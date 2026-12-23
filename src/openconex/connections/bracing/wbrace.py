# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""End of a W-shape brace, its web in the plane of the gusset (AISC Design Guide 29, §3.1
and §3.2).

The brace stops short of the gusset and connecting parts carry its force across:

* on the web (:class:`WebParts`), one part on each side of the web and of the gusset: a tee
  or two angles back to back, which are stiff in compression, or a flat plate;
* on the flanges (:class:`ClawAngles`), four angles, two on the outer face of each flange,
  one on each side of the gusset.

A :class:`WEnd` has either or both. With both, the force goes to each by the areas of the
flanges and of the rest of the section. The parts are always bolted to the gusset, in
double shear, and bolted or welded to the brace. Plates on the web alone are refused:
Design Guide 29 advises against them in a brace that takes compression.

Positions along the brace are measured from the work point. The bolts of both kinds of part
that are farthest from it, on the gusset, are on one line, ``s_start``; ``WEnd.free`` goes
from that line to the end of the brace.

Checks: tension of the brace with the shear lag factor of Table D3.1 (§D2, §D3), block shear
of its web and flanges (§J4.3), bolts (§J3.7, §J3.11) with the reduction for fillers
(§J5.2), fillets (§J2.4, §J5.1a), tension, block shear and compression of the parts (§J4.1,
§J4.3, §J4.4), rupture and block shear of the gusset, and detailing.

Plates that reinforce the net section (AISC 341-22 F2.5b(c), :class:`.brace.Reinforcement`)
lie between the flanges and the claw angles, which move out by their thickness. The bearing
and the block shear of the flanges leave them out, on the safe side.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from openconex.connections.bracing.brace import (
    CLEARANCE,
    GEOMETRY,
    MANUAL,
    SIXTEENTH,
    Brace,
    BraceBolts,
    Joint,
    Library,
    _exit,
    _inside,
    _rename,
    bolt_strength,
    frame_of,
    gusset_polygon,
    joint_of,
    reinforcement_checks,
    reinforcement_layout,
    steel_grade,
    whitmore,
)
from openconex.connections.splice.splice import filler_factor
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import ELECTRODES, SteelGrade
from openconex.core.model import required
from openconex.core.shapes import aisc_shapes
from openconex.kernel import bolts as kb
from openconex.kernel import elements as ke
from openconex.kernel import welds as kw
from openconex.kernel.design import SPEC, TENSION_RUPTURE, WELD, Calc
from openconex.units import Kind

__all__ = ["ClawAngles", "PartKind", "PartSection", "PartWeld", "WEnd", "WebParts",
           "angle_part", "check_w_end", "claw_angle", "flange_face", "flange_share",
           "plate_part", "tee_part"]

DG29 = "AISC Design Guide 29"
K_PART = 1.2
"""Effective length factor of the parts between the gusset and the brace: fixed at both
ends, which can move sideways."""
MIN_CLAW = 4.0
"""Least distance between the bolt groups of a claw angle, in gages, for which its
eccentricity can be left out (Thornton, Engineering Journal)."""


class PartKind(StrEnum):
    TEE = "tee"
    """A tee with its flange on the web and the gusset."""
    ANGLES = "angles"
    """Two angles back to back, one leg of each on the web and the gusset."""
    PLATE = "plate"
    """A flat plate, only together with claw angles."""


@dataclass(frozen=True)
class PartSection:
    """Cross section of the part on one side of the web."""

    label: str
    kind: PartKind
    area: float
    t: float
    """Thickness on the web: tee flange, angle leg or plate."""
    width: float
    """Width on the web: tee flange, the two legs or the plate."""
    depth: float
    """How far the part stands out of the web."""
    xbar: float
    """From the web to the centroid of the part."""
    r: float
    """Least radius of gyration of one tee, angle or plate."""


def tee_part(label: str) -> PartSection:
    """A WT, MT or ST from the AISC catalog."""
    s = aisc_shapes().get(label)
    if s.type not in ("WT", "MT", "ST"):
        raise ValueError(f"{label} is not a tee")
    p = {k: v for k, v in s.properties.items() if v is not None}
    return PartSection(s.label, PartKind.TEE, p["A"], p["tf"], p["bf"], p["d"], p["y"],
                       min(p["rx"], p["ry"]))


def _angle(label: str, long_leg: bool) -> tuple[str, float, float, float, float, float, float]:
    """(label, A, t, connected leg, other leg, x̄ from the connected leg, r_z)."""
    s = aisc_shapes().get(label)
    if s.type != "L":
        raise ValueError(f"{label} is not an angle")
    p = {k: v for k, v in s.properties.items() if v is not None}
    a, b = max(p["d"], p["b"]), min(p["d"], p["b"])
    # The catalog gives x̄ from the back of the long leg and ȳ from that of the short one
    if long_leg:
        return s.label, p["A"], p["t"], a, b, p["x"], p["rz"]
    return s.label, p["A"], p["t"], b, a, p["y"], p["rz"]


def angle_part(label: str, long_leg: bool = True) -> PartSection:
    """Two angles back to back, with their long (or short) legs on the web."""
    name, area, t, leg, out, xbar, r = _angle(label, long_leg)
    return PartSection(name, PartKind.ANGLES, 2 * area, t, 2 * leg, out, xbar, r)


def plate_part(thickness: float, width: float) -> PartSection:
    return PartSection("", PartKind.PLATE, thickness * width, thickness, width, thickness,
                       thickness / 2, thickness / math.sqrt(12))


@dataclass(frozen=True)
class PartWeld:
    """Fillets along the brace that join a part to it, instead of bolts: on both long edges
    of a web part, and on the toe and the heel (``heel``) of a claw angle.

    ``end``: a transverse fillet too, across the end of the part on the brace. It avoids the
    shear lag of longitudinal fillets alone (Table D3.1, Case 4); its strength is not
    counted."""

    size: float
    length: float
    heel: bool = True
    end: bool = False


@dataclass(frozen=True)
class WebParts:
    """Part on each side of the web. ``gusset.end`` is the edge distance at both ends of the
    part and ``brace.end`` that of the web."""

    section: PartSection
    gusset: BraceBolts
    brace: BraceBolts | PartWeld
    grade: str = "ASTM A992"

    def __post_init__(self) -> None:
        groups = [self.gusset, *([self.brace] if isinstance(self.brace, BraceBolts) else [])]
        for b in groups:
            if self.section.kind is not PartKind.PLATE and b.lines != 2:
                raise ValueError("a tee or a pair of angles has two lines of bolts")
            if b.lines < 2 or b.gage <= 0:
                raise ValueError("the parts on the web need two or more lines of bolts")


@dataclass(frozen=True)
class ClawAngles:
    """Four angles on the outer faces of the flanges. Each has one line of bolts on the
    gusset, at ``gusset.gage_heel`` from its heel, and one on the flange, at
    ``brace.gage_heel``. ``long_on_gusset``: the long leg is the one on the gusset."""

    label: str
    gusset: BraceBolts
    brace: BraceBolts | PartWeld
    grade: str = "ASTM A572 Gr. 50"
    long_on_gusset: bool = True

    def __post_init__(self) -> None:
        for b in (self.gusset, self.brace):
            if isinstance(b, BraceBolts) and (b.lines != 1 or b.gage_heel <= 0):
                raise ValueError("a claw angle has one line of bolts on each leg, at "
                                 "'gage_heel' from its heel")


@dataclass(frozen=True)
class WEnd:
    """What joins a W-shape brace to its gusset (see the module docstring)."""

    free: float
    """From the gusset bolts farthest from the work point to the end of the brace."""
    web: WebParts | None = None
    flanges: ClawAngles | None = None

    def __post_init__(self) -> None:
        if self.web is None and self.flanges is None:
            raise ValueError("a W-shape brace needs parts on its web or on its flanges")
        if self.free <= 0:
            raise ValueError("the brace has to end past the bolts of the gusset")
        if self.flanges is None:
            if required(self.web, "web").section.kind is PartKind.PLATE:
                raise ValueError("plates on the web alone buckle in compression: use tees or "
                                 "angles, or add angles on the flanges")
        elif self.web is not None and _reach(self.web.gusset) > _reach(self.flanges.gusset) + 1e-6:
            raise ValueError("the web parts cannot reach farther into the gusset than the "
                             "angles of the flanges")


def _reach(b: BraceBolts) -> float:
    return (b.rows - 1) * b.pitch + b.end


@dataclass(frozen=True)
class ClawSection:
    """One claw angle: ``area``, thickness ``t``, legs, ``xbar`` of the leg on the gusset and
    ``ybar`` of the leg on the flange (from the back of each leg to the centroid)."""

    label: str
    area: float
    t: float
    leg_gusset: float
    leg_flange: float
    xbar: float
    ybar: float
    r: float


def claw_angle(claws: ClawAngles) -> ClawSection:
    name, area, t, leg, out, xbar, r = _angle(claws.label, claws.long_on_gusset)
    ybar = _angle(claws.label, not claws.long_on_gusset)[5]
    return ClawSection(name, area, t, leg, out, xbar, ybar, r)


def _end(brace: Brace) -> WEnd:
    return required(brace.w_end, "w_end")


# --------------------------------------------------------------------------- geometry
def _main(end: WEnd) -> BraceBolts:
    """Gusset bolts that reach nearest the work point."""
    return end.flanges.gusset if end.flanges is not None else required(end.web, "web").gusset


def flange_face(brace: Brace) -> float:
    """From the axis of the brace to the back of the claw angles: the outer face of a flange
    or of its reinforcing plate."""
    r = brace.reinforcement
    return brace.section.height / 2 + (r.thickness if r is not None else 0.0)


def _claw_line(brace: Brace, claws: ClawAngles) -> float:
    """From the axis of the brace to the bolts of a claw angle on the gusset."""
    return flange_face(brace) + claws.gusset.gage_heel


def w_joint(brace: Brace) -> Joint:
    """Joint of the brace in the gusset. ``strips``: what each group of bolts spreads at
    30°, joined where they overlap."""
    end, b = _end(brace), _main(_end(brace))
    s_end = brace.tip + b.end
    s_start = s_end + (b.rows - 1) * b.pitch
    tan30 = math.tan(math.radians(30))
    strips = []
    if end.web is not None:
        g = end.web.gusset
        half = (g.lines - 1) * g.gage / 2 + (g.rows - 1) * g.pitch * tan30
        strips.append((-half, half))
        width = (g.lines - 1) * g.gage
    if end.flanges is not None:
        y, spread = _claw_line(brace, end.flanges), (b.rows - 1) * b.pitch * tan30
        strips += [(-y - spread, -y + spread), (y - spread, y + spread)]
        width = 2 * y
    merged: list[tuple[float, float]] = []
    for lo, hi in sorted(strips):
        if merged and lo <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return Joint(s_start, s_end, width, width / 2, tuple(merged))


def brace_end_position(brace: Brace) -> float:
    """From the work point to the end of the W shape."""
    return joint_of(brace).s_start + _end(brace).free


def part_half_width(brace: Brace) -> float:
    """Half width, across the brace, of what is bolted to the gusset."""
    end = _end(brace)
    if end.flanges is not None:
        return flange_face(brace) + claw_angle(end.flanges).leg_gusset
    return required(end.web, "web").section.width / 2


def reduced_section(brace: Brace) -> float:
    """Bolts or end of the welds on the brace farthest from the work point."""
    end = _end(brace)
    reach = 0.0
    for part in (end.web, end.flanges):
        if part is not None:
            b = part.brace
            reach = max(reach, b.length if isinstance(b, PartWeld) else _reach(b))
    return brace_end_position(brace) + reach


def flange_share(brace: Brace) -> float:
    """Part of the brace force that goes through the flanges, by areas."""
    end, sec = _end(brace), brace.section
    if end.flanges is None:
        return 0.0
    if end.web is None:
        return 1.0
    return 2 * sec.width * sec.t / sec.area


def side_width(brace: Brace) -> float:
    """Width of the brace and its parts across the plane of the gusset."""
    end, tg = _end(brace), brace.gusset.thickness
    out = brace.section.width
    if end.web is not None:
        out = max(out, tg + 2 * end.web.section.depth)
    if end.flanges is not None:
        out = max(out, tg + 2 * claw_angle(end.flanges).leg_flange)
    return out


# --------------------------------------------------------------------------- shear lag
def _case4(length: float, width: float, xbar: float) -> float:
    """Table D3.1 Case 4: longitudinal welds only."""
    return 3 * length**2 / (3 * length**2 + width**2) * max(1 - xbar / length, 0.0)


def _weld_lag(w: PartWeld, width: float, xbar: float) -> float:
    """U of a welded joint: Case 4, or Case 2 with a transverse fillet too."""
    if w.end:
        return max(1 - xbar / w.length, 0.0)
    return _case4(w.length, width, xbar)


def _half_xbar(brace: Brace) -> float:
    """Half of the W cut along the middle of its web: from there to its centroid, the fillets
    taken with the web."""
    s = brace.section
    flanges = s.width * s.t
    rest = s.area / 2 - flanges
    return (flanges * s.width / 4 + rest * s.tw / 4) / (s.area / 2)


def _tee_xbar(brace: Brace) -> float:
    """Half of the W cut at mid-depth: from the face of the flange to its centroid."""
    s = brace.section
    flange = s.width * s.t
    stem = s.area / 2 - flange
    return (flange * s.t / 2 + stem * (s.t + s.height / 2) / 2) / (s.area / 2)


@dataclass(frozen=True)
class NetSection:
    """Net section of the brace: ``U`` and where it comes from."""

    An: float
    U: float
    expression: str
    clause: str


def net_section(brace: Brace) -> NetSection:
    """A_n and U of the W at its connection (B4.3b, D3), without its reinforcement.

    With the flanges and the web connected U = 1 (Case 1), except when they have only
    longitudinal fillets: then each takes the factor of Case 4 with x̄ = 0, averaged by
    areas."""
    end, s = _end(brace), brace.section
    an = s.area
    if end.web is not None and isinstance(end.web.brace, BraceBolts):
        b = end.web.brace
        an -= b.lines * (b.bolt.hole_dimensions[0] + SIXTEENTH) * s.tw
    if end.flanges is not None and isinstance(end.flanges.brace, BraceBolts):
        b = end.flanges.brace
        an -= 4 * (b.bolt.hole_dimensions[0] + SIXTEENTH) * s.t
    table = f"{SPEC} §D3, Table D3.1 Case"
    if end.web is not None and end.flanges is not None:
        def lag(joint: BraceBolts | PartWeld, width: float) -> float:
            return _weld_lag(joint, width, 0.0) if isinstance(joint, PartWeld) else 1.0

        flange = 2 * s.width * s.t / s.area
        Uf = lag(end.flanges.brace,
                 brace.gusset.thickness + 2 * claw_angle(end.flanges).leg_flange)
        Uw = lag(end.web.brace, end.web.section.width)
        if min(Uf, Uw) >= 1.0:
            return NetSection(an, 1.0, r"\text{flanges and web connected}", f"{table} 1")
        return NetSection(an, flange * Uf + (1 - flange) * Uw,
                          rf"\frac{{A_f U_f + A_w U_w}}{{A_g}},\ U_f = {Uf:.3f},\ "
                          rf"U_w = {Uw:.3f}", f"{table} 4")
    if end.web is not None:
        joint, xbar, width = end.web.brace, _half_xbar(brace), end.web.section.width
        case7 = (0.70, 4)
    else:
        claws = required(end.flanges, "flanges")
        joint, xbar = claws.brace, _tee_xbar(brace)
        width = brace.gusset.thickness + 2 * claw_angle(claws).leg_flange
        case7 = (0.90 if s.width >= 2 / 3 * s.height else 0.85, 3)
    if isinstance(joint, PartWeld):
        return NetSection(an, _weld_lag(joint, width, xbar),
                          r"1 - \bar{x}/l" if joint.end else
                          r"\frac{3l^2}{3l^2 + w^2}(1 - \bar{x}/l)",
                          f"{table} {2 if joint.end else 4}")
    lj = (joint.rows - 1) * joint.pitch
    u2 = 1 - xbar / lj if lj > 0 else 0.0
    u7 = case7[0] if joint.rows >= case7[1] else 0.0
    return NetSection(an, max(u2, u7, 0.0), rf"\max(1 - \bar{{x}}/l,\ U_7),\ U_7 = {u7:g}",
                      f"{table}s 2 and 7")


# --------------------------------------------------------------------------- checks
def _worst(results: Iterable[CheckResult], check_id: str) -> CheckResult:
    """The governing one of several checks of the same thing."""
    return _rename(max(results, key=lambda r: r.ratio), check_id)


@dataclass(frozen=True)
class _Context:
    brace: Brace
    ec: float
    method: Method
    combo: str
    library: Library
    steel: SteelGrade
    gusset: SteelGrade

    @property
    def pre(self) -> str:
        return f"{self.brace.prefix}."

    def edge(self, t: float) -> float:
        """From the far bolt of the line ``t`` to the edge of the gusset, along the brace."""
        f, poly = frame_of(self.brace, self.ec), gusset_polygon(self.brace, self.ec)
        p = f.at(joint_of(self.brace).s_start, t)
        return _exit(poly, p, f.e) if _inside(poly, p) else 0.0

    def side(self, t: float, b: BraceBolts) -> float:
        """Least distance from the bolts of the line ``t`` to the edge of the gusset, across
        the brace and away from its axis."""
        f, poly = frame_of(self.brace, self.ec), gusset_polygon(self.brace, self.ec)
        d = f.n if t > 0 else (-f.n[0], -f.n[1])
        far = joint_of(self.brace).s_start
        points = [f.at(far - i * b.pitch, t) for i in range(b.rows)]
        return min(_exit(poly, p, d) if _inside(poly, p) else 0.0 for p in points)

    def bolts(self, b: BraceBolts, P: float, t: float, Fu: float, edge: float, planes: int,
              key: str, groups: int = 1, factor: float = 1.0) -> CheckResult:
        return bolt_strength(b, P, t, Fu, edge, planes, self.method, self.combo,
                             self.pre + key, groups, factor)

    def tear(self, b: BraceBolts, edge: float, t: float, ant: float, steel: SteelGrade,
             T: float, lines: int) -> CheckResult:
        """Block shear with ``lines`` shear planes along bolt lines of ``b``."""
        hole = b.bolt.hole_dimensions[0] + SIXTEENTH
        lgv = edge + (b.rows - 1) * b.pitch
        return ke.block_shear(lines * lgv * t, lines * (lgv - (b.rows - 0.5) * hole) * t,
                              max(ant, 0.0), steel.Fy, steel.Fu, T, self.method, 1.0, self.combo)


def _fillers(brace: Brace) -> tuple[float, float]:
    """Total thickness of the fillers under the web parts: (on the brace, on the gusset)."""
    gap = brace.gusset.thickness - brace.section.tw
    return max(gap, 0.0), max(-gap, 0.0)


def _web_checks(x: _Context, web: WebParts, P: float) -> list[CheckResult]:
    brace, pre, sec, part = x.brace, x.pre, x.brace.section, web.section
    st = steel_grade(web.grade, x.library)
    T = max(P, 0.0)
    g, m = web.gusset, web.brace
    fill_brace, fill_gusset = _fillers(brace)
    kg = filler_factor(fill_gusset)
    edge = min(x.edge(v) for v in _lines(g))
    hole = g.bolt.hole_dimensions[0] + SIXTEENTH
    tg = brace.gusset.thickness
    out = [x.bolts(g, P, tg, x.gusset.Fu, edge, 2, "bolts_gusset", factor=kg)]
    on_parts = [x.bolts(g, P, 2 * part.t, st.Fu, g.end, 2, "", factor=kg)]
    tears = [_part_tear(x, web, g, st, T)]
    out.append(_rename(x.tear(g, edge, tg, (g.lines - 1) * (g.gage - hole) * tg, x.gusset, T, 2),
                       pre + "gusset_block_shear"))
    nets = [(2 * part.area - 2 * g.lines * hole * part.t, _part_lag(web, g))]
    if isinstance(m, BraceBolts):
        km = filler_factor(fill_brace)
        out.append(x.bolts(m, P, sec.tw, x.steel.Fu, m.end, 2, "bolts_brace_web", factor=km))
        on_parts.append(x.bolts(m, P, 2 * part.t, st.Fu, g.end, 2, "", factor=km))
        tears.append(_part_tear(x, web, m, st, T))
        dh = m.bolt.hole_dimensions[0] + SIXTEENTH
        ant = (m.lines - 1) * (m.gage - dh) * sec.tw
        block = x.tear(m, m.end, sec.tw, ant, x.steel, T, 2)
        nets.append((2 * part.area - 2 * m.lines * dh * part.t, _part_lag(web, m)))
        gap = _end(brace).free + m.end
    else:
        out += _weld(x, m, abs(P), 4, fill_brace / 2, part.t, sec.tw / 2, st, "web_part")
        agv = 2 * m.length * sec.tw
        block = ke.block_shear(agv, agv, part.width * sec.tw, x.steel.Fy, x.steel.Fu, T,
                               x.method, 1.0, x.combo)
        nets.append((2 * part.area, _part_lag(web, m)))
        gap = _end(brace).free
    out.append(_rename(block, pre + "web_block_shear"))
    out.append(_worst(on_parts, pre + "bolts_web_part"))
    out.append(_worst(tears, pre + "web_part_block_shear"))
    out += _tension_and_compression(x, "web_part", 2 * part.area, nets, part.r, gap, st, P,
                                    part.kind is PartKind.PLATE)
    # detailing: the parts between the fillets of the brace
    c = Calc(Method.LRFD)
    room = c.step("T", "d - 2 k_{des}", sec.height - 2 * sec.kdes, Kind.LENGTH, GEOMETRY)
    weld = 2 * m.size if isinstance(m, PartWeld) else 0.0
    out.append(c.result(pre + "web_part_fit", GEOMETRY, part.width + weld, room, Kind.LENGTH))
    return out


def _lines(b: BraceBolts) -> list[float]:
    return [(i - (b.lines - 1) / 2) * b.gage for i in range(b.lines)]


def _part_tear(x: _Context, web: WebParts, b: BraceBolts, st: SteelGrade,
               T: float) -> CheckResult:
    """Block shear of the two web parts at the bolts ``b``: the strips outside the outer
    lines and, in a plate, the block between them too."""
    part = web.section
    hole = b.bolt.hole_dimensions[0] + SIXTEENTH
    spread = (b.lines - 1) * b.gage
    tension = [part.width - spread - hole]
    if part.kind is PartKind.PLATE:
        tension.append((b.lines - 1) * (b.gage - hole))
    return x.tear(b, web.gusset.end, 2 * part.t, min(tension) * 2 * part.t, st, T, 2)


def _part_lag(web: WebParts, joint: BraceBolts | PartWeld) -> float:
    """U of a web part (Table D3.1); 1 for a plate."""
    part = web.section
    if part.kind is PartKind.PLATE:
        return 1.0 if isinstance(joint, BraceBolts) else _weld_lag(joint, part.width, 0.0)
    if isinstance(joint, PartWeld):
        return _weld_lag(joint, part.width, part.xbar)
    lj = (joint.rows - 1) * joint.pitch
    u = 1 - part.xbar / lj if lj > 0 else 0.0
    if part.kind is PartKind.ANGLES:
        return max(u, 0.8 if joint.rows >= 4 else 0.6 if joint.rows == 3 else 0.0)
    if joint.rows >= 3:
        # the depth of the shape that the tee was cut from is twice its own
        u = max(u, 0.90 if part.width >= 2 / 3 * 2 * part.depth else 0.85)
    return max(u, 0.0)


def _tension_and_compression(x: _Context, key: str, area: float,
                             nets: list[tuple[float, float]], r: float, gap: float,
                             st: SteelGrade, P: float, plate: bool) -> list[CheckResult]:
    pre, T = f"{x.pre}{key}_", max(P, 0.0)
    out = [_rename(ke.tension_yielding(area, st.Fy, T, x.method, x.combo), pre + "yield")]
    clause = f"{SPEC} §J4.1(b), §D3"
    an, U = min(nets, key=lambda n: n[0] * n[1])
    c = Calc(x.method, x.combo)
    c.step("A_g", "", area, Kind.AREA, clause)
    an = c.step("A_n", r"A_g - n (d_h + 1/16) t", an, Kind.AREA, clause)
    u = c.step("U", r"\text{Table D3.1}", U, clause=clause)
    if plate:
        ae = c.step("A_e", r"\min(U A_n,\ 0.85 A_g)", min(u * an, 0.85 * area), Kind.AREA, clause)
    else:
        ae = c.step("A_e", "U A_n", u * an, Kind.AREA, clause)
    rn = c.step("R_n", "F_u A_e", st.Fu * ae, Kind.FORCE, clause, F_u=(st.Fu, Kind.STRESS))
    out.append(c.result(pre + "rupture", clause, T,
                        c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause), Kind.FORCE))
    if P < 0:
        clause = f"{SPEC} §J4.4"
        c = Calc(x.method, x.combo)
        lc = c.step("L_c", "K L", K_PART * gap, Kind.LENGTH, clause,
                    K=(K_PART, Kind.DIMENSIONLESS), L=(gap, Kind.LENGTH))
        slender = c.step("L_c/r", "L_c/r", lc / r, clause=clause, r=(r, Kind.LENGTH))
        res = ke.compression(area, st.Fy, slender, -P, x.method, x.combo)
        res = res.model_copy(update={"steps": tuple(c.steps) + res.steps})
        out.append(_rename(res, pre + "compression"))
    return out


def _weld(x: _Context, w: PartWeld, demand: float, lines: int, gap: float, t_part: float,
          t_brace: float, st: SteelGrade, key: str) -> list[CheckResult]:
    """``lines`` fillets along the brace for the whole force. ``gap``: filler between the
    part and the brace, which the size of the fillet has to make up (§J5.1a). ``t_brace``:
    thickness of the brace behind each fillet."""
    pre = f"{x.pre}{key}_"
    clause = f"{SPEC} §J2.4, §J5.1a"
    c = Calc(x.method, x.combo)
    leg = c.step("w_e", "w - t_{filler}", max(w.size - gap, 0.0), Kind.THICKNESS, clause,
                 w=(w.size, Kind.THICKNESS), t_f=(gap, Kind.THICKNESS))
    le = c.step("l_e", r"\beta l\ (l > 100 w)", kw.fillet_effective_length(w.size, w.length, True),
                Kind.LENGTH, clause, l=(w.length, Kind.LENGTH))
    rn = c.step("R_n", r"n \times 0.60 F_{EXX} (0.707 w_e) l_e",
                lines * 0.6 * ELECTRODES[x.brace.electrode].FEXX * leg / math.sqrt(2) * le,
                Kind.FORCE, clause, n=(lines, Kind.DIMENSIONLESS))
    out = [c.result(pre + "weld", clause, demand, c.available(rn, WELD, Kind.FORCE, clause),
                    Kind.FORCE)]
    metals = [ke.shear_rupture(lines * w.length * t, Fu, demand, x.method, x.combo)
              for t, Fu in ((t_part, st.Fu), (t_brace, x.steel.Fu))]
    out.append(_worst(metals, pre + "base_metal"))
    thin = min(t_part, x.brace.section.tw if key == "web_part" else x.brace.section.t)
    out += [_rename(r, pre + "weld_" + r.id.split(".")[-1])
            for r in kw.fillet_size_checks(w.size, w.length, thin, t_part)]
    return out


def _claw_checks(x: _Context, claws: ClawAngles, P: float) -> list[CheckResult]:
    brace, pre, sec, a = x.brace, x.pre, x.brace.section, claw_angle(claws)
    st = steel_grade(claws.grade, x.library)
    T = max(P, 0.0)
    g, m = claws.gusset, claws.brace
    tg = brace.gusset.thickness
    y = _claw_line(brace, claws)
    edge = min(x.edge(y), x.edge(-y))
    side = min(x.side(y, g), x.side(-y, g))
    hole = g.bolt.hole_dimensions[0] + SIXTEENTH
    out = [x.bolts(g, P, tg, x.gusset.Fu, edge, 2, "bolts_gusset_claw", 2)]
    on_claws = [x.bolts(g, P, 2 * a.t, st.Fu, g.end, 2, "", 2)]
    # one shear plane for each flange, and the tension from the bolts to the sides of the
    # gusset or between the two lines, the least
    net = min(2 * side - hole, 2 * y - hole) * tg
    out.append(_rename(x.tear(g, edge, tg, net, x.gusset, T, 2),
                       pre + "gusset_claw_block_shear"))
    tears = [x.tear(g, g.end, a.t, 4 * (a.leg_gusset - g.gage_heel - hole / 2) * a.t, st, T, 4)]
    nets = [(4 * (a.area - hole * a.t), _claw_lag(g, a.xbar))]
    if isinstance(m, BraceBolts):
        dh = m.bolt.hole_dimensions[0] + SIXTEENTH
        gage = tg / 2 + m.gage_heel
        out.append(x.bolts(m, P, sec.t, x.steel.Fu, m.end, 1, "bolts_brace_flange", 4))
        on_claws.append(x.bolts(m, P, a.t, st.Fu, g.end, 1, "", 4))
        tears.append(x.tear(m, g.end, a.t, 4 * (a.leg_flange - m.gage_heel - dh / 2) * a.t, st,
                            T, 4))
        nets.append((4 * (a.area - dh * a.t), _claw_lag(m, a.ybar)))
        block = x.tear(m, m.end, sec.t, 4 * (sec.width / 2 - gage - dh / 2) * sec.t, x.steel,
                       T, 4)
        gap = _end(brace).free + m.end
    else:
        lines = 8 if m.heel else 4
        out += _weld(x, m, abs(P), lines, 0.0, a.t, sec.t, st, "claw")
        inner = tg / 2 + (0.0 if m.heel else a.leg_flange)
        agv = 4 * m.length * sec.t
        block = ke.block_shear(agv, agv, 4 * max(sec.width / 2 - inner, 0.0) * sec.t, x.steel.Fy,
                               x.steel.Fu, T, x.method, 1.0, x.combo)
        nets.append((4 * a.area, _weld_lag(m, a.leg_flange, a.ybar)))
        gap = _end(brace).free
    out.append(_rename(block, pre + "flange_block_shear"))
    out.append(_worst(on_claws, pre + "bolts_claw"))
    out.append(_worst(tears, pre + "claw_block_shear"))
    out += _tension_and_compression(x, "claw", 4 * a.area, nets, a.r, gap, st, P, False)
    return out + _claw_detail(x, claws, a)


def _claw_lag(b: BraceBolts, xbar: float) -> float:
    lj = (b.rows - 1) * b.pitch
    return max(1 - xbar / lj if lj > 0 else 0.0,
               0.8 if b.rows >= 4 else 0.6 if b.rows == 3 else 0.0)


def _claw_detail(x: _Context, claws: ClawAngles, a: ClawSection) -> list[CheckResult]:
    brace, sec, g, m = x.brace, x.brace.section, claws.gusset, claws.brace
    tg = brace.gusset.thickness
    group = (g.rows - 1) * g.pitch / 2
    if isinstance(m, BraceBolts):
        L = group + _end(brace).free + m.end + (m.rows - 1) * m.pitch / 2
        gage = max(g.gage_heel, m.gage_heel)
    else:
        L, gage = group + _end(brace).free + m.length / 2, g.gage_heel
    clause = "Thornton, Engineering Journal (brace-to-gusset angles)"
    c = Calc(Method.LRFD)
    c.step("L", r"\text{between the centroids of the two joints}", L, Kind.LENGTH, clause)
    c.step("g", r"\max(g_1, g_2)", gage, Kind.LENGTH, clause)
    have = c.step("L/g", "L/g", L / gage, clause=clause)
    out = [c.result(x.pre + "claw_eccentricity", clause, MIN_CLAW, have, Kind.DIMENSIONLESS)]
    c = Calc(Method.LRFD)
    if isinstance(m, BraceBolts):
        need = c.step("g_{min}", "t_w + 2 (k_{des} - t_f + d_b)",
                      sec.tw + 2 * (sec.kdes - sec.t + m.bolt.diameter), Kind.LENGTH, GEOMETRY)
        have = c.step("g_f", "t_g + 2 g_2", tg + 2 * m.gage_heel, Kind.LENGTH, GEOMETRY)
        out.append(c.result(x.pre + "brace_flange_gage", GEOMETRY, need, have, Kind.LENGTH))
    else:
        need = c.step("b", "t_g + 2 (b_a + w)", tg + 2 * (a.leg_flange + m.size), Kind.LENGTH,
                      GEOMETRY)
        out.append(c.result(x.pre + "claw_fit", GEOMETRY, need, sec.width, Kind.LENGTH))
    return out


def _tension_of_brace(x: _Context, P: float) -> list[CheckResult]:
    n, T = net_section(x.brace), max(P, 0.0)
    out = [_rename(ke.tension_yielding(x.brace.section.area, x.steel.Fy, T, x.method, x.combo),
                   x.pre + "member_yield")]
    c = Calc(x.method, x.combo)
    an = c.step("A_n", r"A_g - \sum (d_h + 1/16) t", n.An, Kind.AREA, f"{SPEC} §B4.3b",
                A_g=(x.brace.section.area, Kind.AREA))
    U = c.step("U", n.expression, n.U, clause=n.clause)
    Fu, lay = x.steel.Fu, reinforcement_layout(x.brace)
    if lay is not None:
        r = x.brace.plates
        ar = c.step("A_r", r"2 (b_r - 2 (d_h + 1/16)) t_r", lay.area, Kind.AREA, n.clause,
                    b_r=(r.width, Kind.LENGTH), t_r=(r.thickness, Kind.THICKNESS))
        ae = c.step("A_e", "U (A_n + A_r)", U * (an + ar), Kind.AREA, n.clause)
        Fu = c.step("F_u", r"\min(F_{u,brace},\ F_{u,plate})",
                    min(Fu, steel_grade(r.grade, x.library).Fu), Kind.STRESS, n.clause)
    else:
        ae = c.step("A_e", "U A_n", U * an, Kind.AREA, n.clause)
    rn = c.step("R_n", "F_u A_e", Fu * ae, Kind.FORCE, f"{SPEC} Eq. D2-2")
    out.append(c.result(x.pre + "member_rupture", n.clause, T,
                        c.available(rn, TENSION_RUPTURE, Kind.FORCE, n.clause), Kind.FORCE))
    return out


def _gusset_net(x: _Context, P: float) -> CheckResult:
    """Rupture of the gusset on the Whitmore section, less the holes of a row of each part."""
    end, tg = _end(x.brace), x.brace.gusset.thickness
    holes = 0.0
    if end.web is not None:
        holes += end.web.gusset.lines * (end.web.gusset.bolt.hole_dimensions[0] + SIXTEENTH)
    if end.flanges is not None:
        holes += 2 * (end.flanges.gusset.bolt.hole_dimensions[0] + SIXTEENTH)
    clause = f"{MANUAL} Part 9 (Whitmore); {SPEC} §J4.1(b)"
    c = Calc(x.method, x.combo)
    an = c.step("A_n", r"(l_{w,e} - \sum (d_h + 1/16)) t_g",
                max(whitmore(x.brace, x.ec)[1] - holes, 0.0) * tg, Kind.AREA, clause)
    rn = c.step("R_n", "F_u A_n", x.gusset.Fu * an, Kind.FORCE, clause)
    return c.result(x.pre + "whitmore_rupture", clause, max(P, 0.0),
                    c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause), Kind.FORCE)


def _claw_strip(x: _Context, claws: ClawAngles, P: float) -> CheckResult:
    """The strip of the gusset that the bolts of one flange spread, for the force of the
    flange."""
    b, tg = claws.gusset, x.brace.gusset.thickness
    y, spread = _claw_line(x.brace, claws), (b.rows - 1) * b.pitch * math.tan(math.radians(30))
    f, poly = frame_of(x.brace, x.ec), gusset_polygon(x.brace, x.ec)
    width = math.inf
    for t in (y, -y):
        p = f.at(joint_of(x.brace).s_end, t)
        d = f.n if t > 0 else (-f.n[0], -f.n[1])
        out = _exit(poly, p, d) if _inside(poly, p) else 0.0
        width = min(width, min(out, spread) + min(spread, y) if out else 0.0)
    r = ke.tension_yielding(width * tg, x.gusset.Fy, abs(P) / 2, x.method, x.combo)
    return _rename(r, x.pre + "gusset_claw_strip", f"{MANUAL} Part 9 (Whitmore); {SPEC} §J4.1(a)")


def _spacing(x: _Context) -> list[CheckResult]:
    """Spacing and edge distances of all the bolts: the worst of each limit."""
    end, sec, tg = _end(x.brace), x.brace.section, x.brace.gusset.thickness
    found: dict[str, list[CheckResult]] = {}

    def add(prefix: str, results: Iterable[CheckResult], only: str = "") -> None:
        for r in results:
            name = r.id.split(".")[-1]
            if not only or name == only:
                found.setdefault(prefix + name, []).append(r)

    def group(b: BraceBolts, edge: float, *plies: float) -> None:
        for t in plies:
            add("bolt_", kb.bolt_spacing_checks(b.bolt, b.pitch if b.rows > 1 else None, edge, t))
            if b.lines > 1:
                add("bolt_gage_", kb.bolt_spacing_checks(b.bolt, b.gage, None, t))

    def cross(b: BraceBolts, edge: float, t: float) -> None:
        add("bolt_", kb.bolt_spacing_checks(b.bolt, None, edge, t), "min_edge")

    def gusset(b: BraceBolts, lines: list[float], sides: list[float]) -> None:
        for edge in [x.edge(t) for t in lines] + sides:
            add("gusset_bolt_", kb.bolt_spacing_checks(b.bolt, None, edge, tg), "min_edge")

    if end.web is not None:
        part, g = end.web.section, end.web.gusset
        group(g, g.end, part.t)
        gusset(g, _lines(g), [x.side(t, g) for t in (_lines(g)[0], _lines(g)[-1])])
        for b in (g, end.web.brace):
            if isinstance(b, BraceBolts):
                cross(b, (part.width - (b.lines - 1) * b.gage) / 2, part.t)
        if isinstance(end.web.brace, BraceBolts):
            m = end.web.brace
            group(m, m.end, sec.tw)
            group(m, g.end, part.t)
    if end.flanges is not None:
        a, g, y = claw_angle(end.flanges), end.flanges.gusset, _claw_line(x.brace, end.flanges)
        group(g, g.end, a.t)
        cross(g, a.leg_gusset - g.gage_heel, a.t)
        gusset(g, [y, -y], [x.side(y, g), x.side(-y, g)])
        if isinstance(end.flanges.brace, BraceBolts):
            m = end.flanges.brace
            group(m, m.end, sec.t)
            group(m, g.end, a.t)
            cross(m, a.leg_flange - m.gage_heel, a.t)
            cross(m, sec.width / 2 - tg / 2 - m.gage_heel, sec.t)
            if x.brace.reinforcement is not None:
                r = x.brace.reinforcement
                group(m, m.end, r.thickness)
                cross(m, r.width / 2 - tg / 2 - m.gage_heel, r.thickness)
    return [_worst(r, x.pre + key) for key, r in found.items()]


def _brace_gap(x: _Context) -> CheckResult:
    """The end of the W stays off the gusset, which is in the plane of its web."""
    brace = x.brace
    f, poly, half = frame_of(brace, x.ec), gusset_polygon(brace, x.ec), flange_face(brace)
    start = joint_of(brace).s_start
    reach = [(u - f.wp[0]) * f.e[0] + (w - f.wp[1]) * f.e[1] for u, w in poly
             if abs((u - f.wp[0]) * f.n[0] + (w - f.wp[1]) * f.n[1]) <= half]
    reach += [start + _exit(poly, f.at(start, t), f.e) for t in (-half, 0.0, half)
              if _inside(poly, f.at(start, t))]
    c = Calc(Method.LRFD)
    gap = c.step("g_e", r"\text{end of the brace to the gusset}",
                 brace_end_position(brace) - max(reach, default=0.0), Kind.LENGTH, GEOMETRY)
    return c.result(x.pre + "brace_gap", GEOMETRY, CLEARANCE, gap, Kind.LENGTH)


def check_w_end(brace: Brace, P: float, ec: float, method: Method, combo: str, library: Library,
                steel: SteelGrade | None = None) -> list[CheckResult]:
    """Checks of the W-shape brace, its parts and the gusset at them, for the brace force
    ``P`` (tension positive). Called by :func:`.brace.check_brace_end`, which adds what is
    common to every brace."""
    end = _end(brace)
    x = _Context(brace, ec, method, combo, library, steel or steel_grade(brace.grade, library),
                 steel_grade(brace.gusset.grade, library))
    Pf = flange_share(brace) * P
    out = _tension_of_brace(x, P)
    out += reinforcement_checks(brace, P, method, combo, library, x.steel)
    out.append(_gusset_net(x, P))
    if end.web is not None:
        out += _web_checks(x, end.web, P - Pf)
    if end.flanges is not None:
        out += _claw_checks(x, end.flanges, Pf)
        out.append(_claw_strip(x, end.flanges, Pf))
    return [*out, *_spacing(x), _brace_gap(x)]
