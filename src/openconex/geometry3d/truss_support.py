# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Solid model of a truss support on a column (optional extra ``3d``).

Built from :func:`openconex.drawing.truss_support.truss_layout` in the same axes:
x normal to the plates, y across them and z up along the column. The truss members
are schematic square bars of their area along their axes.
"""

from __future__ import annotations

import math

from openconex.connections.truss.support import TrussSupport
from openconex.drawing.truss_support import Bar, truss_layout

from .base_plate import Part, _box, _fuse_all, _require

__all__ = ["truss_support_parts"]


def _bolt(y: float, z: float, x0: float, x1: float, d: float):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x0, y, z), gp_Dir(1, 0, 0)), d / 2,
                                    x1 - x0).Shape()


def _bar(b: Bar):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
    shape = _box(0.0, -b.size / 2, -b.size / 2, b.length, b.size, b.size)
    rotation = gp_Trsf()
    rotation.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), -math.radians(b.angle))
    shape = BRepBuilderAPI_Transform(shape, rotation, True).Shape()
    move = gp_Trsf()
    move.SetTranslation(gp_Vec(b.x0, 0, b.z0))
    return BRepBuilderAPI_Transform(shape, move, True).Shape()


def truss_support_parts(conn: TrussSupport) -> list[Part]:
    """Column, column and truss plates, stiffeners, bolts and members."""
    _require()
    lay = truss_layout(conn)
    column = [b for b in lay.boxes if b.name.startswith("column_") and b.name != "column_plate"]
    parts = [Part("column", _fuse_all([_box(b.x0, b.y0, b.z0, b.x1 - b.x0, b.y1 - b.y0,
                                            b.z1 - b.z0) for b in column]))]
    parts += [Part(b.name, _box(b.x0, b.y0, b.z0, b.x1 - b.x0, b.y1 - b.y0, b.z1 - b.z0))
              for b in lay.boxes if b not in column]
    parts += [Part(f"bolt{i + 1}", _bolt(*bolt)) for i, bolt in enumerate(lay.bolts)]
    parts += [Part(f"member_{bar.name}", _bar(bar)) for bar in lay.bars]
    return parts
