#!/usr/bin/env python3
"""make_ssd_cradle.py — build the wall-mount cradle for a 2.5" SATA SSD.

The drive mounts horizontally like a shelf: its long (100 mm) side rests
against the vertical backplate, the shelf cantilevers out from the wall, and
the drive is screwed down into its four BOTTOM mounting holes (the "lower
holes").  The cradle itself bolts to the wall with two M3 bolts whose hex
nuts are captured in spin-proof hex pockets.

Hole pattern is SFF-8201 (2.5" Form Factor Drive Dimensions), verified
against the Seagate laptop-HDD manual and the Intel SSD 530 spec:
  bottom holes 4 PL, M3x0.5:
    rows 14.00 / 90.60 mm from the connector-end datum,
    columns 4.07 mm from each long edge (61.72 mm apart).

Print orientation: shelf flat on the bed.  The four drive-screw holes are
then vertical (clean bores); the two wall-bolt holes are horizontal (small,
3.4 mm, printable); the hex nut pockets are flat-top oriented so their roof
is a short chord rather than a vertex.

Naming (specs/CONVENTIONS.md): one-piece part, no multipart suffix ->
ssd-cradle-2_5.stl  (the drive is a standard 2.5" SATA drive).

Usage:  .venv/bin/python tools/make_ssd_cradle.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import math
import trimesh
from build123d import (
    Align, Axis, Box, Circle, Location, Mode, Plane,
    BuildPart, BuildSketch, BuildLine, Polyline, make_face, Locations,
    RegularPolygon, extrude, export_stl,
)
from cadlib.export import shape_to_trimesh

OUT = ROOT / "patterns"
SCRATCH = str(ROOT / ".pi" / "tmp")

# ---- SFF-8201 drive geometry (mm) -----------------------------------------
DRIVE_L = 100.20          # length (A10 nominal)
DRIVE_W = 69.85           # width
HOLE_ROW = [14.00, 90.60]     # from connector-end datum
HOLE_COL_EDGE = 4.07           # from each long edge
HOLE_COL_SEP = DRIVE_W - 2 * HOLE_COL_EDGE   # 61.71 ~ spec 61.72

# ---- cradle dimensions -----------------------------------------------------
SHELF_L = 104.0           # X, along the wall
BP_T = 4.0                # backplate thickness (Y)
SHELF_T = 4.0             # shelf thickness (Z)
BP_H = 40.0               # backplate height above shelf top (Z)
SHELF_D = 76.0            # shelf depth (Y)

# drive sits with its long side on the backplate front face (Y = BP_T) and
# its connector-end datum at X = -DRIVE_L/2 (centred on the shelf)
DRIVE_X0 = -DRIVE_L / 2.0
SCREW_X = [DRIVE_X0 + r for r in HOLE_ROW]                 # 14.00, 90.60 -> centred
SCREW_Y = [BP_T + HOLE_COL_EDGE, BP_T + DRIVE_W - HOLE_COL_EDGE]  # 8.07, 69.78
SCREW_POINTS = [(x, y) for x in SCREW_X for y in SCREW_Y]

# wall bolts: vertical pair on the backplate, resisting the overturning moment
WALL_BOLT_Z = [10.0, 32.0]      # above the shelf top
WALL_BOLT_D = 3.4               # M3 clearance

# hex nut trap: M3 nut 5.4 A/F x 2.3 thk -> pocket 5.7 A/F x 2.5 deep
NUT_AF = 5.7
NUT_DEPTH = 2.5
NUT_R = NUT_AF / math.sqrt(3.0)   # circumradius of the hex pocket

ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)


def hex_pocket_points():
    """Return the (x, z) centres of the two wall-bolt hex pockets on the
    backplate front face, flat-top oriented (rotation=30 puts a flat chord on
    top so the roof prints as a short bridge, not a vertex)."""
    return [(0.0, z) for z in WALL_BOLT_Z]


def build_cradle():
    with BuildPart() as bp:
        # -- L body: shelf (horizontal) + backplate (vertical), fused --------
        # shelf: X centred, Y from wall (0) outward, Z from 0 up to SHELF_T
        with BuildSketch(Plane.XY) as shelf_sk:
            with BuildLine():
                Polyline(
                    (-SHELF_L / 2, 0), (SHELF_L / 2, 0),
                    (SHELF_L / 2, SHELF_D), (-SHELF_L / 2, SHELF_D),
                    (-SHELF_L / 2, 0),
                )
            make_face()
        extrude(amount=SHELF_T)                       # shelf slab Z 0..4

        # backplate: rises from the shelf at the wall end (Y 0..BP_T)
        with BuildSketch(Plane.XY) as bp_sk:
            with BuildLine():
                Polyline(
                    (-SHELF_L / 2, 0), (SHELF_L / 2, 0),
                    (SHELF_L / 2, BP_T), (-SHELF_L / 2, BP_T),
                    (-SHELF_L / 2, 0),
                )
            make_face()
        extrude(amount=SHELF_T + BP_H)                # backplate Z 0..44

        # -- 4 drive-screw clearance holes, vertical through the shelf -------
        with BuildSketch(Plane.XY.offset(SHELF_T)) as screw_sk:
            with Locations(*SCREW_POINTS):
                Circle(1.7)                           # M3 clearance ~3.4
        extrude(amount=-SHELF_T - 1, mode=Mode.SUBTRACT)

        # -- 2 wall-bolt clearance holes, horizontal through the backplate ---
        # axis along +Y (into the wall).  Plane.XZ normal is -Y, so extrude
        # with a negative amount to go +Y.
        with BuildSketch(Plane.XZ) as bolt_sk:
            with Locations(*[(x, z) for x, z in hex_pocket_points()]):
                Circle(WALL_BOLT_D / 2)
        extrude(amount=-BP_T, mode=Mode.SUBTRACT)     # Y 0..BP_T

        # -- 2 hex nut traps on the back (wall-side) face, recessed ----------
        # Flat-top hex: on Plane.XZ, rotation=0 puts the across-flats axis on
        # Z (verified: Z-extent = A/F = 5.7), so the pocket roof is a flat
        # 5.7 mm chord that bridges cleanly instead of a vertex that droops.
        # Pocket depth NUT_DEPTH from Y=0 inward (+Y, into the plate).
        with BuildSketch(Plane.XZ) as nut_sk:
            with Locations(*[(x, z) for x, z in hex_pocket_points()]):
                RegularPolygon(radius=NUT_R, side_count=6, rotation=0)
        extrude(amount=-NUT_DEPTH, mode=Mode.SUBTRACT)

    return bp.part


def main():
    print("building ssd cradle ...")
    part = build_cradle()

    OUT.mkdir(exist_ok=True)
    path = OUT / "ssd-cradle-2_5.stl"
    export_stl(part, str(path))

    m = shape_to_trimesh(part, tmp_dir=SCRATCH)
    v = m.vertices
    ext = v.max(axis=0) - v.min(axis=0)
    print(f"  ssd-cradle-2_5.stl: watertight={m.is_watertight} "
          f"bbox={ext[0]:.2f}x{ext[1]:.2f}x{ext[2]:.2f} "
          f"vol={m.volume:.1f}mm^3 tris={len(m.faces)}")

    ok = m.is_watertight
    print()
    print("CRADLE BUILT OK" if ok else "CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())