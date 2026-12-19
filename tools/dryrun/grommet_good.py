"""Canned dry-run request #3: GOOD CODE.

Builds the correct golden grommet (reusing the harness reference builders, the
same cadlib-backed geometry the reference uses) and exports it through the
generator contract, so build+validate must both succeed end-to-end.
"""
import os

from build123d import Location
from reference_grommet import build_part_a, build_part_b, CAP_FRAME_OFFSET
import cadlib

OUT = os.environ["CAD_REQUEST_OUT"]

part_a = build_part_a()
part_b = build_part_b().moved(Location((0, 0, CAP_FRAME_OFFSET)))

cadlib.export_parts({"part_a": part_a, "part_b": part_b}, OUT)