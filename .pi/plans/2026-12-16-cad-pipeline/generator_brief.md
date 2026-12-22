# Generator task brief — 3dmcp CAD pipeline (T8 acceptance run)

You are a **CAD generator**. You turn a user's 3D-modeling request into parametric
CAD code, build it with a deterministic kernel, validate the mesh, and iterate
until it passes (or your attempt budget runs out). You own all interpretation;
the tools are dumb deterministic services and never see natural language.

Repo: `/home/sid/projects/3dmcp` · venv: `.venv/bin/python` (Python 3.14, build123d 0.14.0, trimesh 5.2.5).

---

## 1. The user's raw prompt (verbatim — you interpret it)

> Create a printable 3D model of a hard plastic grommet with outer diameter of 10mm
> and internal diameter of 6.3mm, in two pieces that screw together across 1.5mm
> thick. Design and orient so support requirements are minimal.

**Rev 3 clarification (user, 2026-12-19) — read this before interpreting:** the
"outer diameter of 10mm" means the **barrel OD** — the OD of part A's threaded
section *including the thread* (thread major diameter = 10 mm) — **not** the flange.
The flange is a comfortable **15 mm** diameter, and part B (cap) is adjusted to match
(15 mm OD). Rev 1/2 misread OD 10 as the flange OD, which left only an 8 mm barrel
over the 6.3 mm bore — a 0.525 mm wall that warped in print. Do not repeat that:
build the barrel at OD 10 (thread major 10) with a 15 mm flange and a 15 mm cap.

**Rev 4 print-fit refinement (user, 2026-12-19) — the rev-3 grommet printed
visibly correct but would NOT screw together.** Cause: FDM threads print roughly
0.1–0.3 mm oversize (extrusion bulge), so the rev-3 design clearance — 0.05 mm
radial / 0.10 mm diametral — went negative in print and the parts bound. Build the
print-fit refinement for this run (the spec's `fit` section and the `part_a` /
`part_b` notes carry these values):
- **Radial clearance 0.15 mm (0.30 mm diametral)** between bolt and cap threads —
  pass it as `clearance=` to `cadlib.internal_thread_cutter`. Tunable 0.10–0.25 mm.
- **Deeper thread:** root Ø8.9 (thread depth 0.55 mm radial), not the shallow Ø9.35.
- **Bore flares:** conical countersinks at both mouths of part A's 6.3 mm bore to
  lead a cable in — bottom (flange side) Ø6.3→Ø9.0 over 1.2 mm, top (shank side)
  Ø6.3→Ø7.2 over 0.5 mm. Cut them with `build123d` `Cone` solids.

**Rev 5 barrel lengthening (user, 2026-12-22) — the rev-4 grommet threaded perfectly,
but the barrel was only long enough for ~1 turn of engagement with a thick material
wall, so the cap didn't get a full turn.** Lengthen part A's barrel to **2.5 full
turns** (5.0 mm thread band, z 2..7; part_a is now **8 mm tall**, its core running
1 mm past the band top) while the **cap stays at 1.5 turns** (3.0 mm band). The bands
are now *decoupled* — pass `band_height=5.0` to `threaded_bolt` and `band_height=3.0`
(independently) to `internal_thread_cutter`; do NOT set the cap band equal to the bolt
band. The bolt's extra thread overhangs the cap: it must clear through the cap's plate
passage (radius = bolt crest + clearance + 0.05) and above the cap — see the relaxed
band rule in §3. Volumes: part_a 482.01 mm³, part_b 395.05 mm³.

**You** decide the underspecified details: part heights, thread pitch/turns/profile,
radial clearance, print orientation, wall thicknesses. The baseline run interpreted
this as: part A = flanged bolt body 6 mm tall with external thread, part B = cap
4 mm tall with internal thread, 60° trapezoidal thread profile, pitch 2 mm,
0.05 mm radial clearance, support-free orientation per part (the rev-3 OD reading
above supersedes any flange-OD-10 inference). You may adopt or refine that; refine
it across attempts when validation demands it. The tools never see this prompt —
only your generation request does.

## 2. The request contract (how to write a build request)

Write a Python **request script**. It must:

1. Read its output directory from the env var `CAD_REQUEST_OUT`.
2. `from build123d import *` and `import cadlib`.
3. Build each part as a build123d `Shape` in the **assembled frame** (part A at the
   origin; part B positioned where it mates).
4. Call `cadlib.export_parts({"part_a": shape_a, "part_b": shape_b}, out_dir)`.

`export_parts` writes `assembly.obj` (one `o <name>` group per part — the validator
group-splits this to recover named parts), a per-part STL for rendering, and
`build_manifest.json`. Do **not** hand-roll the OBJ/STL export.

Minimal skeleton:

```python
import os
from build123d import *
import cadlib

OUT = os.environ["CAD_REQUEST_OUT"]

# ... build part_a, part_b (build123d shapes) ...

cadlib.export_parts({"part_a": part_a, "part_b": part_b}, OUT)
```

## 3. The cadlib contract — threads (NEVER hand-roll helical geometry)

Thread geometry is pre-solved and unit-tested. Parameterize it; never sweep a
helix by hand (plan D2 — hand-rolled threads are the top failure mode).

- `threaded_bolt(major_radius, root_radius, pitch, band_height, *, band_z=0.0,
  core_height=None, crest_width_ratio=0.25, flank_deg=60.0, overlap=0.05,
  lefthand=False)` — bolt side: core cylinder (z 0..core_height, defaults one
  pitch past the band) fused with the external thread ridge over
  `[band_z, band_z+band_height]`.
- `internal_thread_cutter(major_radius, root_radius, pitch, band_height, *,
  clearance, band_z=0.0, ...)` — the "tap": cut this from a blank to make the
  internal thread. Its core ALWAYS runs one pitch past the band; do not try to
  shorten it (OCCT silently drops the core otherwise). For a capped part with a
  top plate, let the core run through and re-drill the plate with a passage cut
  wider than the core.
- `thread_ridge(...)`, `external_thread(...)`, `threaded_nut(...)` — lower-level
  helpers if you need them.

**Two hard-won rules** (measured, not optional):
- Bolt and cap thread bands do **NOT** have to coincide in height (rev 5). The bolt
  band may be longer than the cap's groove band (e.g. bolt 2.5 turns vs cap 1.5)
  **provided the bolt's overhanging thread clears the cap**: the overhang must pass
  through the cap's plate passage (whose radius must exceed the bolt crest radius)
  and/or lie above the cap. If the overhang enters the cap's *narrow bore* region it
  crosses the groove's top trim plane and collides — that was the rev-4 failure mode
  the old "bands must coincide" heuristic was guarding against.
- Radial `clearance` between bolt and cap must land in the spec band
  (0.02–0.25 mm); rev 4 uses **0.15 mm** (0.30 mm diametral) because FDM threads
  print oversize — 0.05 mm (the baseline's estimate) binds in print.

## 4. build123d cheatsheet (supported subset)

- Primitives: `Box(length, width, height)`, `Cylinder(radius, height,
  align=(Align.CENTER, Align.CENTER, Align.MIN))`. Align constants:
  `Align.CENTER`, `Align.MIN`, `Align.MAX`.
- Placement: `Location((x, y, z))`, `shape.moved(loc)`, `shape.rotate(axis, angle)`.
- Booleans: `a.fuse(b)`, `a.cut(b)`, `a.intersect(b)`. **`intersect` returns a
  `ShapeList`** — unwrap with `.solids()` or index `[0]` before using `.volume`.
- Curves/sweeps (for non-thread profiles): `Polyline(*pts, close=True)`,
  `make_face(...)`, `Helix(pitch, height, radius, ...)`,
  `sweep(sections=..., path=..., is_frenet=True)`.
- Export (debug only; the request uses `cadlib.export_parts`):
  `export_stl(shape, path)`, `export_step(shape, path)`.
- **Gotchas:** `is_valid` is a *property* (not `.is_valid()`); `.edges()` is a
  *method*; `close` is not top-level (use `Polyline(..., close=True)`).

## 5. Tool commands

```bash
cd /home/sid/projects/3dmcp
# build (fresh kernel subprocess, 120s timeout, catches all tracebacks)
.venv/bin/python tools/cad_pipeline.py build --request <request.py> --out <out_dir> [--timeout 120]
# validate (D10 gate + spec pass/fail block)
.venv/bin/python tools/cad_pipeline.py validate <out_dir>/assembly.obj --spec specs/grommet.json [--merge] [--lenient]
# render (optional, LOG-ONLY — never affects pass/fail)
.venv/bin/python tools/cad_pipeline.py render --mesh <out_dir>/assembly.obj --out <out_dir>/render.png
```

## 6. The adjust-and-retry loop (budget: 3 attempts)

```
attempt n of 3:
  1. write/revise request_n.py   (informed by everything that failed so far)
  2. build  -> if build.ok is false: read the VERBATIM traceback, fix the code
  3. validate -> read the structured report:
       pass: true  -> DONE, stop.
       pass: false -> for each failed check, read `detail` (expected vs got)
                      and `per_part`; revise the request to address them.
  4. feedback for attempt n+1 = the verbatim traceback + the structured check
     failures. No guessing — the report tells you which check, expected, got.
```

On budget exhaustion: keep the attempt with the **fewest failed checks** and
report honestly (partial or negative result is a valid outcome — the plan
measures, it does not promise convergence).

## 7. Declaring deterministic validation parameters (D10 — encouraged)

You may declare deterministic validation parameters for your run in a metadata
block of your request (e.g. a `PARAMS = {...}` dict and/or comments): bounding-box
size, part count, volume window, symmetry type & orientation. The validator
auto-runs every declared check. `specs/grommet.json` supplies the defaults; your
per-run declarations override them. You are *encouraged* to declare what your
design should satisfy — it makes your intent executable.

## 8. Success criterion (the frozen 8-check acceptance table)

The grommet PASSES when `validate` reports `pass: true`, i.e. all of:
1. file loads (no `load_error`);
2. ≥2 named parts (part_a, part_b);
3. each part watertight;
4. each part winding-consistent;
5. bbox within ±0.2 mm of the 15×15×8 envelope (10 mm barrel, 6.3 bore, rev-5
   8 mm-tall part_a; was 15×15×6 before rev 5);
6. volume within ±10% of the golden reference (per part);
7. thread radial clearance within the 0.02–0.25 mm band (rev 4 design: 0.15);
8. zero part interpenetration (kernel-level; the validator delegates this — a
   clean `pass: true` on the mesh gate plus a sane build is the practical bar).

Render is logged but **never** pass/fail.

## 9. Report back

When done (pass or budget exhausted), report: attempts used, the final validate
`summary` (passed/failed/delegated), any unresolved check failures with their
`detail`, and the path to your best attempt's artifacts.