#!/usr/bin/env python
"""Thin CLI over the pure pipeline functions in tools/cadlib/pipeline.py.

Subcommands (plan D5/D6 rev 2): build | validate | render. No loop logic and
no LLM calls live in this layer — the agent (orchestrator or a dispatched
sub-agent) owns prompt refinement, tool invocation, and the adjust-and-retry
loop. A future MCP server can import the same pure functions directly.

Usage:
  cad_pipeline.py build    --request request.py --out artifacts/<run>/attempt_n [--timeout 120]
  cad_pipeline.py validate MESH --spec specs/grommet.json [--merge] [--lenient]
  cad_pipeline.py render   --mesh MESH --out artifacts/<run>/render.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cadlib import pipeline  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cad_pipeline", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_build = sub.add_parser("build", help="compile a CAD source to STL")
    p_build.add_argument("--request", required=True,
                         help="CAD source: .scad (OpenSCAD, primary) or .py (legacy build123d request)")
    p_build.add_argument("--out", required=True, help="output directory for parts/manifest")
    p_build.add_argument("--timeout", type=int, default=120, help="compile/build subprocess timeout (s)")

    p_val = sub.add_parser("validate", help="run the D10 gate + spec pass/fail block")
    p_val.add_argument("mesh", help="mesh file (assembly OBJ or part STL)")
    p_val.add_argument("--spec", required=True, help="spec JSON (e.g. specs/grommet.json)")
    p_val.add_argument("--merge", action="store_true", help="merge duplicate vertices first")
    p_val.add_argument("--lenient", action="store_true", help="per-part isolation on broken indices")

    p_ren = sub.add_parser("render", help="headless Blender render (log-only, never pass/fail)")
    p_ren.add_argument("--mesh", required=True, help="mesh file to render")
    p_ren.add_argument("--out", required=True, help="output PNG path")

    args = ap.parse_args(argv)

    if args.cmd == "build":
        src = Path(args.request)
        if src.suffix.lower() == ".scad":
            report = pipeline.compile_scad(src, args.out, args.timeout)
        else:
            report = pipeline.build_request(args.request, args.out, args.timeout)
    elif args.cmd == "validate":
        report = pipeline.validate_request(args.mesh, args.spec, args.merge, args.lenient)
    elif args.cmd == "render":
        report = pipeline.render_scene(args.mesh, args.out)
    else:  # pragma: no cover
        ap.error("unknown subcommand")

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())