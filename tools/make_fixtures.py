#!/usr/bin/env python
"""Build test fixtures for the validator (plan T4 / D7 test strategy).

Outputs (in tools/fixtures/):
  grommet_reference.obj   assembled 2-part golden reference, named groups part_a/part_b
  broken_index.obj        one valid group + one out-of-bounds group (lenient-loader test)
  merge_contrast_box.stl  kernel-style box export with per-face duplicated vertices
                          (process=False reads non-watertight; --merge reads watertight)

Run: .venv/bin/python tools/make_fixtures.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import trimesh
from build123d import Align, Box, Cylinder, Location, export_stl

from reference_grommet import (build_part_a, build_part_b, CAP_FRAME_OFFSET)

FIX = Path(__file__).parent / "fixtures"
FIX.mkdir(parents=True, exist_ok=True)


def _load_merged_stl(shape, name):
    """Export a build123d shape to STL and reload it with vertices merged, so
    the resulting trimesh is watertight (clean reference, no --merge needed)."""
    with tempfile.TemporaryDirectory(dir=FIX.parent.parent / ".pi" / "tmp") as td:
        p = Path(td) / f"{name}.stl"
        export_stl(shape, str(p))
        return trimesh.load(str(p))  # default process=True -> merged


def write_grouped_obj(path, parts):
    """Write parts as a single OBJ with `o <name>` groups and per-part vertices."""
    offset = 0
    with open(path, "w") as f:
        f.write("# generated fixture — assembled multi-part mesh\n")
        for name, m in parts:
            f.write(f"o {name}\n")
            for v in m.vertices:
                f.write(f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")
            for face in m.faces:
                f.write("f " + " ".join(str(int(i) + 1 + offset) for i in face) + "\n")
            offset += len(m.vertices)


def grommet_reference():
    pa = _load_merged_stl(build_part_a(), "ref_a")
    pb = _load_merged_stl(build_part_b().moved(Location((0, 0, CAP_FRAME_OFFSET))), "ref_b")
    out = FIX / "grommet_reference.obj"
    write_grouped_obj(out, [("part_a", pa), ("part_b", pb)])
    print(f"wrote {out}  (part_a {len(pa.faces)} tris, part_b {len(pb.faces)} tris)")


def broken_index():
    # valid group: a watertight box (8 verts, 12 tris), indices 1..8
    box = trimesh.creation.box(extents=(4, 4, 4))
    # bad group: faces referencing indices far beyond the vertex count
    out = FIX / "broken_index.obj"
    with open(out, "w") as f:
        f.write("# fixture — one valid group, one out-of-bounds group\n")
        f.write("o good\n")
        for v in box.vertices:
            f.write(f"v {v[0]} {v[1]} {v[2]}\n")
        for face in box.faces:
            f.write("f " + " ".join(str(int(i) + 1) for i in face) + "\n")
        f.write("o bad\n")
        f.write("f 50 51 52\n")
        f.write("f 53 54 55\n")
    print(f"wrote {out}  (good: {len(box.faces)} tris; bad: indices 50-55 vs {len(box.vertices)} verts)")


def merge_contrast_box():
    # kernel-style export: STL stores per-face vertices, so a process=False load
    # sees duplicated (unmerged) vertices -> reads non-watertight until merged.
    shape = Box(6, 6, 6)
    out = FIX / "merge_contrast_box.stl"
    export_stl(shape, str(out))
    m_unmerged = trimesh.load(str(out), process=False)
    m_merged = trimesh.load(str(out), process=False)
    m_merged.merge_vertices()
    print(f"wrote {out}")
    print(f"  process=False: watertight={m_unmerged.is_watertight} "
          f"verts={len(m_unmerged.vertices)}")
    print(f"  after merge:   watertight={m_merged.is_watertight} "
          f"verts={len(m_merged.vertices)}")


if __name__ == "__main__":
    grommet_reference()
    broken_index()
    merge_contrast_box()