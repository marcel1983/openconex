# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Shear tab on a plate embedded in a concrete wall or column (ACI 318-19 Chapter 17).

The beam hands over its reaction ``V`` at the bolts of the shear tab, at a distance ``a``
from the face of the concrete, and its axial force ``N``. The studs take the shear, the
torsion of a tab that is not centred and, with the concrete in compression, the moments
``V a`` and ``N e`` (:mod:`.plate`).

Placement tolerance: the plate may end up to ``tolerance_x`` and ``tolerance_y`` away from
its place, while the beam stays in line. Every check runs with the plate at the corners of
that rectangle and the worst result stays: the tab is welded off the centre of the plate and
the studs are nearer to one edge.

Concrete breakout in shear, for studs welded to a common plate (§17.7.2.1, R17.7.2.1): the
row farthest from the edge takes the whole force. Three cases:

* ``breakout_shear_edge``: toward the edge that the shear points to;
* ``breakout_shear_side``: parallel to each side edge, twice the strength;
* ``breakout_shear_couple``: the horizontal forces of the torsion, toward each side edge.

If the front rows would break out first with their share of the shear, only the farthest
row counts for the steel strength.

Not included: friction under the compressed area, prying of the plate, ASD for the concrete
(ACI 318 is a strength design method: the ASD combinations only check the shear tab) and
seismic design (§17.10).

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import pairwise

from openconex.connections.base_plate.pedestal import Bar, Section, flexural_strength
from openconex.connections.shear.check import (
    ShearConnection,
    ShearType,
    check_shear_connection,
)
from openconex.connections.shear.extended_single_plate import ExtendedSinglePlate
from openconex.connections.shear.single_plate import SinglePlate
from openconex.core.checks import CheckResult
from openconex.core.loads import Forces, LoadCombination, Method, combine
from openconex.kernel import anchors as ka
from openconex.kernel.anchors import Edges
from openconex.kernel.design import FLEXURE, Calc, Resistance
from openconex.units import Kind, to_internal

from .plate import Attachment, Distribution, EmbeddedPlate, stud_shear, stud_tension

__all__ = [
    "ConcreteMember",
    "EmbeddedConnection",
    "MemberBars",
    "MemberKind",
    "SeismicDemand",
    "SeismicScope",
    "ShearHairpins",
    "TensionBars",
    "check_anchorage",
    "check_embedded_envelope",
    "check_embedded_plate",
    "check_stud_forces",
    "embedded_detailing",
    "seismic_scope",
    "tab_mechanism",
]

ACI = "ACI 318-19"
SPEC = "AISC 360-22"
PCD = "ACI 349.2R-07, Example B1(b)"
BEARING = Resistance(0.65, 2.0)

Point = tuple[float, float]


def _inch(v: float) -> float:
    return to_internal(v, "in", Kind.LENGTH)


class MemberKind(StrEnum):
    WALL = "wall"
    COLUMN = "column"


@dataclass(frozen=True)
class MemberBars:
    """Vertical bars of the wall or column, equal on both faces, for its own bending."""

    diameter: float
    spacing: float
    axis: float
    """From the face of the concrete to the centre of the bars."""
    fy: float
    axial: float = 0.0
    """Factored axial force of the member, compression positive; in a wall, on the strip
    that works with the connection."""
    share: float = 1.0
    """Part of the moment of the connection that goes to the more loaded side (above or
    below): 0.5 for equal stiffness; 1.0 is the conservative end."""


@dataclass(frozen=True)
class ConcreteMember:
    kind: MemberKind
    fc: float
    thickness: float
    """In the direction of the studs, h_a."""
    edges: Edges = ka.NO_EDGES
    """From the centre of the plate, in its place, to each edge; None: far."""
    cover: float = _inch(1.5)
    """Specified cover for reinforcement (§20.5.1.3)."""
    cracked: bool = True
    lightweight: float = 1.0
    supplementary: bool = False
    """Supplementary reinforcement that ties the breakout: φ = 0.75 (Table 17.5.3)."""
    edge_factor: float | None = None
    """ψc,V of §17.7.2.5 with edge reinforcement (1.2 or 1.4); None: from ``cracked``."""
    corner_reinforcement: bool = False
    """Reinforcement at the corners, §17.7.2.2.2(c)."""
    bars: MemberBars | None = None
    """None: the bending of the member is not checked here."""

    def __post_init__(self) -> None:
        if self.kind is MemberKind.COLUMN and None in (self.edges.left, self.edges.right):
            raise ValueError("a column needs its left and right edges")


@dataclass(frozen=True)
class TensionBars:
    """Hairpins or stirrups along the studs that replace the breakout in tension."""

    diameter: float
    legs: int
    """Legs that work with each stud."""
    distance: float
    """From the stud to the leg, at most 0.5 h_ef (R17.5.2.1.1)."""
    cover: float
    """Clear cover at the face where the plate is."""
    straight: float
    """Straight length of the leg beyond the breakout surface."""
    fy: float
    spacing: float = 0.0
    side_cover: float = 0.0
    tied: bool = False
    in_core: bool = False


@dataclass(frozen=True)
class ShearHairpins:
    """Hairpins around the farthest studs that replace the breakout toward an edge."""

    diameter: float
    legs: int
    """All the legs parallel to the shear."""
    straight: float
    """Straight length of a leg beyond the breakout surface."""
    axis: float
    """Least of the cover to the centre of the bar and half its spacing."""
    fy: float


@dataclass(frozen=True)
class EmbeddedConnection:
    plate: EmbeddedPlate
    member: ConcreteMember
    tab: ShearConnection
    """Single plate, conventional or extended; ``support_t`` and ``support_Fu`` are those of
    the embedded plate."""
    tab_x: float = 0.0
    tab_y: float = 0.0
    """Middle of the tab from the centre of the plate, by design."""
    tolerance_x: float = _inch(1)
    tolerance_y: float = _inch(1)
    tension_bars: TensionBars | None = None
    hairpins: ShearHairpins | None = None
    projection: float | None = None
    """Strip around the tab that presses on the concrete; None: 2 t of the plate."""

    def __post_init__(self) -> None:
        if self.tab.type not in (ShearType.SINGLE_PLATE, ShearType.EXTENDED_SINGLE_PLATE):
            raise ValueError("the embedded plate takes a single plate, conventional or extended")
        if self.tolerance_x < 0 or self.tolerance_y < 0:
            raise ValueError("the placement tolerance cannot be negative")

    @property
    def element(self) -> SinglePlate | ExtendedSinglePlate:
        el = self.tab.element
        assert isinstance(el, SinglePlate | ExtendedSinglePlate)
        return el

    @property
    def lever(self) -> float:
        """From the face of the concrete to the centre of the bolts of the tab."""
        el = self.element
        if isinstance(el, ExtendedSinglePlate):
            return el.a + (el.lines - 1) * el.gage / 2
        return el.a

    @property
    def attachment(self) -> Attachment:
        return Attachment(self.element.thickness, self.element.length, self.tab_x, self.tab_y)


@dataclass(frozen=True)
class SeismicDemand:
    """Earthquake in a combination of a structure in SDC C to F (§17.10).

    The forces given to :func:`check_embedded_plate` are then those of §17.10.5.3(b), (c) or
    (d) and §17.10.6.3: what the attachment can deliver, or the earthquake times Ω0.
    """

    strength: Forces
    """The same combination with the earthquake at strength level."""
    quake: Forces
    """Part of the earthquake in ``strength``."""
    ductile: bool = False
    """§17.10.5.3(a): the studs yield before the concrete fails, so their tension is that of
    ``strength``; the shear has no such option."""
    yielding_tab: bool = False
    """The forces come from the yielding of the tab (:func:`tab_mechanism`): the tab itself is
    checked for ``strength``."""


@dataclass(frozen=True)
class SeismicScope:
    """What §17.10.5.1 and §17.10.6.1 ask from one combination."""

    tension: bool
    """More than 20 % of the tension of the studs comes from the earthquake."""
    shear: bool
    tension_share: float
    shear_share: float


SEISMIC_SHARE = 0.20


def seismic_scope(conn: EmbeddedConnection, s: SeismicDemand) -> SeismicScope:
    """Part of the tension and shear of the studs that comes from the earthquake, with the
    plate in its place. The tension is not linear with the load, so its part is the larger of
    what the earthquake adds and what it gives alone."""
    a = conn.attachment

    def pull(V: float, P: float) -> float:
        if not V and not P:
            return 0.0
        return stud_tension(conn.plate, a, conn.member.fc, -P, V * conn.lever - P * a.y,
                            -P * a.x, conn.projection).total

    all_, q = s.strength, s.quake
    total = pull(all_.V2, all_.P)
    alone = max(total - pull(all_.V2 - q.V2, all_.P - q.P), pull(q.V2, q.P), 0.0)
    t = min(alone / total, 1.0) if total > 0 else 0.0
    v = min(abs(q.V2 / all_.V2), 1.0) if all_.V2 else float(bool(q.V2))
    return SeismicScope(t > SEISMIC_SHARE, v > SEISMIC_SHARE, t, v)


def tab_mechanism(conn: EmbeddedConnection, forces: Forces, Ry: float,
                  hardening: float = 1.1) -> float:
    """How many times ``forces`` the shear tab can deliver before it yields in bending, shear
    or tension with its expected strength (§17.10.5.3(b), §17.10.6.3(a)); at least 1.

    Each mechanism alone is an upper bound: their interaction would only lower it.
    """
    el = conn.element
    area, fy = el.thickness * el.length, hardening * Ry * el.plate_Fy
    found = []
    if forces.V2:
        V = abs(forces.V2)
        found += [0.6 * fy * area / V, fy * area * el.length / 4 / (V * conn.lever)]
    if forces.P:
        found.append(fy * area / abs(forces.P))
    return max(min(found, default=1.0), 1.0)


def _named(r: CheckResult, key: str) -> CheckResult:
    return r.model_copy(update={"id": f"embedded_plate.{key}",
                                "text_id": f"check.embedded_plate.{key}"})


def _edges_of(studs: Sequence[Point], e: Edges) -> Edges:
    """Edges measured from the outer studs of a group."""
    xs, ys = zip(*studs, strict=True)
    return Edges(None if e.left is None else e.left + min(xs),
                 None if e.right is None else e.right - max(xs),
                 None if e.bottom is None else e.bottom + min(ys),
                 None if e.top is None else e.top - max(ys))


def _spans(studs: Sequence[Point]) -> tuple[float, float]:
    xs, ys = zip(*studs, strict=True)
    return max(xs) - min(xs), max(ys) - min(ys)


def _breakout_area(studs: Sequence[Point], hef: float, e: Edges) -> float:
    """A_Nc of any group: union of the squares of 3 h_ef around each stud, within the edges."""
    r = 1.5 * hef
    lo_x = -math.inf if e.left is None else -e.left
    hi_x = math.inf if e.right is None else e.right
    lo_y = -math.inf if e.bottom is None else -e.bottom
    hi_y = math.inf if e.top is None else e.top
    boxes = [(max(x - r, lo_x), min(x + r, hi_x), max(y - r, lo_y), min(y + r, hi_y))
             for x, y in studs]
    xs = sorted({v for b in boxes for v in b[:2]})
    area = 0.0
    for a, b in pairwise(xs):
        spans = sorted((y0, y1) for x0, x1, y0, y1 in boxes if x0 <= a and x1 >= b)
        top = -math.inf
        for y0, y1 in spans:
            area += (b - a) * max(y1 - max(y0, top), 0.0)
            top = max(top, y1)
    return area


@dataclass(frozen=True)
class _Case:
    """The connection with the plate moved (dx, dy) from its place."""

    plate: EmbeddedPlate
    member: ConcreteMember
    attachment: Attachment
    edges: Edges
    method: Method
    combo: str
    seismic: bool = False
    """Concrete strengths in tension times 0.75 (§17.10.5.4)."""

    @property
    def studs(self) -> tuple[Point, ...]:
        return self.plate.studs

    def breakout(self, group: Sequence[Point], demand: float,
                 ecc: Point = (0.0, 0.0), seismic: bool = False) -> CheckResult:
        m, hef = self.member, self.plate.hef
        edges, (sx, sy) = _edges_of(group, self.edges), _spans(group)
        area = _breakout_area(group, ka._effective_hef(hef, edges, sx, sy), self.edges)
        return ka.breakout_tension(
            hef, m.fc, demand, self.method, sx, sy, edges, ecc[0], m.cracked, m.lightweight,
            m.supplementary, seismic, self.combo, len(group), ecc[1], area)

    def breakout_shear(self, group: Sequence[Point], side: str, demand: float,
                       eccentricity: float = 0.0, parallel: bool = False) -> CheckResult:
        """Breakout of a ``group`` in one line toward (or along) the edge at ``side``."""
        m, p = self.member, self.plate
        near = _edges_of(group, self.edges)
        vertical = side in ("bottom", "top")
        ca2 = (near.left, near.right) if vertical else (near.bottom, near.top)
        ca1 = getattr(near, side)
        corner = min((c for c in ca2 if c is not None), default=math.inf) > 1.5 * p.hef
        welded = (p.thickness >= max(_inch(0.375), p.stud.diameter / 2) - 1e-6
                  and p.spacing >= _inch(2.5) - 1e-6 and (corner or m.corner_reinforcement))
        return ka.breakout_shear(
            p.stud.diameter, p.hef, ca1, m.fc, demand, self.method,
            _spans(group)[0 if vertical else 1], ca2, m.thickness, eccentricity, m.cracked,
            m.supplementary, m.lightweight, self.combo, len(group), welded, parallel,
            narrow=True, psi_c=m.edge_factor)


def _row(studs: Sequence[Point], side: str, far: bool) -> list[Point]:
    """Studs in the line nearest to an edge, or farthest from it."""
    i = 1 if side in ("bottom", "top") else 0
    away = 1.0 if side in ("bottom", "left") else -1.0
    values = [away * p[i] for p in studs]
    pick = max(values) if far else min(values)
    return [p for p, v in zip(studs, values, strict=True) if abs(v - pick) < 1.0]


def _tension(case: _Case, d: Distribution, bars: TensionBars | None) -> list[CheckResult]:
    p, m = case.plate, case.member
    pulled = [(s, t) for s, t in zip(case.studs, d.tension, strict=True) if t > 1e-6 * d.total]
    group = [s for s, _ in pulled]
    top = max(d.tension)
    stud, hef = p.stud, p.hef
    out = [
        ka.steel_tension(stud.diameter, stud.Fu, stud.Fy, top, case.method, case.combo,
                         stud=True),
        ka.pullout(stud.bearing_area, m.fc, top, case.method, m.cracked, case.seismic,
                   case.combo),
    ]
    if bars is None:
        n = len(group)
        ecc = [abs(sum(t * s[i] for s, t in pulled) / d.total - sum(s[i] for s in group) / n)
               for i in (0, 1)]
        out.append(case.breakout(group, d.total, (ecc[0], ecc[1]), case.seismic))
    else:
        area = bars.legs * math.pi * bars.diameter**2 / 4
        out += ka.anchor_reinforcement_design(
            top, bars.fy, area, bars.diameter, bars.cover, bars.distance, m.fc, hef,
            bars.straight, case.method, case.combo, spacing=bars.spacing,
            side_cover=bars.side_cover, tied=bars.tied, in_core=bars.in_core)
    blowouts = []
    force = dict(pulled)
    for side in ("left", "right", "bottom", "top"):
        if getattr(case.edges, side) is None:
            continue
        row = _row(group, side, far=False)
        near = _edges_of(row, case.edges)
        ca1 = getattr(near, side)
        i = 0 if side in ("bottom", "top") else 1
        sides = (near.left, near.right) if i == 0 else (near.bottom, near.top)
        blowouts.append(ka.side_face_blowout(
            ca1, stud.bearing_area, m.fc, max(force[s] for s in row), case.method, hef,
            min((c for c in sides if c is not None), default=None),
            lightweight=m.lightweight, seismic=case.seismic, combo=case.combo))
        # Neighbours closer than 6 c_a1 work together (§17.6.4.2).
        line = sorted(row, key=lambda s: s[i])
        if len(line) > 1 and max(b[i] - a[i] for a, b in pairwise(line)) < 6 * ca1:
            blowouts.append(ka.side_face_blowout(
                ca1, stud.bearing_area, m.fc, sum(force[s] for s in row), case.method, hef,
                spacing=line[-1][i] - line[0][i], lightweight=m.lightweight,
                seismic=case.seismic, combo=case.combo))
    if blowouts:
        out.append(max(blowouts, key=lambda r: (r.applicable, r.ratio)))
    return out


def _ductile(case: _Case, d: Distribution, bars: TensionBars | None) -> list[CheckResult]:
    """Studs that yield before the concrete fails, §17.10.5.3(a), with nominal strengths."""
    m, stud = case.member, case.plate.stud
    clause = f"{ACI} §17.10.5.3(a)"
    phi = {"anchor.concrete_breakout_tension": (
               r"N_{ua,g}/N_{cbg}", ka.CONCRETE_A if m.supplementary else ka.CONCRETE_B),
           "anchor.pullout": (r"N_{ua,i}/N_{pn}", ka.PULLOUT),
           "anchor.side_face_blowout": (r"N_{ua}/N_{sb}", ka.CONCRETE_B),
           "anchor.reinforcement": (r"N_{ua,i}/(A_s f_y)", ka.ANCHOR_REINFORCEMENT)}
    c = Calc(case.method, case.combo)
    worst = 0.0
    for r in _tension(replace(case, seismic=False), d, bars):
        if r.id in phi and r.applicable:
            symbol, factor = phi[r.id]
            worst = max(worst, c.step(symbol, "", r.ratio * factor.phi, clause=clause))
    top = max(d.tension)
    nsa = 1.2 * stud.area * ka.futa(stud.Fu, stud.Fy)
    steel = c.step(r"N_{ua,i}/(1.2 N_{sa})", "", top / nsa, clause=clause,
                   N_ua=(top, Kind.FORCE), N_sa=(nsa / 1.2, Kind.FORCE))
    out = [c.result("anchor.ductile_steel", clause, worst, steel, Kind.DIMENSIONLESS)]
    clause = f"{ACI} §17.10.5.3(a)(iii)"
    c = Calc(case.method, case.combo)
    need = c.step("l_{min}", "8 d_a", 8 * stud.diameter, Kind.LENGTH, clause)
    out.append(_named(c.result("stretch_length", clause, need,
                               stud.length - stud.head_thickness, Kind.LENGTH),
                      "stretch_length"))
    return out


def _shear(case: _Case, V: float, x: float,
           hairpins: ShearHairpins | None,
           forces: Sequence[Point] | None = None) -> list[CheckResult]:
    """``forces``: shear of each stud; None: equal shares plus the torsion."""
    p, m, stud = case.plate, case.member, case.plate.stud
    studs = case.studs
    forces = stud_shear(studs, V, x) if forces is None else forces
    offset = abs(x - sum(s[0] for s in studs) / len(studs))
    out: list[CheckResult] = []
    steel = max(math.hypot(*f) for f in forces)
    ahead = "bottom" if V > 0 else "top"
    if getattr(case.edges, ahead) is not None:
        rear, front = _row(studs, ahead, far=True), _row(studs, ahead, far=False)
        if hairpins is None:
            r = case.breakout_shear(rear, ahead, abs(V), offset)
            out.append(_named(r, "breakout_shear_edge"))
        else:
            area = hairpins.legs * math.pi * hairpins.diameter**2 / 4
            out += ka.shear_reinforcement(abs(V), hairpins.fy, area, hairpins.diameter,
                                          hairpins.straight, hairpins.axis, m.fc,
                                          case.method, case.combo)
        share = abs(V) * len(front) / len(studs)
        if _spans(studs)[1] > 0 and case.breakout_shear(front, ahead, share, offset).ratio > 1:
            steel = max(math.hypot(*f) for f in stud_shear(rear, V, x))
    out.append(ka.steel_shear(stud.diameter, stud.Fu, stud.Fy, steel, case.method,
                              combo=case.combo, stud=True))
    beside, couple = [], []
    for side, sign in (("left", -1), ("right", 1)):
        if getattr(case.edges, side) is None:
            continue
        beside.append(case.breakout_shear(_row(studs, side, far=True), side, abs(V),
                                          parallel=True))
        pushed = [(s, sign * f[0]) for s, f in zip(studs, forces, strict=True)
                  if sign * f[0] > 1e-6 * abs(V)]
        if pushed:
            couple.append(case.breakout_shear(_row([s for s, _ in pushed], side, far=True),
                                              side, sum(f for _, f in pushed)))
    for key, found in (("breakout_shear_side", beside), ("breakout_shear_couple", couple)):
        if found:
            out.append(_named(max(found, key=lambda r: r.ratio), key))
    full = case.breakout(studs, 0.0, (offset, 0.0))
    nominal = [s.value for s in full.steps if s.symbol == "N_{cbg}"][-1]
    out.append(ka.pryout(nominal, p.hef, abs(V), case.method, case.combo))
    return out


def _interaction(case: _Case, tension: list[CheckResult],
                 shear: list[CheckResult]) -> CheckResult:
    def worst(rs: list[CheckResult]) -> float:
        return max((r.ratio for r in rs if r.applicable and r.kind is Kind.FORCE), default=0.0)

    return ka.tension_shear_interaction(worst(tension), 1.0, worst(shear), 1.0, case.method,
                                        case.combo)


def _bearing(case: _Case, d: Distribution) -> list[CheckResult]:
    """Concrete under the compressed area, and the plate as a cantilever over it."""
    p, m = case.plate, case.member
    x0, x1, y0, y1 = d.region
    cx, cy = d.centre
    clause = f"{ACI} §22.8.3.2"
    c = Calc(case.method, case.combo)
    c.step("C", "", d.compression, Kind.FORCE, f"{ACI} §R17.2.1")
    half_x = min(cx - x0, x1 - cx)
    half_y = min(cy - y0, y1 - cy)
    a1 = c.step("A_1", r"4 x_C y_C\ \mathrm{(area\ centred\ on\ C)}", 4 * half_x * half_y,
                Kind.AREA, clause)
    e = case.edges
    free = [edge + at - half for edge, at, half in (
        (e.left, cx, half_x), (e.right, -cx, half_x), (e.bottom, cy, half_y),
        (e.top, -cy, half_y)) if edge is not None]
    reach = max(min(free, default=math.inf), 0.0)
    reach = min(reach, 2 * m.thickness)
    ratio = math.sqrt((half_x + reach) * (half_y + reach) / (half_x * half_y))
    k = c.step(r"\sqrt{A_2/A_1}", r"\le 2", min(ratio, 2.0), clause=clause)
    fc = min(m.fc, to_internal(10_000, "psi", Kind.STRESS))
    bn = c.step("B_n", r"0.85 f'_c A_1 \sqrt{A_2/A_1}", 0.85 * fc * a1 * k, Kind.FORCE, clause)
    out = [_named(c.result("bearing", clause, d.compression,
                           c.available(bn, BEARING, Kind.FORCE, clause, "B_n"), Kind.FORCE),
                  "bearing")]
    clause = f"{SPEC} §F11"
    c = Calc(case.method, case.combo)
    a = case.attachment
    lever = c.step("c", r"\le 2t", max(a.x - a.width / 2 - x0, x1 - a.x - a.width / 2,
                                       a.y - a.height / 2 - y0, y1 - a.y - a.height / 2, 0.0),
                   Kind.LENGTH, clause)
    mu = c.step("m_u", r"\frac{C}{A_1}\frac{c^2}{2}", d.compression / a1 * lever**2 / 2,
                Kind.FORCE, clause)
    mn = c.step("m_n", r"\frac{F_y t^2}{4}", p.Fy * p.thickness**2 / 4, Kind.FORCE, clause)
    out.append(_named(c.result("plate_bearing_bending", clause, mu,
                               c.available(mn, FLEXURE, Kind.FORCE, clause, "m_n"),
                               Kind.FORCE), "plate_bearing_bending"))
    return out


def _plate_width(p: EmbeddedPlate, a: Attachment, s: Point) -> tuple[float, float]:
    """(lever, effective width) of the plate between a stud and the attachment."""
    gx, gy = a.gap(s)
    w = math.hypot(gx, gy)
    if gx > 0 and gy > 0:
        # Line through the corner of the attachment, square to the lever: it reaches ``w``
        # outward and, inward, the middle of the attachment (ACI 349.2R-07: no more than 4t).
        inner = min(w, max(a.width / 2 * w / gy, a.height / 2 * w / gx))
        return w, min(w + inner, 4 * p.thickness)
    # Straight across: 45° each way, up to half the way to the next stud or the plate edge.
    i = 1 if gx > 0 else 0
    half = (p.width, p.height)[i] / 2
    j = 1 - i
    line = [q[i] for q in p.studs if abs(q[j] - s[j]) < 1.0]
    after = min((v - s[i] for v in line if v > s[i] + 1.0), default=None)
    before = min((s[i] - v for v in line if v < s[i] - 1.0), default=None)
    up = min(w, half - s[i] if after is None else after / 2)
    down = min(w, half + s[i] if before is None else before / 2)
    return w, up + down


def _plate_bending(case: _Case, d: Distribution) -> CheckResult | None:
    """Bending of the plate between the most demanding stud in tension and the tab."""
    p = case.plate
    found = []
    clause = f"{SPEC} §F11; {PCD}"
    for s, t in zip(case.studs, d.tension, strict=True):
        w, b = _plate_width(p, case.attachment, s)
        if t <= 0 or w <= 0:
            continue
        c = Calc(case.method, case.combo)
        lever = c.step("w", "", w, Kind.LENGTH, clause)
        mu = c.step("M_u", "T w", t * lever, Kind.MOMENT, clause, T=(t, Kind.FORCE))
        be = c.step("b_e", r"\le 2w", b, Kind.LENGTH, clause)
        mn = c.step("M_n", r"F_y \frac{b_e t^2}{4}", p.Fy * be * p.thickness**2 / 4,
                    Kind.MOMENT, clause, t=(p.thickness, Kind.THICKNESS))
        found.append(_named(c.result(
            "plate_bending", clause, mu,
            c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT),
            "plate_bending"))
    return max(found, key=lambda r: r.ratio, default=None)


def check_anchorage(plate: EmbeddedPlate, member: ConcreteMember, attachment: Attachment,
                    V: float, N: float = 0.0, Mx: float = 0.0, My: float = 0.0, *,
                    edges: Edges | None = None, tension_bars: TensionBars | None = None,
                    hairpins: ShearHairpins | None = None, projection: float | None = None,
                    method: Method = Method.LRFD, combo: str = "", seismic: bool = False,
                    ductile: bool = False) -> list[CheckResult]:
    """Studs, concrete and embedded plate for the forces at the ``attachment``: ``V`` down,
    ``N`` away from the concrete, and the moments (tension at the top and on the right).

    ``seismic`` lowers the concrete strengths in tension (§17.10.5.4); ``ductile`` adds the
    conditions of §17.10.5.3(a).
    """
    case = _Case(plate, member, attachment, member.edges if edges is None else edges, method,
                 combo, seismic)
    for side in ("left", "right", "bottom", "top"):
        near = getattr(_edges_of(plate.studs, case.edges), side)
        if near is not None and near <= 0:
            raise ValueError("there are studs outside the concrete")
    d = stud_tension(plate, attachment, member.fc, N, Mx + N * attachment.y,
                     My + N * attachment.x, projection)
    out: list[CheckResult] = []
    tension = _tension(case, d, tension_bars) if d.total > 0 else []
    shear = _shear(case, V, attachment.x, hairpins) if V else []
    out += tension + shear
    if tension and shear:
        out.append(_interaction(case, tension, shear))
    if tension and ductile:
        out += _ductile(case, d, tension_bars)
    if d.compression > 0:
        out += _bearing(case, d)
    bending = _plate_bending(case, d)
    if bending is not None:
        out.append(bending)
    return out


def check_stud_forces(plate: EmbeddedPlate, member: ConcreteMember, tension: Sequence[float],
                      shear: Sequence[Point], *, edges: Edges | None = None,
                      tension_bars: TensionBars | None = None,
                      hairpins: ShearHairpins | None = None, method: Method = Method.LRFD,
                      combo: str = "", seismic: bool = False,
                      ductile: bool = False) -> list[CheckResult]:
    """Studs and concrete for stud forces that come from another analysis (a finite element
    model): the ``tension`` of each stud (negative counts as zero) and its ``shear`` (to the
    right, up) as the force of the plate on the stud. ``seismic`` and ``ductile`` as in
    :func:`check_anchorage`."""
    if len(tension) != len(plate.studs) or len(shear) != len(plate.studs):
        raise ValueError("one tension and one shear for each stud")
    case = _Case(plate, member, Attachment(1.0, 1.0), member.edges if edges is None else edges,
                 method, combo, seismic)
    pull = tuple(max(t, 0.0) for t in tension)
    down = -sum(v for _, v in shear)
    n = len(plate.studs)
    cx, cy = (sum(s[i] for s in plate.studs) / n for i in (0, 1))
    twist = sum((x - cx) * vy - (y - cy) * vx
                for (x, y), (vx, vy) in zip(plate.studs, shear, strict=True))
    out: list[CheckResult] = []
    if sum(pull) > 0:
        d = Distribution(pull, 0.0, (0.0, 0.0), (0.0, 0.0, 0.0, 0.0))
        out += _tension(case, d, tension_bars)
    pulled = bool(out)
    yielding = _ductile(case, d, tension_bars) if pulled and ductile else []
    pushed: list[CheckResult] = []
    if down:
        # A down force V at x from the centre twists the group by -V x.
        pushed = _shear(case, down, cx - twist / down, hairpins, shear)
    out += pushed
    if pulled and pushed:
        out.append(_interaction(case, out[:-len(pushed)], pushed))
    return out + yielding


def _member_flexure(conn: EmbeddedConnection, V: float, combo: str) -> CheckResult:
    """Bending of the wall or column under the moment of the beam about its axis."""
    m = conn.member
    assert m.bars is not None
    b = m.bars
    clause = f"{ACI} §22.2-§22.4"
    c = Calc(Method.LRFD, combo)
    total = c.step(r"\Delta M", r"V\left(a + \frac{h}{2}\right)",
                   abs(V) * (conn.lever + m.thickness / 2), Kind.MOMENT, clause,
                   a=(conn.lever, Kind.LENGTH), h=(m.thickness, Kind.LENGTH))
    mu = c.step("M_u", r"\alpha \Delta M", b.share * total, Kind.MOMENT, clause,
                alpha=(b.share, Kind.DIMENSIONLESS))
    e, half = m.edges, conn.plate.width / 2
    sides = [math.inf if v is None else v for v in (e.left, e.right)]
    if m.kind is MemberKind.WALL:
        sides = [min(v, half + m.thickness) for v in sides]
        width = c.step("b", r"B + 2h", sum(sides), Kind.LENGTH, clause)
    else:
        width = c.step("b", "", sum(sides), Kind.LENGTH, clause)
    n = max(math.floor(width / b.spacing), 2)
    area = n * math.pi * b.diameter**2 / 4
    u = m.thickness / 2 - b.axis
    section = Section("rectangular", m.thickness, width, (Bar(u, area), Bar(-u, area)))
    phi_mn, _, _ = flexural_strength(section, b.axial, m.fc, b.fy)
    c.step("P_u", "", b.axial, Kind.FORCE, clause)
    cap = c.step(r"\phi M_n", r"\mathrm{strain\ compatibility\ at\ } P_u", phi_mn, Kind.MOMENT,
                 clause, n=(n, Kind.DIMENSIONLESS))
    return _named(c.result("member_flexure", clause, mu, cap, Kind.MOMENT), "member_flexure")


def embedded_detailing(conn: EmbeddedConnection, method: Method = Method.LRFD,
                       combo: str = "") -> list[CheckResult]:
    """Dimensions that do not depend on the loads."""
    p, m, stud = conn.plate, conn.member, conn.plate.stud
    out: list[CheckResult] = []

    def limit(key: str, clause: str, symbol: str, expression: str, need: float,
              have: float) -> None:
        c = Calc(method, combo)
        c.step(symbol, expression, need, Kind.LENGTH, clause)
        out.append(_named(c.result(key, clause, need, max(have, 0.0), Kind.LENGTH), key))

    limit("stud_spacing", f"{ACI} Table 17.9.2(a)", "s_{min}", "4 d_a", 4 * stud.diameter,
          p.spacing)
    limit("stud_diameter", f"{SPEC} §I8.1", "d", r"\le 2.5 t", stud.diameter,
          2.5 * p.thickness)
    limit("stud_back_cover", f"{ACI} §20.5.1.3", "h_{min}", r"t + L + c_c",
          p.thickness + stud.length + m.cover, m.thickness)
    tx, ty = conn.tolerance_x, conn.tolerance_y
    e = _edges_of(p.studs, m.edges)
    clear = [v - t for v, t in ((e.left, tx), (e.right, tx), (e.bottom, ty), (e.top, ty))
             if v is not None]
    if clear:
        limit("stud_side_cover", f"{ACI} Table 17.9.2(a), §20.5.1.3", "c_{min}",
              r"c_c + d_h/2", m.cover + stud.head_diameter / 2, min(clear))
    a = conn.attachment
    limit("tab_on_plate", "OpenConex (geometry)", "h_{min}", r"l_p + 2w + 2(|y| + tol_y)",
          a.height + 2 * (conn.element.weld + abs(a.y) + ty), p.height)
    if conn.tension_bars is not None:
        limit("reinforcement_distance", f"{ACI} §R17.5.2.1.1", "g", r"\le 0.5 h_{ef}",
              conn.tension_bars.distance, 0.5 * p.hef)
    return out


def check_embedded_plate(conn: EmbeddedConnection, forces: Forces, method: Method = Method.LRFD,
                         combo: str = "",
                         seismic: SeismicDemand | None = None) -> list[CheckResult]:
    """Everything for one combination: ``V2`` down and ``P`` compression positive.

    The shear tab is checked with either method; studs, concrete, embedded plate and member,
    only with LRFD.

    With ``seismic``, the studs take ``forces`` in tension and in shear, each one only when
    the earthquake gives more than 20 % of it; otherwise, those of ``seismic.strength``.
    """
    p = conn.plate
    el = replace(conn.element, support_t=p.thickness, support_Fu=p.Fu)
    tab = seismic.strength if seismic and seismic.yielding_tab else forces
    out = check_shear_connection(replace(conn.tab, element=el), tab, method, combo)
    out += embedded_detailing(conn, method, combo)
    scope = seismic_scope(conn, seismic) if seismic else None
    pull = push = forces
    if seismic and scope:
        if not scope.tension or seismic.ductile:
            pull = seismic.strength
        if not scope.shear:
            push = seismic.strength
    reduced = scope is not None and scope.tension
    V, N = push.V2, -pull.P
    if not V and not N:
        return out
    if method is not Method.LRFD:
        clause = f"{ACI} Chapter 17 (strength design: LRFD combinations only)"
        r = Calc(method, combo).result("anchor.concrete_asd", clause, max(abs(V), abs(N)), 0.0,
                                       Kind.FORCE, applicable=False)
        return [*out, r]
    e, a = conn.member.edges, conn.attachment
    worst: dict[str, CheckResult] = {}
    shifts = {(sx * conn.tolerance_x, sy * conn.tolerance_y) for sx in (-1, 1)
              for sy in (-1, 1)}
    for dx, dy in sorted(shifts):
        moved = Edges(None if e.left is None else e.left + dx,
                      None if e.right is None else e.right - dx,
                      None if e.bottom is None else e.bottom + dy,
                      None if e.top is None else e.top - dy)
        for r in check_anchorage(p, conn.member, replace(a, x=a.x - dx, y=a.y - dy), V, N,
                                 pull.V2 * conn.lever, edges=moved,
                                 tension_bars=conn.tension_bars, hairpins=conn.hairpins,
                                 projection=conn.projection, method=method, combo=combo,
                                 seismic=reduced, ductile=bool(
                                     seismic and seismic.ductile and reduced)):
            old = worst.get(r.id)
            if old is None or (r.applicable, r.ratio) > (old.applicable, old.ratio):
                worst[r.id] = r
    out += worst.values()
    if conn.member.bars is not None and V:
        out.append(_member_flexure(conn, seismic.strength.V2 if seismic else V, combo))
    return out


def check_embedded_envelope(conn: EmbeddedConnection, combinations: Iterable[LoadCombination],
                            case_forces: Mapping[str, Forces]) -> list[CheckResult]:
    """Every combination."""
    out: list[CheckResult] = []
    for combo in combinations:
        out += check_embedded_plate(conn, combine(combo, case_forces), combo.method, combo.name)
    return out
