# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Solid model of an HSS splice (optional extra ``3d``).

Built from :func:`openconex.drawing.hss_splice.hss_splice_layout`. The member stands
vertical: 3D x is the width axis y of the layout, 3D y the depth axis z and 3D z the
member axis u (``tube_a`` below).
"""

from __future__ import annotations

from openconex.connections.splice.hss import HSSSplice
from openconex.drawing.hss_splice import Prism, RibShape, hss_splice_layout

from .base_plate import Part, _box, _cut_all, _cylinder, _require
from .moment import _cylinder_y

__all__ = ["hss_splice_parts"]


def _prism(p: Prism):
    h = p.u1 - p.u0
    if p.shape == "disc":
        return _cylinder(0, 0, p.u0, p.r, h)
    if p.shape == "tube_round":
        return _cut_all(_cylinder(0, 0, p.u0, p.r, h),
                        [_cylinder(0, 0, p.u0 - 1, p.r - p.t, h + 2)])
    box = _box(p.y0, p.z0, p.u0, p.y1 - p.y0, p.z1 - p.z0, h)
    if p.shape == "tube_rect":
        return _cut_all(box, [_box(p.y0 + p.t, p.z0 + p.t, p.u0 - 1, p.y1 - p.y0 - 2 * p.t,
                                   p.z1 - p.z0 - 2 * p.t, h + 2)])
    return box


def _rib(r: RibShape):
    """Triangular plate of thickness t in the plane of the member axis and (uy, uz)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt, gp_Vec

    ny, nz = -r.uz, r.uy                     # normal to the stiffener, in the section
    half = r.t / 2
    tip = (r.y + r.uy * r.height, r.z + r.uz * r.height)
    pts = [(r.y, r.z, r.u_plate), (tip[0], tip[1], r.u_plate),
           (r.y, r.z, r.u_plate + r.sign * r.length)]
    poly = BRepBuilderAPI_MakePolygon()
    for y, z, u in pts:
        poly.Add(gp_Pnt(y - ny * half, z - nz * half, u))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(ny * r.t, nz * r.t, 0)).Shape()


def hss_splice_parts(s: HSSSplice) -> list[Part]:
    """Tubes, plates, bolts and stiffeners."""
    _require()
    lay = hss_splice_layout(s)
    parts = [Part(p.name, _prism(p)) for p in lay.prisms]
    for i, b in enumerate(lay.bolts):
        r, h = b.d / 2, b.c1 - b.c0
        if b.axis == "u":
            shape = _cylinder(b.a, b.b, b.c0, r, h)
        elif b.axis == "z":                       # along the depth: 3D y
            shape = _cylinder_y(b.b, b.c0, b.a, r, h)
        else:                                     # along the width: 3D x
            from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
            from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
            shape = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(b.c0, b.b, b.a), gp_Dir(1, 0, 0)),
                                             r, h).Shape()
        parts.append(Part(f"bolt{i + 1}", shape))
    parts += [Part(f"stiffener{i + 1}", _rib(r)) for i, r in enumerate(lay.ribs)
              if r.t > 0]
    return parts
