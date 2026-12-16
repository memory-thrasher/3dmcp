#!/usr/bin/env python
"""Grade a mesh file for printability: dimensions, watertightness, winding, components.

Usage: .venv/bin/python tools/validate_mesh.py file.obj [file2.stl ...]
"""
import sys
import numpy as np
import trimesh


def report_mesh(name, m):
    info = {
        "name": name,
        "vertices": int(len(m.vertices)),
        "faces": int(len(m.faces)),
        "bounds_min": [round(float(x), 4) for x in m.bounds[0]],
        "bounds_max": [round(float(x), 4) for x in m.bounds[1]],
        "extents": [round(float(x), 4) for x in m.extents],
        "watertight": bool(m.is_watertight),
        "winding_consistent": bool(m.is_winding_consistent),
        "euler_number": int(m.euler_number),
        "volume_mm3": round(float(m.volume), 4) if m.is_watertight else None,
        "degenerate_faces": int(len(m.faces) - len(m.nondegenerate_faces)),
    }
    return info


def validate(path):
    out = {"path": path}
    try:
        loaded = trimesh.load(path, force="scene", process=False)
    except Exception as e:  # noqa: BLE001
        out["load_error"] = str(e)
        return out

    geoms = loaded.geometry if hasattr(loaded, "geometry") else {"mesh": loaded}
    meshes = {k: v for k, v in geoms.items() if isinstance(v, trimesh.Trimesh)}
    if not meshes:
        out["error"] = "no triangle meshes found"
        return out

    out["parts"] = [report_mesh(k, m) for k, m in meshes.items()]
    all_v = np.vstack([m.vertices for m in meshes.values()])
    out["overall_bounds_min"] = [round(float(x), 4) for x in all_v.min(axis=0)]
    out["overall_bounds_max"] = [round(float(x), 4) for x in all_v.max(axis=0)]
    out["overall_extents"] = [round(float(x), 4) for x in (all_v.max(axis=0) - all_v.min(axis=0))]
    # component separation (if >1 part): min distance between parts, if cheap enough
    if len(meshes) > 1:
        try:
            names = list(meshes)
            a, b = meshes[names[0]], meshes[names[1]]
            out["parts_separated"] = bool(
                (a.bounds[1] < b.bounds[0]).any() or (b.bounds[1] < a.bounds[0]).any()
            )
        except Exception:  # noqa: BLE001
            pass
    return out


if __name__ == "__main__":
    import json
    for p in sys.argv[1:]:
        print(json.dumps(validate(p), indent=2))