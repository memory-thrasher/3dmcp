"""Blender headless render script (called by cadlib.pipeline.render_scene).

Loads a mesh (assembly OBJ or part STL), frames it with a fixed 3/4 camera, and
renders a PNG with Cycles. LOG-ONLY — the output never feeds pass/fail (plan
D8); a human looks at the PNG.

Invoked as:
  blender --background --factory-startup --python render_blender.py -- \
      --mesh <path> --out <png>
"""
import sys

import bpy
from mathutils import Vector


def _get_arg(name):
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
    return None


def _import_mesh(path):
    p = path.lower()
    if p.endswith(".obj"):
        bpy.ops.wm.obj_import(filepath=path)
    elif p.endswith(".stl"):
        # Blender 5.0: STL importer lives under wm (was import_mesh.stl in 3.x)
        bpy.ops.wm.stl_import(filepath=path)
    else:
        raise ValueError(f"render_blender: unsupported mesh format: {p}")


def _world_bounds():
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mins = [Vector(o.matrix_world @ Vector(c)) for o in objs for c in o.bound_box]
    lo = Vector((min(v.x for v in mins), min(v.y for v in mins), min(v.z for v in mins)))
    hi = Vector((max(v.x for v in mins), max(v.y for v in mins), max(v.z for v in mins)))
    return lo, hi


def main():
    mesh_path = _get_arg("--mesh")
    out_png = _get_arg("--out")
    if not mesh_path or not out_png:
        print("render_blender: --mesh and --out are required")
        sys.exit(1)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    _import_mesh(mesh_path)

    lo, hi = _world_bounds()
    center = (lo + hi) / 2
    size = float((hi - lo).length)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.render.resolution_x = 640
    scene.render.resolution_y = 640
    scene.render.film_transparent = False
    scene.render.filepath = out_png

    # World background (soft grey) + sun light.
    world = bpy.data.worlds.new("World")
    scene.world = world
    nt = world.node_tree  # Blender 5.0: nodes are on by default (use_nodes deprecated)
    if nt is None:  # older API fallback
        world.use_nodes = True
        nt = world.node_tree
    if nt is not None and "Background" in nt.nodes:
        bg = nt.nodes["Background"]
        bg.inputs[0].default_value = (0.18, 0.18, 0.20, 1.0)
        bg.inputs[1].default_value = 1.0

    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = 3.0
    sun = bpy.data.objects.new("Sun", sun_data)
    sun.rotation_euler = (0.9, 0.2, 0.6)
    scene.collection.objects.link(sun)

    # Fixed 3/4 camera framed on the mesh.
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.clip_start = max(size * 0.001, 0.01)
    cam_data.clip_end = size * 20 + 10
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam_pos = center + Vector((size * 1.3, -size * 1.3, size * 1.0))
    cam.location = cam_pos
    direction = center - cam_pos
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    bpy.ops.render.render(write_still=True)
    print(f"render_blender: wrote {out_png}")


main()