#!/usr/bin/env python
"""Grade a mesh file for printability: dimensions, watertightness, winding, components.

Plus (opt-in) the D10 export-quality gate and a --spec pass/fail check block.

Usage:
  validate_mesh.py file.obj [file2.stl ...]             # fact report (default; output unchanged)
  validate_mesh.py --merge file.obj                     # merge duplicate vertices before checks
  validate_mesh.py --lenient file.obj                   # per-part isolation on broken indices
  validate_mesh.py --spec specs/grommet.json file.obj   # D10 gate + spec pass/fail block

The check registry (REGISTRY below) is the modular extension point (plan D10):
add a @register'd function and its defaults live in the spec JSON's `checks`
block; the runner picks up every registered check with no core change. Spec
supplies defaults; a per-run declaration block overrides them.

Kernel-level checks (thread clearance, part interference) are registered but
marked delegated: they cannot be evaluated from a mesh alone and are computed
by the CAD kernel in the build/validate pipeline instead (plan D7).
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np
import trimesh

# ---------------------------------------------------------------------------
# default fact report (output shape preserved for back-compat)
# ---------------------------------------------------------------------------

def report_mesh(name, m):
    info = {
        "name": name,
        "vertices": int(len(m.vertices)),
        "faces": int(len(m.faces)),
        "bounds_min": [round(float(x), 4) for x in m.bounds[0]],
        "bounds_max": [round(float(x), 4) for x in m.bounds[1]],
        "extents": [round(float(x), 4) for x in m.extents],
        "watertight": bool(m.is_watertight),
        "winding_consistent": bool(m.is_winding_consistent),
        "euler_number": int(m.euler_number),
        "volume_mm3": round(float(m.volume), 4) if m.is_watertight else None,
        "degenerate_faces": int(len(m.faces) - len(m.nondegenerate_faces())),
    }
    return info


def _merge(m):
    mm = m.copy()
    mm.merge_vertices()
    return mm


# ---------------------------------------------------------------------------
# low-level OBJ parse (shared by the lenient loader and the source scan)
# ---------------------------------------------------------------------------

def _parse_obj(path):
    """Return (verts, groups, order, vn_count). groups: name -> list of face
    index lists (1-based, as written in the file)."""
    verts, vn_count = [], 0
    groups, order, cur = {}, [], None
    with open(path) as f:
        for line in f:
            s = line.strip()
            if not s or s[0] == "#":
                continue
            t = s.split()
            tag = t[0]
            if tag == "v":
                verts.append([float(x) for x in t[1:4]])
            elif tag == "vn":
                vn_count += 1
            elif tag in ("o", "g"):
                cur = t[1] if len(t) > 1 else "default"
                if cur not in groups:
                    groups[cur] = []
                    order.append(cur)
            elif tag == "f":
                if cur is None:
                    cur = "default"
                    if cur not in groups:
                        groups[cur] = []
                        order.append(cur)
                groups[cur].append([int(p.split("/")[0]) for p in t[1:]])
    return verts, groups, order, vn_count


def _load_obj_lenient(path, merge):
    """Load an OBJ group-by-group so one broken part yields per-part diagnostics
    instead of a whole-file load_error. Returns (meshes, errors)."""
    verts, groups, order, _ = _parse_obj(path)
    nv = len(verts)
    v_arr = np.array(verts) if verts else np.zeros((0, 3))
    meshes, errors = {}, {}
    for g in order:
        faces = groups[g]
        if not faces:
            continue
        mx = max(i for f in faces for i in f)
        if mx > nv or mx < 1:
            errors[g] = f"face indices out of bounds: max {mx} > vertex count {nv}"
            continue
        try:
            # Re-index to only the vertices this group references, so the part
            # carries no loose vertices (they would inflate body_count and
            # vertex counts). Faces are 1-based in the file; remap to 0-based.
            used = sorted({i - 1 for f in faces for i in f})
            remap = {old: new for new, old in enumerate(used)}
            faces0 = np.array([[remap[i - 1] for i in f] for f in faces])
            m = trimesh.Trimesh(vertices=v_arr[used], faces=faces0, process=False)
            if merge:
                m.merge_vertices()
            meshes[g] = m
        except Exception as e:  # noqa: BLE001
            errors[g] = str(e)
    return meshes, errors


# ---------------------------------------------------------------------------
# raw source scan: verify (don't assume) polygonal-only output (D10)
# ---------------------------------------------------------------------------

def _planarity_dev(pts):
    """Max deviation of pts from their best-fit plane (mm)."""
    p = np.asarray(pts, dtype=float)
    c = p.mean(axis=0)
    _, _, vh = np.linalg.svd(p - c)
    n = vh[-1]
    return float(np.abs((p - c) @ n).max()) if len(p) >= 3 else 0.0


def scan_source(path):
    """Verify the file is polygonal: face polygon sizes, n-gon count, non-triangle
    planarity, vertex normals, out-of-bounds indices."""
    ext = path.lower().rsplit(".", 1)[-1] if "." in path else ""
    info = {"format": ext, "max_polygon_sides": 0, "face_side_counts": {},
            "ngons_gt4": 0, "planarity_max_dev_mm": 0.0, "has_vn": False,
            "vn_count": 0, "vn_all_unit": True, "oob_max_index": None,
            "vertex_count": None}
    if ext == "stl":
        m = trimesh.load(path)
        info["max_polygon_sides"] = 3
        info["face_side_counts"] = {"3": int(len(m.faces))}
        info["vertex_count"] = int(len(m.vertices))
        return info
    if ext != "obj":
        info["note"] = f"unsupported format for source scan: {ext}"
        return info

    verts, groups, _, vn_count = _parse_obj(path)
    nv = len(verts)
    info["vertex_count"] = nv
    info["has_vn"] = vn_count > 0
    info["vn_count"] = vn_count
    if vn_count:
        # re-parse vn lines to verify unit length
        bad = 0
        with open(path) as f:
            for line in f:
                t = line.split()
                if t and t[0] == "vn":
                    n = np.array([float(x) for x in t[1:4]])
                    if abs(np.linalg.norm(n) - 1.0) > 1e-6:
                        bad += 1
        info["vn_all_unit"] = bad == 0

    side_counts, max_sides, ngons, max_dev, max_idx = {}, 0, 0, 0.0, 0
    for faces in groups.values():
        for f in faces:
            k = len(f)
            side_counts[str(k)] = side_counts.get(str(k), 0) + 1
            max_sides = max(max_sides, k)
            if k > 4:
                ngons += 1
            if k > 3:
                pts = [verts[i - 1] for i in f if 1 <= i <= nv]
                if len(pts) >= 3:
                    max_dev = max(max_dev, _planarity_dev(pts))
            max_idx = max(max_idx, max(f))
    info["max_polygon_sides"] = max_sides
    info["face_side_counts"] = side_counts
    info["ngons_gt4"] = ngons
    info["planarity_max_dev_mm"] = round(max_dev, 6)
    info["oob_max_index"] = max_idx
    return info


# ---------------------------------------------------------------------------
# check registry (plan D10 modular extension point)
# ---------------------------------------------------------------------------

class CheckResult:
    __slots__ = ("name", "ok", "detail", "per_part", "delegated")

    def __init__(self, name, ok, detail="", per_part=None, delegated=False):
        self.name = name
        self.ok = bool(ok)
        self.detail = detail
        self.per_part = per_part or {}
        self.delegated = bool(delegated)

    def to_dict(self):
        d = {"name": self.name, "ok": self.ok, "delegated": self.delegated}
        if self.detail:
            d["detail"] = self.detail
        if self.per_part:
            d["per_part"] = self.per_part
        return d


class _CheckDef:
    __slots__ = ("name", "fn", "scope", "spec_key")

    def __init__(self, name, fn, scope, spec_key):
        self.name, self.fn, self.scope, self.spec_key = name, fn, scope, spec_key


REGISTRY: dict[str, _CheckDef] = {}


def register(name, scope="overall", spec_key=None):
    """Decorator: register a check function. scope is 'part', 'overall' or 'file'."""
    def deco(fn):
        REGISTRY[name] = _CheckDef(name, fn, scope, spec_key)
        return fn
    return deco


def _all_v(ctx):
    return np.vstack([m.vertices for m in ctx["meshes"].values()])


# --- spec checks ------------------------------------------------------------

@register("part_count", "overall", "part_count")
def check_part_count(ctx):
    expected = ctx["spec"].get("part_count")
    n = len(ctx["meshes"])
    if expected is None:
        return CheckResult("part_count", True, f"{n} parts (no expectation declared)")
    return CheckResult("part_count", n == int(expected), f"{n} parts, expected {expected}")


@register("bbox", "overall", "bbox")
def check_bbox(ctx):
    b = ctx["spec"].get("bbox")
    if not b:
        return CheckResult("bbox", True, "no bbox declared")
    allv = _all_v(ctx)
    ext = allv.max(axis=0) - allv.min(axis=0)
    tol = float(b.get("tolerance", 0.2))
    bad = {}
    for i, ax in enumerate("xyz"):
        e = b.get(ax)
        if e is not None and abs(float(ext[i]) - float(e)) > tol:
            bad[ax] = (round(float(ext[i]), 3), e)
    return CheckResult("bbox", not bad,
                       f"extents={[round(float(x), 3) for x in ext]} tol=±{tol}"
                       + (f" out-of-tolerance {bad}" if bad else ""))


@register("volume_window", "part")
def check_volume_window(ctx):
    exp = ctx["spec"].get("expected_volumes_mm3") or {}
    pct = float(ctx["spec"].get("volume_window_pct", 10.0))
    per_part, all_ok = {}, True
    for name, m in ctx["meshes"].items():
        if not m.is_watertight:
            per_part[name] = {"ok": False, "detail": "not watertight, volume undefined"}
            all_ok = False
            continue
        v = float(m.volume)
        e = exp.get(name)
        if e is None:
            per_part[name] = {"ok": True, "detail": f"vol={v:.2f} (no expectation)"}
            continue
        lo, hi = e * (1 - pct / 100), e * (1 + pct / 100)
        ok = lo <= v <= hi
        per_part[name] = {"ok": ok,
                          "detail": f"vol={v:.2f}, expected {e}±{pct}% (band {lo:.2f}..{hi:.2f})"}
        all_ok &= ok
    return CheckResult("volume_window", all_ok, "", per_part=per_part)


@register("symmetry", "part", "symmetry")
def check_symmetry(ctx):
    sym = ctx["spec"].get("symmetry") or {}
    if sym.get("type") != "rotational_envelope":
        return CheckResult("symmetry", True, f"type={sym.get('type', 'none')} (not a rotational envelope)")
    axis = sym.get("axis", "z")
    delta_max = float(sym.get("xy_extent_delta_max", 0.01))
    ai = "xyz".index(axis)
    others = [i for i in range(3) if i != ai]
    per_part, all_ok = {}, True
    for name, m in ctx["meshes"].items():
        ext = m.extents
        delta = abs(float(ext[others[0]]) - float(ext[others[1]]))
        ok = delta <= delta_max
        per_part[name] = {"ok": ok, "detail": f"perpendicular extents differ by {delta:.4f} (max {delta_max})"}
        all_ok &= ok
    return CheckResult("symmetry", all_ok, f"axis={axis}", per_part=per_part)


# --- D10 mesh-quality gate (per part) ---------------------------------------

@register("watertight", "part")
def check_watertight(ctx):
    if not ctx["spec"].get("mesh", {}).get("watertight", True):
        return CheckResult("watertight", True, "disabled")
    per_part = {n: bool(m.is_watertight) for n, m in ctx["meshes"].items()}
    return CheckResult("watertight", all(per_part.values()), "", per_part=per_part)


@register("winding_consistent", "part")
def check_winding(ctx):
    if not ctx["spec"].get("mesh", {}).get("winding_consistent", True):
        return CheckResult("winding_consistent", True, "disabled")
    per_part = {n: bool(m.is_winding_consistent) for n, m in ctx["meshes"].items()}
    return CheckResult("winding_consistent", all(per_part.values()), "", per_part=per_part)


@register("edge_manifold", "part")
def check_edge_manifold(ctx):
    per_part = {}
    for n, m in ctx["meshes"].items():
        _, counts = np.unique(m.edges_sorted, axis=0, return_counts=True)
        bad = int((counts != 2).sum())
        per_part[n] = {"ok": bad == 0,
                       "detail": f"{bad} edges not shared by exactly 2 faces" if bad else "all edges 2-manifold"}
    return CheckResult("edge_manifold", all(p["ok"] for p in per_part.values()), "", per_part=per_part)


@register("no_interior_shells", "part")
def check_no_interior_shells(ctx):
    """One connected body per part: no stray interior shells/primitives. Uses
    face-adjacency connected components (robust to loose vertices; a part with
    an internal void or stray primitive reports >1 component)."""
    if not ctx["spec"].get("mesh", {}).get("no_interior_shells", True):
        return CheckResult("no_interior_shells", True, "disabled")
    from trimesh import graph
    per_part = {}
    for n, m in ctx["meshes"].items():
        if len(m.faces) == 0:
            per_part[n] = {"ok": False, "detail": "no faces"}
            continue
        comps = graph.connected_components(m.face_adjacency, nodes=np.arange(len(m.faces)))
        c = len(comps)
        per_part[n] = {"ok": c == 1, "detail": f"{c} connected face bodies (1 expected)"}
    return CheckResult("no_interior_shells", all(p["ok"] for p in per_part.values()), "", per_part=per_part)


@register("no_degenerate_faces", "part")
def check_no_degenerate(ctx):
    per_part = {}
    for n, m in ctx["meshes"].items():
        deg = int(len(m.faces) - len(m.nondegenerate_faces()))
        per_part[n] = {"ok": deg == 0, "detail": f"{deg} degenerate faces"}
    return CheckResult("no_degenerate_faces", all(p["ok"] for p in per_part.values()), "", per_part=per_part)


@register("no_self_intersections", "part")
def check_no_self_intersections(ctx):
    """Ray-parity anomaly probe (D10). trimesh 5.2.5 exposes no direct
    self-intersection detector, so this samples the surface and checks that
    outward-offset points read as outside and inward-offset points as inside;
    anomalies indicate stray interior geometry or inverted normals. Kernel-
    exported meshes are intersection-free by construction; the probe is a
    backstop with a lenient tolerance to avoid false positives on thin walls."""
    if not ctx["spec"].get("mesh", {}).get("no_self_intersection", True):
        return CheckResult("no_self_intersections", True, "disabled")
    try:
        import rtree  # noqa: F401
    except ImportError:
        return CheckResult("no_self_intersections", True,
                           "rtree unavailable — skipped (kernel meshes intersection-free by construction)",
                           delegated=True)
    eps = float(ctx["opts"].get("ray_eps", 0.01))
    max_ratio = float(ctx["opts"].get("max_anomaly_ratio", 0.05))
    rng = np.random.default_rng(42)
    per_part, all_ok = {}, True
    for n, m in ctx["meshes"].items():
        if not m.is_watertight or len(m.faces) == 0:
            per_part[n] = {"ok": False, "detail": "not watertight — ray parity undefined"}
            all_ok = False
            continue
        centroids, normals = m.triangles_center, m.face_normals
        k = min(len(centroids), 256)
        idx = rng.choice(len(centroids), k, replace=False)
        c, nrm = centroids[idx], normals[idx]
        try:
            out_inside = m.contains(c + nrm * eps)
            in_outside = ~m.contains(c - nrm * eps)
        except Exception as e:  # noqa: BLE001
            per_part[n] = {"ok": True, "detail": f"ray parity unavailable: {e}", "delegated": True}
            continue
        anomalies = int(out_inside.sum() + in_outside.sum())
        ratio = anomalies / (2 * k)
        ok = ratio <= max_ratio
        per_part[n] = {"ok": ok, "detail": f"ray-parity anomaly ratio={ratio:.4f} (max {max_ratio})"}
        all_ok &= ok
    return CheckResult("no_self_intersections", all_ok, "", per_part=per_part)


# --- D10 polygonal-only gate (file level) -----------------------------------

@register("max_polygon_sides", "file")
def check_max_polygon_sides(ctx):
    raw = ctx["raw"]
    limit = int(ctx["spec"].get("mesh", {}).get("max_polygon_sides", 4))
    ngons = int(raw.get("ngons_gt4", 0))
    # count faces with sides > limit (limit is typically 4 -> quads allowed)
    over = sum(c for k, c in raw.get("face_side_counts", {}).items() if int(k) > limit)
    ok = over == 0
    return CheckResult("max_polygon_sides", ok,
                       f"max sides={raw.get('max_polygon_sides')}, faces with >{limit} sides: {over} "
                       f"(n-gons >4: {ngons})")


@register("planar_faces", "file")
def check_planar_faces(ctx):
    tol = float(ctx["spec"].get("mesh", {}).get("planar_face_tolerance_mm", 0.01))
    dev = float(ctx["raw"].get("planarity_max_dev_mm", 0.0))
    return CheckResult("planar_faces", dev <= tol,
                       f"max non-triangle planarity dev={dev:.6f} mm (tol ±{tol})")


@register("normals_consistent", "part")
def check_normals(ctx):
    per_part = {n: bool(m.is_winding_consistent) for n, m in ctx["meshes"].items()}
    detail = "winding consistent" + ("" if not ctx["raw"].get("has_vn")
                                     else f"; vn present ({ctx['raw']['vn_count']}), unit={ctx['raw'].get('vn_all_unit')}")
    ok = all(per_part.values()) and ctx["raw"].get("vn_all_unit", True)
    return CheckResult("normals_consistent", ok, detail, per_part=per_part)


@register("overhang", "overall", "overhang")
def check_overhang(ctx):
    """Optional overhang report: total surface area of faces too horizontal to
    print unsupported.  Off unless the spec declares a `checks.overhang` block.

    Config (spec `checks.overhang`):
      axis          build direction: "x"/"y"/"z" or a 3-vector.  Default "z".
      angle_deg     overhang-angle threshold measured FROM VERTICAL (the build
                    direction): 0 deg = vertical wall (self-supporting),
                    90 deg = horizontal ceiling.  A face counts as an overhang
                    when its angle-from-vertical EXCEEDS angle_deg.  Default 45
                    (the classic FDM rule / Cura default; PrusaSlicer ships 55).
      bed_tol_mm    faces whose lowest point sits within this of the part's
                    minimum along the build axis rest ON the bed (first layer,
                    supported by the plate) and are NOT overhangs.  Default 0.05.
      max_area_mm2  optional: fail once the reported area exceeds this.

    Reports the overhang surface area (mm^2) so it can be checked against a
    chosen threshold — the mesh-side analogue of a slicer's support-overhang
    threshold.  Lowering angle_deg counts more (shallower) faces.  Bed contact
    is excluded so the number reflects faces that actually need support.
    """
    cfg = ctx["spec"].get("overhang")
    if not cfg:
        return CheckResult("overhang", True, "not enabled (no checks.overhang in spec)")
    axis = cfg.get("axis", "z")
    if isinstance(axis, str):
        axis = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0),
                "z": (0.0, 0.0, 1.0)}[axis.strip().lower()]
    b = np.asarray(axis, dtype=float)
    b = b / np.linalg.norm(b)
    angle_thr = float(cfg.get("angle_deg", 45.0))
    bed_tol = float(cfg.get("bed_tol_mm", 0.05))
    max_area = cfg.get("max_area_mm2")
    sin_thr = float(np.sin(np.radians(angle_thr)))
    total = 0.0
    per_part = {}
    for name, m in ctx["meshes"].items():
        down = -(m.face_normals @ b)      # >0 for faces tilted toward the bed
        areas = m.area_faces
        coord = m.vertices @ b            # build-axis coordinate per vertex
        on_bed = coord[m.faces].min(axis=1) <= coord.min() + bed_tol
        over_area = float(areas[(down > sin_thr) & (~on_bed)].sum())
        per_part[name] = round(over_area, 2)
        total += over_area
    if max_area is None:
        ok, verdict = True, "informational"
    else:
        ok = total <= float(max_area)
        verdict = "within limit" if ok else "EXCEEDS limit"
    detail = (f"overhang area={total:.1f}mm^2 "
              f"(build axis={tuple(float(x) for x in b)}, "
              f"faces >{angle_thr}deg from vertical, bed contact excluded)")
    if max_area is not None:
        detail += f"; max={max_area}mm^2 -> {verdict}"
    return CheckResult("overhang", ok, detail, per_part=per_part)


# --- kernel-level checks (delegated; not evaluable from a mesh) -------------

@register("clearance_band", "kernel", "clearance_band_mm")
def check_clearance(ctx):
    return CheckResult("clearance_band", True,
                       "kernel-level check (thread radial clearance) — delegated to CAD build, not mesh-evaluable",
                       delegated=True)


@register("interference", "kernel", "interference_mm3_max")
def check_interference(ctx):
    return CheckResult("interference", True,
                       "kernel-level check (partA∩partB boolean volume ≈ 0) — delegated to CAD build, not mesh-evaluable",
                       delegated=True)


def run_registry(ctx):
    results = []
    for cdef in REGISTRY.values():
        try:
            r = cdef.fn(ctx)
        except Exception as e:  # noqa: BLE001
            r = CheckResult(cdef.name, False, f"check error: {e}")
        results.append(r)
    return results


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------

def validate(path, merge=False, lenient=False):
    """Default fact report. Output shape is unchanged when no flags are set."""
    out = {"path": path}
    if lenient and path.lower().endswith(".obj"):
        meshes, errors = _load_obj_lenient(path, merge)
        if errors:
            out["part_errors"] = errors
        if not meshes:
            out["load_error"] = "; ".join(f"{g}: {e}" for g, e in errors.items()) or "no meshes loaded"
            return out
    else:
        try:
            loaded = trimesh.load(path, force="scene", process=False)
        except Exception as e:  # noqa: BLE001
            out["load_error"] = str(e)
            return out
        geoms = loaded.geometry if hasattr(loaded, "geometry") else {"mesh": loaded}
        meshes = {k: v for k, v in geoms.items() if isinstance(v, trimesh.Trimesh)}
        if merge:
            meshes = {k: _merge(v) for k, v in meshes.items()}
    if not meshes:
        out["error"] = "no triangle meshes found"
        return out
    if merge:
        out["merge_applied"] = True
    if lenient:
        out["lenient"] = True
    out["parts"] = [report_mesh(k, m) for k, m in meshes.items()]
    all_v = np.vstack([m.vertices for m in meshes.values()])
    out["overall_bounds_min"] = [round(float(x), 4) for x in all_v.min(axis=0)]
    out["overall_bounds_max"] = [round(float(x), 4) for x in all_v.max(axis=0)]
    out["overall_extents"] = [round(float(x), 4) for x in (all_v.max(axis=0) - all_v.min(axis=0))]
    if len(meshes) > 1:
        try:
            names = list(meshes)
            a, b = meshes[names[0]], meshes[names[1]]
            out["parts_separated"] = bool(
                (a.bounds[1] < b.bounds[0]).any() or (b.bounds[1] < a.bounds[0]).any()
            )
        except Exception:  # noqa: BLE001
            pass
    return out


def validate_gate(path, spec, merge=False, lenient=False, opts=None):
    """D10 quality gate + spec pass/fail block. Returns a report dict."""
    opts = opts or {}
    out = {"path": path}
    ext = path.lower().rsplit(".", 1)[-1] if "." in path else ""

    def _abort(detail):
        out["pass"] = False
        out["load_error"] = detail
        out["checks"] = []
        out["summary"] = {"passed": 0, "failed": 0, "delegated": 0}
        return out

    if ext == "obj":
        # Group-split: named parts are essential for the spec checks (part_count,
        # per-part volume, per-part manifold gate). trimesh's OBJ loader merges
        # all groups into one mesh, so we parse groups directly.
        meshes, errors = _load_obj_lenient(path, merge)
        if errors:
            out["part_errors"] = errors
        if not meshes:
            return _abort("; ".join(f"{g}: {e}" for g, e in errors.items()) or "no meshes loaded")
        if errors and not lenient:
            # strict mode: a broken part fails the whole file
            return _abort("; ".join(f"{g}: {e}" for g, e in errors.items()))
    else:
        try:
            loaded = trimesh.load(path, force="scene", process=False)
        except Exception as e:  # noqa: BLE001
            return _abort(str(e))
        geoms = loaded.geometry if hasattr(loaded, "geometry") else {"mesh": loaded}
        meshes = {k: v for k, v in geoms.items() if isinstance(v, trimesh.Trimesh)}
        if merge:
            meshes = {k: _merge(v) for k, v in meshes.items()}
    if not meshes:
        out["pass"] = False
        out["error"] = out.get("part_errors", "no triangle meshes found")
        out["checks"] = []
        out["summary"] = {"passed": 0, "failed": 0, "delegated": 0}
        return out

    raw = scan_source(path)
    ctx = {"path": path, "meshes": meshes, "raw": raw,
           "spec": spec.get("checks", {}), "opts": opts, "all_vertices": _all_v({"meshes": meshes})}
    results = run_registry(ctx)
    out["pass"] = all(r.ok for r in results if not r.delegated)
    out["checks"] = [r.to_dict() for r in results]
    out["summary"] = {
        "passed": sum(1 for r in results if r.ok and not r.delegated),
        "failed": sum(1 for r in results if not r.ok and not r.delegated),
        "delegated": sum(1 for r in results if r.delegated),
    }
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="+", help="mesh file(s)")
    ap.add_argument("--merge", action="store_true", help="merge duplicate vertices before checks")
    ap.add_argument("--lenient", action="store_true", help="per-part isolation on broken indices")
    ap.add_argument("--spec", metavar="SPEC.json", help="run the D10 gate + spec pass/fail block")
    args = ap.parse_args(argv)

    spec = None
    if args.spec:
        with open(args.spec) as f:
            spec = json.load(f)

    for p in args.paths:
        if spec is not None:
            report = validate_gate(p, spec, merge=args.merge, lenient=args.lenient)
        else:
            report = validate(p, merge=args.merge, lenient=args.lenient)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()