#!/usr/bin/env python
"""Reproducible dry-run driver for the tool CLI (plan T5 / D6).

Runs the three canned requests through the pure pipeline functions and asserts
the build+validate behavior the agent loop depends on — at zero token cost:

  syntax_error  -> build ok=false, verbatim SyntaxError traceback
  wrong_dims    -> build ok=true, validate pass=false, bbox/volume fail (expected-vs-got)
  good          -> build ok=true, validate pass=true (full gate)

Run: .venv/bin/python tools/dryrun/run_dryrun.py
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from cadlib import pipeline  # noqa: E402

HERE = Path(__file__).parent
OUT_ROOT = HERE.parent.parent / "artifacts" / "dryrun"
SPEC = HERE.parent.parent / "specs" / "grommet.json"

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
    if OUT_ROOT.exists():
        shutil.rmtree(OUT_ROOT)

    # 1. syntax error -> verbatim traceback
    out = OUT_ROOT / "syntax"
    m = pipeline.build_request(HERE / "grommet_syntax_error.py", out, timeout=60)
    check("syntax_error: build fails", m["ok"] is False, f"rc={m['returncode']}")
    check("syntax_error: verbatim SyntaxError traceback",
          "SyntaxError" in m.get("traceback", ""), m.get("traceback", "").strip().splitlines()[-1] if m.get("traceback") else "")

    # 2. wrong dims -> build ok, validate reports bbox/volume failures
    out = OUT_ROOT / "wrong"
    m = pipeline.build_request(HERE / "grommet_wrong_dims.py", out, timeout=60)
    check("wrong_dims: build succeeds", m["ok"] is True, f"parts={m.get('parts')}")
    rep = pipeline.validate_request(out / "assembly.obj", SPEC)
    failed = {c["name"] for c in rep["checks"] if not c["ok"] and not c["delegated"]}
    check("wrong_dims: validate fails on dims", rep["pass"] is False and {"bbox", "volume_window"} <= failed,
          f"failed={sorted(failed)}")
    bbox_detail = next((c for c in rep["checks"] if c["name"] == "bbox"), {})
    _detail = bbox_detail.get("detail", "")
    # Spec-driven, not a hard-coded constant: rev 3 changed the expected bbox
    # from 10x10x6 to 15x15x8 ("barrel OD 10 / flange OD 15") but this check
    # still grepped for "10.0" and silently rotted.  Read the expected dims from
    # the spec so the check tracks it.  The detail must quote the spec's expected
    # bbox dimensions - that expected-vs-got pair is the feedback the agent needs.
    _exp_bbox = json.loads(SPEC.read_text())["checks"]["bbox"]
    check("wrong_dims: bbox reports expected-vs-got",
          all(str(float(_exp_bbox[ax])) in _detail
              for ax in "xyz" if _exp_bbox.get(ax) is not None),
          _detail)

    # 3. good -> build ok, validate passes full gate
    out = OUT_ROOT / "good"
    m = pipeline.build_request(HERE / "grommet_good.py", out, timeout=120)
    check("good: build succeeds", m["ok"] is True, f"build_s={m['timings']['build_s']}")
    rep = pipeline.validate_request(out / "assembly.obj", SPEC)
    failed = [c["name"] for c in rep["checks"] if not c["ok"] and not c["delegated"]]
    check("good: validate passes full gate", rep["pass"] is True and not failed,
          f"summary={rep['summary']}")

    print(f"\n{_passed}/{_passed + _failed} dry-run checks passed")
    return 1 if _failed else 0


if __name__ == "__main__":
    sys.exit(main())