# Result — text-to-CAD pipeline vs baseline floor (grommet)

**Measured delta: +8 checks (baseline 0/8 → pipeline 8/8), on attempt 1 of 3.**

**Rev 3 (2026-12-19)** — corrected the seed prompt's ambiguous "OD 10": it is the **barrel**
(the threaded section of part A, thread-major included) diameter, *not* the flange. The flange
and cap are now a comfortable **Ø15**, and the barrel wall is **1.525 mm**. Rev 1/2 had misread
OD 10 as the flange OD, leaving only an Ø8 barrel over the 6.3 bore — a **0.525 mm** wall at the
thread root that warped during printing. Rev 3 re-runs the whole pipeline (spec → golden
reference → generator → validation) against the corrected design and passes 8/8 on attempt 1.

The pipeline the research prescribes — LLM writes parametric CAD code → deterministic kernel →
mesh export → executable validation → agent-driven repair loop — was run on the exact grommet
prompt and beat the hand-composed baseline floor by the full margin. This is the plan's frozen
deliverable; a partial or negative delta was a valid outcome, and the measurement is reported
as-is.

- **Date:** 2026-12-19 (rev 3) · **Repo:** `/home/sid/projects/3dmcp` · **Prompt:** the raw
  grommet request below, verbatim, to both agents (prompt-fairness rule).
- **Render:** [`artifacts/acceptance_rev3/attempt_1/out/render.png`](../../artifacts/acceptance_rev3/attempt_1/out/render.png)
  (log-only, never pass/fail). Review package: [`review/`](../../review/).

## Revision history

| Rev | Reading of "OD 10" | Barrel (thread major) | Flange / cap | Wall bore→root | Outcome |
|---|---|---|---|---|---|
| 1 / 2 | the **flange** OD | Ø8 (root Ø7.35) | Ø10 / Ø10 | **0.525 mm** (warped) | 8/8 on the then-spec, but wrong design intent |
| **3** | the **barrel** OD | **Ø10** (root Ø9.35) | **Ø15 / Ø15** | **1.525 mm** | **8/8, attempt 1** — matches intent |

Rev 1/2 is superseded (kept for the audit trail); the spec, golden reference, generator brief and
this report were all updated for rev 3.

## The prompt (verbatim, both agents)

> Create a printable 3D model of a hard plastic grommet with outer diameter of 10mm and
> internal diameter of 6.3mm, in two pieces that screw together across 1.5mm thick. Design
> and orient so support requirements are minimal.

## The 8-check acceptance table (rev 3)

Success was frozen before the run. Baseline = `baseline/grommet_qwen_direct.obj` (Qwen4-35B,
hand-composed OBJ, no tools). Pipeline = Qwen4 generator sub-agent driving the build/validate
tools. Both scores independently re-verified by the main session.

| # | Check | Baseline | Pipeline (rev 3) | Pipeline evidence |
|---|---|:---:|:---:|---|
| 1 | File loads (no `load_error`) | ✗ | ✓ | loads clean |
| 2 | ≥2 named parts | ✗ | ✓ | `part_a`, `part_b` |
| 3 | Each part watertight | ✗ | ✓ | both watertight |
| 4 | Each part winding-consistent | ✗ | ✓ | both consistent |
| 5 | BBox within ±0.2 mm of 15×15×6 | ✗ | ✓ | 15.0 × 14.995 × 6.0 |
| 6 | Volume within ±10% of golden reference | ✗ | ✓ | 449.10 / 400.39 mm³ (exact match) |
| 7 | Thread radial clearance in 0.02–0.15 mm band | ✗ | ✓ | 0.05 mm, cadlib-guaranteed |
| 8 | Zero part interpenetration (kernel-level) | ✗ | ✓ | **0.00000000 mm³** OCCT boolean |
| | **Score** | **0 / 8** | **8 / 8** | **delta +8** |

## Run details (rev 3)

| | Baseline | Pipeline (rev 3) |
|---|---|---|
| Approach | hand-composed OBJ vertices/faces, no tools | LLM → parametric build123d+cadlib code → kernel subprocess → validate |
| Model | Qwen4-35B-A3B (one-shot) | Qwen4-35B-A3B (generator sub-agent, `worker`) |
| Wall time | 44 m 42 s | 4 m 13 s total (build itself seconds) |
| Attempts used | 1 (one-shot) | **1 of 3** (one in-attempt build fix: unqualified `threaded_bolt` → `cadlib.threaded_bolt`) |
| Kernel error rate | n/a (no kernel) | **0 / 1 builds** after the in-attempt fix |
| Outcome | unusable mesh | PASS, 8/8 |

**Baseline failure mode (unchanged, rev-independent):** the design layer was correct (the vertex
cloud encodes the spec exactly) but the execution layer collapsed: 435 faces referenced vertex
indices up to **518** while only **330** vertices exist, so the validator raises
`load_error: "index 365 is out of bounds for axis 0 with size 330"`. Hand index bookkeeping
drifts past ~300 vertices without tooling — exactly the failure the code-as-intermediary pattern
exists to prevent.

## Pipeline interpretation decisions (rev 3 — the agent's work product)

The tools never see the raw prompt; the generator interpreted it (with the rev-3 OD clarification
in the brief):

- **Split:** part A = flanged bolt body 6 mm — **Ø15 × 2 mm flange** + threaded barrel, external
  thread **major Ø10 / root Ø9.35**; part B = cap **Ø15 × 4 mm**, internal thread, **1.5 mm top
  plate** (the "across 1.5 mm thick" dimension). Assembled coaxially, cap at frame z 2..6.
- **Wall:** bore→thread-root = (9.35 − 6.3)/2 = **1.525 mm** — the rev-1/2 warping wall (0.525 mm)
  is gone.
- **Thread:** 60° trapezoidal (printable ISO-metric approximation), pitch 2 mm, 1.5 turns, band
  height 3 mm on both sides — bands coincide in height (hard rule 1).
- **Clearance:** 0.05 mm radial (inside the 0.02–0.15 band; hard rule 2).
- **Bore:** 6.3 mm through part A; the cap plate carries a **10.2 mm** passage (a 6.3 mm passage
  through a *threaded* cap is geometrically impossible given the 9.35 bolt root). The 6.3 mm bore
  lives in part A, as the spec records.
- **Orientation:** parts modeled print-ready — part A flange-down (threads up), cap plate-down;
  overhangs are short annular steps on flat faces, 60° flanks self-supporting.
- **Threads** built exclusively via cadlib's pre-solved `threaded_bolt` / `internal_thread_cutter`;
  no hand-rolled helical geometry (plan D2).

## Independent verification (main session, rev 3, not the sub-agent's word)

1. Re-ran `cad_pipeline.py validate` on the generated assembly → `pass: true` (13/0/2).
2. Read the generator's `request.py` → genuine: own interpretation docstring (rev-3 clarification
   quoted), own `PARAMS` D10 declaration, cadlib-only threads, both hard rules, assembled frame.
3. Captured the generator's actual B-rep shapes and ran OCCT booleans directly:
   **interference 0.00000000 mm³** (check #8). The overall min-distance is 0 **only** because the
   flange/cap seating faces are coincident by design (a zero-volume face contact, identical to the
   golden reference) — BRepExtrema support points all lie at z = 2.000 with radii 4.725 / 5.000 /
   5.050, which geometrically confirm the 0.05 mm radial clearance (check #7), not interpenetration.
4. Volumes match the golden reference (449.10 / 400.39 mm³ mesh; B-rep 449.241 / 400.591); render
   verified non-blank and framed (object spans 45% W × 49% H, centered).

## Honest caveats

- **Single prompt, single run, first attempt.** This measures the delta on the grommet, not a
  distribution. The retry loop (budget 3) was available but not exercised — attempt 1 passed
  (after one in-attempt build fix), so convergence behaviour under *validation* failure is
  untested here.
- **Geometric correctness is the bar, not physical print-fit.** The 2 mm-pitch printed thread's
  FDM printability is a stretch target and out of scope; the parts are dimensionally and
  topologically correct, which is what the 8 checks measure. The rev-3 wall (1.525 mm) addresses
  the reported warping, but a physical test is still the ultimate arbiter.
- **Checks #7/#8 are kernel-level.** The mesh validator delegates them (a mesh cannot prove a
  radial gap); they were verified here by direct OCCT boolean + the cadlib construction guarantee.
- The baseline and the pipeline are the same base model; the delta isolates the *method*
  (tools + kernel + validation loop), not a model upgrade.
- **The rev-3 fix is a design-intent correction, not a pipeline failure.** Rev 1/2 passed 8/8
  because the spec at the time encoded the (mis)reading; the validator can only check what the
  spec says. The miscommunication was in the prompt→spec step, which is the agent's work product.

## Reproducibility (rev 3)

```bash
cd /home/sid/projects/3dmcp
# build + validate the generator's rev-3 attempt
.venv/bin/python tools/cad_pipeline.py build \
    --request artifacts/acceptance_rev3/request.py \
    --out artifacts/acceptance_rev3/attempt_1/out
.venv/bin/python tools/cad_pipeline.py validate \
    artifacts/acceptance_rev3/attempt_1/out/assembly.obj --spec specs/grommet.json
# golden reference (the tolerance calibration the volumes/bboxes are seeded from)
.venv/bin/python tools/reference_grommet.py
# tool-layer dry run (failure-feedback mechanics, zero token cost)
.venv/bin/python tools/dryrun/run_dryrun.py
```

Pipeline layer: `tools/cad_pipeline.py` (CLI) over pure functions in `tools/cadlib/pipeline.py`
(MCP-wrap-ready, no loop logic / no LLM calls in the tool layer). Generator brief:
`generator_brief.md` (this dir, carries the rev-3 OD clarification). Spec-as-data:
`specs/grommet.json` (rev 3). Validator + D10 gate: `tools/validate_mesh.py`.