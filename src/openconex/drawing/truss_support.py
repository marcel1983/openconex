# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Drawing of a truss support on a column (ezdxf, DXF R2013).

Layout axes (:func:`truss_layout`, also used by the 3D model), as in
:mod:`openconex.connections.truss.support`: x normal to the plates from the column
into the truss (the faying surface at x = 0), z up along the column and y across
the plates, with the bolt-group centroid at the origin. Views: elevation looking
along y (x across, z up) and the face of the truss plate seen from the truss (y
across, z up). The truss members are drawn schematically, as bars of their area
along their axes. Layers SP-*.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path

from openconex.connections.truss.support import TrussSupport, WColumnSide
from openconex.i18n import tr
from openconex.units import Kind, UnitSystem, to_internal

from .base_plate import _Sheet
from .splice import LAYERS, Box

__all__ = ["Bar", "TrussDrawing", "TrussLayout", "truss_layout", "truss_support_dxf",
           "write_truss_support_dxf"]

INCH = to_internal(1.0, "in", Kind.LENGTH)


@dataclass(frozen=True)
class TrussDrawing:
    title: str = ""
    number: str = ""
    revision: str = "0"
    date: str = ""


@dataclass(frozen=True)
class Bar:
    """A truss member: from (x0, z0) along the angle θ for ``length``, square section
    of side ``size`` centred on its axis (schematic)."""

    name: str
    x0: float
    z0: float
    angle: float
    length: float
    size: float


@dataclass
class TrussLayout:
    boxes: list[Box] = field(default_factory=list)
    """Column (walls or flanges and web), plates and stiffeners, as boxes with the
    ranges (x0, x1) → Box.x, (y0, y1) → Box.y and (z0, z1) → Box.z."""
    bolts: list[tuple[float, float, float, float, float]] = field(default_factory=list)
    """(y, z, x0, x1, d): bolts along x."""
    bars: list[Bar] = field(default_factory=list)


def truss_layout(conn: TrussSupport) -> TrussLayout:
    lay = TrussLayout()
    tp = conn.truss_plate
    t_t = tp.thickness
    lay.boxes.append(Box("truss_plate", 0.0, t_t, -tp.width / 2, tp.width / 2, -tp.bottom,
                         tp.top))
    reach = max(tp.top, tp.bottom) + 300.0
    col = conn.column
    if isinstance(col, WColumnSide):
        s = col.shape
        x_back = 0.0
        lay.boxes += [
            Box("column_flange_front", -s.tf, 0.0, -s.bf / 2, s.bf / 2, -reach, reach,
                "SP-PERFIL"),
            Box("column_web", -s.d + s.tf, -s.tf, -s.tw / 2, s.tw / 2, -reach, reach,
                "SP-PERFIL"),
            Box("column_flange_back", -s.d, -s.d + s.tf, -s.bf / 2, s.bf / 2, -reach, reach,
                "SP-PERFIL")]
    else:
        cp = conn.column_plate
        t_c = cp.thickness
        x_back = -t_c
        lay.boxes.append(Box("column_plate", -t_c, 0.0, -cp.width / 2, cp.width / 2,
                             -cp.bottom, cp.top))
        B, H, t = col.B, col.H, col.t
        x0 = -t_c - H
        lay.boxes += [
            Box("column_wall_front", -t_c - t, -t_c, -B / 2, B / 2, -reach, reach, "SP-PERFIL"),
            Box("column_wall_back", x0, x0 + t, -B / 2, B / 2, -reach, reach, "SP-PERFIL"),
            Box("column_wall_left", x0 + t, -t_c - t, -B / 2, -B / 2 + t, -reach, reach,
                "SP-PERFIL"),
            Box("column_wall_right", x0 + t, -t_c - t, B / 2 - t, B / 2, -reach, reach,
                "SP-PERFIL")]
        st = col.stiffener
        if st is not None:
            zs = conn.bolts.row_z()
            levels = [(a + b) / 2 for a, b in pairwise(zs)]
            for i, z in enumerate(levels):
                for sign in (1, -1):
                    y0, y1 = sorted((sign * B / 2, sign * (B / 2 + st.plate_leg)))
                    lay.boxes.append(Box(f"stiffener{i + 1}{'+' if sign > 0 else '-'}",
                                         -t_c - st.wall_leg, -t_c, y0, y1, z - st.thickness / 2,
                                         z + st.thickness / 2))
    d = conn.bolts.bolt.diameter
    for z in conn.bolts.row_z():
        for y in conn.bolts.column_y():
            lay.bolts.append((y, z, x_back - 0.6 * d, t_t + 0.6 * d, d))
    span = max(tp.top + tp.bottom, 600.0)
    for m in conn.members:
        size = max(math.sqrt(m.area) * 1.5, 50.0)
        lay.bars.append(Bar(m.name, t_t, m.z, m.angle, span, size))
    return lay


def _bar_corners(b: Bar) -> list[tuple[float, float]]:
    """(x, z) corners of a bar in the elevation."""
    a = math.radians(b.angle)
    ux, uz = math.cos(a), math.sin(a)
    nx, nz = -uz, ux
    h = b.size / 2
    p0 = (b.x0, b.z0)
    p1 = (b.x0 + ux * b.length, b.z0 + uz * b.length)
    return [(p0[0] + nx * h, p0[1] + nz * h), (p1[0] + nx * h, p1[1] + nz * h),
            (p1[0] - nx * h, p1[1] - nz * h), (p0[0] - nx * h, p0[1] - nz * h)]


def _description(conn: TrussSupport, lang: str, q) -> list[str]:
    lay = conn.bolts
    col = conn.column
    name = col.shape.name if isinstance(col, WColumnSide) else \
        f"HSS {q(col.H)} × {q(col.B)} × {q(col.t)}"
    lines = [f"{tr('input.column', lang)}: {name}",
             f"{tr('input.bolts', lang)}: {lay.rows} × {lay.columns} × Ø "
             f"{q(lay.bolt.diameter)} {lay.bolt.grade}"]
    for key, plate in (("column_plate", conn.column_plate), ("truss_plate", conn.truss_plate)):
        if key == "column_plate" and isinstance(col, WColumnSide):
            continue
        lines.append(f"{tr(f'input.{key}', lang)}: PL {q(plate.thickness)} × {q(plate.width)}"
                     f" × {q(plate.top + plate.bottom)}")
    if not isinstance(col, WColumnSide) and col.stiffener is not None:
        st = col.stiffener
        lines.append(f"{tr('input.truss_stiffeners', lang)}: PL {q(st.thickness)}, "
                     f"{q(st.weld_size)}")
    return lines


def _draw(sheet: _Sheet, conn: TrussSupport, lay: TrussLayout, opt: TrussDrawing,
          lang: str) -> None:
    u = sheet.u
    msp = sheet.msp
    # elevation: (x, z); skip the side walls, seen edge-on behind the front one
    for b in lay.boxes:
        if b.name in ("column_wall_left",):
            continue
        sheet.rect(u(b.x0), u(b.z0), u(b.x1), u(b.z1), b.layer)
    for y, z, x0, x1, _ in lay.bolts:
        if y == lay.bolts[0][0]:
            msp.add_line((u(x0), u(z)), (u(x1), u(z)), dxfattribs={"layer": "SP-PERNO"})
    for bar in lay.bars:
        msp.add_lwpolyline([(u(x), u(z)) for x, z in _bar_corners(bar)], close=True,
                           dxfattribs={"layer": "SP-PERFIL"})
        a = math.radians(bar.angle)
        msp.add_line((u(bar.x0), u(bar.z0)),
                     (u(bar.x0 + math.cos(a) * bar.length), u(bar.z0 + math.sin(a) * bar.length)),
                     dxfattribs={"layer": "SP-EJES"})
    x_right = max([b.x1 for b in lay.boxes] +
                  [x for bar in lay.bars for x, _ in _bar_corners(bar)])
    z_top = max(b.z1 for b in lay.boxes)
    z_bot = min(b.z0 for b in lay.boxes)
    # face of the truss plate seen from the truss: (y, z), to the right
    width = max(b.y1 for b in lay.boxes)
    off = x_right + width + 6 * INCH

    def face(y: float, z: float) -> tuple[float, float]:
        return (u(off + y), u(z))

    for b in lay.boxes:
        if b.name in ("truss_plate", "column_plate") or b.name.startswith(
                ("column_wall_front", "column_flange_front")):
            (a0, c0), (a1, c1) = face(b.y0, b.z0), face(b.y1, b.z1)
            sheet.rect(a0, c0, a1, c1, b.layer)
        elif b.name.startswith("stiffener"):
            (a0, c0), (a1, c1) = face(b.y0, b.z0), face(b.y1, b.z1)
            sheet.rect(a0, c0, a1, c1, "SP-RELLENO")
    for y, z, _, _, d in lay.bolts:
        msp.add_circle(face(y, z), u(d) / 2, dxfattribs={"layer": "SP-PERNO"})
    label_h = 1.4 * sheet.text_h
    x_left = min(b.x0 for b in lay.boxes)
    sheet.text(tr("drawing.elevation", lang), u(x_left), u(z_top) + 2 * sheet.text_h,
               height=label_h, layer="SP-TEXTO")
    sheet.text(tr("drawing.truss_plate_face", lang), u(off - width), u(z_top) + 2 * sheet.text_h,
               height=label_h, layer="SP-TEXTO")
    y = u(z_bot) - 3 * sheet.text_h
    for text in _description(conn, lang, sheet.label):
        sheet.text(text, u(x_left), y, layer="SP-TEXTO")
        y -= 1.6 * sheet.text_h
    title = " · ".join(v for v in (opt.title, opt.number, f"Rev. {opt.revision}", opt.date)
                       if v)
    if title:
        sheet.text(title, u(x_left), y - sheet.text_h, height=1.2 * sheet.text_h,
                   layer="SP-TEXTO")


def truss_support_dxf(conn: TrussSupport, units: UnitSystem, lang: str = "es",
                      options: TrussDrawing | None = None):
    sheet = _Sheet(units, lang)
    for name, (color, ltype) in LAYERS.items():
        if name not in sheet.doc.layers:
            sheet.doc.layers.add(name, color=color, linetype=ltype)
    lay = truss_layout(conn)
    size = conn.truss_plate.top + conn.truss_plate.bottom
    sheet.setup_dims(sheet.u(max(size, 600.0)) / 60)
    _draw(sheet, conn, lay, options or TrussDrawing(), lang)
    return sheet.doc


def write_truss_support_dxf(conn: TrussSupport, path: str | Path, units: UnitSystem,
                            lang: str = "es", options: TrussDrawing | None = None) -> Path:
    path = Path(path)
    truss_support_dxf(conn, units, lang, options).saveas(path)
    return path
