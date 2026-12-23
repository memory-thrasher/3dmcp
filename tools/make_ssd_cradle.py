#!/usr/bin/env python3
"""make_ssd_cradle.py — build the wall-mount cradle for a 2.5" SATA SSD.

Rev 2 (Sid feedback 2026-12-23):
  1. Nut traps moved to the FRONT (room-side) face of the backplate, each in a
     boss that stands proud of the plate.  With the nut recessed in the REAR
     face, tightening the bolt only squeezed the plate internally and never
     clamped it to the wall; on the front face the bolt head bears on the
     wall-side and the nut draws the plate TIGHT against the wall.
  2. The nut carries the clamping load, so it is NOT sunk into the thin plate:
     a cylindrical boss outset from the plate gives the nut ~5.5 mm of solid
     material behind it instead of a 1.5 mm pocket floor.
  3. Backplate is a trapezoid: the bottom (shelf-end) corners are clipped so
     the plate is wide at the top, narrow at the bottom — no wasted plastic at
     the bottom corners, and a less blocky look.
  4. Two ribs under the shelf, 20 mm apart, stiffening the cantilever.

The drive seats horizontally like a shelf: its long (100 mm) side against the
backplate front face, bottom on the shelf top, screwed down through 4 M3
clearance holes on the SFF-8201 bottom-hole pattern.

Hole pattern is SFF-8201 (2.5" Form Factor Drive Dimensions), cross-checked
against the Seagate laptop-HDD manual and the Intel SSD 530 spec:
  bottom holes 4 PL, M3x0.5:
    rows 14.00 / 90.60 mm from the connector-end datum,
    columns 4.07 mm from each long edge (61.72 mm apart).

PRINT ORIENTATION: stand the part on its shelf outer edge (the shelf vertical,
the backplate horizontal-ish leaning back).  This puts the two nut bosses
vertical (they print without support) and the shelf ribs self-supporting.
The trapezoid is widest at the top for the same reason.

Naming (specs/CONVENTIONS.md): one-piece part -> ssd-cradle-2_5.stl.

Usage:  .venv/bin/python tools/make_ssd_cradle.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import math
import trimesh
from build123d import (
    Align, Axis, Box, Circle, Cylinder, Location, Mode, Plane,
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

# ---- cradle dimensions -----------------------------------------------------
SHELF_L = 104.0           # X, along the wall
BP_T = 4.0                # backplate thickness (Y)
SHELF_T = 4.0             # shelf thickness (Z)
BP_H = 40.0               # backplate height above shelf top (Z)
SHELF_D = 76.0            # shelf depth (Y)
CLIP = 18.0               # trapezoid: clip at each TOP corner (X)
APRON = 14.0              # backplate extends this far BELOW the shelf (Z<0)
                          # so the rib gussets have wall to fuse to AND, in a
                          # backplate-flat print, plate sits under every rib layer
                          # (no cantilevered ledge -> no overhang).

# drive datum: connector-end at X = -DRIVE_L/2, long side on backplate front
DRIVE_X0 = -DRIVE_L / 2.0
SCREW_X = [DRIVE_X0 + r for r in HOLE_ROW]
SCREW_Y = [BP_T + HOLE_COL_EDGE, BP_T + DRIVE_W - HOLE_COL_EDGE]
SCREW_POINTS = [(x, y) for x in SCREW_X for y in SCREW_Y]

# wall bolts: vertical pair on the backplate, resisting the overturning moment.
# They MUST sit above the drive's Z-band (shelf top 4 .. drive top 11) because
# the front-face nut bosses protrude from the same face the drive seats against;
# a boss below Z=11 would collide with the seated drive (verified 248 mm^3).
# Boss radius 6.5 -> bolt Z must be >= 11 + 6.5 = 17.5.  Overturning load is
# trivial (~1.6 N tension on the top bolt), so spacing is not strength-critical.
WALL_BOLT_Z = [20.0, 37.0]      # bosses span Z 13.5..26.5 and 30.5..43.5, both
                                # clear of the drive (top Z=11) and inside the
                                # backplate (top Z=44)
WALL_BOLT_D = 3.4               # M3 clearance

# hex nut + front-face boss
NUT_AF = 5.7                    # 5.4 nut + 0.3 clearance
NUT_DEPTH = 2.5                 # 2.3 nut + 0.2
NUT_R = NUT_AF / math.sqrt(3.0) # hex circumradius
BOSS_D = 13.0                   # boss diameter around the bolt
BOSS_H = 4.0                    # boss stands this proud of the front face

# ribs under the shelf
RIB_T = 3.0                   # rib thickness (X)
RIB_GAP = 20.0               # centre-to-centre spacing
RIB_OUT = 34.0               # how far the rib runs out from the backplate (Y)
RIB_H = 14.0                 # how far the rib hangs BELOW the shelf underside
                             # (downward, -Z).  Deepest at the root, tapering
                             # to zero at the tip; never rises above Z=0.

ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)


def backplate_outline():
    """Wall-plate outline in the XZ plane (as mounted).  Two features:

    * TRAPEZOID (Sid, 2026-12-23): the SMALL side is away from the shelf.  The
      plate is full width SHELF_L at the shelf end (Z=0) and the two TOP corners
      are clipped by CLIP, so it narrows going up.  The taper starts AT the
      shelf end (Z=0), not below it, so the 104 mm shelf never overhangs the
      plate sides at the junction.
    * APRON: below the shelf the plate runs down to Z=-APRON at full shelf-end
      width.  This gives the rib gussets real wall to fuse to (they tie shelf
      underside <-> wall) and, in a backplate-flat print, puts plate directly
      under every rib layer so nothing cantilevers into air (no overhang).

    Returns a closed point list (hexagon: full-width apron + tapered wall)."""
    half = SHELF_L / 2.0
    top = BP_H + SHELF_T          # Z of the plate top (shelf top + height)
    bot = -APRON                  # Z of the plate bottom (apron, below shelf)
    return [
        (-half, bot),             # apron bottom-left  (full width)
        (half, bot),              # apron bottom-right (full width)
        (half, 0.0),              # shelf-end right    (full width, taper starts here)
        (half - CLIP, top),       # top-right, clipped in (small side up)
        (-half + CLIP, top),      # top-left,  clipped in
        (-half, 0.0),             # shelf-end left
    ]


def build_cradle():
    with BuildPart() as bp:
        # -- shelf slab: X centred, Y 0..SHELF_D, Z 0..SHELF_T --------------
        with BuildSketch(Plane.XY) as shelf_sk:
            with BuildLine():
                Polyline(
                    (-SHELF_L / 2, 0), (SHELF_L / 2, 0),
                    (SHELF_L / 2, SHELF_D), (-SHELF_L / 2, SHELF_D),
                    (-SHELF_L / 2, 0),
                )
            make_face()
        extrude(amount=SHELF_T)

        # -- backplate: trapezoid in XZ, extruded in Y (BP_T thick) ---------
        # sketch on Plane.XZ (normal -Y): local (u,v) -> (X, Z); extrude -amount
        # goes +Y (into the part), giving Y 0..BP_T.
        with BuildSketch(Plane.XZ) as bp_sk:
            with BuildLine():
                Polyline(*backplate_outline(), close=True)
            make_face()
        extrude(amount=-BP_T)

        # -- two ribs under the shelf, RIB_GAP apart ------------------------
        # Each rib is a web hanging BELOW the shelf underside (Z<0), fused to
        # the shelf's bottom face.  It is a right triangle in the YZ plane,
        # RIB_T thick in X, centred at X = +/-RIB_GAP/2:
        #   top edge    on the shelf underside (Z=0), Y = BP_T .. BP_T+RIB_OUT
        #   back edge   on the backplate front-face plane (Y=BP_T), Z=0..-RIB_H
        #   hypotenuse  from (BP_T+RIB_OUT, 0) down to (BP_T, -RIB_H)
        # Deepest at the root (where cantilever bending moment is greatest),
        # tapering to nothing at the tip.  It never rises above Z=0, so it
        # cannot collide with the seated drive (which lives at Z=4..11).
        for cx in (-RIB_GAP / 2.0, RIB_GAP / 2.0):
            with BuildSketch(Plane.YZ.offset(cx)) as rib_sk:
                with BuildLine():
                    Polyline(
                        (BP_T, 0.0),
                        (BP_T + RIB_OUT, 0.0),
                        (BP_T, -RIB_H),
                        close=True,
                    )
                make_face()
            extrude(amount=RIB_T / 2.0, both=True)   # centred on the offset plane

        # -- 4 drive-screw clearance holes, vertical through the shelf -------
        with BuildSketch(Plane.XY.offset(SHELF_T)) as screw_sk:
            with Locations(*SCREW_POINTS):
                Circle(1.7)                           # M3 clearance ~3.4
        extrude(amount=-SHELF_T - 1, mode=Mode.SUBTRACT)

        # -- 2 front-face nut bosses (outset from the plate) -----------------
        # cylinders on the front face (Y=BP_T), axis +Y, standing BOSS_H proud.
        # Plane.XZ normal is -Y, so extrude(amount=-BOSS_H) goes +Y.
        with BuildSketch(Plane.XZ.offset(-BP_T)) as boss_sk:
            with Locations(*[(x, z) for x, z in [(0.0, z) for z in WALL_BOLT_Z]]):
                Circle(BOSS_D / 2.0)
        extrude(amount=-BOSS_H)

        # -- 2 wall-bolt clearance holes, through boss + plate ---------------
        with BuildSketch(Plane.XZ.offset(-(BP_T + BOSS_H))) as bolt_sk:
            with Locations(*[(x, z) for x, z in [(0.0, z) for z in WALL_BOLT_Z]]):
                Circle(WALL_BOLT_D / 2.0)
        extrude(amount=BP_T + BOSS_H, mode=Mode.SUBTRACT)  # Y 0..BP_T+BOSS_H

        # -- 2 hex nut pockets, from the FRONT (boss) face inward ------------
        # flat-top hex (rotation=0 on Plane.XZ -> across-flats on Z).  Pocket
        # opens at the boss front face (Y=BP_T+BOSS_H) and runs NUT_DEPTH in.
        with BuildSketch(Plane.XZ.offset(-(BP_T + BOSS_H))) as nut_sk:
            with Locations(*[(x, z) for x, z in [(0.0, z) for z in WALL_BOLT_Z]]):
                RegularPolygon(radius=NUT_R, side_count=6, rotation=0)
        extrude(amount=NUT_DEPTH, mode=Mode.SUBTRACT)      # +Y into the boss

    return bp.part


def main():
    print("building ssd cradle (rev 3) ...")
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