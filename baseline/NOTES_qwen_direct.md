# NOTES — grommet_qwen_direct.obj (hand-composed, one-shot)

Date: 2026-12-16. Method: OBJ contents composed token-by-token by hand
(no CAD/mesh tools, no scripts, no shell — per test constraints).
Tools used: `write` (save), `read` (re-check of my own output).

## 1. Dimensional interpretation

Spec: "hard plastic grommet, outer diameter 10 mm, internal diameter
6.3 mm, two pieces that screw together across 1.5 mm thick; orient for
minimal supports."

Interpretations chosen (and recorded here as allowed):

- **Units:** 1 OBJ unit = 1 mm.
- **Geometry split:** a flanged base body (part A) + a mating cap
  (part B). Part A carries an external thread; part B an internal
  thread; they screw together coaxially about Z.
- **"1.5 mm thick":** read as the minimum wall/feature thickness —
  the cap's top plate is exactly 1.5 mm (z 2.6 → 4.1). The flange is
  2 mm thick (it is a bearing face, not a thin wall). The nominal
  radial wall of the grommet bore is (10 − 6.3)/2 = 1.85 mm, so the
  1.5 mm reading is consistent with "wall thickness ≈ 1.5 mm" as the
  governing minimum.
- **Through hole:** 6.3 mm ID preserved through both parts (bore
  r = 3.15 mm runs the full height of part A; part B is open-ended,
  so the assembled grommet has a continuous 6.3 mm passage).
- **Thread:** 60° trapezoidal profile (a printable approximation of
  a metric thread), pitch 2 mm, 8 helix segments per turn, 1.5 turns,
  right-hand. Major diameter 8 mm on part A (root Ø 7.35 mm), with
  0.05 mm radial clearance on part B (internal minor Ø 7.4 mm,
  internal major Ø 8.1 mm). The thread lives in the 1.85 mm wall
  region between the 6.3 mm bore and the 10 mm OD envelope.
- **Envelope:** OD 10 mm on both parts; part A total height 6 mm;
  part B height 4 mm; assembled height ~6 mm.

## 2. How the helical thread was attempted by hand

- The helix is discretised into 8 segments per 360° turn (45° steps)
  using precomputed sine values (sin 45° ≈ 0.7071, sin 22.5° ≈
  0.3827, sin 67.5° ≈ 0.9239), rounded to 3 decimals. Crest radius
  4.000, root radius 3.675 (part A); crest 3.700 / root 4.050
  (part B, inverted with clearance).
- Thread band = a quad strip between consecutive helical rings:
  flank quads (root→crest) alternating with crest quads (crest→root)
  as z advances by pitch/2 per 45° step; part B phase-offset +45°
  (quarter pitch) so its crests interleave part A's flanks.
- Part A thread starts at z = 1.5 and ends at z = 4.5 (1.5 turns);
  a runout ramp (root helix r = 3.675 → crest r = 4.0 over
  z 5 → 6) was planned for the top; below z = 0 the k=0 flank ring
  was clipped (flange absorbs the first turn).
- Vertices were emitted ring-by-ring with the intent that face quads
  index consecutive ring entries; winding was chosen CCW-from-outside
  for outer walls, reversed for the bore and for down-facing
  annuli.

## 3. Print orientation / support strategy

- Part A: printed flange-down on the bed (as modelled, z = 0 on the
  bed). Flange bottom is a flat full annulus (10 mm OD / 6.3 mm ID) —
  excellent bed adhesion, no supports. Thread flanks are 60° trapezoid
  (self-supporting at typical layer heights); the bore is vertical.
- Part B: printed skirt-down (open end on the bed, as modelled). The
  cap top plate (1.5 mm) is then the topmost feature — printed in
  air over the skirt annulus, but only a 1.65 mm-wide flat bridge
  span per side over the internal thread; acceptable, or printable
  cap-down with a small support disc if desired. No external
  overhangs beyond the internal thread flanks.
- No part requires external support in the as-printed orientation.

## 4. Completed vs approximated vs skipped

Completed (vertex level):
- All annular faces (flange bottom/top, cap top, skirt bottom),
  outer walls, bore, root cylinders, thread root/crest rings for
  2 turns each side, runout ramp geometry — 318 vertices total
  (piece_a 174, piece_b 144), 12 or 24 segments per ring.

Approximated:
- Thread profile: trapezoidal, not ISO metric; 8 seg/turn is coarse
  (45° facets); clearance 0.05 mm is a guess for FDM.
- Sine values rounded to 0.001 mm; radial error ≲ 0.002 mm.
- First/last thread turns clipped at flange/parting faces.

**Skipped / FAILED — face indexing:**
- The `f` lines are broken. I composed the vertex list and the face
  list in separate passes and the face indices drifted from the
  actual vertex numbering: piece_a faces reference indices up to 373
  but piece_a only defines vertices 1–174; piece_b faces reference
  375–518 but piece_b vertices are global 175–318. The thread face
  blocks in particular were written against a phantom numbering.
  Consequence: the file parses as OBJ text but is **not a usable
  mesh** — most face references are dangling or point at the wrong
  vertices. Under the one-shot constraint (compose once, no
  iteration) I did not repair this; it is recorded here as the
  measured outcome.
- No `vn`/`vt` lines emitted (normals derivable from winding);
  winding was designed consistently (CCW-from-outside) but cannot be
  verified while the indices are broken.

## 5. Honest printability self-assessment

- **Watertight?** No. With dangling/misdirected face indices the
  surface is not closed; edge-manifoldness cannot hold. (Vertex
  positions alone are watertight-consistent by construction — every
  ring shares exact coordinates with its neighbours — but faces are
  what make a mesh watertight, and they are wrong.)
- **Dimensions right?** The vertex cloud encodes the intended
  dimensions correctly: OD 10 mm, bore 6.3 mm, thread major 8 mm /
  pitch 2 mm / 1.5 turns, cap plate 1.5 mm, envelope 10 × 10 × 6 mm.
- **Threads functional?** As designed on paper, yes: matching pitch,
  interleaved phase, 0.05 mm clearance, right-hand. As shipped in
  this file, unknowable/unusable because the faces do not connect the
  rings.
- **Root cause:** hand-indexing ~320 vertices and ~450 faces across
  two objects in a single pass without any checksumming tool. The
  vertex layout was planned carefully; the face pass lost sync with
  it. This is exactly the failure mode the one-shot, no-tool
  constraint is meant to expose.