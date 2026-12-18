# Context for: Text-to-CAD pipeline planning (LLM → parametric CAD code → kernel → mesh validation loop)

Scouted 2026-12-16 from `/home/sid/projects/3dmcp` (git: clean, 2 commits: `1f0734b Initial import: text-to-3D research notes, baseline floor test, mesh validator`, `7e318d1 Initial commit`).

## Project Structure

```
/home/sid/projects/3dmcp/
├── README.md                      # "mcp toolset for llms to create 3d models, leans towards printables"
├── .gitignore                     # .venv/, __pycache__/, *.egg-info
├── research/NOTES.md              # landscape research (2026-12-15)
├── baseline/
│   ├── NOTES_qwen_direct.md       # floor-test writeup (2026-12-16)
│   └── grommet_qwen_direct.obj    # broken baseline artifact (318 planned vertices, faces misindexed)
├── tools/validate_mesh.py         # trimesh-based printability grader
└── .venv/                         # Python 3.14.4; numpy 2.5.5, trimesh 5.2.5, pip 25.1.1 (nothing else)
```

## 1. research/NOTES.md — landscape findings

### Two classes of text-to-3D
- **Class A (mesh generators / diffusion)**: Hunyuan3D 2.x, TRELLIS 2, Tripo3D/Meshy, Step1X-3D, Hi3DGen, etc. Optimize *visual plausibility*, not dimensional fidelity — no dimension control, threads out of reach, watertightness not guaranteed at screw-joint tolerance. **Wrong tool for functional parts.**
- **Class B (text-to-CAD) — the relevant class**: dominant pattern is **code-as-intermediary**. LLM emits parametric CAD code (OpenSCAD / CadQuery / build123d / KCL); a deterministic kernel evaluates it into solid geometry; export STL/STEP. Rationale quoted: *"LLMs hallucinate; parametric CAD engines do not."*

### Code-as-intermediary prior art
- **CADAM** (YC W25, GPL-3, ~4.3k stars): Claude/Gemini/OpenAI → OpenSCAD code → WASM kernel; auto-extracted parameters become sliders; bundles BOSL/BOSL2/MCAD (pre-built threads/connectors). "AI TinkerCAD", iteration-ready not manufacturing-ready.
- **CQAsk**: LLM → CadQuery → STL/STEP, open-source CLI/web. Also CadQuery-mcp, FreeCAD MCP.
- **MakeMe**: text → OpenSCAD, CPU-only.
- **Zoo (ex-KittyCAD)**: KCL language, proprietary engine, Text-to-CAD API. Press: "mixed results... requires users to avoid vague and nebulous concepts."

### Kernel options noted
- **CadQuery/build123d** (OCCT, pip; STEP out; threads via libraries) — **Blender** (installed; mesh-level ops) — **OpenSCAD** (apt; BOSL2 threads; no STEP) — trimesh (pip, validation) — FreeCAD (apt).

### Effectiveness evidence
- **Graph-CAD (ICLR 2026)**: raw `bpy` codegen by general models fails badly — **48.4% syntax-error rate for Qwen-Plus**; graph-mediated + fine-tuned Qwen3-8B → **2.0%** (~24x on executability). Mediated representations + domain adaptation matter.
- **CADAM HN practitioners**: "AI is surprisingly good with openscad", but hallucinates library functions and fails to close geometry (missing epsilon on unions); precise dimensioned prompts work well, vague prompts fail; open-weights models "up to but not beyond" closed frontier models; ~15 min vs hours manual.
- **Zoo**: mixed results; vague concepts fail.
- **neuralCAD-Edit**: even frontier models lag humans at CAD *editing*; VLM self-judges are over-optimistic.
- **Benchmarks are weak**: "the metrics don't exist" for physical design output; Chamfer/Hausdorff/MMD measure shape similarity, not dimensional compliance.

### Synthesis (the notes' own conclusion — directly relevant to planning)
1. Raw mesh synthesis by an LLM is the wrong floor (arithmetic fails at scale, no self-validation).
2. The working pattern: **LLM writes parametric CAD code → deterministic kernel → mesh export → programmatic validation loop (watertight? manifold? bbox matches spec? volume sane?) → render + visual check → iterate.**
3. **Validation is the missing layer** — everything that works pairs generation with executable checks; research trend (Seek-CAD, ToolCAD, Cadrille) adds visual/self-critique loops.
4. Thread libraries exist (BOSL2 `threads()`, CadQuery community) — **never hand-roll threads**.

## 2. baseline/NOTES_qwen_direct.md — floor-test result

Task: Qwen4-35B-A3B via pool-text-md, one-shot, hand-composed OBJ grommet (OD 10 / ID 6.3 mm, two screw-together pieces, 1.5 mm thick), no CAD kernel/libs/scripts.

### What the agent got RIGHT (design layer)
Vertex-level design was correct and fully specified:
- **Dimensions encoded correctly**: OD 10 mm, bore 6.3 mm (r=3.15, through both parts), part A height 6 mm, part B height 4 mm, envelope 10×10×6 mm, cap top plate exactly 1.5 mm (z 2.6→4.1), flange 2 mm.
- **Thread interpretation**: 60° trapezoidal profile (printable metric approximation), **pitch 2 mm**, 8 helix segments/turn (45° steps), **1.5 turns**, right-hand, major Ø 8 mm on part A (root Ø 7.35), part B internal minor Ø 7.4 / major Ø 8.1 → **0.05 mm radial clearance** (a guess for FDM, recorded as such). Part B phase-offset +45° so crests interleave. Thread band z 1.5→4.5 with runout ramp; lives in the (10−6.3)/2 = 1.85 mm wall.
- **Print orientation**: part A flange-down (flat full annulus bed contact, 60° flanks self-supporting), part B skirt-down (only a 1.65 mm internal bridge span); no external supports needed.
- 318 vertices total (piece_a 174, piece_b 144), rings with exact shared coordinates; winding designed CCW-from-outside.

### Why it FAILED (face-index drift)
- Vertex list and face list were composed in **separate passes**; face indices drifted from actual vertex numbering: piece_a faces reference indices up to **373** but piece_a only defines vertices **1–174**; piece_b faces reference **375–518** but its vertices are global **175–318**. Thread face blocks written against "phantom numbering".
- Consequence: file parses as OBJ text but is **not a usable mesh** — dangling/misdirected face references; not watertight, manifoldness impossible. Not repaired (one-shot constraint).
- Agent's own root-cause: hand-indexing ~320 vertices / ~450 faces in one pass with no checksumming tool.
- **Measured by the validator** (exact output): `{"path": "baseline/grommet_qwen_direct.obj", "load_error": "index 365 is out of bounds for axis 0 with size 330"}`

**Implication for the planner**: the design/reasoning layer of the model is adequate; the failure is *symbolic bookkeeping at scale* — exactly what a deterministic kernel + code-as-intermediary removes, and exactly what the validation loop must catch when it doesn't.

## 3. tools/validate_mesh.py — exact interface

CLI:
```
.venv/bin/python tools/validate_mesh.py file.obj [file2.stl ...]
```
One JSON object per input path, printed to stdout (`json.dumps(..., indent=2)`).

**Load**: `trimesh.load(path, force="scene", process=False)` — scene mode so multi-object OBJ/STL yields per-part meshes keyed by geometry name; `process=False` means **no vertex merging/processing**.

**Per-part stats** (`parts` list): `name`, `vertices`, `faces`, `bounds_min/max`, `extents`, `watertight` (`is_watertight`), `winding_consistent` (`is_winding_consistent`), `euler_number`, `volume_mm3` (**`None` when not watertight**), `degenerate_faces` count.

**Overall**: `overall_bounds_min/max`, `overall_extents` across all parts (vertex vstack).

**Multi-part**: `parts_separated` (bool) — only true when AABBs are disjoint on some axis (crude check, first two parts only, silently skipped on exception).

**Output keys on failure**:
- Load exception → `{"path": ..., "load_error": "<msg>"}` and nothing else. This is how the baseline fails: trimesh's loader raises a numpy IndexError on out-of-bounds face indices ("index 365 is out of bounds for axis 0 with size 330"); `validate()` catches **any** exception and degrades to `load_error`. No partial per-part stats are produced for a file with bad indices.
- Scene with no `trimesh.Trimesh` members → `{"path":..., "error": "no triangle meshes found"}`.

**What it does NOT check** (gaps a planner should know): no comparison against a target spec (bbox/volume thresholds), no dimension assertions, no per-part volume plausibility, no thread-fit check between parts, no render. It reports facts; grading logic must live elsewhere (or be extended).

Sanity check run: `trimesh.creation.box()` loads watertight — environment is functional.

## 4. Environment facts (verified 2026-12-16, exact outputs)

### Python
```
$ python3 --version
Python 3.14.4
$ .venv/bin/python --version
Python 3.14.4
$ .venv/bin/pip list
Package Version
------- -------
numpy   2.5.5
pip     25.1.1
trimesh 5.2.5
$ .venv/bin/python -c "import trimesh, numpy; print('trimesh', trimesh.__version__, '| numpy', numpy.__version__, '| import OK')"
trimesh 5.2.5 | numpy 2.5.5 | import OK
```
`.venv` contains **only** numpy/trimesh/pip — no CAD kernel installed yet.

### CadQuery feasibility on Python 3.14 (PyPI metadata only; nothing installed)
```
$ curl -s https://pypi.org/pypi/cadquery/json          # exit=0
requires_python: >=3.11        version: 2.8.0
latest release files: cadquery-2.8.0-py3-none-any.whl, cadquery-2.8.0.tar.gz   (pure-Python wheel)
cadquery requires_dist (heavy): cadquery-ocp<8.0,>=7.9.3.1 | ezdxf>=1.3.0 | multimethod | nlopt | runtype | casadi | trame, trame-vtk, trame-vuetify | pyparsing | scipy | numba
```
Note: the PyPI `OCP` package (v0.1.9) is a placeholder; the real OCCT binding cadquery uses is **`cadquery-ocp`**:
```
$ curl -s https://pypi.org/pypi/cadquery-ocp/json      # exit=0
version: 8.0.1.1.0 | requires_python: <3.15,>=3.11
latest release tags: cp311, cp312, cp313, cp314
cadquery_ocp-8.0.1.1.0-cp314-cp314-manylinux_2_28_x86_64.whl   <-- exists
(7.9.3.1.1 and 8.0.1.0.0 also ship cp314 manylinux wheels)
```
Transitive heavy deps on cp314 (all verified via PyPI JSON):
```
numba  0.68.1  cp314 manylinux wheels: yes   (tags cp310..cp315)
scipy  1.18.1  scipy-1.18.1-cp314-cp314-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl: yes
casadi 3.8.2   cp311-abi3-manylinux_2_28_x86_64.whl (abi3 → compatible with CPython ≥3.11 incl. 3.14): yes
ezdxf  1.4.x   pure Python: yes
```
Host glibc: `ldd (Ubuntu GLIBC 2.43-2ubuntu2.4) 2.43`, arch `x86_64` — satisfies manylinux_2_28.

**Verdict: CadQuery 2.8.0 is installable on this Python 3.14.4 x86_64 host.** Caveat: cadquery's `requires_dist` pulls trame/VTK viewer deps unconditionally — install size will be large (OCCT + VTK + scipy + numba + casadi), several hundred MB.

build123d alternative (also checked):
```
$ curl -s https://pypi.org/pypi/build123d/json
version: 0.14.0 | requires_python: <3.15,>=3.11        (3.14.4 fits)
depends: cadquery-ocp-novtk<8.1,>=8.0  ->  cadquery_ocp_novtk-8.0.1.1.0-cp314-cp314-manylinux_2_28_x86_64.whl exists
```
**Verdict: build123d 0.14.0 is also feasible on 3.14.4** (novtk variant = lighter, no VTK).

### Blender
```
$ blender --version
Blender 5.0.1
$ blender -b --factory-startup --python-expr "import bpy, sys; print('VERSION', bpy.app.version_string, file=sys.stderr); print('CYCLES', bpy.app.build_options.cycles, file=sys.stderr)"
VERSION 5.0.1
CYCLES True
```
Headless operation works; Cycles build enabled → headless rendering for the visual-check stage is viable.

### OpenSCAD (apt, not installed — per instruction)
```
$ apt-cache policy openscad
openscad:
  Installed: (none)
  Candidate: 2021.01-11
  Version table:
     2021.01-11 500
        500 http://archive.ubuntu.com/ubuntu resolute/universe amd64 Packages
```
Candidate is **2021.01** — old (no geometry-node API; BOSL2 expects a 2021.01+ *development snapshot* for full feature use). Flag for kernel-choice decision.

### Disk & network
```
$ df -h .
Filesystem                   Size  Used Avail Use% Mounted on
/dev/mapper/m2--fast-ubuntu  393G  341G   32G  92% /home/sid/projects
```
**32 GB free** — enough for a CadQuery/build123d install, but the volume is 92% full; avoid leaving large render caches/temp meshes around.

Network confirmed working: `curl https://pypi.org/pypi/...` all exit 0; `$ .venv/bin/pip index versions cadquery` → `cadquery (2.8.0)  Available versions: 2.8.0, 2.7.0, 2.6.1, ...` (pip index works, resolver can see the package).

## Key Findings (for the planner)

1. **The research notes already prescribe the architecture** the planning session is about: LLM writes parametric CAD code → deterministic kernel → mesh export → programmatic validation loop → render → iterate. The baseline floor test empirically confirms *why* (design-layer competence, symbolic-bookkeeping failure).
2. **Kernel choice is genuinely open on this host**: CadQuery 2.8.0 / build123d 0.14.0 both install cleanly on Python 3.14.4 (cp314/abi3 wheels verified; nothing installed yet). OpenSCAD from apt is ancient (2021.01). Blender 5.0.1 is installed with working headless + Cycles but is mesh-level, not a parametric B-rep kernel — best suited for the render/visual-check stage and mesh post-processing, not as the CAD kernel.
3. **Validation infra exists but is a reporter, not a grader**: `tools/validate_mesh.py` emits watertight/winding/bounds/euler/volume/degenerate-facts per part plus overall bounds, and degrades gracefully to `load_error` JSON on broken files (proven on the baseline OBJ). It has **no spec-comparison logic** — the loop's pass/fail criteria (bbox vs 10/6.3 mm, volume sanity, thread clearance, part separation) must be built on top or into it.
4. **Generator integration**: the baseline used Qwen4-35B-A3B via pool-text-md as a one-shot worker agent. Graph-CAD evidence suggests raw codegen has ~50% syntax-error rates for general models — the loop design (execute → catch errors → feed trace back → retry) is the mitigator, and the harness should give the generator a retry budget with the kernel's exception text as feedback. Model dispatch policy lives in `process-adoption/MODEL-FAMILIES.md` + palace room `agent-use-policy` (per AGENTS.md).
5. **The grommet test case is well-specified** in the baseline notes (all dimensions/interpretations enumerated in §"Dimensional interpretation" above) — reusable as the pipeline's acceptance target and as ground truth for the validator's spec checks.

## Gotchas

- **`validate_mesh.py` uses `process=False`**: no vertex merging. Kernel exporters that emit duplicated vertices per face will look non-watertight/winding-broken; either merge on export or change the flag consciously.
- **Out-of-bounds face indices kill the whole load**, not just one part — one broken part in a multi-part file yields only `load_error`, no partial stats. If the loop needs per-part diagnostics on partially-broken meshes, the validator needs hardening (e.g., pre-scan face indices, or load with trimesh's error-tolerant paths).
- **`volume_mm3` is `None` when not watertight** — loop logic must not assume a number.
- **`parts_separated` is AABB-only** and only compares the first two parts; "screwed-together" parts *overlap* in bounds by design (thread engagement), so this check is inapplicable to assembled mating parts — don't use it as a fit criterion.
- **CadQuery install drags trame/VTK** (unconditional deps) — heavy on a 92%-full disk; build123d's `cadquery-ocp-novtk` is the lighter path if VTK isn't needed.
- **OpenSCAD 2021.01 (apt candidate)** predates the geometry-node era; BOSL2's thread library works best on 2021.01+ dev snapshots. If OpenSCAD+BOSL2 is chosen, the apt package may be insufficient (flatpak/snap/build-from-source would be needed) — a real cost the planner should weigh against pip-installable CadQuery.
- **Thread libraries exist** (BOSL2 `threads()`, CadQuery community thread libs) — research notes explicitly say never hand-roll; the generator prompt/guardrails should enforce using them.
- **VLM self-judgment is over-optimistic** (neuralCAD-Edit finding) — don't let the generator grade its own renders without an independent check; prefer executable validation for pass/fail, visual check as secondary signal.
- The `.venv` currently has no kernel; the first planner step that installs CadQuery/build123d should pin versions and record the install in the venv (currently only numpy 2.5.5 / trimesh 5.2.5).
