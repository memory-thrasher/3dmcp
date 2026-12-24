"""Pure pipeline functions — the MCP-wrap-ready core of the tool layer.

NO CLI parsing, NO loop logic, NO LLM calls live here (plan D5/D6 rev 2). Each
function is a deterministic service the agent (or a future MCP server) drives:

  build_request   run generator CAD code in a fresh kernel subprocess
  validate_request  run the D10 gate + spec pass/fail block on a mesh
  render_scene    headless Blender render (log-only, never pass/fail)

``tools/cad_pipeline.py`` is a thin argparse CLI over these; an MCP server can
import them directly with no redesign.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

_TOOLS = Path(__file__).resolve().parent.parent          # tools/
_REPO = _TOOLS.parent                                    # repo root
for _p in (str(_TOOLS),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import validate_mesh  # noqa: E402  (tools/ on path)


def build_request(request_path, out_dir, timeout=120):
    """Execute a generator CAD request in a fresh kernel subprocess.

    Contract: the request script reads its output directory from the env var
    ``CAD_REQUEST_OUT``, imports ``cadlib`` (tools/ is on PYTHONPATH), builds
    its parts, and calls ``cadlib.export_parts({...}, out_dir)``.

    Returns a manifest dict:
      ok, returncode, timings, parts, assembly_obj,
      and on failure: error + verbatim traceback (stderr) for the agent loop.
    """
    request_path = Path(request_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["CAD_REQUEST_OUT"] = str(out_dir)
    env["PYTHONPATH"] = os.pathsep.join([str(_TOOLS), env.get("PYTHONPATH", "")]).rstrip(os.pathsep)

    t0 = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, str(request_path)],
            env=env, capture_output=True, text=True, timeout=timeout, cwd=str(_REPO),
        )
    except subprocess.TimeoutExpired as e:
        return {
            "ok": False, "error": f"build timed out after {timeout}s",
            "timings": {"build_s": round(time.time() - t0, 2)},
            "traceback": (e.stderr or "") if isinstance(e.stderr, str) else "",
        }
    elapsed = round(time.time() - t0, 2)

    manifest = {"ok": proc.returncode == 0, "returncode": proc.returncode,
                "timings": {"build_s": elapsed},
                "stdout": proc.stdout, "stderr": proc.stderr}

    if proc.returncode != 0:
        manifest["error"] = "request script exited nonzero"
        manifest["traceback"] = proc.stderr  # verbatim kernel traceback for the loop
        return manifest

    asm = out_dir / "assembly.obj"
    manifest["assembly_obj"] = str(asm) if asm.exists() else None
    manifest["parts"] = sorted(p.stem for p in out_dir.glob("*.stl"))
    bm = out_dir / "build_manifest.json"
    if bm.exists():
        manifest["detail"] = json.loads(bm.read_text())
    return manifest


def compile_scad(scad_path, out_dir, timeout=120, openscad=None):
    """Compile an OpenSCAD .scad source to STL via the openscad CLI (CGAL).

    This is the OpenSCAD authoring path (Sid, 2026-12-24): the agent writes a
    declarative .scad (union/difference of primitives) instead of imperative
    build123d Python; this function is the deterministic compile step.  The
    post-export validate_request / render_scene are unchanged (they consume the
    STL, so they are tool-agnostic).

    The openscad executable is resolved from: explicit `openscad` arg, then the
    OPENSCAD_BIN env var, then "openscad" on PATH.  QT_QPA_PLATFORM defaults to
    offscreen (headless server) but is never forced if the caller already set it.

    Returns a manifest dict:
      ok, stl, returncode, timings.compile_s, and on failure error + log tail.
    """
    scad_path = Path(scad_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = openscad or os.environ.get("OPENSCAD_BIN") or "openscad"
    out_stl = out_dir / (scad_path.stem + ".stl")

    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")

    t0 = time.time()
    try:
        proc = subprocess.run(
            [exe, "-o", str(out_stl), str(scad_path)],
            env=env, capture_output=True, text=True, timeout=timeout, cwd=str(_REPO),
        )
    except FileNotFoundError:
        return {"ok": False, "error": f"openscad executable not found: {exe}",
                "timings": {"compile_s": round(time.time() - t0, 2)}}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"openscad timed out after {timeout}s",
                "timings": {"compile_s": round(time.time() - t0, 2)}}
    elapsed = round(time.time() - t0, 2)
    ok = proc.returncode == 0 and out_stl.exists()
    manifest = {"ok": ok, "returncode": proc.returncode,
                "timings": {"compile_s": elapsed},
                "log": (proc.stderr or "")[-2000:]}
    if ok:
        manifest["stl"] = str(out_stl)
    else:
        manifest["error"] = "openscad exited nonzero or produced no STL"
    return manifest


def validate_request(mesh_path, spec_path, merge=False, lenient=False):
    """Run the D10 gate + spec pass/fail block. Returns the structured report
    (pass/fail, per-check ok/detail, delegated kernel checks)."""
    spec = json.loads(Path(spec_path).read_text())
    return validate_mesh.validate_gate(str(mesh_path), spec, merge=merge, lenient=lenient)


def render_scene(mesh_path, out_png, blender="/usr/bin/blender", script=None, timeout=300):
    """Headless Blender render of a mesh (assembly OBJ or part STL). Log-only:
    the returned dict records the PNG path and the Blender log tail; this never
    feeds pass/fail (plan D8)."""
    mesh_path = Path(mesh_path)
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    script = Path(script) if script else (_TOOLS / "render_blender.py")
    cmd = [blender, "--background", "--factory-startup", "--python", str(script),
           "--", "--mesh", str(mesh_path), "--out", str(out_png)]
    t0 = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"render timed out after {timeout}s",
                "png": None, "log": ""}
    ok = proc.returncode == 0 and out_png.exists()
    return {
        "ok": ok,
        "png": str(out_png) if out_png.exists() else None,
        "timings": {"render_s": round(time.time() - t0, 2)},
        "log": proc.stderr[-2000:],
    }