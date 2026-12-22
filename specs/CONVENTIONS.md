# Grommet / printable-part conventions

Standing rules for every grommet and flanged sleeve this repo produces. These are
durable conventions (not tied to a single revision); when a revision changes the
geometry, update the spec + golden reference, not this file by hand.

Source: Sid's directions, 2026-12-22 (rev 5). Verified against
`specs/grommet.json` + `tools/reference_grommet.py`.

## 1. File naming

- Two-piece grommets: `grommet-{OD}-{ID}` where **OD and ID are the barrel thread
  major diameter and the bore diameter in mm**. Replace `.` with `_`.
  - e.g. OD 12 / ID 6.5 -> `grommet_12_6_5` (two files: `..._part_a.stl`, `..._part_b.stl`).
- One-piece sleeves: `sleeve-{OD}-{ID}`, same `.` -> `_` rule.
  - e.g. OD 12 / ID 11 -> `sleeve_12_11.stl`.
- **Open question (flagged to Sid):** the `grommet-{OD}-{ID}` convention assumes a
  round bore. A grommet with a *rectangular* internal window has no single ID number.
  Interim name used: `grommet_9_5_2x2_7` (OD 9, window 5.2 x 2.7). **Awaiting Sid's
  confirmation** — alternatives: `grommet_9_rect5_2x2_7`, or confirm the window width
  (5.2) as the "ID". (This grommet was originally specced at OD 6, which left only a
  0.07 mm shell at the thread crests; Sid raised it to **OD 9** on 2026-12-22.)

## 2. Flange width (standardized)

- Flange extends **5 mm beyond the OD on each side => +10 mm total** over the barrel
  OD. Flange OD = OD + 10.
  - OD 12 grommet -> flange/cap OD 22. OD 9 grommet -> flange/cap OD 19.
- Applied to grommets and flanged sleeves unless Sid says otherwise.
- **Hole-fit sizing (Sid, 2026-12-22):** Sid drills with imperial bits, so size the
  barrel OD to drop into a standard hole with a small margin — e.g. a nominal **Ø9**
  print in a **3/8" (9.525 mm)** hole leaves ~0.5 mm diametral margin. Ask which hole
  size a new grommet must fit before fixing its OD.

## 3. Thread turns

- **Bolt barrel (part_a): >= 2 full thread turns.** A thicker material wall between
  flange and cap must still leave the cap a full turn of engagement. (Rev 4 shipped
  1.5 turns and the cap only got ~1 turn with a thick wall — Sid's print feedback.)
- **Cap (part_b): ~1.5 turns.**
- The bolt band may be *longer* than the cap groove band **iff** the bolt's overhanging
  thread clears the cap: the overhang must pass through the cap's plate passage (which
  is wider than the bolt crest) and/or above the cap. This relaxes the rev-4
  "bands must coincide" heuristic — see `tools/reference_grommet.py` rev 5.

## 4. FDM print-fit tolerances

- **Radial clearance: start at 0.15 mm (0.30 mm diametral), tunable 0.10-0.25.**
  FDM prints threads ~0.1-0.3 mm oversize (extrusion bulge); a tighter nominal
  clearance goes negative in print and the parts bind. (Rev 3 shipped 0.05 radial and
  would not assemble.)
- **Thread depth: ~0.55 mm radial** (major -> root) for engagement on the OD-10/12
  family. Scale down for very small parts (e.g. ~0.30 mm on an OD-6 barrel).
- **Bore flares at both mouths** (conical countersinks) so a cable leads in:
  generous flare on the flange side, modest flare on the shank side.

## 5. Hard geometry rules (from print + kernel experience)

- **Fuse landmine:** a helical ridge band must not protrude above the core cylinder it
  is fused with — BRepAlgoAPI_Fuse silently returns ridge-only. The core always runs
  >= 1 pitch past the band top (`threaded_bolt`/`internal_thread_cutter` enforce this).
- **Cap plate passage is wider than the bolt root** (r = crest + clearance + 0.05). A
  bore narrower than the bolt root cannot pass through a threaded cap.
- **Boolean-face coincidence hardening:** the plate passage starts 0.05 mm below the
  skirt interface and exceeds the groove radius, so no coincident faces remain.

## 6. Process

- Design-intent changes go through the full chain: spec -> golden reference ->
  generator brief -> acceptance run -> independent verification. Never hand-patch.
- `specs/*.json` is validation ground truth only; it is never fed to the generator.
- Validation (watertight / manifold / zero interference) **cannot** catch print-fit
  binding — the physical print is the final arbiter.