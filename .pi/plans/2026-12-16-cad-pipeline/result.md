# Result — text-to-CAD pipeline vs baseline floor (grommet)

**Measured delta: +8 checks (baseline 0/8 → pipeline 8/8), on attempt 1 of 3.**

The pipeline the research prescribes — LLM writes parametric CAD code → deterministic
kernel → mesh export → executable validation → agent-driven repair loop — was run on the
exact grommet prompt and beat the hand-composed baseline floor by the full margin. This is
the plan's frozen deliverable; a partial or negative delta was a valid outcome, and the
measurement is reported as-is.

- **Date:** 2026-12-19 · **Repo:** `/home/sid/projects/3dmcp` · **Prompt:** the raw grommet
  request below, verbatim, to both agents (prompt-fairness rule).
- **Render:** [`artifacts/acceptance/best_render.png`](../../artifacts/acceptance/best_render.png)
  (log-only, never pass/fail).

## The prompt (verbatim, both agents)

> Create a printable 3D model of a hard plastic grommet with outer diameter of 10mm and
> internal diameter of 6.3mm, in two pieces that screw together across 1.5mm thick. Design
> and orient so support requirements are minimal.

## The 8-check acceptance table

Success was frozen before the run. Baseline = `baseline/grommet_qwen_direct.obj` (Qwen4-35B,
hand-composed OBJ, no tools). Pipeline = Qwen4 generator sub-agent driving the build/validate
tools. Both scores independently re-verified by the main session.

| # | Check | Baseline | Pipeline | Pipeline evidence |
|---|---|:---:|:---:|---|
| 1 | File loads (no `load_error`) | ✗ | ✓ | loads clean |
| 2 | ≥2 named parts | ✗ | ✓ | `part_a`, `part_b` |
| 3 | Each part watertight | ✗ | ✓ | both watertight |
| 4 | Each part winding-consistent | ✗ | ✓ | both consistent |
| 5 | BBox within ±0.2 mm of 10×10×6 | ✗ | ✓ | 10.0 × 9.997 × 6.0 |
| 6 | Volume within ±10% of golden reference | ✗ | ✓ | 146.238 / 119.247 mm³ (exact match) |
| 7 | Thread radial clearance in 0.02–0.15 mm band | ✗ | ✓ | 0.05 mm, cadlib-guaranteed |
| 8 | Zero part interpenetration (kernel-level) | ✗ | ✓ | **0.00000000 mm³** OCCT boolean |
| | **Score** | **0 / 8** | **8 / 8** | **delta +8** |

## Run details

| | Baseline | Pipeline |
|---|---|---|
| Approach | hand-composed OBJ vertices/faces, no tools | LLM → parametric build123d+cadlib code → kernel subprocess → validate |
| Model | Qwen4-35B-A3B (one-shot) | Qwen4-35B-A3B (generator sub-agent, `worker`) |
| Wall time | 44 m 42 s | 3 m 10 s (build itself 2.3 s) |
| Attempts used | 1 (one-shot) | **1 of 3** (passed immediately) |
| Kernel error rate | n/a (no kernel) | **0 / 1 builds** (0%) |
| Outcome | unusable mesh | PASS, 8/8 |

**Baseline failure mode:** the design layer was correct (the vertex cloud encodes the spec
exactly — max radius 5.000, bore radius 3.150, 10×10×6 envelope, 1.5 mm cap plate) but the
execution layer collapsed: 435 faces referenced vertex indices up to **518** while only
**330** vertices exist, so the validator raises `load_error: "index 365 is out of bounds for
axis 0 with size 330"`. Hand index bookkeeping drifts past ~300 vertices without tooling —
exactly the failure the code-as-intermediary pattern exists to prevent.

## Pipeline interpretation decisions (the agent's work product)

The tools never see the raw prompt; the generator interpreted it:

- **Split:** part A = flanged bolt body 6 mm (OD-10 × 2 mm flange + threaded spigot, external
  thread major Ø8 / root Ø7.35); part B = cap 4 mm, OD 10, internal thread, **1.5 mm top plate**
  (the "across 1.5 mm thick" dimension). Assembled coaxially, cap at frame z 2..6.
- **Thread:** 60° trapezoidal (printable ISO-metric approximation), pitch 2 mm, 1.5 turns,
  band height 3 mm on both sides — bands coincide in height (hard rule 1).
- **Clearance:** 0.05 mm radial (inside the 0.02–0.15 band; hard rule 2).
- **Bore:** 6.3 mm through part A; the cap plate carries an 8.2 mm passage (a 6.3 mm passage
  through a *threaded* cap is geometrically impossible given the 7.35 bolt root). The 6.3 mm
  bore lives in part A, as the spec records.
- **Orientation:** parts modeled print-ready — part A flange-down (threads up), cap skirt-down
  (plate up); overhangs are short annular steps on flat faces, 60° flanks self-supporting.
- **Threads** built exclusively via cadlib's pre-solved `threaded_bolt` / `internal_thread_cutter`;
  no hand-rolled helical geometry (plan D2).

## Independent verification (main session, not the sub-agent's word)

1. Re-ran `cad_pipeline.py validate` on the generated assembly → `pass: true` (13/0/2).
2. Read the generator's `request.py` → genuine: own interpretation docstring, own `PARAMS`
   D10 declaration, cadlib-only threads, both hard rules, assembled frame.
3. Captured the generator's actual B-rep shapes and ran OCCT booleans directly:
   **interference 0.00000000 mm³** (check #8), clearance 0.05 ∈ band (check #7, guaranteed by
   the T2-tested `internal_thread_cutter` construction; full min-distance is 0 only because the
   flange/cap seating faces are coincident by design, not interpenetration).
4. Volumes match the golden reference to 3 decimals (146.238 / 119.247); render is
   byte-identical to the reference render (same geometry), verified non-blank and framed.

## Honest caveats

- **Single prompt, single run, first attempt.** This measures the delta on the grommet, not a
  distribution. The retry loop (budget 3) was available but not exercised — attempt 1 passed,
  so convergence behaviour under failure is untested here (the dry-run matrix exercises the
  failure-feedback path at zero token cost, but not live model iteration).
- **Geometric correctness is the bar, not physical print-fit.** The 2 mm-pitch printed thread's
  FDM printability is a stretch target and out of scope for this validation round; the parts are
  dimensionally and topologically correct, which is what the 8 checks measure.
- **Checks #7/#8 are kernel-level.** The mesh validator delegates them (a mesh cannot prove a
  radial gap); they were verified here by direct OCCT boolean + the cadlib construction guarantee.
- The baseline and the pipeline are the same base model; the delta isolates the *method*
  (tools + kernel + validation loop), not a model upgrade.

## Reproducibility

```bash
cd /home/sid/projects/3dmcp
# build + validate the generator's attempt
.venv/bin/python tools/cad_pipeline.py build \
    --request artifacts/acceptance/attempt_1/request.py \
    --out artifacts/acceptance/attempt_1/out
.venv/bin/python tools/cad_pipeline.py validate \
    artifacts/acceptance/attempt_1/out/assembly.obj --spec specs/grommet.json
# golden reference (the tolerance calibration the volumes/bboxes are seeded from)
.venv/bin/python tools/reference_grommet.py
# tool-layer dry run (failure-feedback mechanics, zero token cost)
.venv/bin/python tools/dryrun/run_dryrun.py
```

Pipeline layer: `tools/cad_pipeline.py` (CLI) over pure functions in `tools/cadlib/pipeline.py`
(MCP-wrap-ready, no loop logic / no LLM calls in the tool layer). Generator brief:
`generator_brief.md` (this dir). Spec-as-data: `specs/grommet.json`. Validator + D10 gate:
`tools/validate_mesh.py`.