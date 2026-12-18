# Plan: Text-to-CAD Pipeline for 3dmcp (validated on grommet, measured floor→improvement delta)

- **Plan dir:** `/home/sid/projects/3dmcp/.pi/plans/2026-12-16-cad-pipeline/`
- **Scout context:** `scout-context.md` (read first; all env facts verified there)
- **Date:** 2026-12-16 · **Repo:** clean at `1f0734b` · **Todos:** `todos.md` (tag `cad-pipeline`)
- **Status:** rev 2 — Sid's Phase 4 architectural review applied (tool/agent separation); awaiting execution go-ahead
- **Rev 2 changes (2026-12-16, Sid):** the generation tool and validation tool are dumb deterministic services with NO LLM call inside; the text model (orchestrator or a dispatched sub-agent) owns prompt refinement, tool calls, and the adjust-and-retry loop. D5/D6/D9 rewritten; T5/T6/T8 updated. Interpretation note: "the latest prompt" = the agent's latest generation request (CAD code + parameter block); natural-language → request conversion happens in the agent layer, never in the tool layer.

---

## 1. Goal & success criterion

Build the pipeline the research prescribes — **LLM writes parametric CAD code → deterministic
kernel → mesh export → executable validation → bounded repair loop → secondary render check** —
and measure its output against the existing baseline floor test.

**The deliverable is the measured floor→improvement delta**, run on the exact grommet prompt:

> Grommet, OD 10 mm / bore ID 6.3 mm through both parts, two screw-together pieces
> (part A height 6 mm with external thread, part B height 4 mm with internal thread),
> 1.5 mm thick cap plate, support-minimizing print orientation.

**Prompt-fairness rule (rev 2):** the *agent* (me, or the dispatched sub-agent) receives the
user's original raw prompt — "Create a printable 3D model of a hard plastic grommet with outer
diameter of 10mm and internal diameter of 6.3mm, in two pieces that screw together across
1.5mm thick. Design and orient so support requirements are minimal." — exactly as the baseline
agent did. Interpretation (heights, pitch, clearance, orientation) is the agent's work product,
refined across attempts when validation demands it. The tools never see the raw prompt; they see
only the agent's latest generation request. This keeps the delta apples-to-apples with the
baseline (which also had to interpret the raw prompt).

**Success criterion (fixed before the run, so the delta is honest):**

| Check | Baseline `grommet_qwen_direct.obj` | Pipeline target |
|---|---|---|
| File loads (no `load_error`) | ✗ (index OOB) | ✓ |
| ≥2 named parts | ✗ | ✓ (part_a, part_b) |
| Each part watertight | ✗ (impossible: won't load) | ✓ |
| Each part winding-consistent | ✗ | ✓ |
| BBox matches spec ±0.2 mm (10×10×6 envelope, 6.3 bore) | ✗ | ✓ |
| Volume within ±10% of golden reference | ✗ (None) | ✓ |
| Thread engagement: radial clearance within spec band | ✗ | ✓ |
| Zero part interpenetration (kernel-level) | ✗ | ✓ |
| Renders in headless Blender (secondary, not pass/fail) | n/a | PNG produced + logged |

Baseline expected score: **0/8** (it emits `load_error`). Pipeline "PASS" = all 8 executable
checks green. **A partial or negative delta is a valid, reportable outcome** — the plan does not
guarantee convergence; it guarantees honest measurement.

## 2. Scope

**In scope:** pipeline CLI harness, kernel install, spec-as-data, validator extension (minimal),
golden reference grommet, generator integration (pool-text-md), Blender render step, acceptance
run, delta report, local commit(s).

**Out of scope:** MCP-server packaging (later phase, per Sid), multi-prompt generalization,
VLM self-grading of renders, STEP export beyond free fallout, repairing the baseline artifact,
OpenSCAD install (see §3 kernel decision).

## 3. Key decisions

### D1 — Kernel: build123d 0.14.0 via `cadquery-ocp-novtk` (pinned)
- Scout-verified: cp314 manylinux wheel exists for `cadquery-ocp-novtk 8.0.1.1.0`; build123d
  requires `<3.15,>=3.11` → fits Python 3.14.4.
- Rejected: full `cadquery 2.8.0` (unconditional trame/VTK/scipy/numba/casadi — hundreds of MB
  on a 92%-full disk; VTK unused headless) → kept as **fallback #1** if the novtk wheel fails at
  runtime. `cadquery-ocp-novtk 7.9.3.1.1` as fallback #2 (older OCCT, same API surface we need).
- Rejected: OpenSCAD (apt candidate 2021.01 too old for BOSL2 dev features; source-build/flatpak
  cost unjustified) and FreeCAD (headless API friction). Blender is mesh-level → render stage only.
- **Spike gate (todo T1):** install + `import build123d` + box→STL export must pass before any
  further work. If it fails on 3.14, escalate to Sid with fallback options before proceeding.

### D2 — Threads: harness `cadlib`, never generator-hand-rolled `[ASSUMPTION]`
PyPI + GitHub search (2026-12-16): **no maintained thread library exists** for build123d/CadQuery
(only 0–1-star experiments). BOSL2's `threads()` requires OpenSCAD dev snapshots (D1 rejects that
kernel). Decision: `tools/cadlib/threads.py` — one vetted parametric thread function (build123d
`Helix` + sweep/loft profile, right-hand, configurable major/root diameter, pitch, turns,
clearance), shipped **as harness library code with unit self-tests** (profile area, pitch,
clearance, watertightness of a test nut/bolt pair). The generator prompt *mandates* importing
`cadlib` and forbids hand-rolling helical geometry per run. This honors the research rule
("never hand-roll threads") at the library level: threads are implemented once, tested, and
versioned — the generator only parameterizes them.
- Risk if Sid disagrees: alternative is generator-written OpenSCAD+BOSL2 (needs kernel swap,
  §3 D1) — bigger cost, defer unless requested.

### D3 — Spec as data: `specs/grommet.json`
Machine-readable target derived from `baseline/NOTES_qwen_direct.md` §dimensional interpretation
(the one thing the baseline got right — reuse it as ground truth): OD 10, bore 6.3, part heights
6/4, cap plate 1.5, thread pitch 2 mm, 1.5 turns, radial clearance band (baseline estimated
0.05 mm — spec stores a band, e.g. 0.02–0.15 mm, configurable), envelope tolerance ±0.2 mm,
volume tolerance ±10%, per-part identity expectations. Validator compares mesh facts against
this file; nothing is hard-coded in logic.

### D4 — Volume ground truth: golden reference, not hand-tuned tolerances
Harness builds a **golden reference grommet** with `cadlib` (same spec JSON, known-good code,
written by the plan not the generator). Its measured volumes/bboxes seed the spec's expected
values. Self-test rule: **the reference must pass every check it defines** — if the reference
fails, the check/tolerance is wrong, not the reference (fix one, re-test). This makes tolerance
calibration executable instead of vibes.

### D5 — Generator: a dispatched text-model sub-agent (rev 2, Sid's direction)
- The generator is **a text model that calls the tools** — not a tool that calls a model.
  For the acceptance run: dispatch a Qwen4-35B sub-agent (pool-text-md, per model-dispatch
  policy) as the loop operator. The main session (me) is the default operator for dev/smoke.
- The sub-agent's task brief carries: the user's **raw prompt**, the build123d **API cheatsheet**
  (supported subset: `Box`, `Cylinder`, `extrude`, `revolve`, `fillet`, `Helix`, `sweep`, boolean
  ops, `export_stl/export_step`, `Location`/`Plane`), the **cadlib contract** (import `cadlib`,
  parameterize threads; never hand-roll helical geometry), and the **tool commands**
  (`.venv/bin/python tools/cad_pipeline.py build|validate|render`).
- The sub-agent writes the CAD code itself, invokes the tools, reads the structured validation
  report, and adjusts on failure. Any text model can drive the same tools — MCP or CLI wrapper
  comes later and wraps the identical pure functions; no redesign.
- Mitigates Graph-CAD's ~48% raw-codegen failure via the feedback loop (D6) + cheatsheet +
  cadlib (threads pre-solved).

### D6 — Repair loop: agent-driven, bounded, feedback-fed (rev 2)
The loop lives in the **agent**, not in harness code:
```
agent: attempt n of MAX_ATTEMPTS (default 3):
  request_n = write/revise CAD code (build123d + cadlib, informed by failures so far)
  build     = $ cad_pipeline.py build --request request_n.py --out artifacts/<run>/attempt_n/
              # kernel subprocess, fresh interpreter, 120s timeout, catches ALL tracebacks
  report    = $ cad_pipeline.py validate --mesh artifacts/<run>/attempt_n/*.obj --spec specs/grommet.json
  if report.PASS: stop
  else: feedback_{n} = verbatim traceback + structured check failures (which check, expected, got)
        revise request_{n+1} with the missing details (e.g. add explicit pitch/clearance/phase)
```
- Feedback is *verbatim* kernel tracebacks / structured check failures — the agent reads them
  directly from tool output; no feedback plumbing in harness code.
- On budget exhaustion: agent keeps the best attempt (lowest check-failure count) and reports
  honestly; budget is raisable by the orchestrator (default 3, up to 5 on rerun).
- Timeouts: build subprocess 120s (hard, in harness); the agent's own pacing is orchestrator-
  managed (sub-agent stall monitoring per standing rules).

### D7 — Validation: extend, don't rewrite
`tools/validate_mesh.py` stays the fact reporter. Pipeline-side additions (minimal diff):
- **Lenient loader** (pipeline-internal, or `--lenient` flag on validate_mesh.py): pre-scan
  face indices before `trimesh.load`, so one broken part yields per-part diagnostics instead of
  whole-file `load_error`. (Scout gotcha #2.)
- **Merge pass**: after load, `merge_vertices()` before watertight/volume checks — kernel
  exporters emit duplicated vertices; `process=False` + no merge = false negatives.
  validate_mesh.py gains opt-in `--merge`; default behavior unchanged. (Gotcha #1.)
- **`--spec file.json` mode**: adds the pass/fail check block from §1 table (bbox, volume vs
  golden, clearance band, part identity). Existing no-spec output format unchanged (back-compat).
- **Never use `parts_separated`** for fit: threaded parts overlap by design. Interference is
  checked at the **kernel level** instead: boolean intersection volume of partA∩partB ≈ 0
  (clearance means no contact) — computed in the generator contract's post-step or harness.
- `volume_mm3=None` on non-watertight handled explicitly (check fails with reason, not crash).
- D10 quality gate (manifold purity, polygonal-only, normal consistency, modular parameter
  registry) is implemented in this layer.

### D8 — Render: secondary signal only
Headless Blender 5.0.1 (Cycles verified): fixed 3/4 camera, two parts laid out per print
orientation, `--factory-startup`, PNG to run artifacts dir. Logged in report with path; **never**
feeds pass/fail (neuralCAD-Edit finding: VLM self-judgment over-optimistic; no VLM in the loop
at all for this plan — human looks at the PNG).

### D9 — Layout & artifacts
```
tools/cad_pipeline.py          # CLI: build|validate|render subcommands (rev 2: no run/loop subcommand)
tools/cadlib/__init__.py
tools/cadlib/threads.py        # + test_cadlib.py self-test
specs/grommet.json             # spec-as-data (validation ground truth; never fed to the generator)
artifacts/<run-id>/            # attempt code, meshes, renders, manifest, report.json
.pi/plans/2026-12-16-cad-pipeline/result.md   # delta report (deliverable)
```
Rev 2: `build`/`validate`/`render` are thin CLIs over pure functions in `tools/cadlib` so an MCP
server can wrap the identical functions later without redesign (Sid: "the same separation whether
we're using the mcp or the cli wrapper"). The tool layer contains no LLM call and no loop logic.
Run manifest records: generator (model + dispatch path), versions (build123d/ocp/trimesh),
attempt count, timings, disk delta. `.gitignore`: `artifacts/` meshes optional-commit policy —
commit final grommet meshes + report, not intermediates.

### D10 — Export quality gate (Sid's post-export requirements, folded 2026-12-18, no re-audit)
Every exported mesh passes a standing quality gate inside `validate`, conjunctive with the
frozen 8-check acceptance table (a mesh failing the gate fails validation regardless):
- **Pure manifold, always:** watertight (no gaps), consistent winding, no self-intersections
  (trimesh `.self_intersections`), no interior primitives/shells (one connected body per part;
  stray shells or ray-parity anomalies fail).
- **Polygonal output only:** no B-spline or curved-edge representations survive export; no
  n-gons with n > 4 (quads allowed — small tolerance band for 4-gons); every polygonal face
  planar within tolerance. STL/OBJ are polygonal by definition — the gate verifies rather than
  assumes it.
- **Normal/tangent consistency where faces connect:** winding consistency plus, when normals are
  present (OBJ `vn`), shared-vertex normals agreeing across adjacent faces; edge manifoldness
  (every edge shared by exactly two consistently-directed faces).
- **Modular deterministic parameter registry:** the LLM authoring CAD code is encouraged to
  declare deterministic validation parameters — bbox size, part count, volume window, symmetry
  type & orientation — in a metadata block of its request; the validator auto-runs every
  declared check. Implemented as a check registry (name → validator + parameters) so the list
  expands without touching core logic. Spec JSON supplies defaults; per-run declarations
  override them.

## 4. Execution order (todos in `todos.md`, tag `cad-pipeline`)

1. **T1 spike:** install pinned build123d+novtk into `.venv`, verify import + box→STL, record
   disk delta; abort-escalate if broken. *(Gate for everything.)*
2. **T2 cadlib:** threads.py + self-test (test bolt+nut watertight, clearance correct).
3. **T3 golden reference + spec:** `specs/grommet.json`, reference build, seed expected values;
   reference passes its own checks.
4. **T4 validator extension:** lenient load, `--merge`, `--spec` check block; unit-test against
   baseline OBJ (must still emit `load_error` cleanly) and a broken-index fixture.
5. **T5 tool CLI (rev 2):** `build`/`validate`/`render` subcommands over pure functions; no loop
   logic, no LLM calls. Dry-run with canned requests (broken syntax / wrong dims / good code)
   proving build+validate behavior and report format at zero token cost.
6. **T6 agent wiring (rev 2):** sub-agent task-brief template (raw prompt + cheatsheet + cadlib
   contract + tool commands + retry instructions + budget); one cheap live smoke call via a small
   sub-agent driving the real tools.
7. **T7 Blender render step** + integration into the run artifacts.
8. **T8 acceptance run (rev 2):** dispatch a Qwen sub-agent as loop operator on the raw grommet
   prompt — **monitoring armed at launch** (log file + pidfile + watch loop; expected ≲10–20 min
   but armed regardless per standing rules). Main session collects per-attempt outcomes.
9. **T9 delta report** (`result.md`): check table baseline vs pipeline, attempts used, kernel
   error rate, honest narrative; write back learnings to memory store (via main session —
   palace MCP not available in this planner session).
10. **T10 local commit(s)** — no push (standing rule).

## 5. Premortem (accepted vs mitigated)

| # | Failure mode | Likelihood | Handling |
|---|---|---|---|
| P1 | build123d/novtk install breaks at runtime on 3.14 despite wheels | M | T1 spike gate first; fallbacks: full cadquery, ocp-novtk 7.9.3.1.1; escalate to Sid if all fail |
| P2 | Generated thread geometry fails watertightness/engagement | M | cadlib unit tests isolate library vs generator; clearance band configurable; partial-pass still measurable |
| P3 | Generator sub-agent doesn't converge in 3 attempts | M-H | Honest delta report is still the deliverable; feedback is verbatim tracebacks the agent reads directly; budget raisable to 5 for a rerun |
| P4 | Sub-agent dispatch/pool unavailable at run time | L | pool_status probe pre-run (T6/T8); dispatch fails fast; main session can operate the tools directly as fallback |
| P5 | Disk fills during install (92% full, 32G free) | L | Pre/post `df` recorded; pip cache in /tmp + cleanup; abort if free < 10G |
| P6 | Checks too strict → good part reports FAIL | M | Golden reference must pass its own checks (D4); tolerances live in spec JSON, tunable once |
| P7 | False non-watertight from vertex duplication | H→0 | D7 merge pass + lenient loader; tested on fixture |
| P8 | Long run stalls silently | L | Per-attempt timeouts; monitoring armed at launch; pidfile discipline |
| P9 | Scope creep into MCP/render polish | M | §2 out-of-scope list; todos bounded; Sid veto at review |
| P10 | VLM/self-judgment creeps into pass/fail | L | No VLM in loop (D8); render is log-only |

**Accepted risks:** partial convergence (P3) — the plan measures rather than promises;
thread-quality ceiling — FDM-printability of a 2 mm-pitch printed thread is a stretch target,
geometric correctness is the bar, print-fit is out of scope for this validation round.

## 6. Test strategy

- **Unit:** cadlib self-test (thread profile/clearance/watertight bolt-nut); validator tests
  (baseline OBJ → `load_error` preserved; broken-index fixture → per-part diagnostics; merge
  on/off watertightness contrast); spec-compare tests (in-spec/out-of-spec bboxes).
- **Dry-run:** T5 fake-generator matrix proves loop mechanics (retry on syntax error, retry on
  validation failure, budget exhaustion path) with zero model cost.
- **Live:** single smoke generation (T6), then the acceptance run (T8) with monitoring.
- **Regression:** `validate_mesh.py` default output format unchanged (baseline re-run diff).

## 7. Doc strategy

- `result.md` in plan dir: the delta report (primary deliverable doc).
- `tools/cad_pipeline.py --help` + module docstring: usage (generate/validate/render/run).
- `specs/grommet.json` field comments (JSON-with-`_comment` or README note): what each tolerance means.
- `baseline/NOTES_qwen_direct.md` untouched (historical record); result.md links to it.
- Memory store write-back (main session): kernel choice, thread-library absence, loop outcome.

## 8. Assumptions for Sid's review (Phase 4)

1. **[D2]** Harness-owned `cadlib` thread library (no maintained upstream lib exists) — the
   "never hand-roll" rule is enforced at library level, generator parameterizes only.
2. **[§1]** Success = 8 executable checks; render is logged but never pass/fail; baseline scored
   0/8 expected.
3. **[D6]** Default retry budget 3 (raisable to 5); per-attempt timeouts 180s gen / 120s exec.
4. **[D9]** Final meshes + report committed locally (no push); intermediates gitignored.
5. **[D5/D6, rev 2]** Loop operated by a dispatched text-model sub-agent calling the tools
   (Sid's direction); tools contain no LLM call and no loop logic; "latest prompt" = the agent's
   latest generation request (code + parameters). Raw user prompt stays at the agent layer.
6. **[P2]** Geometric thread correctness is the bar; physical FDM print-fit testing is out of
   scope this round.

## 9. Effort estimate

~6–9 agent-hours in one session: T1 spike ~20 min · T2 cadlib ~45 min · T3 spec/reference ~30
min · T4 validator ~45 min · T5 tool CLI+fake-req ~45 min · T6 agent wiring ~45 min · T7 render ~30 min ·
T8 acceptance run ~30–60 min wall (monitoring armed) · T9/T10 report+commit ~45 min.