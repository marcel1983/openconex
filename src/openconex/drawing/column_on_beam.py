# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Drawing of a column supported on a W or rectangular HSS beam (ezdxf, DXF R2013).

Layout axes (:func:`column_on_beam_layout`, also used by the 3D model), as in
:mod:`openconex.connections.column_on_beam.support`: x along the beam, y across it and
z up, with the origin on the top face of the beam on the web plane (W) or the tube
axis (HSS). Views: elevation along the beam (x across, z up) and section across the
beam at the column (y across, z up). Layers SP-*.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openconex.connections.column_on_beam.hss_beam import ColumnOnHSSBeam
from openconex.connections.column_on_beam.support import ColumnOnBeam, ColumnSection
from openconex.core.model import HSSShape, IShape
from openconex.i18n import tr
from openconex.units import Kind, UnitSystem, to_internal

from .base_plate import _Sheet
from .splice import LAYERS, Box

__all__ = ["ColumnOnBeamDrawing", "ColumnOnBeamLayout", "Tube", "column_on_beam_dxf",
           "column_on_beam_layout", "write_column_on_beam_dxf"]

INCH = to_internal(1.0, "in", Kind.LENGTH)
Model = ColumnOnBeam | ColumnOnHSSBeam


@dataclass(frozen=True)
class ColumnOnBeamDrawing:
    title: str = ""
    number: str = ""
    revision: str = "0"
    date: str = ""


@dataclass(frozen=True)
class Tube:
    """Round column: vertical tube of diameter ``D`` and wall ``t`` centred at (x, y)."""

    name: str
    x: float
    y: float
    D: float
    t: float
    z0: float
    z1: float


@dataclass
class ColumnOnBeamLayout:
    boxes: list[Box] = field(default_factory=list)
    """Beam, plates, stiffeners and rectangular or W columns."""
    tubes: list[Tube] = field(default_factory=list)
    """Round columns."""
    bolts: list[tuple[float, float, float, float, float]] = field(default_factory=list)
    """(x, y, z0, z1, d): vertical bolts."""


def _column_boxes(name: str, col: ColumnSection, y0: float, z0: float, z1: float
                  ) -> list[Box]:
    """Flanges and web (W) or walls (rectangular HSS) of a vertical column."""
    s = col.shape
    if isinstance(s, IShape):
        h = s.d / 2 - s.tf
        rects = [(h, s.d / 2, -s.bf / 2, s.bf / 2), (-s.d / 2, -h, -s.bf / 2, s.bf / 2),
                 (-h, h, -s.tw / 2, s.tw / 2)]
    else:
        b, t = s.bf, s.t
        h = s.d / 2 - t
        rects = [(h, s.d / 2, -b / 2, b / 2), (-s.d / 2, -h, -b / 2, b / 2),
                 (-h, h, b / 2 - t, b / 2), (-h, h, -b / 2, -b / 2 + t)]
    out = []
    for i, (a0, a1, b0, b1) in enumerate(rects):
        if not col.web_along_beam:
            a0, a1, b0, b1 = b0, b1, a0, a1
        out.append(Box(f"{name}_{i}", a0, a1, y0 + b0, y0 + b1, z0, z1, "SP-PERFIL"))
    return out


def _column(lay: ColumnOnBeamLayout, name: str, col: ColumnSection, y0: float, z0: float,
            z1: float) -> None:
    s = col.shape
    if isinstance(s, HSSShape) and col.is_round:
        lay.tubes.append(Tube(name, 0.0, y0, s.d, s.t, z0, z1))
    else:
        lay.boxes += _column_boxes(name, col, y0, z0, z1)


def column_on_beam_layout(conn: Model) -> ColumnOnBeamLayout:
    lay = ColumnOnBeamLayout()
    col = conn.column
    e = conn.eccentricity
    tp = conn.plate_thickness
    size = max(col.length, col.width)
    reach = max(conn.plate.length if conn.plate is not None else 0.0, col.length) / 2 \
        + max(size, 300.0)
    end = conn.beam.end_distance
    x0, x1 = -reach, (end if end is not None else reach)
    if isinstance(conn, ColumnOnHSSBeam):
        b = conn.beam
        B, H, t = b.B, b.H, b.t
        lay.boxes += [Box("beam_top", x0, x1, -B / 2, B / 2, -t, 0.0, "SP-PERFIL"),
                      Box("beam_bottom", x0, x1, -B / 2, B / 2, -H, -H + t, "SP-PERFIL"),
                      Box("beam_side+", x0, x1, B / 2 - t, B / 2, -H + t, -t, "SP-PERFIL"),
                      Box("beam_side-", x0, x1, -B / 2, -B / 2 + t, -H + t, -t, "SP-PERFIL")]
        depth = H
    else:
        s = conn.beam.shape
        lay.boxes += [
            Box("beam_top", x0, x1, -s.bf / 2, s.bf / 2, -s.tf, 0.0, "SP-PERFIL"),
            Box("beam_web", x0, x1, -s.tw / 2, s.tw / 2, -s.d + s.tf, -s.tf, "SP-PERFIL"),
            Box("beam_bottom", x0, x1, -s.bf / 2, s.bf / 2, -s.d, -s.d + s.tf, "SP-PERFIL")]
        depth = s.d
    plate = conn.plate
    if plate is not None:
        lay.boxes.append(Box("plate", -plate.length / 2, plate.length / 2,
                             e - plate.width / 2, e + plate.width / 2, 0.0, tp))
    height = max(size * 2, 600.0)
    _column(lay, "column", col, e, tp, tp + height)
    if conn.through:
        low = conn.lower_column or col
        if plate is not None:
            lay.boxes.append(Box("lower_plate", -plate.length / 2, plate.length / 2,
                                 e - plate.width / 2, e + plate.width / 2, -depth - tp,
                                 -depth))
        _column(lay, "lower_column", low, e, -depth - tp - height, -depth - tp)
    st = conn.stiffeners
    if st is not None and isinstance(conn, ColumnOnBeam):
        s = conn.beam.shape
        if st.pairs == 2:
            f = col.face_thickness
            xs = [-(col.length / 2 - f / 2), col.length / 2 - f / 2]
        else:
            xs = [0.0]
        z_bot = -s.d + s.tf if st.full_depth else -s.d / 2
        for i, x in enumerate(xs):
            for sign in (1, -1):
                ya, yb = sorted((sign * s.tw / 2, sign * (s.tw / 2 + st.width)))
                lay.boxes.append(Box(f"stiffener{i + 1}{'+' if sign > 0 else '-'}",
                                     x - st.thickness / 2, x + st.thickness / 2, ya, yb,
                                     z_bot, -s.tf))
    grid = getattr(conn, "bolts", None)
    if grid is not None and isinstance(conn, ColumnOnBeam):
        d = grid.bolt.diameter
        s = conn.beam.shape
        for x in grid.xs():
            for y in grid.ys():
                lay.bolts.append((x, e + y, -s.tf - 0.6 * d, tp + 0.6 * d, d))
                if conn.through:
                    lay.bolts.append((x, e + y, -s.d - tp - 0.6 * d, -s.d + s.tf + 0.6 * d, d))
    return lay


def _description(conn: Model, lang: str, q) -> list[str]:
    lines = [f"{tr('input.configuration', lang)}: {conn.configuration}",
             f"{tr('input.beam', lang)}: {conn.beam.shape.name}",
             f"{tr('input.column', lang)}: {conn.column.shape.name}"]
    if conn.through and conn.lower_column is not None:
        lines.append(f"{tr('input.lower_column', lang)}: {conn.lower_column.shape.name}")
    plate = conn.plate
    if plate is not None:
        lines.append(f"PL {q(plate.thickness)} × {q(plate.length)} × {q(plate.width)}")
    grid = getattr(conn, "bolts", None)
    if grid is not None:
        lines.append(f"{tr('input.bolts', lang)}: {grid.rows} × {grid.columns} × Ø "
                     f"{q(grid.bolt.diameter)} {grid.bolt.grade}")
    st = conn.stiffeners
    if st is not None:
        lines.append(f"{tr('input.bearing_stiffeners', lang)}: PL {q(st.thickness)} × "
                     f"{q(st.width)}")
    weld = conn.weld
    lines.append(f"{tr('input.column_weld', lang)}: "
                 + ("CJP" if weld.kind == "cjp" else q(weld.size)))
    return lines


def _draw(sheet: _Sheet, conn: Model, lay: ColumnOnBeamLayout, opt: ColumnOnBeamDrawing,
          lang: str) -> None:
    u = sheet.u
    msp = sheet.msp
    # elevation: (x, z); stiffeners and bolts behind the web drawn once
    seen: set[tuple[float, float, float, float]] = set()
    for b in lay.boxes:
        key = (b.x0, b.x1, b.z0, b.z1)
        if key in seen:
            continue
        seen.add(key)
        sheet.rect(u(b.x0), u(b.z0), u(b.x1), u(b.z1), b.layer)
    for t in lay.tubes:
        for x in (t.x - t.D / 2, t.x - t.D / 2 + t.t, t.x + t.D / 2 - t.t, t.x + t.D / 2):
            msp.add_line((u(x), u(t.z0)), (u(x), u(t.z1)), dxfattribs={"layer": "SP-PERFIL"})
    for x, _, z0, z1, _ in lay.bolts:
        msp.add_line((u(x), u(z0)), (u(x), u(z1)), dxfattribs={"layer": "SP-PERNO"})
    x_left = min(b.x0 for b in lay.boxes)
    x_right = max(b.x1 for b in lay.boxes)
    z_top = max([b.z1 for b in lay.boxes] + [t.z1 for t in lay.tubes])
    z_bot = min([b.z0 for b in lay.boxes] + [t.z0 for t in lay.tubes])
    # section across the beam: (y, z), to the right
    y_min = min([b.y0 for b in lay.boxes] + [t.y - t.D / 2 for t in lay.tubes])
    off = x_right - y_min + 8 * INCH
    seen = set()
    for b in lay.boxes:
        key = (b.y0, b.y1, b.z0, b.z1)
        if key in seen:
            continue
        seen.add(key)
        layer = b.layer if b.x0 <= 0.0 <= b.x1 or b.name.startswith("beam") else "SP-RELLENO"
        sheet.rect(u(off + b.y0), u(b.z0), u(off + b.y1), u(b.z1), layer)
    for t in lay.tubes:
        for y in (t.y - t.D / 2, t.y - t.D / 2 + t.t, t.y + t.D / 2 - t.t, t.y + t.D / 2):
            msp.add_line((u(off + y), u(t.z0)), (u(off + y), u(t.z1)),
                         dxfattribs={"layer": "SP-PERFIL"})
    for _, y, z0, z1, _ in lay.bolts:
        msp.add_line((u(off + y), u(z0)), (u(off + y), u(z1)), dxfattribs={"layer": "SP-PERNO"})
    label_h = 1.4 * sheet.text_h
    sheet.text(tr("drawing.elevation", lang), u(x_left), u(z_top) + 2 * sheet.text_h,
               height=label_h, layer="SP-TEXTO")
    sheet.text(tr("drawing.beam_section", lang), u(off + y_min), u(z_top) + 2 * sheet.text_h,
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


def column_on_beam_dxf(conn: Model, units: UnitSystem, lang: str = "es",
                       options: ColumnOnBeamDrawing | None = None):
    sheet = _Sheet(units, lang)
    for name, (color, ltype) in LAYERS.items():
        if name not in sheet.doc.layers:
            sheet.doc.layers.add(name, color=color, linetype=ltype)
    lay = column_on_beam_layout(conn)
    size = max(b.z1 for b in lay.boxes) - min(b.z0 for b in lay.boxes)
    sheet.setup_dims(sheet.u(max(size, 600.0)) / 60)
    _draw(sheet, conn, lay, options or ColumnOnBeamDrawing(), lang)
    return sheet.doc


def write_column_on_beam_dxf(conn: Model, path: str | Path, units: UnitSystem,
                             lang: str = "es",
                             options: ColumnOnBeamDrawing | None = None) -> Path:
    path = Path(path)
    column_on_beam_dxf(conn, units, lang, options).saveas(path)
    return path
