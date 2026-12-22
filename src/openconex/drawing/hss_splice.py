# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Drawing of an HSS splice (ezdxf, DXF R2013).

Layout axes (:func:`hss_splice_layout`, also used by the 3D model): u along the
member from the joint (``tube_a`` at u < 0, drawn below), y along the width B and z
along the depth H, as in :mod:`openconex.connections.splice.hss`. Views: elevation
looking along z (y across, u up) and section at the joint looking down on
``tube_a`` (y across, z up). Layers SP-*.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openconex.connections.splice.hss import (
    HSSSplice,
    HSSSpliceKind,
    bolt_positions,
    stiffener_layout,
)
from openconex.core.model import HSSKind, HSSShape
from openconex.i18n import tr
from openconex.units import Kind, UnitSystem, to_internal

from .base_plate import _Sheet
from .splice import LAYERS

__all__ = ["HSSSpliceDrawing", "HSSSpliceLayout", "Prism", "hss_splice_dxf",
           "hss_splice_layout", "write_hss_splice_dxf"]

INCH = to_internal(1.0, "in", Kind.LENGTH)
K = HSSSpliceKind


@dataclass(frozen=True)
class HSSSpliceDrawing:
    title: str = ""
    number: str = ""
    revision: str = "0"
    date: str = ""


@dataclass(frozen=True)
class Prism:
    """A solid along u from u0 to u1. ``shape``: "box" (y0..y1 × z0..z1), "disc"
    (radius r), "tube_rect" (outer y0..y1 × z0..z1, wall t) or "tube_round" (radius r,
    wall t)."""

    name: str
    shape: str
    u0: float
    u1: float
    y0: float = 0.0
    y1: float = 0.0
    z0: float = 0.0
    z1: float = 0.0
    r: float = 0.0
    t: float = 0.0
    layer: str = "SP-PLACA"


@dataclass(frozen=True)
class Bolt:
    """A bolt along ``axis`` ("u", "y" or "z") at (a, b) on the other two axes in the
    order (y, z), (u, z) or (u, y), from c0 to c1, of diameter d."""

    axis: str
    a: float
    b: float
    c0: float
    c1: float
    d: float


@dataclass(frozen=True)
class RibShape:
    """A stiffener: root (y, z) on the tube face, direction (uy, uz) away from the
    tube, ``height`` from the face at the plate, tapering to the face at ``length``
    along u from ``u_plate`` (``sign`` -1 down, +1 up), thickness t."""

    y: float
    z: float
    uy: float
    uz: float
    height: float
    length: float
    u_plate: float
    sign: int
    t: float


@dataclass
class HSSSpliceLayout:
    prisms: list[Prism] = field(default_factory=list)
    bolts: list[Bolt] = field(default_factory=list)
    ribs: list[RibShape] = field(default_factory=list)
    length: float = 0.0


def _tube(name: str, tube: HSSShape, u0: float, u1: float) -> Prism:
    if tube.kind is HSSKind.ROUND:
        return Prism(name, "tube_round", u0, u1, r=tube.d / 2, t=tube.t, layer="SP-PERFIL")
    return Prism(name, "tube_rect", u0, u1, -tube.bf / 2, tube.bf / 2, -tube.d / 2,
                 tube.d / 2, t=tube.t, layer="SP-PERFIL")


def _plate(name: str, round_: bool, width: float, depth: float, u0: float, u1: float,
           layer: str = "SP-PLACA") -> Prism:
    if round_:
        return Prism(name, "disc", u0, u1, r=width / 2, layer=layer)
    return Prism(name, "box", u0, u1, -width / 2, width / 2, -depth / 2, depth / 2,
                 layer=layer)


def hss_splice_layout(s: HSSSplice) -> HSSSpliceLayout:
    """Tubes, plates, bolts and stiffeners of the splice."""
    a, b = s.tube_a, s.tube_b
    round_ = a.kind is HSSKind.ROUND
    size = max(a.d, a.bf, b.d, b.bf)
    reach = max(1.2 * size, 8 * INCH)
    lay = HSSSpliceLayout()
    lo = hi = 0.0                      # the tube ends
    ribs = stiffener_layout(s)
    if s.kind.flange:
        f = s.flange
        assert f is not None
        ta, tb = f.plate_a.thickness, f.plate_b.thickness
        lay.prisms += [_plate("plate_a", round_, f.width, f.depth, -ta, 0.0),
                       _plate("plate_b", round_, f.width, f.depth, 0.0, tb)]
        lo, hi = -ta, tb
        for y, z in bolt_positions(s):
            lay.bolts.append(Bolt("u", y, z, -ta - 0.6 * f.bolt.diameter,
                                  tb + 0.6 * f.bolt.diameter, f.bolt.diameter))
        st = f.stiffeners
        for rib in ribs:
            up = rib.side == "b"
            lay.ribs.append(RibShape(rib.y, rib.z, rib.uy, rib.uz, rib.height, rib.length,
                                     tb if up else -ta, 1 if up else -1,
                                     st.thickness if st else 0.0))
    elif s.kind is K.BUTT_PLATE:
        p = s.butt
        assert p is not None
        t = p.plate.thickness
        lay.prisms.append(_plate("butt_plate", round_, p.width, p.depth, -t / 2, t / 2))
        lo, hi = -t / 2, t / 2
        st = p.stiffeners
        for rib in ribs:
            up = rib.side == "b"
            lay.ribs.append(RibShape(rib.y, rib.z, rib.uy, rib.uz, rib.height, rib.length,
                                     t / 2 if up else -t / 2, 1 if up else -1,
                                     st.thickness if st else 0.0))
    elif s.kind is K.THROUGH_PLATE:
        p = s.through
        assert p is not None
        lo, hi = -p.gap / 2, p.gap / 2
        half = p.gap / 2 + p.weld_length
        t = p.plate.thickness
        lay.prisms.append(Prism("through_plate", "box", -half, half, -p.width / 2,
                                p.width / 2, -t / 2, t / 2))
        if p.cross_width > 0:
            lay.prisms.append(Prism("through_plate_cross", "box", -half, half, -t / 2,
                                    t / 2, -p.cross_width / 2, p.cross_width / 2))
    elif s.kind is K.SIDE_PLATES:
        sp = s.side
        assert sp is not None
        lo, hi = -sp.gap / 2, sp.gap / 2
        d = sp.bolt.diameter
        for axis, pair in (("z", sp.plates_z), ("y", sp.plates_y)):
            if pair is None:
                continue
            face = max(a.d, b.d) / 2 if axis == "z" else max(a.bf, b.bf) / 2
            t = pair.plate.thickness
            half = sp.gap / 2 + pair.length / 2
            for sign in (1, -1):
                c0, c1 = sorted((sign * face, sign * (face + t)))
                if axis == "z":
                    lay.prisms.append(Prism(f"side_plate_z{'+' if sign > 0 else '-'}", "box",
                                            -half, half, -pair.width / 2, pair.width / 2,
                                            c0, c1))
                else:
                    lay.prisms.append(Prism(f"side_plate_y{'+' if sign > 0 else '-'}", "box",
                                            -half, half, c0, c1, -pair.width / 2,
                                            pair.width / 2))
            lines = [(j - (pair.lines - 1) / 2) * pair.gage for j in range(pair.lines)]
            for side in (-1, 1):
                for i in range(pair.rows):
                    u = side * (sp.gap / 2 + pair.lev_member + i * pair.spacing)
                    for c in lines:
                        if sp.blind is None:
                            lay.bolts.append(Bolt(axis, u, c, -face - t - 0.6 * d,
                                                  face + t + 0.6 * d, d))
                        else:
                            for sign in (1, -1):
                                c0, c1 = sorted((sign * (face - 2 * d),
                                                 sign * (face + t + 0.6 * d)))
                                lay.bolts.append(Bolt(axis, u, c, c0, c1, d))
    reach += max((r.length for r in lay.ribs), default=0.0)
    lay.length = reach
    lay.prisms.insert(0, _tube("tube_a", a, lo - reach, lo))
    lay.prisms.insert(1, _tube("tube_b", b, hi, hi + reach))
    return lay


def _rib_outline(r: RibShape) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """(elevation polyline in (y, u), section segment in (y, z))."""
    tip = (r.y + r.uy * r.height, r.z + r.uz * r.height)
    end = r.u_plate + r.sign * r.length
    if abs(r.uy) > 1e-9:
        elevation = [(r.y, r.u_plate), (tip[0], r.u_plate), (r.y, end)]
    else:
        elevation = [(r.y, r.u_plate), (r.y, end)]
    return elevation, [(r.y, r.z), tip]


def _description(s: HSSSplice, lay: HSSSpliceLayout, lang: str, q) -> list[str]:
    lines = [tr(f"hss_splice.kind.{s.kind}", lang),
             f"{tr('input.tube_a', lang)}: {s.tube_a.name}",
             f"{tr('input.tube_b', lang)}: {s.tube_b.name}"]
    if s.kind.flange and s.flange is not None:
        f = s.flange
        size = f"Ø {q(f.width)}" if s.tube_a.kind is HSSKind.ROUND else \
            f"{q(f.width)} × {q(f.depth)}"
        lines.append(f"{tr('input.end_plates', lang)}: PL {q(f.plate_a.thickness)} / "
                     f"{q(f.plate_b.thickness)} × {size}")
        lines.append(f"{tr('input.bolts', lang)}: {len(lay.bolts)} × Ø "
                     f"{q(f.bolt.diameter)} {f.bolt.grade}")
        lines.append(f"{tr('input.tube_weld', lang)}: {q(f.weld_a.size)} / "
                     f"{q(f.weld_b.size)}")
    elif s.kind is K.GROOVE and s.groove is not None:
        g = s.groove
        lines.append(g.weld.upper() + (f", E = {q(g.throat)}" if g.weld == "pjp" else ""))
    elif s.kind is K.BUTT_PLATE and s.butt is not None:
        p = s.butt
        size = f"Ø {q(p.width)}" if s.tube_a.kind is HSSKind.ROUND else \
            f"{q(p.width)} × {q(p.depth)}"
        lines.append(f"{tr('input.hss_butt_plate', lang)}: PL {q(p.plate.thickness)} × {size}")
        lines.append(f"{tr('input.tube_weld', lang)}: {q(p.weld_a.size)} / "
                     f"{q(p.weld_b.size)}")
    elif s.kind is K.THROUGH_PLATE and s.through is not None:
        p = s.through
        cross = f" + PL {q(p.plate.thickness)} × {q(p.cross_width)}" if p.cross_width else ""
        lines.append(f"PL {q(p.plate.thickness)} × {q(p.width)} × "
                     f"{q(p.gap + 2 * p.weld_length)}{cross}")
        lines.append(f"{tr('input.tube_weld', lang)}: {q(p.weld_size)} × 4 × "
                     f"{q(p.weld_length)}")
    elif s.kind is K.SIDE_PLATES and s.side is not None:
        sp = s.side
        for name, pair in (("z", sp.plates_z), ("y", sp.plates_y)):
            if pair is not None:
                lines.append(f"{tr(f'input.side_plates_{name}', lang)}: 2 PL "
                             f"{q(pair.plate.thickness)} × {q(pair.width)} × "
                             f"{q(pair.length + sp.gap)}")
        bolt = sp.blind.name if sp.blind is not None and sp.blind.name else sp.bolt.grade
        lines.append(f"{tr('input.bolts', lang)}: {len(lay.bolts)} × Ø "
                     f"{q(sp.bolt.diameter)} {bolt}")
    if lay.ribs:
        lines.append(f"{tr('input.hss_stiffeners', lang)}: {len(lay.ribs)} PL "
                     f"{q(lay.ribs[0].t)}")
    return lines


def _draw(sheet: _Sheet, s: HSSSplice, lay: HSSSpliceLayout, opt: HSSSpliceDrawing,
          lang: str) -> None:
    u = sheet.u
    msp = sheet.msp

    def y_range(p: Prism) -> tuple[float, float]:
        return (-p.r, p.r) if p.shape in ("disc", "tube_round") else (p.y0, p.y1)

    def z_range(p: Prism) -> tuple[float, float]:
        return (-p.r, p.r) if p.shape in ("disc", "tube_round") else (p.z0, p.z1)

    # elevation: (y, u)
    for p in lay.prisms:
        y0, y1 = y_range(p)
        sheet.rect(u(y0), u(p.u0), u(y1), u(p.u1), p.layer)
        if p.shape.startswith("tube"):
            for y in (y0 + p.t, y1 - p.t):
                msp.add_line((u(y), u(p.u0)), (u(y), u(p.u1)),
                             dxfattribs={"layer": p.layer, "linetype": "DASHED"})
    for bolt in lay.bolts:
        if bolt.axis == "u":
            msp.add_line((u(bolt.a), u(bolt.c0)), (u(bolt.a), u(bolt.c1)),
                         dxfattribs={"layer": "SP-PERNO"})
        elif bolt.axis == "z":
            msp.add_circle((u(bolt.b), u(bolt.a)), u(bolt.d) / 2,
                           dxfattribs={"layer": "SP-PERNO"})
        else:
            msp.add_line((u(bolt.c0), u(bolt.a)), (u(bolt.c1), u(bolt.a)),
                         dxfattribs={"layer": "SP-PERNO"})
    for rib in lay.ribs:
        elevation, _ = _rib_outline(rib)
        msp.add_lwpolyline([(u(y), u(v)) for y, v in elevation],
                           dxfattribs={"layer": "SP-PLACA"})
    y_max = max(y_range(p)[1] for p in lay.prisms)
    msp.add_line((u(-y_max - INCH), 0.0), (u(y_max + INCH), 0.0),
                 dxfattribs={"layer": "SP-EJES"})
    # section at the joint: (y, z), to the right of the elevation
    off = 2 * y_max + 4 * INCH

    def sec(y: float, z: float) -> tuple[float, float]:
        return (u(y + off), u(z))

    for p in lay.prisms:
        if p.name == "tube_b":
            continue
        if p.shape in ("disc", "tube_round"):
            msp.add_circle(sec(0, 0), u(p.r), dxfattribs={"layer": p.layer})
            if p.shape == "tube_round":
                msp.add_circle(sec(0, 0), u(p.r - p.t), dxfattribs={"layer": p.layer})
        else:
            (a0, b0), (a1, b1) = sec(p.y0, p.z0), sec(p.y1, p.z1)
            sheet.rect(a0, b0, a1, b1, p.layer)
            if p.shape == "tube_rect":
                (a0, b0), (a1, b1) = sec(p.y0 + p.t, p.z0 + p.t), sec(p.y1 - p.t, p.z1 - p.t)
                sheet.rect(a0, b0, a1, b1, p.layer)
    for bolt in lay.bolts:
        if bolt.axis == "u":
            msp.add_circle(sec(bolt.a, bolt.b), u(bolt.d) / 2,
                           dxfattribs={"layer": "SP-PERNO"})
        elif bolt.axis == "z":
            msp.add_line(sec(bolt.b, bolt.c0), sec(bolt.b, bolt.c1),
                         dxfattribs={"layer": "SP-PERNO"})
        else:
            msp.add_line(sec(bolt.c0, bolt.b), sec(bolt.c1, bolt.b),
                         dxfattribs={"layer": "SP-PERNO"})
    for rib in lay.ribs:
        if rib.sign < 0:
            _, (p0, p1) = _rib_outline(rib)
            msp.add_line(sec(*p0), sec(*p1), dxfattribs={"layer": "SP-PLACA"})
    z_max = max(z_range(p)[1] for p in lay.prisms)
    label_h = 1.4 * sheet.text_h
    top = max(p.u1 for p in lay.prisms)
    sheet.text(tr("drawing.elevation", lang), u(-y_max), u(top) + 2 * sheet.text_h,
               height=label_h, layer="SP-TEXTO")
    sheet.text(tr("drawing.section", lang), u(off - y_max), u(z_max) + 2 * sheet.text_h,
               height=label_h, layer="SP-TEXTO")
    y = u(min(p.u0 for p in lay.prisms)) - 3 * sheet.text_h
    for text in _description(s, lay, lang, sheet.label):
        sheet.text(text, u(-y_max), y, layer="SP-TEXTO")
        y -= 1.6 * sheet.text_h
    title = " · ".join(v for v in (opt.title, opt.number, f"Rev. {opt.revision}", opt.date)
                       if v)
    if title:
        sheet.text(title, u(-y_max), y - sheet.text_h, height=1.2 * sheet.text_h,
                   layer="SP-TEXTO")


def hss_splice_dxf(s: HSSSplice, units: UnitSystem, lang: str = "es",
                   options: HSSSpliceDrawing | None = None):
    sheet = _Sheet(units, lang)
    for name, (color, ltype) in LAYERS.items():
        if name not in sheet.doc.layers:
            sheet.doc.layers.add(name, color=color, linetype=ltype)
    lay = hss_splice_layout(s)
    size = max(s.tube_a.d, s.tube_a.bf, s.tube_b.d, s.tube_b.bf)
    sheet.setup_dims(sheet.u(max(2 * size, 250.0)) / 50)
    _draw(sheet, s, lay, options or HSSSpliceDrawing(), lang)
    return sheet.doc


def write_hss_splice_dxf(s: HSSSplice, path: str | Path, units: UnitSystem,
                         lang: str = "es", options: HSSSpliceDrawing | None = None) -> Path:
    path = Path(path)
    hss_splice_dxf(s, units, lang, options).saveas(path)
    return path


def rib_points(r: RibShape) -> list[tuple[float, float, float]]:
    """Corners (y, z, u) of the mid-plane triangle of a stiffener."""
    tip = (r.y + r.uy * r.height, r.z + r.uz * r.height)
    return [(r.y, r.z, r.u_plate), (tip[0], tip[1], r.u_plate),
            (r.y, r.z, r.u_plate + r.sign * r.length)]

