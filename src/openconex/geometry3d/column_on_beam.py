# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Solid model of a column supported on a W or rectangular HSS beam (optional extra ``3d``).

Built from :func:`openconex.drawing.column_on_beam.column_on_beam_layout` in the same
axes: x along the beam, y across it and z up.
"""

from __future__ import annotations

from openconex.drawing.column_on_beam import Model, Tube, column_on_beam_layout

from .base_plate import Part, _box, _cut_all, _cylinder, _fuse_all, _require

__all__ = ["column_on_beam_parts"]


def _tube(t: Tube):
    outer = _cylinder(t.x, t.y, t.z0, t.D / 2, t.z1 - t.z0)
    inner = _cylinder(t.x, t.y, t.z0 - 1.0, t.D / 2 - t.t, t.z1 - t.z0 + 2.0)
    return _cut_all(outer, [inner])


def column_on_beam_parts(conn: Model) -> list[Part]:
    """Beam, columns, plates, stiffeners and bolts."""
    _require()
    lay = column_on_beam_layout(conn)

    def solid(b):
        return _box(b.x0, b.y0, b.z0, b.x1 - b.x0, b.y1 - b.y0, b.z1 - b.z0)

    parts: list[Part] = []
    for member in ("beam", "column", "lower_column"):
        shapes = [solid(b) for b in lay.boxes
                  if b.name == member or b.name.startswith((f"{member}_", f"{member}+",
                                                            f"{member}-"))]
        shapes += [_tube(t) for t in lay.tubes if t.name == member]
        if shapes:
            parts.append(Part(member, _fuse_all(shapes)))
    members = ("beam", "column", "lower_column")
    parts += [Part(b.name, solid(b)) for b in lay.boxes
              if not b.name.startswith(members)]
    parts += [Part(f"bolt{i + 1}", _cylinder(x, y, z0, d / 2, z1 - z0))
              for i, (x, y, z0, z1, d) in enumerate(lay.bolts)]
    return parts
