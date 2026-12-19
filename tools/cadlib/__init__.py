"""cadlib — vetted parametric CAD primitives for the 3dmcp pipeline.

The generator (LLM) imports this library and parameterizes it; it never
hand-rolls geometry (plan D2). Every primitive ships with self-tests
(test_cadlib.py): run `.venv/bin/python tools/cadlib/test_cadlib.py`.
"""

from .threads import (
    thread_ridge,
    external_thread,
    internal_thread_cutter,
    threaded_bolt,
    threaded_nut,
)
from .export import (
    shape_to_trimesh,
    write_grouped_obj,
    export_parts,
)

__all__ = [
    "thread_ridge",
    "external_thread",
    "internal_thread_cutter",
    "threaded_bolt",
    "threaded_nut",
    "shape_to_trimesh",
    "write_grouped_obj",
    "export_parts",
]