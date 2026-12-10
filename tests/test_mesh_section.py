# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Section plane of the 3D viewer: clipping of the meshes (no Qt needed)."""

import pytest

from openconex.geometry3d.mesh import MeshPart, _normal, axis_range, clip_meshes

TRIANGLE = ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 10.0, 0.0))
EDGE = ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0))


def _area(triangle):
    (ax, ay, _), (bx, by, _), (cx, cy, _) = triangle
    return abs((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) / 2


def test_crossing_triangle_is_cut_and_keeps_its_winding():
    cut = clip_meshes([MeshPart("plate", (TRIANGLE,), (EDGE,))], axis=0, position=4.0)
    part = cut[0]
    assert all(max(p[0] for p in t) <= 4.0 + 1e-12 for t in part.triangles)
    # area of the triangle left of x = 4: 50 - 0.5 x 6 x 6
    assert sum(_area(t) for t in part.triangles) == pytest.approx(50 - 18)
    assert all(_normal(*t) == pytest.approx(_normal(*TRIANGLE)) for t in part.triangles)
    assert part.edges == (((0.0, 0.0, 0.0), (4.0, 0.0, 0.0)),)


def test_keep_above_and_whole_triangles():
    meshes = [MeshPart("plate", (TRIANGLE,))]
    above = clip_meshes(meshes, axis=0, position=4.0, keep_above=True)[0]
    assert sum(_area(t) for t in above.triangles) == pytest.approx(18)
    assert clip_meshes(meshes, axis=1, position=20.0) == meshes  # all below the plane
    assert clip_meshes(meshes, axis=1, position=-1.0) == []  # the part disappears


def test_axis_range():
    assert axis_range([MeshPart("plate", (TRIANGLE,))], 1) == (0.0, 10.0)
    assert axis_range([], 0) is None
