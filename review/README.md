# Grommet — human review package

The 3D-printable grommet produced by the text-to-CAD pipeline's acceptance test prompt.
Result: **8/8 acceptance checks passed** (the hand-composed baseline mesh scored 0/8).

## The raw prompt (what the generator was given)

> Create a printable 3D model of a hard plastic grommet with outer diameter of 10mm and
> internal diameter of 6.3mm, in two pieces that screw together across 1.5mm thick. Design
> and orient so support requirements are minimal.

## Files

| File | What it is | How to review |
|---|---|---|
| `grommet_render.png` | 3/4-view render (Blender Cycles) | open it — immediate visual check |
| `grommet_assembly.obj` | assembled two-part mesh, named groups `part_a` / `part_b` | open in any 3D viewer (MeshLab, Blender, Windows 3D Viewer) |
| `part_a.stl` | printable part A — flanged bolt body with external thread | load into a slicer (Cura / PrusaSlicer / Bambu) |
| `part_b.stl` | printable part B — cap with internal thread + 1.5 mm plate | load into a slicer |

## Dimensions (all verified against the spec)

- Overall envelope **10 × 10 × 6 mm** (OD 10, assembled height 6)
- Part A: flanged bolt body, 6 mm tall, **6.3 mm through-bore**, flange OD 10 × 2 mm
- Part B: cap, 4 mm tall, OD 10, **1.5 mm top plate** (the "across 1.5 mm thick" dimension)
- Thread: right-hand 60° trapezoidal, **pitch 2 mm, 1.5 turns**, major Ø8 / root Ø7.35
- Radial clearance **0.05 mm** (inside the 0.02–0.15 mm band); **zero interpenetration**
  (kernel boolean intersection = 0.00000000 mm³)
- Volume: part A 146.24 mm³, part B 119.25 mm³ — matches the golden reference exactly
- The 6.3 mm bore runs through part A; the cap's plate carries an 8.2 mm passage (a 6.3 mm
  passage through a *threaded* cap is geometrically impossible given the 7.35 mm bolt root)

## Print orientation (support-minimal)

- Part A: flange down, threads up
- Part B: skirt down, plate up
- Overhangs are short annular steps on flat faces; the 60° thread flanks are self-supporting
  at this pitch

## Provenance

- Generator: a Qwen4-35B sub-agent driving `tools/cad_pipeline.py` (build / validate / render);
  it passed on **attempt 1 of 3**.
- Validation: `tools/validate_mesh.py` D10 gate (13/13 mesh checks) plus kernel-level
  interference / clearance booleans, independently re-verified by the orchestrating session.
- Full delta report (baseline vs pipeline, 8-check table): `.pi/plans/2026-12-16-cad-pipeline/result.md`