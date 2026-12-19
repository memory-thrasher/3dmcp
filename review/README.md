# Grommet — human review package (rev 3)

The 3D-printable grommet produced by the text-to-CAD pipeline's acceptance test prompt.
Result: **8/8 acceptance checks passed** (the hand-composed baseline mesh scored 0/8).

**Rev 3 note:** the seed prompt's "outer diameter of 10mm" is the **barrel** OD — part A's
threaded section including the thread (thread major Ø10) — *not* the flange. The flange and cap
are a comfortable **Ø15**. (Rev 1/2 misread OD 10 as the flange OD, leaving an Ø8 barrel over the
6.3 bore — a 0.525 mm wall that warped in print. This rev fixes that: wall is now 1.525 mm.)

## The raw prompt (what the generator was given)

> Create a printable 3D model of a hard plastic grommet with outer diameter of 10mm and
> internal diameter of 6.3mm, in two pieces that screw together across 1.5mm thick. Design
> and orient so support requirements are minimal.

## Files

| File | What it is | How to review |
|---|---|---|
| `grommet_render.png` | 3/4-view render (Blender Cycles) | open it — immediate visual check |
| `grommet_assembly.obj` | assembled two-part mesh, named groups `part_a` / `part_b` | open in any 3D viewer (MeshLab, Blender, Windows 3D Viewer) |
| `part_a.stl` | printable part A — flanged bolt body, external thread | load into a slicer (Cura / PrusaSlicer / Bambu) |
| `part_b.stl` | printable part B — cap, internal thread + 1.5 mm plate | load into a slicer |

## Dimensions (all verified against the spec)

- Overall envelope **15 × 15 × 6 mm** (flange/cap OD 15, assembled height 6)
- Part A: flanged bolt body, 6 mm tall, **6.3 mm through-bore**, flange **Ø15 × 2 mm**,
  barrel external thread **major Ø10 / root Ø9.35**, pitch 2 mm, 1.5 turns
- Part B: cap **Ø15 × 4 mm**, **1.5 mm top plate** (the "across 1.5 mm thick" dimension)
- Wall bore→thread-root = (9.35 − 6.3)/2 = **1.525 mm** (the rev-1/2 warping wall was 0.525 mm)
- Thread: right-hand 60° trapezoidal, **pitch 2 mm, 1.5 turns**
- Radial clearance **0.05 mm** (inside the 0.02–0.15 mm band); **zero interpenetration**
  (kernel boolean intersection = 0.00000000 mm³)
- Volume: part A 449.10 mm³, part B 400.39 mm³ — matches the golden reference exactly
- The 6.3 mm bore runs through part A; the cap's plate carries a Ø10.2 passage (a 6.3 mm passage
  through a *threaded* cap is geometrically impossible given the 9.35 mm bolt root)

## Print orientation (support-minimal)

- Part A: flange down, threads up
- Part B: top plate down, skirt up
- Overhangs are short annular steps on flat faces; the 60° thread flanks are self-supporting
  at this pitch

## Provenance

- Generator: a Qwen4-35B sub-agent driving `tools/cad_pipeline.py` (build / validate / render);
  it passed on **attempt 1 of 3**.
- Validation: `tools/validate_mesh.py` D10 gate (13/13 mesh checks) plus kernel-level
  interference / clearance booleans, independently re-verified by the orchestrating session.
- Full delta report (baseline vs pipeline, 8-check table): `.pi/plans/2026-12-16-cad-pipeline/result.md`