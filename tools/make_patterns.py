#!/usr/bin/env python3
"""make_patterns.py — build the requested grommet / sleeve patterns as STL.

Applies the standing conventions in specs/CONVENTIONS.md:
  - flange = OD + 10 mm (5 mm per side beyond the OD)
  - bolt barrel >= 2 full thread turns, cap ~1.5 turns
  - radial clearance 0.15 mm (FDM), thread depth ~0.55 mm (OD-10/12 family)
  - flares at both mouths so a cable leads in

Patterns (5 STL files):
  1. grommet_12_6_5   OD 12 / ID 6.5, two-piece threaded   -> part_a + part_b
  2. sleeve_12_11     OD 12 / ID 11, one-piece, no thread  -> single STL
  3. window grommet   OD 9, rectangular window 5.2 x 2.7   -> part_a + part_b
     (interim name grommet_9_5_2x2_7 — the grommet-{OD}-{ID} convention assumes
      a ROUND bore; awaiting Sid's confirmation for the rectangular case.
      OD 9 chosen by Sid 2026-12-22: drops into a 3/8" (9.525 mm) drilled hole
      with ~0.5 mm margin.)

Usage:  .venv/bin/python tools/make_patterns.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import numpy as np
import trimesh
from build123d import (
    Align, Box, Cone, Cylinder, Location, Plane, Rectangle,
    BuildPart, BuildSketch, loft, export_stl,
)
import cadlib
from cadlib.export import shape_to_trimesh

OUT = ROOT / "patterns"
SCRATCH = str(ROOT / ".pi" / "tmp")

PITCH = 2.0
CLEARANCE = 0.15
ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)


def rect_frustum(w0, h0, w1, h1, height):
    """Solid lofted from rect(w0 x h0) at z=0 to rect(w1 x h1) at z=height."""
    with BuildPart() as bp:
        with BuildSketch(Plane.XY) as _s0:
            Rectangle(w0, h0)
        with BuildSketch(Plane.XY.offset(height)) as _s1:
            Rectangle(w1, h1)
        loft()
    return bp.part


# --------------------------------------------------------------------------
# two-piece threaded grommet with a ROUND bore (grommet_12_6_5)
# --------------------------------------------------------------------------
def build_round_grommet(major_r, root_r, bore_r, flange_r, flange_h,
                        bolt_band_h, bolt_band_z, bolt_core_h,
                        cap_outer_r, cap_h, cap_skirt_h, cap_plate_t,
                        cap_band_h, cap_passage_r, cap_passage_overlap,
                        flare_bot_r, flare_bot_h, flare_top_r, flare_top_h):
    # part_a: threaded spigot + flange, round bore cut through, conical flares
    bolt = cadlib.threaded_bolt(major_r, root_r, PITCH, bolt_band_h,
                                band_z=bolt_band_z, core_height=bolt_core_h)
    flange = Cylinder(flange_r, flange_h, align=ALIGN)
    part_a = bolt.fuse(flange)
    bore = Cylinder(bore_r, bolt_core_h + 2.0, align=ALIGN).moved(
        Location((0, 0, -1.0)))
    part_a = part_a.cut(bore)
    flare_b = Cone(flare_bot_r, bore_r, flare_bot_h, align=ALIGN)
    flare_t = Cone(bore_r, flare_top_r, flare_top_h, align=ALIGN).moved(
        Location((0, 0, bolt_core_h - flare_top_h)))
    part_a = part_a.cut(flare_b).cut(flare_t)

    # part_b: cap in its own frame (z 0..cap_h); core runs through the plate,
    # the (wider) plate passage re-drills the plate region
    blank = Cylinder(cap_outer_r, cap_h, align=ALIGN)
    cutter = cadlib.internal_thread_cutter(major_r, root_r, PITCH, cap_band_h,
                                           clearance=CLEARANCE, band_z=0.0)
    cap = blank.cut(cutter)
    passage = Cylinder(cap_passage_r, cap_plate_t + cap_passage_overlap + 0.05,
                       align=ALIGN).moved(
        Location((0, 0, cap_skirt_h - cap_passage_overlap)))
    cap = cap.cut(passage)
    return part_a, cap


# --------------------------------------------------------------------------
# two-piece threaded grommet with a RECTANGULAR window (window grommet)
# --------------------------------------------------------------------------
def build_window_grommet(major_r, root_r, win_w, win_h, flange_r, flange_h,
                         bolt_band_h, bolt_band_z, bolt_core_h,
                         cap_outer_r, cap_h, cap_skirt_h, cap_plate_t,
                         cap_band_h, cap_passage_r, cap_passage_overlap,
                         bot_flare_w, bot_flare_hrect, bot_flare_axial,
                         top_flare_w, top_flare_hrect, top_flare_axial):
    # part_a: threaded spigot + flange, rectangular window cut through,
    # rectangular (lofted) flares at both mouths
    bolt = cadlib.threaded_bolt(major_r, root_r, PITCH, bolt_band_h,
                                band_z=bolt_band_z, core_height=bolt_core_h)
    flange = Cylinder(flange_r, flange_h, align=ALIGN)
    part_a = bolt.fuse(flange)

    win_len = bolt_core_h + 2.0
    window = Box(win_w, win_h, win_len, align=(Align.CENTER, Align.CENTER, Align.MIN))
    window = window.moved(Location((0, 0, -1.0)))
    part_a = part_a.cut(window)

    # bottom flare: wide at the mouth (z 0), tapering to the window at z=axial
    flare_b = rect_frustum(bot_flare_w, bot_flare_hrect, win_w, win_h, bot_flare_axial)
    # top flare: window at the bottom, wide at the top mouth (z bolt_core_h)
    flare_t = rect_frustum(win_w, win_h, top_flare_w, top_flare_hrect, top_flare_axial)
    flare_t = flare_t.moved(Location((0, 0, bolt_core_h - top_flare_axial)))
    part_a = part_a.cut(flare_b).cut(flare_t)

    # part_b: cap (round plate passage wider than the bolt crest so the
    # overhanging thread clears; the rectangular cable passes through part_a's
    # window and then the cap's round passage)
    blank = Cylinder(cap_outer_r, cap_h, align=ALIGN)
    cutter = cadlib.internal_thread_cutter(major_r, root_r, PITCH, cap_band_h,
                                           clearance=CLEARANCE, band_z=0.0)
    cap = blank.cut(cutter)
    passage = Cylinder(cap_passage_r, cap_plate_t + cap_passage_overlap + 0.05,
                       align=ALIGN).moved(
        Location((0, 0, cap_skirt_h - cap_passage_overlap)))
    cap = cap.cut(passage)
    return part_a, cap


# --------------------------------------------------------------------------
# one-piece flanged sleeve (sleeve_12_11)
# --------------------------------------------------------------------------
def build_sleeve(od_r, id_r, flange_r, flange_h, body_h):
    body = Cylinder(od_r, body_h, align=ALIGN)
    flange = Cylinder(flange_r, flange_h, align=ALIGN)
    sleeve = body.fuse(flange)
    bore = Cylinder(id_r, body_h + 2.0, align=ALIGN).moved(Location((0, 0, -1.0)))
    return sleeve.cut(bore)


# --------------------------------------------------------------------------
def export(shape, name):
    OUT.mkdir(exist_ok=True)
    path = OUT / name
    export_stl(shape, str(path))
    m = shape_to_trimesh(shape, tmp_dir=SCRATCH)
    v = m.vertices
    ext = v.max(axis=0) - v.min(axis=0)
    print(f"  {name}: watertight={m.is_watertight} "
          f"bbox={ext[0]:.2f}x{ext[1]:.2f}x{ext[2]:.2f} "
          f"vol={m.volume:.1f}mm^3 tris={len(m.faces)}")
    return m.is_watertight


def interference(part_a, part_b_asm):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    c = BRepAlgoAPI_Common(part_a.wrapped, part_b_asm.wrapped)
    c.Build()
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(c.Shape(), p)
    return p.Mass()


def main():
    print("building patterns ...")
    ok = True

    # 1) grommet_12_6_5 — OD 12 / ID 6.5, flange+cap OD 22 (+10 standard)
    print("[1] grommet_12_6_5")
    pa, pb = build_round_grommet(
        major_r=6.0, root_r=5.45, bore_r=3.25,          # OD 12 / bore 6.5
        flange_r=11.0, flange_h=2.0,                    # flange/cap OD 22
        bolt_band_h=5.0, bolt_band_z=2.0, bolt_core_h=8.0,   # 2.5 turns
        cap_outer_r=11.0, cap_h=4.0, cap_skirt_h=2.5, cap_plate_t=1.5,
        cap_band_h=3.0,                                 # cap 1.5 turns
        cap_passage_r=6.0 + CLEARANCE + 0.05, cap_passage_overlap=0.05,
        flare_bot_r=4.75, flare_bot_h=1.2,              # bottom flare OD 9.5
        flare_top_r=3.85, flare_top_h=0.5,              # top flare OD 7.7
    )
    ok &= export(pa, "grommet_12_6_5_part_a.stl")
    ok &= export(pb, "grommet_12_6_5_part_b.stl")
    inter = interference(pa, pb.moved(Location((0, 0, 2.0))))
    print(f"  assembly interference = {inter:.9f} mm^3")
    ok &= inter < 1e-6

    # 2) sleeve_12_11 — OD 12 / ID 11, one-piece, flange OD 22 on one side
    print("[2] sleeve_12_11")
    sleeve = build_sleeve(od_r=6.0, id_r=5.5, flange_r=11.0,
                          flange_h=2.0, body_h=8.0)
    ok &= export(sleeve, "sleeve_12_11.stl")

    # 3) window grommet — OD 9, rectangular window 5.2 x 2.7 (interim name).
    #    OD 9 (Sid, 2026-12-22): drops into a 3/8" (9.525 mm) drilled hole with
    #    ~0.5 mm margin; the window corners (r 2.93) sit inside the thread root
    #    (r 3.95) so the threads stay intact and printable.
    print("[3] grommet_9_5_2x2_7 (window grommet, INTERIM NAME)")
    pa_w, pb_w = build_window_grommet(
        major_r=4.5, root_r=3.95,                       # OD 9, depth 0.55
        win_w=5.2, win_h=2.7,                           # rectangular window
        flange_r=9.5, flange_h=2.0,                     # flange/cap OD 19
        bolt_band_h=5.0, bolt_band_z=2.0, bolt_core_h=8.0,   # 2.5 turns
        cap_outer_r=9.5, cap_h=4.0, cap_skirt_h=2.5, cap_plate_t=1.5,
        cap_band_h=3.0,                                 # cap 1.5 turns
        cap_passage_r=4.5 + CLEARANCE + 0.05, cap_passage_overlap=0.05,
        bot_flare_w=6.5, bot_flare_hrect=4.0, bot_flare_axial=1.2,
        top_flare_w=6.0, top_flare_hrect=3.2, top_flare_axial=0.5,
    )
    ok &= export(pa_w, "grommet_9_5_2x2_7_part_a.stl")
    ok &= export(pb_w, "grommet_9_5_2x2_7_part_b.stl")
    inter_w = interference(pa_w, pb_w.moved(Location((0, 0, 2.0))))
    print(f"  assembly interference = {inter_w:.9f} mm^3")
    ok &= inter_w < 1e-6

    print()
    print("ALL PATTERNS BUILT" if ok else "SOME CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())