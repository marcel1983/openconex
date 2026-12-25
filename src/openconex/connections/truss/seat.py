# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Support (heel) joint of a truss on a seat, with a gusset plate.

The chord ends over the seat, on the left, and goes on to the right. The members and the
gusset are those of :mod:`.gusset_joint`, in its axes: ``u`` along the chord, to the right,
and ``w`` across it, from the edge of the gusset towards the members. The seat is on the
face of the chord away from the gusset (bottom chord bearing) or, with ``gusset_side``, on
the same face beyond the gusset (truss hung from its top chord).

Below there is steel, the cap plate of a W or HSS column (:class:`SeatColumn`) or the flange
of a W beam (:class:`SeatBeam`), or concrete (:class:`SeatConcrete`).

Forces. The axial forces of the members and of the chord are given; the reaction R
(compression positive) and the horizontal force H come from the equilibrium of the joint. The
reaction acts at the middle of the seat, and with the eccentricity of the members it leaves
the moment

    M = R s + H a + (moment of the members about the node),

with s along the chord from the node to the seat and a from the axis of the chord to the
seat. The chord takes all of it unless ``member_shares`` gives a part to the members. The
seat takes no moment.

Fixed seats pass H through the bolts or anchors. Sliding seats (:class:`Slide`) pass it by
friction only: the joint fails when H exceeds μR, and μR is used where it is larger than H.

Checks: the members, the gusset and the chord as in :mod:`.gusset_joint`; the vertical legs,
stem or side walls of the chord over the seat (§J10.2, §J10.3 and §J10.5, by analogy), with
or without stiffeners (§J10.8); the strip of the gusset above them (§J4.4); the weld or bolts
of the gusset near the seat; the chord between the gusset and the seat; the plate; bolts and
anchors, with uplift; and the steel or the concrete below. The reaction of the seat is
carried by the parts of the chord alone: the edge of the gusset is not counted.

Not covered: forces across the truss, a seat that is not parallel to the chord, and the
design of the column, the beam or the pedestal as members.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from openconex.connections.base_plate.plate import bearing_stress
from openconex.connections.beam_on_column.support import (
    BeamAtColumn,
    BeamOnColumn,
    ColumnTopForces,
    _column_wall,
    _column_weld,
    _face,
    _faces,
    _Load,
)
from openconex.connections.bracing.brace import (
    CLEARANCE,
    GEOMETRY,
    MANUAL,
    BraceKind,
    BraceSection,
    Point,
    steel_grade,
)
from openconex.connections.bracing.chevron import _middle, _mirror
from openconex.connections.bracing.corner import _outline
from openconex.connections.column_on_beam.support import BasePlate, ColumnSection, ColumnWeld
from openconex.connections.truss import gusset_joint as gj
from openconex.connections.truss.gusset_joint import (
    AngleChord,
    ChordForces,
    GussetJoint,
    GussetJointForces,
    HSSChord,
    TeeChord,
    check_gusset_joint,
    gusset_joint_detailing,
    gusset_outline,
    open_section,
    open_shear,
    placed_members,
)
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL, ELECTRODES
from openconex.core.model import BoltSpec, IShape
from openconex.kernel import anchors, local
from openconex.kernel import bolts as kb
from openconex.kernel import elements as ke
from openconex.kernel import welds as kw
from openconex.kernel.design import (
    FLEXURE,
    SPEC,
    TENSION_YIELD,
    WELD,
    Calc,
    Resistance,
)
from openconex.kernel.hss_section import section_interaction, tube_section
from openconex.kernel.prying import prying_tension
from openconex.units import Kind

__all__ = [
    "Reaction", "SeatBeam", "SeatBolts", "SeatColumn", "SeatConcrete", "SeatForces",
    "SeatPlate", "SeatStiffeners", "Slide", "TrussSeat", "check_truss_seat",
    "check_truss_seat_envelope", "seat_joint_forces", "seat_reaction", "truss_seat_detailing",
]

PREFIX = "truss_seat"
STATICS = "Statics"
YIELDING = Resistance(1.00, 1.50)
CRIPPLING = Resistance(0.75, 2.00)
BUCKLING = Resistance(0.90, 1.67)
BEARING = Resistance(0.75, 2.00)
J8 = Resistance(0.65, 2.31)
ANCHOR_IDS = ("steel_tension", "concrete_breakout_tension", "pullout", "side_face_blowout")
D = Kind.DIMENSIONLESS


# ---------------------------------------------------------------- data

@dataclass(frozen=True)
class SeatPlate:
    """Plate shop-welded to the chord, between it and the support."""

    thickness: float
    width: float
    """Across the truss. Its length is that of the seat."""
    weld: float
    """Two fillets along the chord."""
    grade: str = "ASTM A36"


@dataclass(frozen=True)
class SeatBolts:
    """Bolts or anchors: ``rows`` along the chord at ``spacing``, centred on the seat, two in
    each row, ``gage`` apart."""

    bolt: BoltSpec
    gage: float
    rows: int = 1
    spacing: float = 0.0

    def __post_init__(self) -> None:
        if self.rows < 1 or (self.rows > 1 and self.spacing <= 0):
            raise ValueError("the bolts of the seat need their spacing")

    @property
    def count(self) -> int:
        return 2 * self.rows

    @property
    def run(self) -> float:
        return (self.rows - 1) * self.spacing


@dataclass(frozen=True)
class Slide:
    """Seat that slides along the chord, with slotted holes in it or in its plate."""

    slot: float
    """Whole length of the slots."""
    movement: float
    """Expected to each side."""
    friction: float = 0.2
    """μ of the surfaces that slide."""


@dataclass(frozen=True)
class SeatStiffeners:
    """A pair of stiffeners at the middle of the seat, one on each side of the gusset, welded
    to it and to the vertical legs or stem, and fitted to the outstanding legs or flange."""

    thickness: float
    width: float
    """Of each one, from the face of the gusset."""
    length: float
    """Of the welds to the gusset."""
    weld: float
    grade: str = "ASTM A36"
    clip: float = 0.0


@dataclass(frozen=True)
class SeatColumn:
    """Cap plate on a W or HSS column, centred under the seat."""

    column: ColumnSection
    cap: BasePlate
    weld: ColumnWeld


@dataclass(frozen=True)
class SeatBeam:
    """Flange of a W beam, centred under the seat."""

    beam: IShape
    parallel: bool = False
    """The beam runs along the truss."""
    near_end: bool = False
    """The beam ends next to the seat (Eq. J10-3 and J10-5)."""
    stiffened: bool = False
    """Bearing stiffeners in the beam, designed apart: its web is not checked."""


@dataclass(frozen=True)
class SeatConcrete:
    """Concrete, with cast-in headed anchors when the seat has bolts."""

    fc: float
    area_ratio: float = 1.0
    """A_2/A_1 of §J8."""
    hef: float = 0.0
    """Embedment of the anchors."""
    edges: anchors.Edges = field(default_factory=anchors.Edges)
    """From the outermost anchors to the edges: ``bottom`` and ``top`` along the chord, at its
    end and the other way, ``left`` and ``right`` across it; None: far."""
    depth: float | None = None
    """Thickness of the concrete; None: deep."""
    cracked: bool = True
    grout: bool = False
    """The shear crosses a grout pad (§17.7.1.2.1)."""
    cover: float = 38.0


Support = SeatColumn | SeatBeam | SeatConcrete


@dataclass(frozen=True)
class TrussSeat:
    joint: GussetJoint
    length: float
    """Of the seat along the chord."""
    support: Support
    end: float
    """From the node to the end of the chord, to the left (negative to the right)."""
    offset: float = 0.0
    """From the node to the middle of the seat, positive to the right."""
    plate: SeatPlate | None = None
    bolts: SeatBolts | None = None
    slide: Slide | None = None
    stiffeners: SeatStiffeners | None = None
    gusset_side: bool = False
    k: float = 1.2
    """Effective length factor of the strip of the gusset over the seat."""
    member_shares: Mapping[str, float] = field(default_factory=dict)
    """Fraction of the moment of the reaction that goes to each member, by side; the chord
    takes the rest."""

    def __post_init__(self) -> None:
        if self.length <= 0:
            raise ValueError("the seat needs its length")
        if self.plate is None and (self.gusset_side or isinstance(self.joint.chord, HSSChord)):
            raise ValueError("this seat needs a plate welded to the chord")
        if self.plate is None and self.bolts is None and self.slide is None:
            raise ValueError("the seat needs bolts")
        if self.offset - self.length / 2 < -self.end - 1e-6:
            raise ValueError("the seat goes beyond the end of the chord")
        if self.gusset_side and self.offset + self.length / 2 > -self.joint.left_edge:
            raise ValueError("a seat on the side of the gusset must end before it")
        if self.gusset_side and self.stiffeners is not None:
            raise ValueError("the stiffeners go over a seat away from the gusset")
        if set(self.member_shares) - set(self.joint.members):
            raise ValueError("a member that takes moment is not in the joint")
        if any(v < 0 for v in self.member_shares.values()) or self.chord_share < 0:
            raise ValueError("the shares of the moment must be between 0 and 1")
        if self.slide is not None and self.bolts is not None \
                and self.slide.slot < self.bolts.bolt.diameter:
            raise ValueError("the slot is shorter than the bolt")
        if isinstance(self.support, SeatConcrete) and self.bolts is not None \
                and self.support.hef <= 0:
            raise ValueError("the anchors need their embedment")

    @property
    def chord_share(self) -> float:
        return 1.0 - sum(self.member_shares.values())

    @property
    def plate_t(self) -> float:
        return self.plate.thickness if self.plate is not None else 0.0

    @property
    def level(self) -> float:
        """Ordinate w of the surface of the support."""
        return self.plate_t if self.gusset_side else -_shape(self.joint).depth - self.plate_t

    @property
    def through_plate(self) -> bool:
        """The bolts go through the plate outside the chord."""
        b = self.bolts
        s = _shape(self.joint)
        return b is not None and (self.gusset_side or s.closed or b.gage / 2 > s.half)


@dataclass(frozen=True)
class SeatForces:
    """Axial forces of one combination, tension positive."""

    left: float = 0.0
    middle: float = 0.0
    right: float = 0.0
    chord: float = 0.0
    chord_shear: float = 0.0
    """Of the chord on the right, with the sign of :class:`.ChordForces`."""

    def of(self, side: str) -> float:
        return getattr(self, side)


@dataclass(frozen=True)
class Reaction:
    """What the support gives to the truss."""

    R: float
    """Compression positive."""
    H: float
    """Along the chord, positive to the right, on the truss."""
    M: float
    """Moment that the reaction and the axes leave to the chord and the members, with the
    sign of :class:`.ChordForces`."""
    friction: float
    """μR of a sliding seat."""


@dataclass(frozen=True)
class _Shape:
    """The chord as a section that carries a force across it."""

    depth: float
    half: float
    """Half of the width on the seat."""
    webs: int
    tw: float
    tf: float
    """Of the outstanding legs, flange or face."""
    k: float
    """From the seat to the end of the fillet in the web."""
    back: float
    """From the plane of the truss to the outer face of the web."""
    k1: float
    """From the plane of the truss to where the bending of the seat starts."""
    Fy: float
    Fu: float
    closed: bool


def _shape(joint: GussetJoint) -> _Shape:
    c, tg = joint.chord, joint.thickness
    if isinstance(c, HSSChord):
        s = c.shape
        return _Shape(s.d, s.bf / 2, 2, s.t, s.t, 1.5 * s.t, s.bf / 2, 0.95 * s.bf / 2,
                      s.material.Fy, s.material.Fu, True)
    steel = steel_grade(c.grade, joint.library)
    if isinstance(c, AngleChord):
        out = c._shape["d"] + c._shape["b"] - c.leg
        k = c._shape["kdes"]
        return _Shape(c.leg, tg / 2 + out, 2, c.t, c.t, k, tg / 2 + c.t, tg / 2 + k,
                      steel.Fy, steel.Fu, False)
    k = c._shape["kdes"]
    return _Shape(c.d, c.bf / 2, 1, c.tw, c.tf, k, c.tw / 2, k, steel.Fy, steel.Fu, False)


# ---------------------------------------------------------------- forces

def seat_reaction(seat: TrussSeat, f: SeatForces) -> Reaction:
    """Reaction by equilibrium. In a sliding seat the moment takes the larger of H and the
    friction, in the direction that adds."""
    j = seat.joint
    node = (0.0, -j.chord.e)
    given = GussetJointForces(f.left, f.middle, f.right)
    h, w, m = gj._sum(j, given, j.members, node)
    H = -(h + f.chord)
    W = -(w - f.chord_shear)
    up = -1.0 if seat.gusset_side else 1.0
    R = up * W
    friction = seat.slide.friction * max(R, 0.0) if seat.slide is not None else 0.0
    # moment of the members and of the reaction about the node, counter-clockwise
    base, arm = m + seat.offset * W, seat.level - node[1]
    largest = max(abs(H), friction)
    M = max((base - arm * x for x in ([H] if seat.slide is None else [largest, -largest])),
            key=abs)
    return Reaction(R, H, -M, friction)


def seat_joint_forces(seat: TrussSeat, f: SeatForces) -> GussetJointForces:
    """The joint of :mod:`.gusset_joint`, with the reaction as a load at the node and its
    moment in the chord on the right."""
    r = seat_reaction(seat, f)
    up = -1.0 if seat.gusset_side else 1.0
    return GussetJointForces(f.left, f.middle, f.right, ChordForces(), r.M * seat.chord_share,
                             up * r.R, r.H)


# ---------------------------------------------------------------- helpers

def _own(r: CheckResult, key: str, part: str = "") -> CheckResult:
    check_id = f"{PREFIX}.{part}.{key}" if part else f"{PREFIX}.{key}"
    return r.model_copy(update={"id": check_id, "text_id": f"check.{PREFIX}.{key}"})


def _off(r: CheckResult) -> CheckResult:
    return r.model_copy(update={"applicable": False})


def _flag(key: str, need: float, have: float, symbols: tuple[str, str],
          clause: str = GEOMETRY) -> CheckResult:
    return _own(gj._flag(key, need, have, symbols, clause), key)


def _reaction_steps(seat: TrussSeat, r: Reaction, method: Method, combo: str) -> Calc:
    c = Calc(method, combo)
    c.step("R", r"\text{equilibrium across the chord}", r.R, Kind.FORCE, STATICS)
    c.step("H", r"\text{equilibrium along the chord}", r.H, Kind.FORCE, STATICS)
    c.step("M", r"R s + H a + \sum P e", r.M, Kind.MOMENT, STATICS,
           s=(seat.offset, Kind.LENGTH))
    return c


# ---------------------------------------------------------------- chord on the seat

def _bearing(seat: TrussSeat) -> tuple[float, float]:
    """Length of the seat that is stiff along the chord, and of the support across it."""
    s, sup = _shape(seat.joint), seat.support
    across = min(2 * s.back + 5 * (s.tf + seat.plate_t), 2 * s.half + 5 * seat.plate_t)
    if isinstance(sup, SeatColumn):
        return min(seat.length, sup.column.length + 5 * sup.cap.thickness), across
    if isinstance(sup, SeatBeam) and not sup.parallel:
        b = sup.beam
        return min(seat.length, b.tw + 2 * b.k_des + 5 * seat.plate_t), across
    return seat.length, across


def _web_checks(seat: TrussSeat, R: float, method: Method, combo: str) -> list[CheckResult]:
    """Vertical legs, stem or side walls over the seat."""
    s, lb = _shape(seat.joint), _bearing(seat)[0]
    end = seat.offset + seat.end
    # on the side of the gusset the force enters through the toes, without fillet
    k = 0.0 if seat.gusset_side and not s.closed else s.k
    lb += 5 * seat.plate_t if k == 0 else 0.0
    n = float(s.webs)
    demand = max(R, 0.0)
    clause = f"{SPEC} §J10.2" + (", §K2.3" if s.closed else "")
    c = Calc(method, combo)
    spread = 2.5 if end <= s.depth else 5.0
    rn = c.step("R_n", rf"n F_y t ({spread:g} k + l_b)", n * s.Fy * s.tw * (spread * k + lb),
                Kind.FORCE, clause, n=(n, D), F_y=(s.Fy, Kind.STRESS), t=(s.tw, Kind.THICKNESS),
                k=(k, Kind.LENGTH), l_b=(lb, Kind.LENGTH))
    out = [_own(c.result("x", clause, demand, c.available(rn, YIELDING, Kind.FORCE, clause),
                         Kind.FORCE), "web_yielding")]
    clause = f"{SPEC} §J10.3" + (", §K2.3" if s.closed else "")
    c = Calc(method, combo)
    d = c.step("d", "H - 3t" if s.closed else r"\text{depth}",
               s.depth - 3 * s.tw if s.closed else s.depth, Kind.LENGTH, clause)
    tf = s.tw if k == 0 else s.tf
    root = math.sqrt(E_STEEL * s.Fy * tf / s.tw)
    ratio, x = (s.tw / tf) ** 1.5, lb / d
    if end >= d / 2:
        factor, shape = 0.80, 3 * x
        text = r"0.80 t^2 \left[1 + 3 \frac{l_b}{d}\left(\frac{t}{t_f}\right)^{1.5}\right]"
    elif x <= 0.2:
        factor, shape = 0.40, 3 * x
        text = r"0.40 t^2 \left[1 + 3 \frac{l_b}{d}\left(\frac{t}{t_f}\right)^{1.5}\right]"
    else:
        factor, shape = 0.40, 4 * x - 0.2
        text = (r"0.40 t^2 \left[1 + \left(\frac{4 l_b}{d} - 0.2\right)"
                r"\left(\frac{t}{t_f}\right)^{1.5}\right]")
    rn = c.step("R_n", "n " + text + r"\sqrt{\frac{E F_y t_f}{t}}",
                n * factor * s.tw**2 * (1 + shape * ratio) * root, Kind.FORCE, clause,
                n=(n, D), l_b=(lb, Kind.LENGTH), t=(s.tw, Kind.THICKNESS),
                t_f=(tf, Kind.THICKNESS))
    out.append(_own(c.result("x", clause, demand, c.available(rn, CRIPPLING, Kind.FORCE, clause),
                             Kind.FORCE), "web_crippling"))
    if s.closed:
        clause = f"{SPEC} §J10.5, §K2.3"
        c = Calc(method, combo)
        half = 0.5 if end < s.depth / 2 else 1.0
        h = s.depth - 3 * s.tw
        rn = c.step("R_n", r"k_e \frac{48 t^3 \sqrt{E F_y}}{H - 3t}",
                    half * 48 * s.tw**3 * math.sqrt(E_STEEL * s.Fy) / h, Kind.FORCE, clause,
                    k_e=(half, D), t=(s.tw, Kind.THICKNESS), H=(s.depth, Kind.LENGTH))
        out.append(_own(c.result("x", clause, demand, c.available(
            rn, BUCKLING, Kind.FORCE, clause), Kind.FORCE), "web_buckling"))
    if seat.stiffeners is not None:
        out = [_off(r) for r in out]
    return [r if R > 0 else _off(r) for r in out]


def _inside(seat: TrussSeat) -> tuple[float, float]:
    """Ends of the edge of the gusset that is over the seat and its spread through the
    chord."""
    s, j = _shape(seat.joint), seat.joint
    half = _bearing(seat)[0] / 2 + s.depth
    return max(seat.offset - half, -j.left_edge), min(seat.offset + half, j.right_edge)


def _gusset_strip(seat: TrussSeat, R: float, method: Method, combo: str) -> CheckResult | None:
    """Strip of the gusset over the seat, between the chord and the members."""
    a, b = _inside(seat)
    if seat.gusset_side or b <= a:
        return None
    j, half = seat.joint, _bearing(seat)[0] / 2
    steel, t = steel_grade(j.grade, j.library), j.thickness
    polys = [_mirror(_outline(m, -m.offset)) if side == "left" else _outline(m, -m.offset)
             for side, m in placed_members(j).items()]
    heights = []
    for x in (seat.offset - half, seat.offset, seat.offset + half):
        x = min(max(x, a), b)
        crossed = [w for poly in polys for w in _crossings(poly, x)]
        heights.append(min(crossed) if crossed else _middle(gusset_outline(j), x)[0])
    clause = f"{SPEC} §J4.4"
    c = Calc(method, combo)
    width = c.step("b_e", r"l_b + 2d\ (\text{inside the gusset})", b - a, Kind.LENGTH, clause)
    L = c.step("L", r"\text{mean of three lines, chord to members}", sum(heights) / 3,
               Kind.LENGTH, clause)
    lam = c.step("L_c/r", r"\frac{K L \sqrt{12}}{t}", seat.k * L * math.sqrt(12) / t,
                 clause=clause, K=(seat.k, D), t=(t, Kind.THICKNESS))
    r = ke.compression(width * t, steel.Fy, lam, max(R, 0.0), method, combo)
    out = _own(gj._before(c, r), "gusset_strip")
    return out if R > 0 and seat.stiffeners is None else _off(out)


def _crossings(poly: list[Point], x: float) -> list[float]:
    out = []
    for i, q in enumerate(poly):
        p = poly[i - 1]
        if (p[0] - x) * (q[0] - x) <= 0 and p[0] != q[0]:
            out.append(p[1] + (x - p[0]) / (q[0] - p[0]) * (q[1] - p[1]))
    return out


def _edge_check(seat: TrussSeat, r: Reaction, V: float, method: Method,
                combo: str) -> CheckResult | None:
    """Weld or bolts between the gusset and the chord next to the seat: the reaction enters
    through the length over it and not through the whole edge."""
    a, b = _inside(seat)
    j = seat.joint
    chord = j.chord
    if seat.gusset_side or b <= a or (isinstance(chord, TeeChord) and not chord.throat):
        return None
    R = abs(r.R)
    c = Calc(method, combo)
    if isinstance(chord, AngleChord) and chord.bolts is not None:
        bolts, clause = chord.bolts, f"{SPEC} §J3.7, §J3.11"
        first = j.middle_edge - (bolts.rows - 1) * bolts.pitch / 2
        rows = sum(a - 1e-6 <= first + i * bolts.pitch <= b + 1e-6 for i in range(bolts.rows))
        n = c.step("n_e", r"\text{bolts over the seat}", float(max(rows, 1) * bolts.lines),
                   clause=clause)
        d = bolts.bolt.diameter
        gs, st = steel_grade(j.grade, j.library), steel_grade(chord.grade, j.library)
        q = c.step("r_r", r"\sqrt{\left(\frac{R}{n_e}\right)^2 + \left(\frac{V}{n}\right)^2}",
                   math.hypot(R / n, V / (bolts.rows * bolts.lines)), Kind.FORCE, clause,
                   R=(R, Kind.FORCE), V=(V, Kind.FORCE))
        rn = c.step("r_n", r"\min(2 F_{nv} A_b,\ 2.4 d t_g F_u,\ 2.4 d (2 t_L) F_u)",
                    min(2 * bolts.bolt.Fnv * bolts.bolt.area, 2.4 * d * j.thickness * gs.Fu,
                        4.8 * d * chord.t * st.Fu), Kind.FORCE, clause)
        cap = c.available(rn, Resistance(0.75, 2.00), Kind.FORCE, clause, "r_n")
        return _own(c.result("x", clause, q, cap, Kind.FORCE), "edge_near_seat")
    clause = f"{SPEC} §J2.4"
    Le = c.step("l_e", r"l_b + 2d\ (\text{inside the gusset})", b - a, Kind.LENGTH, clause)
    if isinstance(chord, TeeChord):
        lines, throat = 1, chord.throat
    else:
        lines, throat = 2, chord.weld / math.sqrt(2)
    L = j.length
    if isinstance(chord, AngleChord):
        # the edge at the toes; the heels help along their own length
        L = chord.toe_length or j.length
        Le = min(Le, L)
        if chord.heel_length > 0:
            Le += min(b - a, chord.heel_length)
            L += chord.heel_length
    q = c.step("f", r"\sqrt{\left(\frac{R}{n l_e}\right)^2 + \left(\frac{V}{n l}\right)^2}",
               math.hypot(R / (lines * Le), V / (lines * L)), Kind.FORCE_PER_LENGTH, clause,
               R=(R, Kind.FORCE), V=(V, Kind.FORCE), n=(lines, D), l=(L, Kind.LENGTH))
    rn = c.step("r_n", r"0.60 F_{EXX} E", 0.6 * ELECTRODES[j.electrode].FEXX * throat,
                Kind.FORCE_PER_LENGTH, clause, E=(throat, Kind.THICKNESS))
    cap = c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n")
    return _own(c.result("x", clause, q, cap, Kind.FORCE_PER_LENGTH), "edge_near_seat")


def _stub(seat: TrussSeat, r: Reaction, method: Method, combo: str) -> list[CheckResult]:
    """Chord between the gusset and a seat beyond it."""
    j = seat.joint
    a = -j.left_edge - seat.offset
    if a <= 0:
        return []
    arm = seat.level + j.chord.e
    H = max(abs(r.H), r.friction)
    M = abs(r.R) * a + H * abs(arm)
    chord = j.chord
    if isinstance(chord, HSSChord):
        s = tube_section(chord.shape)
        return [_own(section_interaction(s, -H, 0.0, abs(r.R), 0.0, M, 0.0, method, combo),
                     "chord_overhang")]
    Fy = steel_grade(chord.grade, j.library).Fy
    c = Calc(method, combo)
    c.step("M_r", r"|R| a + |H| h", M, Kind.MOMENT, STATICS, a=(a, Kind.LENGTH))
    out = [_own(gj._before(c, open_section(chord, Fy, ChordForces(-H, M), 0.0, method, combo)),
                "chord_overhang")]
    clause = f"{SPEC} §G3"
    c = Calc(method, combo)
    out.append(_own(open_shear(chord, Fy, c, abs(r.R), clause), "chord_overhang_shear"))
    return out


def _stiffener_checks(seat: TrussSeat, R: float, method: Method, combo: str
                      ) -> list[CheckResult]:
    st = seat.stiffeners
    if st is None:
        return []
    j, s = seat.joint, _shape(seat.joint)
    tg, steel = j.thickness, steel_grade(st.grade, j.library)
    gs = steel_grade(j.grade, j.library)
    F = max(R, 0.0)
    clause = f"{SPEC} §J10.8, §J4.4"
    c = Calc(method, combo)
    strip = 12 * tg
    A = c.step("A_g", r"2 b_s t_s + 12 t_g^2", 2 * st.width * st.thickness + strip * tg,
               Kind.AREA, clause, b_s=(st.width, Kind.LENGTH), t_s=(st.thickness, Kind.THICKNESS),
               t_g=(tg, Kind.THICKNESS))
    rad = c.step("r", r"\sqrt{\frac{t_s (2 b_s + t_g)^3}{12 A_g}}",
                 math.sqrt(st.thickness * (2 * st.width + tg) ** 3 / 12 / A), Kind.LENGTH, clause)
    lam = c.step("L_c/r", r"\frac{0.75 h}{r}", 0.75 * (s.depth + st.length) / rad, clause=clause,
                 h=(s.depth + st.length, Kind.LENGTH))
    out = [_own(gj._before(c, ke.compression(A, min(steel.Fy, gs.Fy), lam, F, method, combo)),
                "stiffener_compression")]
    clause = f"{SPEC} §J7(a), Eq. J7-1"
    c = Calc(method, combo)
    # the part of the width that stands on the outstanding legs or flange
    width = c.step("b_{pb}", r"\min(b_s, b_f') - \text{clip}",
                   max(min(st.width, s.half - tg / 2) - max(st.clip, s.back - tg / 2), 0.0),
                   Kind.LENGTH, clause)
    rn = c.step("R_n", r"1.8 F_y (2 b_{pb} t_s)",
                1.8 * min(steel.Fy, s.Fy) * 2 * width * st.thickness, Kind.FORCE, clause)
    out.append(_own(c.result("x", clause, F, c.available(rn, BEARING, Kind.FORCE, clause),
                             Kind.FORCE), "stiffener_bearing"))
    clause = f"{SPEC} §J2.4, §J10.8"
    c = Calc(method, combo)
    q = c.step("f", r"\frac{R}{4 l}", F / (4 * st.length), Kind.FORCE_PER_LENGTH, clause,
               l=(st.length, Kind.LENGTH))
    FEXX = ELECTRODES[j.electrode].FEXX
    out.append(_own(gj._before(c, kw.fillet_weld_per_length(st.weld, FEXX, q, method, 0.0, combo)),
                    "stiffener_weld"))
    out.append(_own(ke.shear_yielding(2 * st.length * tg, gs.Fy, F, method, combo),
                    "stiffener_gusset_shear"))
    return [r if R > 0 else _off(r) for r in out]


def _member_bending(seat: TrussSeat, r: Reaction, f: SeatForces, method: Method, combo: str
                    ) -> list[CheckResult]:
    """Members that take a part of the moment of the reaction."""
    out = []
    for side, share in seat.member_shares.items():
        if share <= 0:
            continue
        m = seat.joint.members[side]
        Fy = steel_grade(m.grade, seat.joint.library).Fy
        clause = f"{SPEC} §H1.1"
        c = Calc(method, combo)
        mr = c.step("M_r", "k M", abs(r.M) * share, Kind.MOMENT, clause, k=(share, D))
        S = _modulus(m.section)
        mc = c.available(c.step("M_n", "F_y S", Fy * S, Kind.MOMENT, clause), FLEXURE,
                         Kind.MOMENT, clause, "M_n")
        pc = c.available(c.step("P_n", "F_y A_g", Fy * m.section.area, Kind.FORCE, clause),
                         TENSION_YIELD, Kind.FORCE, clause, "P_n")
        p = abs(f.of(side)) / pc
        ratio = c.step(r"\eta", r"\frac{P_r}{P_c} + \frac{8}{9}\frac{M_r}{M_c}" if p >= 0.2 else
                       r"\frac{P_r}{2 P_c} + \frac{M_r}{M_c}",
                       p + 8 / 9 * mr / mc if p >= 0.2 else p / 2 + mr / mc, clause=clause)
        out.append(_own(c.result("x", clause, ratio, 1.0, D), "member_bending", side))
    return out


def _modulus(s: BraceSection) -> float:
    """Elastic section modulus in the plane of the gusset."""
    if s.kind in (BraceKind.ANGLE, BraceKind.DOUBLE_ANGLE):
        n = 2 if s.kind is BraceKind.DOUBLE_ANGLE else 1
        return n * s.i_short / (s.leg - s.ybar)
    H, B = s.height, s.width
    if s.round:
        return math.pi * (H**4 - (H - 2 * s.t) ** 4) / 32 / H
    web = s.tw if s.kind is BraceKind.W else 2 * s.t
    return (B * H**3 - (B - web) * (H - 2 * s.t) ** 3) / 6 / H


# ---------------------------------------------------------------- plate and bolts

def _plate_weld(seat: TrussSeat, r: Reaction, method: Method, combo: str) -> list[CheckResult]:
    """Fillets of the plate to the chord. The compression passes by contact."""
    pl, j = seat.plate, seat.joint
    if pl is None:
        return []
    clause = f"{SPEC} §J2.4"
    c = Calc(method, combo)
    H = max(abs(r.H), r.friction)
    q = c.step("f", r"\frac{\sqrt{H^2 + \max(-R, 0)^2}}{2 N}",
               math.hypot(H, max(-r.R, 0.0)) / (2 * seat.length), Kind.FORCE_PER_LENGTH, clause,
               H=(H, Kind.FORCE), R=(r.R, Kind.FORCE), N=(seat.length, Kind.LENGTH))
    FEXX = ELECTRODES[j.electrode].FEXX
    return [_own(gj._before(c, kw.fillet_weld_per_length(pl.weld, FEXX, q, method, 0.0, combo)),
                 "plate_weld")]


def _pressure_bending(seat: TrussSeat, sup: SeatConcrete, R: float, method: Method,
                      combo: str) -> list[CheckResult]:
    """Pressure on the concrete and the bending that it gives across the truss."""
    s, j, pl = _shape(seat.joint), seat.joint, seat.plate
    width = pl.width if pl is not None else 2 * s.half
    clause = f"{SPEC} §J8"
    c = Calc(method, combo)
    A = c.step("A_1", "N B", seat.length * width, Kind.AREA, clause, N=(seat.length, Kind.LENGTH),
               B=(width, Kind.LENGTH))
    c.step("f_p", r"0.85 f'_c \sqrt{A_2/A_1} \le 1.7 f'_c", bearing_stress(
        sup.fc, sup.area_ratio, method), Kind.STRESS, clause, f_c=(sup.fc, Kind.STRESS))
    nominal = 0.85 * sup.fc * min(math.sqrt(max(sup.area_ratio, 1.0)), 2.0)
    out = [_own(c.result("x", clause, max(R, 0.0), c.available(
        c.step("P_p", r"0.85 f'_c A_1 \sqrt{A_2/A_1}", nominal * A, Kind.FORCE, clause), J8,
        Kind.FORCE, clause, "P_p"), Kind.FORCE), "concrete_bearing")]
    fp = max(R, 0.0) / A
    clause = f"{MANUAL}, Part 14 (cantilever under uniform pressure); {SPEC} §J4.5"
    parts = []
    if s.closed:
        assert pl is not None
        parts.append(("plate_bending", width / 2 - s.k1, [
            (pl.thickness, steel_grade(pl.grade, j.library).Fy)]))
    elif seat.gusset_side:
        assert pl is not None
        parts.append(("plate_bending", width / 2 - s.back, [
            (pl.thickness, steel_grade(pl.grade, j.library).Fy)]))
    else:
        layers = [(s.tf, s.Fy)]
        if pl is not None:
            grade = steel_grade(pl.grade, j.library)
            layers.append((pl.thickness, grade.Fy))
            parts.append(("plate_bending", width / 2 - s.half, [(pl.thickness, grade.Fy)]))
        parts.append(("legs_bending", width / 2 - s.k1, layers))
    for key, n, plates in parts:
        if n <= 0:
            continue
        c = Calc(method, combo)
        c.step("f_p", r"R/(N B)", fp, Kind.STRESS, clause)
        # moments per unit length are forces
        mr = c.step("m_r", r"\frac{f_p n^2}{2}", fp * n * n / 2, Kind.FORCE, clause,
                    n=(n, Kind.LENGTH))
        mn = c.step("m_n", r"\sum \frac{F_y t^2}{4}", sum(F * t * t / 4 for t, F in plates),
                    Kind.FORCE, clause)
        out.append(_own(c.result("x", clause, mr, c.available(mn, FLEXURE, Kind.FORCE, clause,
                                                              "m_n"), Kind.FORCE), key))
    return [r if R > 0 else _off(r) for r in out]


def _tributary(b: float, bolts: SeatBolts, edge: float) -> float:
    reach = 1.75 * b
    inner = min(bolts.spacing / 2, reach) if bolts.rows > 1 else min(edge, reach)
    return min(edge, reach) + inner


def _hung_part(seat: TrussSeat) -> tuple[float, float, float, float, float]:
    """(thickness, F_u, b, a, edge along the chord) of the part of the chord or plate that
    the bolts pull in uplift."""
    b_, s, pl, j = seat.bolts, _shape(seat.joint), seat.plate, seat.joint
    assert b_ is not None
    end = (seat.length - b_.run) / 2
    if seat.through_plate:
        assert pl is not None
        face = s.half if not seat.gusset_side else s.back
        return (pl.thickness, steel_grade(pl.grade, j.library).Fu, b_.gage / 2 - face,
                (pl.width - b_.gage) / 2, end)
    return (s.tf, s.Fu, b_.gage / 2 - s.back, s.half - b_.gage / 2, end)


def _bolt_checks(seat: TrussSeat, r: Reaction, method: Method, combo: str) -> list[CheckResult]:
    """Bolts in shear and tension and the part of the truss that they hold."""
    b = seat.bolts
    if b is None:
        return []
    bolt, n = b.bolt, b.count
    T = max(-r.R, 0.0) / n
    v = 0.0 if seat.slide is not None else abs(r.H) / n
    steel = not isinstance(seat.support, SeatConcrete)
    out = []
    if steel:
        out += [_own(kb.bolt_shear(bolt, v, method, combo=combo), "bolt_shear"),
                _own(kb.bolt_tension_shear(bolt, T, v, method, combo=combo), "bolt_tension")]
    t, Fu, arm, a, end = _hung_part(seat)
    dh = bolt.hole_dimensions[0]
    B = kb.bolt_tension(bolt, 0.0, method).capacity
    if arm > 0 and a > 0:
        # a slot along the chord takes its whole length from the tee
        hole = min(seat.slide.slot, 0.9 * _tributary(arm, b, end)) if seat.slide else dh
        pr = prying_tension(B, t, arm, a, _tributary(arm, b, end), bolt.diameter, hole, Fu, T,
                            method, combo)
        out.append(_own(pr if T > 0 else _off(pr), "uplift_bending"))
    for thick, fu, lc, key in _bearing_parts(seat, dh):
        out.append(_own(kb.bolt_bearing(bolt, thick, fu, v, method, combo=combo),
                        f"{key}_bearing"))
        if math.isfinite(lc):
            out.append(_own(kb.bolt_tearout(bolt, thick, fu, max(lc, 0.0), v, method,
                                            combo=combo), f"{key}_tearout"))
    if seat.slide is not None:
        out = [_off(x) if v == 0 and x.id.split(".")[-1].endswith(("shear", "bearing", "tearout"))
               else x for x in out]
    return out


def _bearing_parts(seat: TrussSeat, dh: float) -> list[tuple[float, float, float, str]]:
    b, sup = seat.bolts, seat.support
    assert b is not None
    between = [b.spacing - dh] if b.rows > 1 else []
    t, Fu, _, _, end = _hung_part(seat)
    if not seat.through_plate:
        end = seat.offset + seat.end - b.run / 2
    out = [(t, Fu, min([end - dh / 2, *between]), "chord")]
    if isinstance(sup, SeatColumn):
        cap = sup.cap
        out.append((cap.thickness, cap.Fu, min([(cap.length - b.run) / 2 - dh / 2, *between]),
                    "support"))
    elif isinstance(sup, SeatBeam):
        beam = sup.beam
        edges = between if sup.parallel else [(beam.bf - b.run) / 2 - dh / 2, *between]
        out.append((beam.tf, beam.material.Fu, min(edges, default=math.inf), "support"))
    return out


# ---------------------------------------------------------------- support

def _beam_checks(seat: TrussSeat, sup: SeatBeam, R: float, method: Method,
                 combo: str) -> list[CheckResult]:
    beam, b = sup.beam, seat.bolts
    lb = seat.length if sup.parallel else _bearing(seat)[1]
    out = [_own(local.web_local_yielding(beam, lb, max(R, 0.0), method, sup.near_end, combo),
                "beam_web_yielding"),
           _own(local.web_local_crippling(beam, lb, max(R, 0.0), method, sup.near_end, combo),
                "beam_web_crippling")]
    out = [x if R > 0 and not sup.stiffened else _off(x) for x in out]
    if b is None or R >= 0:
        return out
    # uplift: the flange as a tee and the web in tension
    across, along = (b.gage, b.run) if sup.parallel else (b.run, b.gage)
    lines = 2 if sup.parallel or b.rows > 1 else 1
    T = -R / b.count
    if lines == 2 and b.rows <= 2:
        arm = (across - beam.tw) / 2
        half = 1.75 * arm
        p = min(along / 2, half) + half
        B = kb.bolt_tension(b.bolt, 0.0, method).capacity
        out.append(_own(prying_tension(B, beam.tf, arm, (beam.bf - across) / 2, p,
                                       b.bolt.diameter, b.bolt.hole_dimensions[0],
                                       beam.material.Fu, T, method, combo),
                        "beam_flange_prying"))
    c = Calc(method, combo)
    clause = f"{SPEC} §J10.2 (web in tension)"
    spread = 2.5 if sup.near_end else 5.0
    rn = c.step("R_n", rf"F_y t_w ({spread:g} k + l_b)",
                beam.material.Fy * beam.tw * (spread * beam.k_des + along), Kind.FORCE, clause,
                k=(beam.k_des, Kind.LENGTH), l_b=(along, Kind.LENGTH))
    out.append(_own(c.result("x", clause, -R, c.available(rn, YIELDING, Kind.FORCE, clause),
                             Kind.FORCE), "beam_web_tension"))
    return out


def _column_checks(seat: TrussSeat, sup: SeatColumn, r: Reaction, method: Method,
                   combo: str) -> list[CheckResult]:
    """Column under its cap plate, as in :mod:`~openconex.connections.beam_on_column`, with
    the chord in place of the beam."""
    s, cap = _shape(seat.joint), sup.cap
    tf = s.tf + seat.plate_t
    chord = IShape(name="chord", d=max(s.depth + seat.plate_t, 2.01 * tf), bf=2 * s.half, tf=tf,
                   tw=s.webs * s.tw, k_des=tf, grade="ASTM A36")
    conn = BeamOnColumn(sup.column, BeamAtColumn(chord, 1.0, k1=s.back), sup.weld, 1.0, cap,
                        plate_weld=1.0)
    face = _face(conn)
    H = max(abs(r.H), r.friction)
    hi, wall, _ = _faces(conn, max(r.R, 0.0), 0.0, face)
    load = _Load(hi, wall, max(r.R, 0.0), 0.0)
    out = [_own(x if r.R > 0 else _off(x), x.id.split(".")[-1])
           for x in _column_wall(conn, load, face, method, combo)]
    top = ColumnTopForces(r.R, H, 0.0, 0.0, 0.0, r.R, H)
    weld = _column_weld(conn, top, 0.0, 0.0, load, 0.0, face, method, combo)
    if weld is not None:
        out.append(_own(weld, "column_weld"))
    b = seat.bolts
    if b is not None and r.R < 0:
        xs = [i * b.spacing - b.run / 2 for i in range(b.rows)]
        arm = min(math.hypot(x - px, b.gage / 2 - py)
                  for x in xs for px, py, _ in sup.column.weld_points())
        a = min((cap.width - b.gage) / 2, (cap.length - b.run) / 2)
        p = _tributary(arm, b, (cap.length - b.run) / 2)
        B = kb.bolt_tension(b.bolt, 0.0, method).capacity
        out.append(_own(prying_tension(B, cap.thickness, arm, a, p, b.bolt.diameter,
                                       b.bolt.hole_dimensions[0], cap.Fu, -r.R / b.count, method,
                                       combo), "cap_prying"))
    return out


def _anchor_checks(seat: TrussSeat, sup: SeatConcrete, r: Reaction, method: Method,
                   combo: str) -> list[CheckResult]:
    """Anchors to ACI 318-19 Chapter 17, all with the same share of the uplift."""
    b = seat.bolts
    if b is None:
        return []
    T = max(-r.R, 0.0)
    V = 0.0 if seat.slide is not None else abs(r.H)
    if method is not Method.LRFD:
        c = Calc(method, combo)
        clause = f"{anchors.ACI} Chapter 17 (LRFD combinations only)"
        return [_off(_own(c.result("x", clause, math.hypot(T, V), 0.0, Kind.FORCE),
                          "anchors_lrfd_only"))]
    d, hef, n = b.bolt.diameter, sup.hef, b.count
    grade = b.bolt.material
    Fu, Fy = grade.Fu, grade.Fy if grade.Fy is not None else grade.Fu
    area = anchors.heavy_hex_bearing_area(d)
    e = sup.edges
    raw = [anchors.steel_tension(d, Fu, Fy, T / n, method, combo),
           anchors.breakout_tension(hef, sup.fc, T, method, b.gage, b.run, e,
                                    cracked=sup.cracked, combo=combo, anchors=n),
           anchors.pullout(area, sup.fc, T / n, method, sup.cracked, combo=combo)]
    near = [(ca, other) for ca, other in ((e.left, e.bottom), (e.right, e.bottom),
                                          (e.bottom, e.left), (e.top, e.left)) if ca is not None]
    if near:
        ca1, ca2 = min(near, key=lambda x: x[0])
        if hef > 2.5 * ca1:
            raw.append(anchors.side_face_blowout(ca1, area, sup.fc, T / n, method, hef, ca2,
                                                 combo=combo))
    pull = [x if T > 0 else _off(x) for x in raw]
    cbg = next(x.value for x in reversed(raw[1].steps) if x.symbol == "N_{cbg}")
    shear = [anchors.steel_shear(d, Fu, Fy, V / n, method, sup.grout, combo),
             anchors.pryout(cbg, hef, V, method, combo)]
    ahead = [ca for ca in (e.bottom, e.top) if ca is not None]
    if ahead:
        # the row next to the edge takes the whole shear
        shear.append(anchors.breakout_shear(d, hef, min(ahead), sup.fc, V, method,
                                            spacing=b.gage, ca2=(e.left, e.right), ha=sup.depth,
                                            cracked=sup.cracked, combo=combo, anchors=2))
    shear = [x if V > 0 else _off(x) for x in shear]
    out = pull + shear
    both = anchors.tension_shear_interaction(
        max(x.ratio for x in pull), 1.0, max(x.ratio for x in shear), 1.0, method, combo)
    out.append(both if T > 0 and V > 0 else _off(both))
    return [_own(x, "anchor_" + x.id.split(".")[-1]) for x in out]


def _slide_checks(seat: TrussSeat, r: Reaction, method: Method,
                  combo: str) -> list[CheckResult]:
    if seat.slide is None:
        return []
    clause = f"{STATICS} (friction)"
    c = Calc(method, combo)
    cap = c.step(r"\mu R", r"\mu \max(R, 0)", r.friction, Kind.FORCE, clause,
                 mu=(seat.slide.friction, D), R=(r.R, Kind.FORCE))
    demand = abs(r.H) if abs(r.H) > 1e-6 * (abs(r.R) + 1.0) else 0.0
    out = _own(c.result("x", clause, demand, cap, Kind.FORCE), "slide_friction")
    return [out if demand > 0 else _off(out)]


# ---------------------------------------------------------------- checks

def check_truss_seat(seat: TrussSeat, forces: SeatForces, method: Method = Method.LRFD,
                     combo: str = "") -> list[CheckResult]:
    """Checks of the joint under one combination, without the detailing. Those of the
    members, the gusset and the chord keep the identifiers of :mod:`.gusset_joint`."""
    r, f = seat_reaction(seat, forces), seat_joint_forces(seat, forces)
    steps = _reaction_steps(seat, r, method, combo)
    out = []
    for x in check_gusset_joint(seat.joint, f, method, combo):
        if ".chord_left." in x.id:
            continue
        out.append(gj._before(steps, x) if x.id.endswith("chord_right.chord_section") else x)
    out += _web_checks(seat, r.R, method, combo)
    V = gj.edge_forces(seat.joint, f).V
    out += [x for x in (_gusset_strip(seat, r.R, method, combo),
                        _edge_check(seat, r, V, method, combo)) if x is not None]
    out += _stub(seat, r, method, combo)
    out += _stiffener_checks(seat, r.R, method, combo)
    out += _member_bending(seat, r, forces, method, combo)
    out += _plate_weld(seat, r, method, combo)
    out += _bolt_checks(seat, r, method, combo)
    out += _slide_checks(seat, r, method, combo)
    sup = seat.support
    if isinstance(sup, SeatBeam):
        out += _beam_checks(seat, sup, r.R, method, combo)
    elif isinstance(sup, SeatColumn):
        out += _column_checks(seat, sup, r, method, combo)
    else:
        out += _pressure_bending(seat, sup, r.R, method, combo)
        out += _anchor_checks(seat, sup, r, method, combo)
    if seat.bolts is None:
        clause = f"{STATICS} (no bolts)"
        c = Calc(method, combo)
        up = c.step("T", r"\max(-R, 0)", max(-r.R, 0.0), Kind.FORCE, clause)
        held = r.R < 0 or (seat.slide is None and abs(r.H) > 1.0)
        out.append(_own(c.result("x", clause, max(up, abs(r.H)) if held else 0.0, 0.0,
                                 Kind.FORCE, held), "not_held"))
    return out


def truss_seat_detailing(seat: TrussSeat) -> list[CheckResult]:
    """Checks that do not depend on the loads."""
    j, s, sup, pl, b = (seat.joint, _shape(seat.joint), seat.support, seat.plate, seat.bolts)
    out = list(gusset_joint_detailing(j))
    if pl is not None:
        thin = min(pl.thickness, s.tw if seat.gusset_side else s.tf)
        out += [_own(r, f"plate_weld_{r.id.split('.')[-1]}")
                for r in kw.fillet_size_checks(pl.weld, seat.length, thin, thin)]
        width = 2 * (s.back if seat.gusset_side else s.half)
        out.append(_flag("plate_weld_fit", width + 2 * pl.weld, pl.width, ("b_{min}", "B")))
    if (st := seat.stiffeners) is not None:
        out += [_own(r, f"stiffener_weld_{r.id.split('.')[-1]}") for r in kw.fillet_size_checks(
            st.weld, st.length, min(st.thickness, j.thickness), st.thickness)]
        root = math.sqrt(E_STEEL / steel_grade(st.grade, j.library).Fy)
        out.append(_own(gj._flag("x", st.width / st.thickness, 0.56 * root, ("b/t", "0.56√(E/F_y)"),
                                 f"{SPEC} §J10.8", D), "stiffener_slenderness"))
        gap = min((abs(q[0] - seat.offset) for side, m in placed_members(j).items()
                   for q in (_mirror(_outline(m, -m.offset)) if side == "left"
                             else _outline(m, -m.offset)) if 0 <= q[1] <= st.length),
                  default=math.inf)
        crossed = any(0 <= w <= st.length for side, m in placed_members(j).items()
                      for w in _crossings(_mirror(_outline(m, -m.offset)) if side == "left"
                                          else _outline(m, -m.offset), seat.offset))
        if crossed or math.isfinite(gap):
            out.append(_flag("stiffener_clearance", CLEARANCE,
                             0.0 if crossed else gap - st.thickness / 2, ("g_{min}", "g")))
    if seat.slide is not None and b is not None:
        room = (seat.slide.slot - b.bolt.diameter) / 2
        out.append(_flag("slot_length", seat.slide.movement, room,
                         (r"\Delta", r"(l_{slot} - d)/2")))
    if b is None:
        return out
    t, _, arm, side_edge, end = _hung_part(seat)
    along = end
    if not seat.through_plate:
        along = min(end, seat.offset + seat.end - b.run / 2)
    if seat.slide is not None:
        # from the end of the slot, not from the bolt
        along -= (seat.slide.slot - b.bolt.hole_dimensions[0]) / 2
    pitch = b.spacing if b.rows > 1 else None
    out += _spacing(b, pitch, min(along, side_edge), t, "chord_bolt")
    # room for the nut or the head next to the web, the weld or the wall
    need = 1.25 * b.bolt.diameter + (pl.weld if pl is not None and seat.through_plate else 0.0)
    out.append(_flag("bolt_clearance", need, max(arm, 0.0), ("g_{min}", "g")))
    if isinstance(sup, SeatColumn):
        cap = sup.cap
        out += _spacing(b, pitch, min((cap.width - b.gage) / 2, (cap.length - b.run) / 2),
                        cap.thickness, "support_bolt")
        xs = [i * b.spacing - b.run / 2 for i in range(b.rows)]
        near = min(math.hypot(x - px, y - py) for x in xs for y in (b.gage / 2, -b.gage / 2)
                   for px, py, _ in sup.column.weld_points())
        out.append(_flag("support_bolt_clearance", 1.25 * b.bolt.diameter + sup.weld.size, near,
                         ("g_{min}", "g")))
        out.append(_flag("seat_on_support", max(seat.length / cap.length, (
            pl.width if pl is not None else 2 * s.half) / cap.width), 1.0, ("N/L_{cap}", "1")))
    elif isinstance(sup, SeatBeam):
        beam = sup.beam
        across = b.gage if sup.parallel else b.run
        out += _spacing(b, pitch, (beam.bf - across) / 2, beam.tf, "support_bolt")
        out.append(_flag("support_bolt_clearance",
                         beam.tw / 2 + max(beam.k_des - beam.tf, 0.0) + b.bolt.diameter,
                         across / 2, ("g_{min}", "g")))
    else:
        clause = f"{anchors.ACI} Table 17.9.2(a)"
        least = min([b.gage, *([b.spacing] if b.rows > 1 else [])])
        out.append(_flag("anchor_spacing", 4 * b.bolt.diameter, least, ("4 d_a", "s"), clause))
        clear = sup.edges.values()
        if clear:
            head = math.sqrt(4 / math.pi * (anchors.heavy_hex_bearing_area(b.bolt.diameter)
                                            + b.bolt.area)) / 2
            out.append(_flag("anchor_edge", max(sup.cover + head, 6 * b.bolt.diameter),
                             min(clear), (r"\max(c_c + d_h/2,\ 6 d_a)", "c"),
                             f"{clause}, §20.5.1.3"))
        if sup.depth is not None:
            out.append(_flag("anchor_depth", sup.hef + sup.cover, sup.depth,
                             ("h_{ef} + c_c", "h_a"), f"{anchors.ACI} §20.5.1.3"))
    return out


def _spacing(b: SeatBolts, pitch: float | None, edge: float, t: float,
             key: str) -> list[CheckResult]:
    out = [_own(r, f"{key}_{r.id.split('.')[-1]}")
           for r in kb.bolt_spacing_checks(b.bolt, pitch, max(edge, 0.0), t)]
    # the distance between the two bolts of a row is not limited above (§J3.6)
    out += [_own(r, f"{key}_gage_min_spacing") for r in kb.bolt_spacing_checks(
        b.bolt, b.gage, None, t) if r.id.endswith("min_spacing")]
    return out


def check_truss_seat_envelope(seat: TrussSeat, cases: Iterable[tuple[str, SeatForces]],
                              method: Method = Method.LRFD) -> list[CheckResult]:
    """Governing result of each check over the combinations, with the detailing.

    ACI 318-19 has no ASD strength for the anchors. :func:`check_truss_seat` leaves a note, since
    the LRFD combinations of the same joint check them; here every combination is of the same
    method, so with ASD the loaded anchors are not checked and the seat does not pass."""
    best: dict[str, CheckResult] = {}
    for name, f in cases:
        for r in check_truss_seat(seat, f, method, name):
            if r.id == f"{PREFIX}.anchors_lrfd_only" and r.demand > 1.0:
                r = r.model_copy(update={"applicable": True})
            old = best.get(r.id)
            if old is None or (r.applicable and (not old.applicable or r.ratio > old.ratio)):
                best[r.id] = r
    return [*best.values(), *truss_seat_detailing(seat)]
