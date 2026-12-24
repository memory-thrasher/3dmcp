// ssd_cradle.scad — the rev-4 SSD wall cradle as declarative CSG.
// Mirrors tools/make_ssd_cradle.py (build123d) geometry exactly, in OpenSCAD.
//
// Coordinate system matches the build123d model:
//   X = along the wall, Y = out from the wall into the room, Z = up.
//   Shelf top surface is the datum Z = 0.
//
// The whole part is one difference() of a union() of primitives — exactly the
// "union of rectangles, subtract rectangles, union triangles, union cylinders,
// subtract cylinders" recipe.

// ---- parameters (mirror make_ssd_cradle.py rev 4) ----
SHELF_L = 104;          // X, shelf length
SHELF_D = 76;           // Y, shelf depth
SHELF_T = 4;            // shelf thickness (top at Z=0, bottom Z=-SHELF_T)
BP_T    = 4;            // backplate thickness (Y)
BP_H    = 44;           // backplate length BELOW the shelf (Z=0..-BP_H)
CLIP    = 18;           // trapezoid: clip at each BOTTOM corner

SCREW_R = 1.7;                    // M3 clearance radius
SCREW_X = [-36.10, 40.50];        // SFF-8201 bottom-hole rows
SCREW_Y = [8.07, 69.78];          // SFF-8201 bottom-hole cols

BOSS_R   = 6.5;          // nut-boss radius (D13)
BOSS_H   = 4;            // boss proud of the front face
WALL_BOLT_Z = [-20, -37];
BOLT_R   = 1.7;          // M3 clearance

NUT_R    = 5.7 / sqrt(3);  // hex circumradius (5.7 across-flats)
NUT_DEPTH = 2.5;

RIB_T   = 3;    // rib thickness (X)
RIB_GAP = 20;   // rib centre spacing -> X = +/-10
RIB_OUT = 34;   // rib run-out from the backplate (Y)
RIB_H   = 14;   // rib depth below the shelf underside

$fn = 64;       // default facet count (sphere/cylinder configurable)

module cradle() {
  difference() {
    union() {
      // shelf slab: X centred, Y 0..SHELF_D, Z -SHELF_T..0
      translate([-SHELF_L/2, 0, -SHELF_T])
        cube([SHELF_L, SHELF_D, SHELF_T]);

      // backplate: trapezoid in XZ, extruded in Y (0..BP_T).
      // polygon (u,v) with v = -Z so rotate([-90,0,0]) lands it in XZ, extruded +Y.
      rotate([-90, 0, 0])
        linear_extrude(BP_T)
          polygon([[-SHELF_L/2, 0], [SHELF_L/2, 0],
                   [SHELF_L/2 - CLIP, BP_H], [-SHELF_L/2 + CLIP, BP_H]]);

      // two rib gussets below the shelf, bracing shelf underside <-> backplate.
      // rotate([0,90,0]) maps X->-Z, Z->X, so the polygon is drawn as
      // (u,v) = (-Z, Y): the triangle (Y,Z) = (BP_T,-SHELF_T), (BP_T+RIB_OUT,
      // -SHELF_T), (BP_T,-SHELF_T-RIB_H) becomes (SHELF_T,BP_T),
      // (SHELF_T,BP_T+RIB_OUT), (SHELF_T+RIB_H,BP_T).
      for (x = [-RIB_GAP/2, RIB_GAP/2])
        translate([x, 0, 0])
          rotate([0, 90, 0])
            linear_extrude(RIB_T, center=true)
              polygon([[SHELF_T, BP_T],
                       [SHELF_T, BP_T + RIB_OUT],
                       [SHELF_T + RIB_H, BP_T]]);

      // two nut bosses on the front face (Y=BP_T), axis +Y, below the shelf
      for (z = WALL_BOLT_Z)
        translate([0, BP_T, z])
          rotate([-90, 0, 0])
            cylinder(r=BOSS_R, h=BOSS_H);
    }

    // 4 drive-screw clearance holes, vertical through the shelf
    for (x = SCREW_X, y = SCREW_Y)
      translate([x, y, -SHELF_T - 1])
        cylinder(r=SCREW_R, h=SHELF_T + 2);

    // 2 wall-bolt clearance holes, through boss + plate (Y)
    for (z = WALL_BOLT_Z)
      translate([0, -1, z])
        rotate([-90, 0, 0])
          cylinder(r=BOLT_R, h=BP_T + BOSS_H + 2);

    // 2 hex nut pockets, from the boss front face inward ($fn=6 -> hexagon)
    for (z = WALL_BOLT_Z)
      translate([0, BP_T + BOSS_H + 0.01, z])
        rotate([-90, 0, 0])
          cylinder(r=NUT_R, h=NUT_DEPTH + 0.02, $fn=6);
  }
}

cradle();