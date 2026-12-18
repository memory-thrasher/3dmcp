"""Self-tests for cadlib.threads — run: .venv/bin/python tools/cadlib/test_cadlib.py

Covers the plan-T2 acceptance bar:
- bolt + nut pair watertight (kernel-valid and mesh-level via trimesh)
- measured clearance within band (bracketing interference test: no
  interference at clearance c; interference at c + 0.01 proves the gap is
  real and bounded)
- pitch exact (band z-extent + volume linearity in band height)

Uses grommet-representative numbers: pitch 2 mm, major r 4.0, root r 3.675,
radial clearance 0.05 mm, 60 deg included flank angle.
"""

from __future__ import annotations

import math
import sys
import tempfile
from pathlib import Path

from build123d import Align, Cylinder, Location, export_stl
import trimesh

from threads import thread_ridge, external_thread, threaded_nut, _volume

# Grommet-representative parameters (baseline/NOTES_qwen_direct.md).
PITCH = 2.0
MAJOR_R = 4.0
ROOT_R = 3.675
CLEARANCE = 0.05
CLEARANCE_BAND = (0.02, 0.15)
BAND_H = 3.0          # 1.5 turns
BAND_Z = 0.5
BOLT_CORE_H = 6.0
NUT_OUTER_R = 5.0
NUT_H = 4.0

_results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    _results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))


def export_stl_mesh(shape, path: Path) -> trimesh.Trimesh:
    export_stl(shape, str(path))
    return trimesh.load(str(path))


def test_ridge_geometry():
    ridge = thread_ridge(MAJOR_R, ROOT_R, PITCH, BAND_H)
    bb = ridge.bounding_box()
    check("ridge: z-extent == band_height",
          abs((bb.max.Z - bb.min.Z) - BAND_H) < 1e-3,
          f"z=({bb.min.Z:.4f}, {bb.max.Z:.4f})")
    check("ridge: radial extent == major diameter",
          abs((bb.max.X - bb.min.X) - 2 * MAJOR_R) < 0.02
          and abs((bb.max.Y - bb.min.Y) - 2 * MAJOR_R) < 0.02,
          f"xy=({bb.max.X - bb.min.X:.4f}, {bb.max.Y - bb.min.Y:.4f})")

    # Volume affine in band height: V(h) = k*h - 2e (e = constant end-trim
    # effect), so successive differences over geometrically doubling bands
    # must double exactly: (V(16p)-V(8p)) == 2*(V(8p)-V(4p)).
    v4 = _volume(thread_ridge(MAJOR_R, ROOT_R, PITCH, 4 * PITCH))
    v8 = _volume(thread_ridge(MAJOR_R, ROOT_R, PITCH, 8 * PITCH))
    v16 = _volume(thread_ridge(MAJOR_R, ROOT_R, PITCH, 16 * PITCH))
    d1, d2 = v8 - v4, v16 - v8
    check("ridge: volume affine in band height (pitch consistent)",
          abs(d2 - 2.0 * d1) < 0.02 * abs(d1), f"d1={d1:.3f} d2={d2:.3f}")

    # Loose analytic sanity: V ~ A_trap * 2*pi*r_mid * turns (Pappus, +/-10%).
    depth = (MAJOR_R - ROOT_R) / 2.0
    crest_w = 0.25 * PITCH
    root_w = crest_w + 2.0 * depth * math.tan(math.radians(30.0))
    area = (crest_w + root_w) / 2.0 * (2 * depth + 0.05)
    mid_r = (MAJOR_R + ROOT_R) / 2.0
    turns = BAND_H / PITCH
    v_approx = area * 2.0 * math.pi * mid_r * turns
    v_actual = _volume(ridge)
    check("ridge: volume within 10% of Pappus approximation",
          abs(v_actual - v_approx) / v_approx < 0.10,
          f"actual={v_actual:.2f} approx={v_approx:.2f}")

    # Lefthand mirror sanity: same volume.
    lh = _volume(thread_ridge(MAJOR_R, ROOT_R, PITCH, BAND_H, lefthand=True))
    check("ridge: lefthand volume matches righthand",
          abs(lh - v_actual) / v_actual < 1e-6, f"lh={lh:.2f}")


def test_bolt_watertight():
    bolt = external_thread(MAJOR_R, ROOT_R, PITCH, BAND_H,
                           band_z=BAND_Z, core_height=BOLT_CORE_H)
    check("bolt: kernel-valid solid", bool(bolt.is_valid))
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent.parent.parent / ".pi" / "tmp") as td:
        m = export_stl_mesh(bolt, Path(td) / "bolt.stl")
        check("bolt: mesh watertight", m.is_watertight)
        check("bolt: mesh winding consistent", m.is_winding_consistent)
        bb = m.bounds
        check("bolt: mesh bbox == 8 x 8 x 6",
              abs((bb[1][0] - bb[0][0]) - 2 * MAJOR_R) < 0.02
              and abs(bb[1][2] - bb[0][2] - BOLT_CORE_H) < 1e-3,
              f"extents={bb[1] - bb[0]}")
        check("bolt: mesh volume positive and sane",
              m.volume > 0 and m.volume < 400.0, f"vol={m.volume:.2f}")
    return bolt


def test_nut_watertight():
    nut = threaded_nut(NUT_OUTER_R, NUT_H, MAJOR_R, ROOT_R, PITCH, BAND_H,
                       band_z=BAND_Z, clearance=CLEARANCE)
    check("nut: kernel-valid solid", bool(nut.is_valid))
    with tempfile.TemporaryDirectory(dir=Path(__file__).parent.parent.parent / ".pi" / "tmp") as td:
        m = export_stl_mesh(nut, Path(td) / "nut.stl")
        check("nut: mesh watertight", m.is_watertight)
        check("nut: mesh winding consistent", m.is_winding_consistent)
        bb = m.bounds
        check("nut: mesh bbox == 10 x 10 x 4",
              abs((bb[1][0] - bb[0][0]) - 2 * NUT_OUTER_R) < 1e-3
              and abs((bb[1][2] - bb[0][2]) - NUT_H) < 1e-3,
              f"extents={bb[1] - bb[0]}")
    return nut


def test_clearance_bracket(bolt, nut):
    # No interference at nominal clearance.
    inter = _volume(bolt.intersect(nut)) if bolt.intersect(nut) else 0.0
    check("pair: no interference at clearance 0.05", inter < 1e-6,
          f"vol={inter:.2e}")

    # Interference at clearance + 0.01 proves the gap is real and bounded.
    # Variant bolt: same core, ridge profile expanded by 0.06 instead of 0.
    ridge_variant = thread_ridge(MAJOR_R, ROOT_R, PITCH, BAND_H,
                                 clearance=CLEARANCE + 0.01)
    ridge_variant = ridge_variant.moved(Location((0, 0, BAND_Z)))
    core = Cylinder(radius=ROOT_R, height=BOLT_CORE_H,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
    bolt_variant = core.fuse(ridge_variant)
    inter2 = _volume(bolt_variant.intersect(nut)) if bolt_variant.intersect(nut) else 0.0
    check("pair: interferes at clearance 0.06 (gap bounded)", inter2 > 1e-3,
          f"vol={inter2:.4f}")

    lo, hi = CLEARANCE, CLEARANCE + 0.01
    check("clearance bracket inside spec band",
          CLEARANCE_BAND[0] <= lo and hi <= CLEARANCE_BAND[1],
          f"measured gap in [{lo}, {hi}] mm, band {CLEARANCE_BAND}")


def main() -> int:
    test_ridge_geometry()
    bolt = test_bolt_watertight()
    nut = test_nut_watertight()
    test_clearance_bracket(bolt, nut)

    n_fail = sum(1 for _, ok, _ in _results if not ok)
    print(f"\n{len(_results) - n_fail}/{len(_results)} checks passed")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())