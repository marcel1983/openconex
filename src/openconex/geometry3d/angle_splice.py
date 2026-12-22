# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Solid model of a bolted angle splice (optional extra ``3d``).

Built from :func:`openconex.drawing.angle_splice.angle_splice_layout`: x along the
member, z up along the vertical legs and y along the horizontal legs.
"""

from __future__ import annotations

from openconex.connections.splice.angle import AngleSplice
from openconex.drawing.angle_splice import angle_splice_layout

from .base_plate import Part, _fuse_all, _require
from .moment import _cylinder_y
from .shear import _cylinder_z
from .splice import _solid

__all__ = ["angle_splice_parts"]


def angle_splice_parts(s: AngleSplice) -> list[Part]:
    """Members, splice plates or angles, fillers and bolts."""
    _require()
    lay = angle_splice_layout(s)
    parts: list[Part] = []
    names = sorted({b.name.rsplit("_", 1)[0] for b in lay.members})
    for name in names:
        boxes = [b for b in lay.members if b.name.rsplit("_", 1)[0] == name]
        parts.append(Part(name, _fuse_all([_solid(b) for b in boxes])))
    parts += [Part(b.name, _solid(b)) for b in lay.plates + lay.fillers]
    for i, (axis, x, c, a0, a1, d) in enumerate(lay.bolts):
        r = d / 2
        shape = (_cylinder_y(x, a0 - r, c, r, a1 - a0 + 2 * r) if axis == "y" else
                 _cylinder_z(x, c, a0 - r, r, a1 - a0 + 2 * r))
        parts.append(Part(f"bolt{i + 1}", shape))
    return parts
