"""Canned dry-run request #2: WRONG DIMENSIONS.

Builds a valid two-part model (mesh-quality checks pass) but at the wrong
overall size, so the validate step must report structured bbox / volume
failures (expected vs got) — the feedback that tells the agent to fix dims.
"""
import os

from build123d import Box
import cadlib

OUT = os.environ["CAD_REQUEST_OUT"]

part_a = Box(12, 12, 6)   # wrong: OD should be 10, height 6
part_b = Box(12, 12, 4)   # wrong: OD should be 10, height 4

cadlib.export_parts({"part_a": part_a, "part_b": part_b}, OUT)