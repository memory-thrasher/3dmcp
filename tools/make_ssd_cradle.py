#!/usr/bin/env python3
"""make_ssd_cradle.py — build the wall-mount cradle for a 2.5" SATA SSD.

Rev 4 (Sid feedback 2026-12-23) — configuration rework:
  1. The shelf sits at the TOP of the backplate; the plate hangs DOWN from it
     with NO lip above the shelf.  The drive is retained by its own 4 M3 screws
     alone (Sid: the plate's LENGTH stabilises the load, equally strong whether
     the load is at the top, middle, or bottom of the plate plane).
  2. Wall-bolt nut traps are BELOW the shelf (on the plate front face, in proud
     bosses) and the ribs are below the shelf too — nuts and ribs on the SAME
     side, fixing the rev-3 complaint.  Side silhouette is an L, not a T.
  3. Load path (Sid): a downward force on the shelf pivots on the midpoint
     between the two nuts (fulcrum) and puts compression on the plate's LOWEST
     extremity, which bears against the wall.
  4. Nut traps stay in proud bosses on the front face (rev-2 lesson): a recessed
     rear-face nut only squeezes the plate internally; the front-face nut draws
     the plate TIGHT against the wall, with ~5.5 mm of solid material behind it.
  5. Trapezoid plate: full width at the shelf end, clipped at the BOTTOM corners
     so the small side is down (away from the shelf).

The drive sits horizontally on the shelf like a shelf load, screwed down through
4 M3 clearance holes on the SFF-8201 bottom-hole pattern.  There is no lip above
the shelf — the backplate top is flush with the shelf top and the drive does not
lean on it.

Hole pattern is SFF-8201 (2.5" Form Factor Drive Dimensions), cross-checked
against the Seagate laptop-HDD manual and the Intel SSD 530 spec:
  bottom holes 4 PL, M3x0.5:
    rows 14.00 / 90.60 mm from the connector-end datum,
    columns 4.07 mm from each long edge (61.72 mm apart).

PRINT ORIENTATION: BACKPLATE-FLAT — lay the backplate on the bed (Sid's pick;
he first said shelf-flat, then corrected himself because backplate-flat lets the
nut holders self-support).  The shelf then stands vertical, the two nut bosses
and their hex pockets point straight up (vertical holes/pockets, no support),
and the plate sits directly under every rib layer so the ribs print with no
overhang.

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
BP_H = 44.0               # backplate length BELOW the shelf top (Z=0..-BP_H).
                          # Rev 4 (Sid): the shelf sits at the TOP of the plate
                          # (no lip above it); the plate hangs DOWN and its
                          # LENGTH is what stabilises the load — the wall-bolt
                          # nuts sit within these extents and the lowest
                          # extremity bears on the wall in compression.
SHELF_D = 76.0            # shelf depth (Y)
CLIP = 18.0               # trapezoid: clip at each BOTTOM corner (X); the small
                          # side is DOWN, away from the shelf

# drive datum: connector-end at X = -DRIVE_L/2, long side on backplate front
DRIVE_X0 = -DRIVE_L / 2.0
SCREW_X = [DRIVE_X0 + r for r in HOLE_ROW]
SCREW_Y = [BP_T + HOLE_COL_EDGE, BP_T + DRIVE_W - HOLE_COL_EDGE]
SCREW_POINTS = [(x, y) for x in SCREW_X for y in SCREW_Y]

# wall bolts: pair on the backplate BELOW the shelf (Sid, rev 4), resisting the
# overturning moment.  The shelf load pivots on the midpoint between the two
# nuts (fulcrum) and bears on the plate's lowest extremity (Z=-BP_H) in
# compression; the plate's length is the stabiliser.  Bosses span Z -13.5..-26.5
# and -30.5..-43.5 — clear of the shelf underside (Z=-4) and inside the plate
# (bottom Z=-44).  Overturning load is trivial, so spacing is not strength-
# critical (Sid: equally strong load at top/middle/bottom of the plane).
WALL_BOLT_Z = [-20.0, -37.0]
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
                             # (downward, -Z, from Z=-SHELF_T).  Deepest at the
                             # root, tapering to zero at the tip; braces the
                             # shelf underside to the lower backplate (Sid:
                             # helpful though not critical).

ALIGN = (Align.CENTER, Align.CENTER, Align.MIN)


def backplate_outline():
    """Wall-plate outline in the XZ plane (as mounted).  Rev 4 (Sid):

    The shelf sits at the TOP of the plate and the plate hangs DOWN from it —
    there is NO lip above the shelf (the drive is retained by its own screws).
    The plate is a trapezoid: full width SHELF_L at the shelf end (Z=0), and the
    two BOTTOM corners are clipped by CLIP so the SMALL side is DOWN, away from
    the shelf (Sid's standing rule).  The plate's length below the shelf (BP_H)
    is what stabilises the load: the wall-bolt nuts sit within these extents and
    the lowest extremity (Z=-BP_H) bears against the wall in compression.

    Returns a closed point list (trapezoid)."""
    half = SHELF_L / 2.0
    bot = -BP_H                   # Z of the plate bottom (hangs below shelf)
    return [
        (-half, 0.0),             # shelf-end top-left   (full width)
        (half, 0.0),              # shelf-end top-right  (full width)
        (half - CLIP, bot),       # bottom-right, clipped in (small side down)
        (-half + CLIP, bot),      # bottom-left,  clipped in
    ]


def build_cradle():
    with BuildPart() as bp:
        # -- shelf slab: X centred, Y 0..SHELF_D, top face at Z=0 ------------
        with BuildSketch(Plane.XY) as shelf_sk:
            with BuildLine():
                Polyline(
                    (-SHELF_L / 2, 0), (SHELF_L / 2, 0),
                    (SHELF_L / 2, SHELF_D), (-SHELF_L / 2, SHELF_D),
                    (-SHELF_L / 2, 0),
                )
            make_face()
        extrude(amount=-SHELF_T)   # Z 0 .. -SHELF_T (shelf top face at Z=0)

        # -- backplate: trapezoid in XZ, extruded in Y (BP_T thick) ---------
        # sketch on Plane.XZ (normal -Y): local (u,v) -> (X, Z); extrude -amount
        # goes +Y (into the part), giving Y 0..BP_T.
        with BuildSketch(Plane.XZ) as bp_sk:
            with BuildLine():
                Polyline(*backplate_outline(), close=True)
            make_face()
        extrude(amount=-BP_T)

        # -- two ribs under the shelf, RIB_GAP apart ------------------------
        # Rev 4 (Sid): ribs and wall-bolt nuts are on the SAME side of the
        # shelf (both below it).  Each rib is a right-triangle web bracing the
        # shelf UNDERSIDE (Z=-SHELF_T) down to the backplate, RIB_T thick in X,
        # centred at X = +/-RIB_GAP/2:
        #   top edge    on the shelf underside (Z=-SHELF_T), Y = BP_T..BP_T+RIB_OUT
        #   back edge   on the backplate front-face plane (Y=BP_T), Z=-SHELF_T..-SHELF_T-RIB_H
        #   hypotenuse  from (BP_T+RIB_OUT, -SHELF_T) down to (BP_T, -SHELF_T-RIB_H)
        # Deepest at the root, tapering to nothing at the tip.  In the
        # backplate-flat print the plate sits directly under every rib layer,
        # so nothing cantilevers into air.
        for cx in (-RIB_GAP / 2.0, RIB_GAP / 2.0):
            with BuildSketch(Plane.YZ.offset(cx)) as rib_sk:
                with BuildLine():
                    Polyline(
                        (BP_T, -SHELF_T),
                        (BP_T + RIB_OUT, -SHELF_T),
                        (BP_T, -SHELF_T - RIB_H),
                        close=True,
                    )
                make_face()
            extrude(amount=RIB_T / 2.0, both=True)   # centred on the offset plane

        # -- 4 drive-screw clearance holes, vertical through the shelf -------
        # Sketch on the shelf TOP face (Z=0), cut down through it.
        with BuildSketch(Plane.XY) as screw_sk:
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
    print("building ssd cradle (rev 4) ...")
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