"""Parametric right-hand trapezoidal threads (printable screw joints).

Construction (plan D2): the generator imports this module and only
parameterizes it — helical geometry is never hand-written.

Ridge: a trapezoidal profile swept along a build123d ``Helix`` and trimmed
to the requested band. The profile is placed on the plane perpendicular to
the helix tangent at its start (X = radial outward, Y = axial), centered on
the helix path at mid-radius, so the swept ridge spans
``[root_radius - overlap, major_radius + clearance]`` radially.

External thread (bolt): core cylinder fused with the ridge.

Internal thread (nut), "tap" construction: the nut blank is cut with the
*bolt solid grown by the radial clearance* — a core cylinder at
``root_radius + clearance`` fused with the clearance-expanded ridge at the
same helical phase. Every nut surface therefore sits at distance >=
clearance from the bolt surface, so mating is guaranteed by construction.
``test_cadlib.py`` verifies this with a clearance-bracketing interference
test (no interference at clearance c; interference at c + 0.01).

Trapezoid convention (printable approximation of ISO metric; ``flank_deg``
is the included angle between the two flanks, default 60°):

    depth       = (major_radius - root_radius) / 2   # radial, from mid-radius
    crest_width = crest_width_ratio * pitch
    root_width  = crest_width + 2 * depth * tan(flank_deg/2)

``clearance > 0`` expands the profile by a true parallel offset
(build123d ``offset``), used for the nut cutter.
"""

from __future__ import annotations

import math

from build123d import (
    Align,
    Cylinder,
    Helix,
    Location,
    Plane,
    Polyline,
    make_face,
    offset,
    sweep,
)

# Radial dip of the ridge inner edge below the root radius, so the ridge
# overlaps the core cylinder for a robust fuse (and the cutter opens the
# groove cleanly into the bore).
DEFAULT_OVERLAP = 0.05
# Extra radial margin on the trim cylinder so the z-end trim never touches
# the crest/root surfaces tangentially.
TRIM_MARGIN = 0.05


def _volume(shape) -> float:
    """Volume of a Solid/Part or the summed volume of a ShapeList."""
    if hasattr(shape, "volume"):
        return float(shape.volume)
    return float(sum(s.volume for s in shape))


def _as_solid(result):
    """Unwrap a boolean/intersect result that must be exactly one solid."""
    shapes = [result] if hasattr(result, "volume") else list(result)
    if len(shapes) != 1:
        raise RuntimeError(f"expected a single solid, got {len(shapes)}")
    return shapes[0]


def _trapezoid_face(depth_out: float, depth_in: float,
                    crest_half_w: float, root_half_w: float):
    """Closed trapezoidal face in the XY plane, centered on the origin.

    X = radial (outward positive), Y = axial. Outer (crest) edge at
    ``x = +depth_out`` with half-width ``crest_half_w``; inner (root) edge at
    ``x = -depth_in`` with half-width ``root_half_w``.
    """
    pts = [
        (depth_out, crest_half_w),
        (depth_out, -crest_half_w),
        (-depth_in, -root_half_w),
        (-depth_in, root_half_w),
    ]
    return make_face(Polyline(*pts, close=True).edges())


def _profile_dims(major_radius: float, root_radius: float, pitch: float,
                  crest_width_ratio: float, flank_deg: float):
    depth = (major_radius - root_radius) / 2.0
    crest_w = crest_width_ratio * pitch
    root_w = crest_w + 2.0 * depth * math.tan(math.radians(flank_deg / 2.0))
    return depth, crest_w, root_w


def thread_ridge(major_radius: float, root_radius: float, pitch: float,
                 band_height: float, *, clearance: float = 0.0,
                 crest_width_ratio: float = 0.25, flank_deg: float = 60.0,
                 overlap: float = DEFAULT_OVERLAP, lefthand: bool = False):
    """Swept trapezoidal ridge solid, trimmed to z in [0, band_height].

    Radial band: [root_radius - overlap, major_radius + clearance].
    ``clearance`` expands the profile by a true parallel offset (nut groove
    expansion); 0 for the bolt ridge. Returns a build123d ``Part``.
    """
    if not (major_radius > root_radius > 0):
        raise ValueError("require major_radius > root_radius > 0")
    if band_height <= 0 or pitch <= 0:
        raise ValueError("band_height and pitch must be positive")

    depth, crest_w, root_w = _profile_dims(
        major_radius, root_radius, pitch, crest_width_ratio, flank_deg)

    face = _trapezoid_face(
        depth_out=depth,
        depth_in=depth + overlap,
        crest_half_w=crest_w / 2.0,
        root_half_w=root_w / 2.0,
    )
    if clearance > 0:
        face = offset(face, clearance)

    mid_radius = (major_radius + root_radius) / 2.0
    helix = Helix(pitch=pitch, height=band_height, radius=mid_radius,
                  lefthand=lefthand)
    plane = Plane(origin=helix @ 0, z_dir=helix % 0, x_dir=(1, 0, 0))
    ridge = sweep(sections=plane * face, path=helix, is_frenet=True)

    # Trim z-ends to the band (cylinder radius clears crest+trim margin).
    trim = Cylinder(
        radius=major_radius + clearance + TRIM_MARGIN,
        height=band_height,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    return _as_solid(ridge.intersect(trim))


def external_thread(major_radius: float, root_radius: float, pitch: float,
                    band_height: float, *, band_z: float = 0.0,
                    core_height: float | None = None,
                    crest_width_ratio: float = 0.25, flank_deg: float = 60.0,
                    overlap: float = DEFAULT_OVERLAP,
                    lefthand: bool = False):
    """Bolt: core cylinder (z 0..core_height) fused with the trimmed ridge
    at z in [band_z, band_z + band_height]. ``core_height`` defaults to
    band_z + band_height + pitch (one pitch of plain shank past the band).
    """
    if core_height is None:
        core_height = band_z + band_height + pitch
    ridge = thread_ridge(
        major_radius, root_radius, pitch, band_height,
        crest_width_ratio=crest_width_ratio, flank_deg=flank_deg,
        overlap=overlap, lefthand=lefthand,
    ).moved(Location((0, 0, band_z)))
    core = Cylinder(
        radius=root_radius, height=core_height,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    return core.fuse(ridge)


def internal_thread_cutter(major_radius: float, root_radius: float,
                           pitch: float, band_height: float,
                           *, clearance: float, band_z: float = 0.0,
                           crest_width_ratio: float = 0.25,
                           flank_deg: float = 60.0,
                           overlap: float = DEFAULT_OVERLAP,
                           lefthand: bool = False):
    """The "tap": bolt solid grown by ``clearance`` — core cylinder at
    root_radius + clearance over z 0..(band_z + band_height + pitch), fused
    with the clearance-expanded ridge at the same helical phase. Cut this
    from a blank to produce the mating internal thread.

    The core always extends one full pitch past the band. Do not shorten it:
    OCCT's fuse silently drops the core when the ridge band protrudes above
    the core top (observed on build123d 0.14.0 / cadquery-ocp 8.0.1.1.0 —
    the "cutter" degenerates to ridge-only and the bore is never cut).
    For capped parts with a top plate, let the core run through the plate
    and re-drill the plate with a passage cut wider than the core; the
    passage dominates the final geometry.
    """
    if clearance <= 0:
        raise ValueError("cutter requires clearance > 0")
    ridge = thread_ridge(
        major_radius, root_radius, pitch, band_height, clearance=clearance,
        crest_width_ratio=crest_width_ratio, flank_deg=flank_deg,
        overlap=overlap, lefthand=lefthand,
    ).moved(Location((0, 0, band_z)))
    core = Cylinder(
        radius=root_radius + clearance,
        height=band_z + band_height + pitch,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    return core.fuse(ridge)


def threaded_bolt(major_radius: float, root_radius: float, pitch: float,
                  band_height: float, *, band_z: float = 0.0,
                  core_height: float | None = None,
                  crest_width_ratio: float = 0.25, flank_deg: float = 60.0,
                  overlap: float = DEFAULT_OVERLAP):
    """Convenience wrapper for :func:`external_thread` (bolt side)."""
    return external_thread(
        major_radius, root_radius, pitch, band_height, band_z=band_z,
        core_height=core_height, crest_width_ratio=crest_width_ratio,
        flank_deg=flank_deg, overlap=overlap,
    )


def threaded_nut(outer_radius: float, height: float, major_radius: float,
                 root_radius: float, pitch: float, band_height: float,
                 *, band_z: float = 0.0, clearance: float,
                 crest_width_ratio: float = 0.25, flank_deg: float = 60.0,
                 overlap: float = DEFAULT_OVERLAP):
    """Nut: cylinder blank (outer_radius, height, z 0..height) cut with the
    clearance-grown tap at band_z. The nut bore in the unthreaded region is
    root_radius + clearance; grooves open out to major_radius + clearance.
    """
    if not (outer_radius > major_radius + clearance > 0):
        raise ValueError("require outer_radius > major_radius + clearance > 0")
    if band_z < 0 or band_z + band_height > height:
        raise ValueError("thread band must lie within the nut height")
    blank = Cylinder(
        radius=outer_radius, height=height,
        align=(Align.CENTER, Align.CENTER, Align.MIN),
    )
    tap = internal_thread_cutter(
        major_radius, root_radius, pitch, band_height, clearance=clearance,
        band_z=band_z, crest_width_ratio=crest_width_ratio,
        flank_deg=flank_deg, overlap=overlap,
    )
    return blank.cut(tap)