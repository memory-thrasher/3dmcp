#!/usr/bin/env python
"""Golden reference grommet — the pipeline's ground truth (plan D3/D4).

Harness-built with cadlib (known-good code, NOT generator output). Encodes a
physically consistent realization of the baseline's design layer
(baseline/NOTES_qwen_direct.md):

  part_a (flanged bolt body, frame z 0..6):
    - flange OD 15 x 2 mm (z 0..2), bore 6.3 through
    - barrel: core r 4.675 (z 2..6), external trapezoidal thread
      MAJOR r 5.0 (OD 10) / root r 4.675 (OD 9.35), pitch 2, 1.5 turns,
      band z 2..5. Wall bore->root = (9.35-6.3)/2 = 1.525 mm (comfortable;
      rev 1/2 used an OD-8 barrel over the 6.3 bore = a 0.525 mm wall that
      warped in print — the seed prompt's "OD 10" meant the barrel, not the
      flange; Sid clarified 2026-12-19).
  part_b (cap, own frame z 0..4, assembled at frame z 2..6):
    - outer r 7.5 (OD 15, matching the flange); skirt z 0..2.5 threaded:
      groove band spans the full skirt and continues into the plate region,
      conjugate to the bolt's 1.5-turn band over the overlap, bore r 4.725
      (= bolt root + 0.05)
    - top plate z 2.5..4.0 — exactly 1.5 mm thick — with a 10.2 mm
      diameter passage (r = bolt crest 5.0 + 0.10) that swallows the
      groove's unengaged remainder and clears the bolt's ridge past the
      skirt (frame z 4.5..5.0). A 6.3 mm passage through a threaded cap
      is geometrically impossible given the bolt root diameter 9.35.
      The passage cut starts 0.05 below the plate interface so no boolean
      faces coincide exactly (sliver-source hardening).

D4 rule: the reference must pass every check it defines. This script
asserts all of them; any failure means the check or the reference is wrong
and must be fixed before the reference seeds tolerances.

Run:
  .venv/bin/python tools/reference_grommet.py            # build + check
  .venv/bin/python tools/reference_grommet.py --seed-spec  # + write measured
                                                           # volumes into
                                                           # specs/grommet.json
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from build123d import Align, Cone, Cylinder, Location, export_stl
import trimesh

sys.path.insert(0, str(Path(__file__).parent))
from cadlib import threaded_bolt, internal_thread_cutter  # noqa: E402

ROOT = Path(__file__).parent.parent
SPEC_PATH = ROOT / "specs" / "grommet.json"
ARTIFACTS = ROOT / "artifacts" / "reference"

# Grommet parameters (rev 4: print-fit refinement — deeper thread, wider
# FDM clearance, bore flares; barrel OD 10 / flange OD 15 unchanged).
PITCH = 2.0
MAJOR_R = 5.0            # barrel thread major radius (OD 10)
ROOT_R = 4.45            # barrel thread root radius (OD 8.9) — deeper thread
CLEARANCE = 0.15         # radial bolt<->cap clearance (0.30 mm diametral; FDM)
BORE_R = 3.15
# Bore flares (countersinks) so a cable can be led into the barrel from either
# mouth. Bottom (flange side) is generous — the flange is OD 15 so the wall is
# ample; top (shank side) is modest to preserve the thinner shank wall.
FLARE_BOTTOM_R = 4.5     # bottom flare mouth radius (OD 9.0)
FLARE_BOTTOM_H = 1.2
FLARE_TOP_R = 3.6        # top flare mouth radius (OD 7.2)
FLARE_TOP_H = 0.5
BOLT_BAND_H = 5.0        # 2.5 turns (rev 5: 2+ full turns so a thick material
                         # wall still leaves the cap a full turn of engagement)
BOLT_BAND_Z = 2.0
BOLT_CORE_H = 8.0        # core runs 1 mm past the band top (z 7) -> part_a 8 mm
FLANGE_R = 7.5           # flange OD 15
FLANGE_H = 2.0
CAP_OUTER_R = 7.5        # cap OD 15 (matching the flange)
CAP_H = 4.0
CAP_SKIRT_H = 2.5
CAP_PLATE_T = 1.5        # 4.0 - 2.5
# Groove band matches the bolt's 1.5-turn band (3.0 mm) so ridge and groove
# trims coincide at both ends (measured zero interference; a ridge crossing
# the groove's top trim plane collides with the trim geometry). The groove
# portion above the skirt is swallowed by the plate passage, which must
# clear the bolt crest with margin: passage radius = major_r + clearance
# + margin, starting 0.05 below the plate interface.
# Cap groove band is DECOUPLED from the bolt band (rev 5): the cap keeps a
# 1.5-turn (3.0 mm) internal thread while the bolt carries 2.5 turns. The bolt's
# extra thread overhangs the cap: z 4.45..6 sits inside the plate passage
# (r 5.20 > crest 5.0) and z 6..7 is above the cap, so interference stays zero.
CAP_BAND_H = 3.0         # 1.5 turns
CAP_PASSAGE_R = MAJOR_R + CLEARANCE + 0.05
CAP_PASSAGE_OVERLAP = 0.05
CAP_FRAME_OFFSET = 2.0   # assembled z of the cap's own frame origin


def build_part_a():
    """Flanged bolt body: threaded spigot + flange disc, bore cut through,
    with conical flares (countersinks) at both bore mouths to lead a cable in."""
    bolt = threaded_bolt(MAJOR_R, ROOT_R, PITCH, BOLT_BAND_H,
                         band_z=BOLT_BAND_Z, core_height=BOLT_CORE_H)
    flange = Cylinder(FLANGE_R, FLANGE_H,
                      align=(Align.CENTER, Align.CENTER, Align.MIN))
    part = bolt.fuse(flange)
    bore = Cylinder(BORE_R, BOLT_CORE_H + 2.0,
                    align=(Align.CENTER, Align.CENTER, Align.MIN))
    bore = bore.moved(Location((0, 0, -1.0)))
    part = part.cut(bore)
    # Bottom flare (z 0..FLARE_BOTTOM_H): wide at the mouth (z 0), tapering to
    # the bore radius at z FLARE_BOTTOM_H.
    flare_b = Cone(FLARE_BOTTOM_R, BORE_R, FLARE_BOTTOM_H,
                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    # Top flare (z BOLT_CORE_H-FLARE_TOP_H .. BOLT_CORE_H): bore radius at the
    # bottom, wide at the top mouth (z BOLT_CORE_H).
    flare_t = Cone(BORE_R, FLARE_TOP_R, FLARE_TOP_H,
                   align=(Align.CENTER, Align.CENTER, Align.MIN))
    flare_t = flare_t.moved(Location((0, 0, BOLT_CORE_H - FLARE_TOP_H)))
    return part.cut(flare_b).cut(flare_t)


def build_part_b():
    """Cap in its own frame (z 0..CAP_H): skirt with internal thread +
    1.5 mm top plate. The tap core runs through the whole cap; the plate
    passage (wider than the core) dominates the plate region."""
    blank = Cylinder(CAP_OUTER_R, CAP_H,
                     align=(Align.CENTER, Align.CENTER, Align.MIN))
    cutter = internal_thread_cutter(
        MAJOR_R, ROOT_R, PITCH, CAP_BAND_H, clearance=CLEARANCE, band_z=0.0,
    )
    cap = blank.cut(cutter)
    passage = Cylinder(
        CAP_PASSAGE_R, CAP_PLATE_T + CAP_PASSAGE_OVERLAP + 0.05,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    passage = passage.moved(Location((0, 0, CAP_SKIRT_H - CAP_PASSAGE_OVERLAP)))
    return cap.cut(passage)


def mesh_of(shape, name: str, tmpdir: Path) -> trimesh.Trimesh:
    path = tmpdir / f"{name}.stl"
    export_stl(shape, str(path))
    return trimesh.load(str(path))


def main() -> int:
    seed_spec = "--seed-spec" in sys.argv
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = ""):
        status = "PASS" if ok else "FAIL"
        print(f"{status}  {name}" + (f"  ({detail})" if detail else ""))
        if not ok:
            failures.append(name)

    print("building golden reference ...")
    part_a = build_part_a()
    part_b = build_part_b()
    part_b_asm = part_b.moved(Location((0, 0, CAP_FRAME_OFFSET)))

    check("part_a: kernel-valid", bool(part_a.is_valid))
    check("part_b: kernel-valid", bool(part_b.is_valid))

    tmp_parent = ROOT / ".pi" / "tmp"
    tmp_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp_parent) as td:
        td = Path(td)
        ma = mesh_of(part_a, "part_a", td)
        mb = mesh_of(part_b_asm, "part_b", td)

        check("part_a: mesh watertight", ma.is_watertight)
        check("part_a: winding consistent", ma.is_winding_consistent)
        check("part_b: mesh watertight", mb.is_watertight)
        check("part_b: winding consistent", mb.is_winding_consistent)

        # Bounding boxes (assembled frame).
        ba = ma.bounds
        bb = mb.bounds
        check("part_a: bbox 15 x 15 x 8",
              abs((ba[1][0] - ba[0][0]) - 15.0) < 0.02
              and abs((ba[1][1] - ba[0][1]) - 15.0) < 0.02
              and abs((ba[1][2] - ba[0][2]) - 8.0) < 1e-3,
              f"extents={ba[1] - ba[0]}")
        check("part_b: bbox 15 x 15 x 4 at z 2..6",
              abs((bb[1][0] - bb[0][0]) - 15.0) < 0.02
              and abs((bb[1][2] - bb[0][2]) - 4.0) < 1e-3
              and abs(bb[0][2] - 2.0) < 1e-3,
              f"extents={bb[1] - bb[0]} z0={bb[0][2]:.3f}")

        # Symmetry: rotational envelope about z (xy extents equal).
        check("symmetry: xy extents equal (rotational envelope)",
              abs((ba[1][0] - ba[0][0]) - (ba[1][1] - ba[0][1])) < 0.01
              and abs((bb[1][0] - bb[0][0]) - (bb[1][1] - bb[0][1])) < 0.01)

        # Assembly: zero interference (clearance 0.05 by construction).
        inter = part_a.intersect(part_b_asm)
        iv = sum(s.volume for s in inter) if not hasattr(inter, "volume") \
            else float(inter.volume)
        check("assembly: zero interference", iv < 1e-6, f"vol={iv:.2e}")

        # Volumes (seed candidates).
        va, vb = float(ma.volume), float(mb.volume)
        check("volumes: positive and sane", 0 < va < 1000 and 0 < vb < 1000,
              f"part_a={va:.2f} part_b={vb:.2f}")

    # Export the reference meshes as the canonical artifacts.
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    export_stl(part_a, str(ARTIFACTS / "reference_part_a.stl"))
    export_stl(part_b_asm, str(ARTIFACTS / "reference_part_b.stl"))
    print(f"exported: {ARTIFACTS}/reference_part_a.stl, reference_part_b.stl")

    if seed_spec:
        spec = json.loads(SPEC_PATH.read_text())
        spec["checks"]["expected_volumes_mm3"] = {
            "part_a": round(va, 3), "part_b": round(vb, 3),
        }
        SPEC_PATH.write_text(json.dumps(spec, indent=2) + "\n")
        print(f"seeded expected volumes into {SPEC_PATH}")

    n_fail = len(failures)
    print(f"\n{'REFERENCE PASS' if not n_fail else 'REFERENCE FAIL'}"
          f" ({n_fail} failures)")
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())