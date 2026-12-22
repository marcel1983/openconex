# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Drawing of a bolted splice of single (L) or double (2L) angles (ezdxf, DXF R2013).

Layout axes (:func:`angle_splice_layout`, also used by the 3D model): x along the
member from the joint (``member_a`` at x < 0), z up along the vertical legs and y
along the horizontal legs. Each angle has its heel on the x axis, the vertical leg
along +z and the horizontal leg along y (+y for a single angle and for the first
angle of a 2L, -y for the second one); the backs of the vertical legs of a 2L are
``back_gap`` apart, centred on y = 0. Views: elevation looking at the vertical legs
(x, z) and plan looking down on the horizontal legs (x, y). Layers SP-*.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from openconex.connections.splice.angle import (
    Angle,
    AngleSplice,
    AngleSpliceKind,
    LegSplice,
)
from openconex.i18n import tr
from openconex.units import Kind, UnitSystem, to_internal

from .base_plate import _Sheet
from .splice import LAYERS, Box

__all__ = ["AngleSpliceDrawing", "AngleSpliceLayout", "angle_splice_dxf",
           "angle_splice_layout", "write_angle_splice_dxf"]

INCH = to_internal(1.0, "in", Kind.LENGTH)
K = AngleSpliceKind


@dataclass(frozen=True)
class AngleSpliceDrawing:
    title: str = ""
    number: str = ""
    revision: str = "0"
    date: str = ""


@dataclass
class AngleSpliceLayout:
    members: list[Box] = field(default_factory=list)
    """Legs of each angle of each member, as boxes."""
    plates: list[Box] = field(default_factory=list)
    """Splice plates and splice angle legs."""
    fillers: list[Box] = field(default_factory=list)
    bolts: list[tuple[str, float, float, float, float, float]] = field(default_factory=list)
    """(axis, x, c, a0, a1, d): a bolt along ``axis`` ("y" or "z") at x and at c on the
    other cross-section axis, from a0 to a1, of diameter d."""
    length: float = 0.0
    """Drawn member length on each side of the joint."""


def _half_length(s: AngleSplice, leg: LegSplice) -> float:
    """Joint to the plate end."""
    return s.joint_gap / 2 + leg.lev_member + leg.length


def _bolt_x(s: AngleSplice, leg: LegSplice) -> list[float]:
    x0 = s.joint_gap / 2 + leg.lev_member
    return [sign * (x0 + i * leg.spacing) for sign in (-1, 1) for i in range(leg.rows)]


def _across(leg: LegSplice) -> list[float]:
    """Gage lines measured from the heel."""
    return [leg.gage + j * leg.gage2 for j in range(leg.lines)]


def angle_splice_layout(s: AngleSplice) -> AngleSpliceLayout:
    """Members, splice elements, fillers and bolts of the splice."""
    legs = dict(s.legs())
    half = max(_half_length(s, leg) for leg in legs.values())
    length = max(1.5 * half, half + 4 * INCH)
    lay = AngleSpliceLayout(length=length)
    k = s.kind
    sides = (1, -1) if k.double else (1,)
    y0 = s.back_gap / 2 if k.double else 0.0
    t_max = max(s.member_a.t, s.member_b.t)

    def box(name, x0, x1, ya, yb, z0, z1, sign, layer="SP-PLACA"):
        """Box in the angle frame (y from the back of the vertical leg) of side ``sign``."""
        a, b = sorted((sign * (y0 + ya), sign * (y0 + yb)))
        return Box(name, x0, x1, a, b, z0, z1, layer)

    for sign in sides:
        n = "1" if sign > 0 else "2"
        for member, x0, x1, tag in ((s.member_a, -length, -s.joint_gap / 2, "a"),
                                    (s.member_b, s.joint_gap / 2, length, "b")):
            a: Angle = member
            lay.members += [
                box(f"member_{tag}{n}_v", x0, x1, 0, a.t, 0, a.leg_v, sign, "SP-PERFIL"),
                box(f"member_{tag}{n}_h", x0, x1, a.t, a.leg_h, 0, a.t, sign, "SP-PERFIL")]
        for name, leg in legs.items():
            xp = _half_length(s, leg)
            if k.nested:
                continue
            tp = leg.thickness
            lo = leg.gage - leg.plate_edge
            if name == "v":
                if s.central(name):
                    if sign > 0:              # one central plate and its fillers
                        lay.plates.append(Box("plate_v", -xp, xp, -tp / 2, tp / 2, lo,
                                              lo + leg.width))
                    f = s.central_filler
                    if f > 0:
                        for tag, xa, xb in (("a", -xp, -s.joint_gap / 2),
                                            ("b", s.joint_gap / 2, xp)):
                            lay.fillers.append(box(f"filler_{tag}{n}", xa, xb, -f, 0, lo,
                                                   lo + leg.width, sign, "SP-RELLENO"))
                else:
                    lay.plates.append(box(f"plate_v{n}", -xp, xp, -tp, 0, lo, lo + leg.width,
                                          sign))
            else:
                lay.plates.append(box(f"plate_h{n}", -xp, xp, lo, lo + leg.width, -tp, 0,
                                      sign))
        if k.nested:
            sa = s.splice_angle
            assert sa is not None
            xp = max(_half_length(s, leg) for leg in legs.values())
            c = t_max
            lay.plates += [box(f"splice_angle{n}_v", -xp, xp, c, c + sa.t, c, c + sa.leg_v,
                               sign),
                           box(f"splice_angle{n}_h", -xp, xp, c + sa.t, c + sa.leg_h, c,
                               c + sa.t, sign)]
            f = s.nested_filler
            if f > 0:
                thin = "a" if s.member_a.t < s.member_b.t else "b"
                t = min(s.member_a.t, s.member_b.t)
                xa, xb = (-xp, -s.joint_gap / 2) if thin == "a" else (s.joint_gap / 2, xp)
                lay.fillers += [
                    box(f"filler_{thin}{n}_v", xa, xb, t, t + f, t + f, c + sa.leg_v, sign,
                        "SP-RELLENO"),
                    box(f"filler_{thin}{n}_h", xa, xb, t + f, c + sa.leg_h, t, t + f, sign,
                        "SP-RELLENO")]
    # bolts: through the vertical legs along y, through the horizontal legs along z
    for name, leg in legs.items():
        d = leg.bolt.diameter
        for x in _bolt_x(s, leg):
            for u in _across(leg):
                if name == "v":
                    ys = [b for b in lay.members + lay.plates + lay.fillers
                          if b.z0 <= u <= b.z1 and b.x0 <= x <= b.x1 and
                          not b.name.endswith("_h")]
                    if s.central("v") or not k.double:
                        lay.bolts.append(("y", x, u, min(b.y0 for b in ys),
                                          max(b.y1 for b in ys), d))
                    else:
                        for sign in sides:
                            mine = [b for b in ys if (b.y0 + b.y1) * sign > 0]
                            lay.bolts.append(("y", x, u, min(b.y0 for b in mine),
                                              max(b.y1 for b in mine), d))
                else:
                    for sign in sides:
                        y = sign * (y0 + u)
                        zs = [b for b in lay.members + lay.plates + lay.fillers
                              if b.y0 <= y <= b.y1 and b.x0 <= x <= b.x1 and
                              not b.name.endswith("_v")]
                        lay.bolts.append(("z", x, y, min(b.z0 for b in zs),
                                          max(b.z1 for b in zs), d))
    return lay


def _description(s: AngleSplice, lay: AngleSpliceLayout, lang: str, q) -> list[str]:
    double = "2" if s.kind.double else ""
    lines = [tr(f"angle_splice.kind.{s.kind}", lang),
             f"{tr('input.member_a', lang)}: {double}{s.member_a.name or ''}",
             f"{tr('input.member_b', lang)}: {double}{s.member_b.name or ''}"]
    for name, leg in s.legs():
        bolts = sum(1 for b in lay.bolts if (b[0] == "y") == (name == "v"))
        if not s.kind.nested:
            plate = next(b for b in lay.plates if b.name.startswith(f"plate_{name}"))
            count = sum(1 for b in lay.plates if b.name.startswith(f"plate_{name}"))
            lines.append(f"{tr(f'input.angle_plate_{name}', lang)}: "
                         f"{count if count > 1 else ''}{' ' if count > 1 else ''}PL "
                         f"{q(leg.thickness)} × {q(leg.width)} × {q(plate.x1 - plate.x0)}")
        lines.append(f"{tr(f'input.angle_bolts_{name}', lang)}: {bolts} × Ø "
                     f"{q(leg.bolt.diameter)} {leg.bolt.grade}")
    if s.splice_angle is not None:
        sa = s.splice_angle
        lines.append(f"{tr('input.splice_angle', lang)}: L {q(sa.leg_v)} × {q(sa.leg_h)} × "
                     f"{q(sa.t)}")
    filler = s.central_filler or s.nested_filler
    if filler > 0:
        lines.append(f"{tr('input.angle_filler', lang)}: {q(filler)}")
    return lines


def _draw(sheet: _Sheet, s: AngleSplice, lay: AngleSpliceLayout, opt: AngleSpliceDrawing,
          lang: str) -> None:
    u = sheet.u
    boxes = lay.members + lay.plates + lay.fillers
    z_top = max(b.z1 for b in boxes)
    z_bot = min(b.z0 for b in boxes)
    y_max = max(b.y1 for b in boxes)
    y_min = min(b.y0 for b in boxes)

    def layer(b: Box) -> str:
        return b.layer

    # elevation (x, z): the vertical legs and the parts seen from +y
    for b in boxes:
        sheet.rect(u(b.x0), u(b.z0), u(b.x1), u(b.z1), layer(b))
    for axis, x, c, a0, a1, d in lay.bolts:
        if axis == "y":
            sheet.msp.add_circle((u(x), u(c)), u(d) / 2, dxfattribs={"layer": "SP-PERNO"})
        else:
            sheet.msp.add_line((u(x), u(a0)), (u(x), u(a1)), dxfattribs={"layer": "SP-PERNO"})
    sheet.msp.add_line((0.0, u(z_bot - INCH)), (0.0, u(z_top + INCH)),
                       dxfattribs={"layer": "SP-EJES"})
    plates = [b for b in lay.plates if b.name.startswith(("plate_v", "splice_angle"))] or \
        lay.plates
    p = plates[0]
    sheet.hdim(u(p.x0), u(p.x1), u(p.z1), u(z_top) + 3 * sheet.text_h)
    # plan (x, y), below the elevation
    def py(y: float) -> float:
        return u(y - y_max + z_bot - 3 * INCH)

    for b in boxes:
        sheet.rect(u(b.x0), py(b.y0), u(b.x1), py(b.y1), layer(b))
    for axis, x, c, a0, a1, d in lay.bolts:
        if axis == "z":
            sheet.msp.add_circle((u(x), py(c)), u(d) / 2, dxfattribs={"layer": "SP-PERNO"})
        else:
            sheet.msp.add_line((u(x), py(a0)), (u(x), py(a1)),
                               dxfattribs={"layer": "SP-PERNO"})
    label_h = 1.4 * sheet.text_h
    sheet.text(tr("drawing.elevation", lang), u(-lay.length), u(z_top) + 6 * sheet.text_h,
               height=label_h, layer="SP-TEXTO")
    sheet.text(tr("drawing.plan", lang), u(-lay.length), py(y_max) + 2 * sheet.text_h,
               height=label_h, layer="SP-TEXTO")
    y = py(y_min) - 3 * sheet.text_h
    for text in _description(s, lay, lang, sheet.label):
        sheet.text(text, u(-lay.length), y, layer="SP-TEXTO")
        y -= 1.6 * sheet.text_h
    title = " · ".join(v for v in (opt.title, opt.number, f"Rev. {opt.revision}", opt.date)
                       if v)
    if title:
        sheet.text(title, u(-lay.length), y - sheet.text_h, height=1.2 * sheet.text_h,
                   layer="SP-TEXTO")


def angle_splice_dxf(s: AngleSplice, units: UnitSystem, lang: str = "es",
                     options: AngleSpliceDrawing | None = None):
    sheet = _Sheet(units, lang)
    for name, (color, ltype) in LAYERS.items():
        if name not in sheet.doc.layers:
            sheet.doc.layers.add(name, color=color, linetype=ltype)
    lay = angle_splice_layout(s)
    size = max(s.member_a.leg_v, s.member_a.leg_h, s.member_b.leg_v, s.member_b.leg_h)
    sheet.setup_dims(sheet.u(max(2 * size, 200.0)) / 50)
    _draw(sheet, s, lay, options or AngleSpliceDrawing(), lang)
    return sheet.doc


def write_angle_splice_dxf(s: AngleSplice, path: str | Path, units: UnitSystem,
                           lang: str = "es", options: AngleSpliceDrawing | None = None
                           ) -> Path:
    path = Path(path)
    angle_splice_dxf(s, units, lang, options).saveas(path)
    return path
