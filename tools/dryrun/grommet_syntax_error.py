"""Canned dry-run request #1: SYNTAX ERROR.

Proves the build step catches the verbatim kernel traceback and returns
ok=false (the feedback the agent loop feeds back on attempt n).
"""
import os

from build123d import Box

OUT = os.environ["CAD_REQUEST_OUT"]
part_a = Box(10, 10, 6)

# Intentional syntax error — this file never executes; the subprocess reports
# the SyntaxError traceback.
def broken(:
    pass