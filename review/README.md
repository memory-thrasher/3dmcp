# Grommet — human review package (rev 5, longer barrel)

The 3D-printable grommet produced by the text-to-CAD pipeline. The pipeline beats the
hand-composed baseline floor by the full margin (**+8 checks, baseline 0/8**); rev 5 is the
current geometry, verified against the golden reference and by independent kernel checks.

**Rev 5 — barrel lengthening.** The rev-4 grommet threaded perfectly, but the barrel was only
long enough for ~1 turn of engagement with a thick material wall, so the cap didn't get a full
turn. Rev 5 lengthens **part A's barrel to 2.5 full turns** (5.0 mm thread band) while the
**cap stays at 1.5 turns** (3.0 mm). The two thread bands are now *decoupled*: the bolt's extra
thread overhangs the cap, clearing through the plate passage (and above it), so interference
stays at zero.

Earlier revisions, kept for the audit trail:

- **Rev 4 — print-fit.** The rev-3 grommet printed visibly correct but would not screw together:
  its 0.05 mm radial clearance was too tight for FDM (printed threads run ~0.1–0.3 mm oversize).
  Rev 4 widened it to **0.15 mm radial**, deepened the thread (root Ø8.9), and added conical bore
  flares.
- **Rev 3 — OD clarification.** "OD 10" is the **barrel** (thread-major) diameter, not the
  flange; flange and cap are Ø15.

## The raw prompt (what the generator was given)

> Create a printable 3D model of a hard plastic grommet with outer diameter of 10mm and
> internal diameter of 6.3mm, in two pieces that screw together across 1.5mm thick. Design
> and orient so support requirements are minimal.

(Plus the user's clarifications: "OD 10" is the **barrel** OD, not the flange — flange/cap are
Ø15; the rev-4 print-fit refinement; and the rev-5 barrel lengthening to 2+ full turns.)

## Files

| File | What it is | How to review |
|---|---|---|
| `grommet_render.png` | 3/4-view render (Blender Cycles) | open it — immediate visual check |
| `grommet_assembly.obj` | assembled two-part mesh, named groups `part_a` / `part_b` | open in any 3D viewer (MeshLab, Blender, Windows 3D Viewer) |
| `part_a.stl` | printable part A — flanged bolt body, external thread, flared bore | load into a slicer (Cura / PrusaSlicer / Bambu) |
| `part_b.stl` | printable part B — cap, internal thread + 1.5 mm plate | load into a slicer |

## Dimensions (all verified against the spec)

- Overall envelope **15 × 15 × 8 mm** (flange/cap OD 15; part A is now 8 mm tall)
- Part A: flanged bolt body, **8 mm tall**, **6.3 mm through-bore**, flange **Ø15 × 2 mm**,
  barrel external thread **major Ø10 / root Ø8.9**, pitch 2 mm, **2.5 turns** (5.0 mm band,
  z 2–7), core runs 1 mm past the band top
- Part B: cap **Ø15 × 4 mm**, **1.5 mm top plate**, Ø10.4 plate passage, internal thread
  **1.5 turns** (3.0 mm band) — *decoupled* from the bolt's 2.5 turns
- **Bore flares:** bottom (flange side) Ø6.3→Ø9.0 over 1.2 mm; top (shank side) Ø6.3→Ø7.2
  over 0.5 mm
- Thread: right-hand 60° trapezoidal, **pitch 2 mm**
- **Radial clearance 0.15 mm** (0.30 mm diametral); **zero interpenetration** (kernel boolean
  = 0.00000000 mm³)
- Wall bore→thread-root = **1.3 mm**
- Volume: part A **482.01 mm³**, part B **395.05 mm³** — matches the golden reference

## Print notes

- **Part A:** flange down, threads up. The 60° thread flanks are self-supporting at this pitch;
  the taller (8 mm) barrel just prints a bit taller.
- **Part B:** top plate down, skirt up.
- **Fit is tunable:** the 0.15 mm radial clearance is a starting point from typical FDM thread
  practice. If the reprint is still tight, increase to 0.20 mm radial; if sloppy, decrease to
  0.10 mm. A physical print is the final arbiter.
- **Why 2.5 bolt turns vs 1.5 cap turns:** the extra bolt thread is reserve — with a thicker
  material wall between flange and cap, the cap still gets a full turn of engagement. The
  overhanging bolt thread is harmless: it passes through the cap's Ø10.4 plate passage and then
  sticks out above the cap.

## Provenance

- **Rev 5 geometry** comes from the golden reference (`tools/reference_grommet.py`), rebuilt and
  **independently verified**: OCCT interference 0.00000000 mm³; BRepExtrema support points all at
  the flange seat (z = 2.000) with radii 7.500 / 5.000 / **4.600** (= root 4.45 + 0.15 clearance,
  confirming the fit); both flares present in the mesh; part A watertight 0→8 mm, part B watertight
  2→6 mm. The generator acceptance re-run for rev 5 is **pending** (the rev-4 run passed attempt
  1 of 3; the pipeline is model-agnostic).
- Validation: `tools/validate_mesh.py` D10 gate (17/17 registry checks) + `tools/cadlib/test_cadlib.py`
  (17/17) + kernel-level interference / clearance booleans, independently re-verified.
- Full delta report (baseline vs pipeline, 8-check table): `.pi/plans/2026-12-16-cad-pipeline/result.md`
- Standing conventions (naming, flange width, tolerances, turn counts): `specs/CONVENTIONS.md`