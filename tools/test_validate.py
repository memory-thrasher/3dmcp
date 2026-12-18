#!/usr/bin/env python
"""Validator test suite (plan T4 / D7 test strategy).

Covers: baseline OBJ -> load_error preserved; broken-index fixture -> partial
per-part stats; merge on/off watertightness contrast; n-gon / planarity source
scan; default-output regression; full D10 gate on the golden reference.

Run: .venv/bin/python tools/test_validate.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import validate_mesh as vm  # noqa: E402

ROOT = Path(__file__).parent.parent
FIX = Path(__file__).parent / "fixtures"
BASELINE = ROOT / "baseline" / "grommet_qwen_direct.obj"
SPEC_PATH = ROOT / "specs" / "grommet.json"
REF_OBJ = FIX / "grommet_reference.obj"
BROKEN = FIX / "broken_index.obj"
MERGE_BOX = FIX / "merge_contrast_box.stl"

_passed = _failed = 0


def check(name, ok, detail=""):
    global _passed, _failed
    if ok:
        _passed += 1
        print(f"PASS  {name}" + (f"  ({detail})" if detail else ""))
    else:
        _failed += 1
        print(f"FAIL  {name}" + (f"  ({detail})" if detail else ""))


def main():
    missing = [str(p) for p in (REF_OBJ, BROKEN, MERGE_BOX) if not p.exists()]
    if missing:
        print("Missing fixtures:", missing)
        print("Regenerate with: .venv/bin/python tools/make_fixtures.py")
        return 1

    # --- 1. baseline default load: load_error preserved, output shape unchanged
    out = vm.validate(str(BASELINE))
    check("baseline default -> load_error", "load_error" in out and "parts" not in out,
          f"keys={sorted(out.keys())}")

    # --- 2. baseline lenient: per-group OOB diagnostics (both groups broken)
    meshes, errors = vm._load_obj_lenient(str(BASELINE), merge=False)
    check("baseline lenient -> per-group diagnostics",
          set(errors) == {"piece_a", "piece_b"} and not meshes,
          f"errors={sorted(errors)}")

    # --- 3. broken-index fixture: good group loads, bad group errors (partial stats)
    meshes, errors = vm._load_obj_lenient(str(BROKEN), merge=False)
    check("broken fixture lenient -> partial stats",
          "good" in meshes and "bad" in errors and not vm._parse_obj(str(BROKEN))[0] is None,
          f"loaded={list(meshes)} errors={list(errors)}")
    if "good" in meshes:
        g = meshes["good"]
        check("broken fixture good group watertight", g.is_watertight,
              f"faces={len(g.faces)}")

    # --- 4. broken-index fixture, strict gate: a broken part fails the whole file
    spec = json.loads(SPEC_PATH.read_text())
    rep = vm.validate_gate(str(BROKEN), spec, lenient=False)
    check("broken fixture strict gate -> load_error", rep["pass"] is False and "load_error" in rep)
    rep_l = vm.validate_gate(str(BROKEN), spec, lenient=True)
    check("broken fixture lenient gate -> partial report",
          rep_l.get("part_errors") is not None and "checks" in rep_l,
          f"part_errors={list(rep_l.get('part_errors', {}))}")

    # --- 5. merge on/off contrast: kernel box reads non-watertight until merged
    out_default = vm.validate(str(MERGE_BOX), merge=False)
    out_merged = vm.validate(str(MERGE_BOX), merge=True)
    wt_default = out_default["parts"][0]["watertight"]
    wt_merged = out_merged["parts"][0]["watertight"]
    check("merge contrast: default non-watertight, merged watertight",
          wt_default is False and wt_merged is True,
          f"default={wt_default} merged={wt_merged}")
    check("merge contrast: merged report flags merge_applied",
          out_merged.get("merge_applied") is True and "merge_applied" not in out_default)

    # --- 6. default-output regression on a loadable single mesh
    reg = vm.validate(str(MERGE_BOX))
    required = {"path", "parts", "overall_bounds_min", "overall_bounds_max", "overall_extents"}
    check("default output shape preserved", required.issubset(reg.keys()),
          f"keys={sorted(reg.keys())}")

    # --- 7. source scan: reference is all-triangle; n-gon and quad detection
    raw_ref = vm.scan_source(str(REF_OBJ))
    check("scan reference: all triangles, no n-gons",
          raw_ref["max_polygon_sides"] == 3 and raw_ref["ngons_gt4"] == 0,
          f"max_sides={raw_ref['max_polygon_sides']} ngons={raw_ref['ngons_gt4']}")

    with tempfile.TemporaryDirectory(dir=ROOT / ".pi" / "tmp") as td:
        quad = Path(td) / "quad.obj"
        quad.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\n")
        rq = vm.scan_source(str(quad))
        check("scan quad: 4-gon allowed (not an n-gon)",
              rq["max_polygon_sides"] == 4 and rq["ngons_gt4"] == 0,
              f"max_sides={rq['max_polygon_sides']}")

        pent = Path(td) / "pent.obj"
        pent.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 0.5 1.5 0\nf 1 2 3 4 5\n")
        rp = vm.scan_source(str(pent))
        check("scan pentagon: flagged as n-gon > 4",
              rp["max_polygon_sides"] == 5 and rp["ngons_gt4"] == 1,
              f"max_sides={rp['max_polygon_sides']} ngons={rp['ngons_gt4']}")

        nonplanar = Path(td) / "nonplanar.obj"
        nonplanar.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0.5\nv 0 1 0\nf 1 2 3 4\n")
        rnp = vm.scan_source(str(nonplanar))
        check("scan non-planar quad: deviation detected",
              rnp["planarity_max_dev_mm"] > 0.01,
              f"dev={rnp['planarity_max_dev_mm']}")

    # --- 8. full D10 gate on the golden reference: must pass every non-delegated check
    rep = vm.validate_gate(str(REF_OBJ), spec)
    non_delegated = [c for c in rep["checks"] if not c["delegated"]]
    failed = [c["name"] for c in non_delegated if not c["ok"]]
    check("golden reference passes full gate", rep["pass"] is True and not failed,
          f"summary={rep['summary']} failed={failed}")
    check("gate delegates kernel-level checks",
          rep["summary"]["delegated"] == 2,
          f"delegated={rep['summary']['delegated']}")

    # --- 9. registry is extensible: adding a check requires no core change
    n_before = len(vm.REGISTRY)
    check("registry populated", n_before >= 13, f"{n_before} registered checks")
    vm.register("smoke_test_check", "overall")(lambda ctx: vm.CheckResult("smoke_test_check", True, "ok"))
    check("registry extensible at runtime", "smoke_test_check" in vm.REGISTRY and len(vm.REGISTRY) == n_before + 1)
    del vm.REGISTRY["smoke_test_check"]

    print(f"\n{_passed}/{_passed + _failed} checks passed")
    return 1 if _failed else 0


if __name__ == "__main__":
    sys.exit(main())