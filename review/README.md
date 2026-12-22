# Grommet — human review package (rev 4, print-fit)

The 3D-printable grommet produced by the text-to-CAD pipeline. Result: **8/8 acceptance
checks passed** (the hand-composed baseline mesh scored 0/8).

**Rev 4 — print-fit refinement.** The rev-3 grommet printed visibly correct but the two
pieces **would not screw together**: its 0.05 mm radial (0.10 mm diametral) clearance was
too tight for FDM, because printed threads run ~0.1–0.3 mm oversize (extrusion bulge), so
the real-world clearance went negative and the threads bound. Rev 4 fixes the fit:

- **Radial clearance 0.15 mm (0.30 mm diametral)** between bolt and cap threads — 3× the
  rev-3 value, giving FDM room. Tunable 0.10–0.25 mm radial.
- **Deeper thread:** root Ø8.9 (depth 0.55 mm radial) instead of the shallow Ø9.35 —
  more engagement/grip. Wall bore→root stays 1.3 mm.
- **Bore flares:** conical countersinks at both mouths of the Ø6.3 bore so a cable leads
  in easily from either side.

## The raw prompt (what the generator was given)

> Create a printable 3D model of a hard plastic grommet with outer diameter of 10mm and
> internal diameter of 6.3mm, in two pieces that screw together across 1.5mm thick. Design
> and orient so support requirements are minimal.

(Plus two clarifications from the user: "OD 10" is the **barrel** OD, not the flange — the
flange/cap are Ø15; and the rev-4 print-fit refinement above.)

## Files

| File | What it is | How to review |
|---|---|---|
| `grommet_render.png` | 3/4-view render (Blender Cycles) | open it — immediate visual check |
| `grommet_assembly.obj` | assembled two-part mesh, named groups `part_a` / `part_b` | open in any 3D viewer (MeshLab, Blender, Windows 3D Viewer) |
| `part_a.stl` | printable part A — flanged bolt body, external thread, flared bore | load into a slicer (Cura / PrusaSlicer / Bambu) |
| `part_b.stl` | printable part B — cap, internal thread + 1.5 mm plate | load into a slicer |

## Dimensions (all verified against the spec)

- Overall envelope **15 × 15 × 6 mm** (flange/cap OD 15, assembled height 6)
- Part A: flanged bolt body, 6 mm tall, **6.3 mm through-bore**, flange **Ø15 × 2 mm**,
  barrel external thread **major Ø10 / root Ø8.9**, pitch 2 mm, 1.5 turns
- Part B: cap **Ø15 × 4 mm**, **1.5 mm top plate**, Ø10.4 plate passage
- **Bore flares:** bottom (flange side) Ø6.3→Ø9.0 over 1.2 mm; top (shank side) Ø6.3→Ø7.2
  over 0.5 mm
- Thread: right-hand 60° trapezoidal, **pitch 2 mm, 1.5 turns**
- **Radial clearance 0.15 mm** (0.30 mm diametral); **zero interpenetration** (kernel
  boolean = 0.00000000 mm³)
- Wall bore→thread-root = **1.3 mm**
- Volume: part A 409.42 mm³, part B 395.05 mm³ — matches the golden reference

## Print notes

- **Part A:** flange down, threads up. **Part B:** top plate down, skirt up. Overhangs are
  short annular steps on flat faces; the 60° thread flanks are self-supporting at this pitch.
- **Fit is tunable:** the 0.15 mm radial clearance is a starting point from typical FDM
  thread practice. If the reprint is still tight, increase to 0.20 mm radial; if sloppy,
  decrease to 0.10 mm. A physical print is the final arbiter.

## Provenance

- Generator: a text-model sub-agent driving `tools/cad_pipeline.py` (build / validate /
  render); it passed on **attempt 1 of 3**.
- Validation: `tools/validate_mesh.py` D10 gate (13/13 mesh checks) plus kernel-level
  interference / clearance booleans, independently re-verified by the orchestrating session
  (interference 0.00000000 mm³; clearance 0.15 mm confirmed from the B-rep support radii).
- Full delta report (baseline vs pipeline, 8-check table): `.pi/plans/2026-12-16-cad-pipeline/result.md`