# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss joints with a gusset plate whose chord is spliced at the joint.

The members are those of :mod:`.gusset_joint`; the chord, of two angles or a WT, is cut and
each piece (:class:`ChordPiece`) ends at the gusset. Both pieces may differ in size and in
slope (ridge joints and kinked chords). The gusset and, optionally, a plate on the outer
face of the outstanding legs or of the flange (:class:`FlangePlate`) carry the whole force of
the chord across the cut.

Coordinates: those of :mod:`.gusset_joint`, with the node on the axis of the left piece, at
``u = 0``, and ``w = 0`` where the edge of the left piece would be without slope. The heels
(or the outer faces of the flanges) of the two pieces meet at the cut, ``u = cut``. Along
each piece, ``s`` runs from the cut and ``t`` from its heel towards the gusset.

Section at the cut (NCHRP Project 12-84). The gusset and the plate work as one section under
the force of everything on one side of the cut, with its eccentricity:

    σ = N/A − M (w − w_c)/I

which is P = F S A/(S + e A) of the report. The strength is that of AISC 360-22 (φ = 0.90 for
yielding and buckling and 0.75 for rupture); the report proposes 0.65 for new bridges. The
force of the plate is its stress at mid thickness times its area. The rest of the force of
each piece goes to the gusset through the vertical legs or the stem, whose welds or bolts
also take the moment that this split leaves, by the elastic method. The ends of the pieces do
not bear on each other: their contact is not counted (§J1.4).

A kinked plate is pushed or pulled at the bend by the change of direction of its force,
q = F (tan β_l + tan β_r), which bends it between the first fasteners.

Checks: the members and the gusset around them, as in :mod:`.gusset_joint`; the section at
the cut; the gusset along each piece; the plate; the fasteners of each piece; and each piece,
without member buckling. Not covered: HSS chords, pieces bolted through the stem of a WT,
seismic design and fatigue.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from openconex.connections.bracing.brace import (
    CLEARANCE,
    GEOMETRY,
    MANUAL,
    SIXTEENTH,
    BraceBolts,
    Library,
    Point,
    _hull,
    check_brace_end,
    end_corners,
    frame_of,
    interface_yield,
    joint_of,
    steel_grade,
)
from openconex.connections.bracing.chevron import _middle, _mirror, free_edge_strength
from openconex.connections.bracing.corner import _outline, _polygon_gap
from openconex.connections.splice.splice import filler_factor
from openconex.connections.truss import gusset_joint as gj
from openconex.connections.truss.gusset_joint import (
    AngleChord,
    ChordForces,
    GussetJoint,
    GussetJointForces,
    JointMember,
    TeeChord,
    open_section,
    open_shear,
    placed_members,
)
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import ELECTRODES, SteelGrade
from openconex.kernel import bolts as kb
from openconex.kernel import elements as ke
from openconex.kernel import welds as kw
from openconex.kernel.design import (
    BOLT,
    FLEXURE,
    SHEAR_RUPTURE,
    SPEC,
    TENSION_RUPTURE,
    TENSION_YIELD,
    WELD,
    Calc,
)
from openconex.units import Kind

__all__ = [
    "Action", "ChordPiece", "CutForces", "FlangePlate", "PlateSide", "SplicedChordJoint",
    "check_spliced_chord", "check_spliced_chord_envelope", "chord_beyond", "cut_forces",
    "piece_actions", "spliced_chord_detailing", "spliced_outline",
]

PREFIX = "chord_splice"
NCHRP = "NCHRP Project 12-84 (chord splice; strength of AISC 360-22)"
STATICS = "Statics"
K_SPLICE = 0.65
MAX_SLOPE = 30.0
_TOL = 1e-6
D = Kind.DIMENSIONLESS


# ---------------------------------------------------------------- data

@dataclass(frozen=True)
class ChordPiece:
    """One of the two pieces of the chord."""

    chord: AngleChord | TeeChord
    """With its welds or bolts to the gusset. The fillets start at the end of the piece; the
    first bolt is at ``bolts.end`` from it."""
    reach: float
    """From the cut to the end of the gusset, along the piece."""
    slope: float = 0.0
    """From the line of the chord [deg], positive when the piece leans to the side of the
    gusset (a ridge seen from below)."""
    setback: float = 6.0
    """From the cut to the end of the piece."""

    def __post_init__(self) -> None:
        if abs(self.slope) > MAX_SLOPE:
            raise ValueError("the slope of a piece of the chord is limited to 30 degrees")
        if self.setback < 0 or self.reach <= self.setback:
            raise ValueError("the piece of the chord does not reach the gusset")

    @property
    def y(self) -> float:
        """From the heel, or the outer face of the flange, to the centroid."""
        c = self.chord
        return c.centroid if isinstance(c, AngleChord) else c.d - c.e

    @property
    def depth(self) -> float:
        """From the heel to the toe of the vertical legs, or to the edge of the stem."""
        return self.chord.leg if isinstance(self.chord, AngleChord) else self.chord.d

    @property
    def flange(self) -> tuple[float, float]:
        """(thickness, width of each half) of the outstanding legs or of the flange."""
        c = self.chord
        if isinstance(c, AngleChord):
            return c.t, c._shape["d"] + c._shape["b"] - c.leg
        return c.tf, c.bf / 2

    @property
    def low(self) -> float:
        """From the heel to the edge of the gusset."""
        return self.chord.recess if isinstance(self.chord, AngleChord) else self.chord.d


@dataclass(frozen=True)
class PlateSide:
    """Fasteners of the flange plate to one piece: bolts or two longitudinal fillets."""

    bolts: BraceBolts | None = None
    """``lines`` lines on each half of the flange, ``gage`` apart; ``gage_heel`` from the back
    of the vertical leg, or from the middle of the stem, to the first one, and ``end`` from
    the first bolt to the end of the piece."""
    edge: float = 38.0
    """From the last bolt to the end of the plate."""
    weld: float = 0.0
    """Size of the fillets along both edges of the plate."""
    length: float = 0.0
    """Of each fillet, from the end of the piece."""

    def __post_init__(self) -> None:
        if (self.bolts is None) == (self.weld <= 0):
            raise ValueError("the flange plate needs bolts or welds on each side, not both")
        if self.bolts is None and self.length <= 0:
            raise ValueError("the fillets of the flange plate need their length")
        if self.bolts is not None and self.bolts.gage_heel <= 0:
            raise ValueError("the bolts of the flange plate need their gage from the heel")

    @property
    def count(self) -> int:
        b = self.bolts
        return 0 if b is None else 2 * b.lines * b.rows


@dataclass(frozen=True)
class FlangePlate:
    """Plate on the outer face of the outstanding legs or of the flange, across the cut."""

    thickness: float
    width: float
    left: PlateSide
    right: PlateSide
    grade: str = "ASTM A572 Gr. 50"


@dataclass(frozen=True)
class SplicedChordJoint:
    """Joint of up to three members to a chord that is spliced at the gusset."""

    chord_left: ChordPiece
    chord_right: ChordPiece
    plate: FlangePlate | None = None
    left: JointMember | None = None
    middle: JointMember | None = None
    right: JointMember | None = None
    cut: float = 0.0
    """From the node to the cut, along the chord."""
    shift: float = 0.0
    """How much farther from the flange plate are the heels of the right piece than those of
    the left one; negative, the opposite. It takes a filler of that thickness."""
    filler_developed: bool = False
    """The filler is fastened beyond the splice as §J5.2 asks."""
    electrode: str = "E70XX"
    library: Mapping[str, SteelGrade] | None = None

    def __post_init__(self) -> None:
        if type(self.chord_left.chord) is not type(self.chord_right.chord):
            raise ValueError("both pieces of the chord must be of the same type")
        for p in (self.chord_left, self.chord_right):
            if not isinstance(p.chord, AngleChord | TeeChord):
                raise ValueError("an HSS chord is spliced away from the joint")
        _ = self.base

    @property
    def pieces(self) -> dict[str, ChordPiece]:
        return {"left": self.chord_left, "right": self.chord_right}

    @property
    def base(self) -> GussetJoint:
        """The joint of :mod:`.gusset_joint` with these members, with the outline of the
        gusset beyond the edges of both pieces."""
        a, b = self.chord_left, self.chord_right
        plain = GussetJoint(
            a.chord, self.cut + b.reach * _cos(b), a.reach * _cos(a) - self.cut, self.left,
            self.middle, self.right, electrode=self.electrode, library=self.library)
        return replace(plain, outline=tuple(spliced_outline(self, plain)))

    @property
    def filler(self) -> tuple[float, float]:
        """Thickness of the filler under each piece (left, right)."""
        return max(-self.shift, 0.0), max(self.shift, 0.0)

    @property
    def kink(self) -> float:
        """tan β_l + tan β_r, positive when the gusset is inside the bend."""
        kink = sum(math.tan(math.radians(p.slope)) for p in self.pieces.values())
        return kink if abs(kink) > _TOL else 0.0


def _cos(p: ChordPiece) -> float:
    return math.cos(math.radians(p.slope))


# ---------------------------------------------------------------- geometry

@dataclass(frozen=True)
class _Axes:
    """Local axes of a piece: origin on its heel at the cut."""

    o: Point
    d: Point
    n: Point

    def at(self, s: float, t: float) -> Point:
        return (self.o[0] + s * self.d[0] + t * self.n[0],
                self.o[1] + s * self.d[1] + t * self.n[1])

    def of(self, p: Point) -> Point:
        u, w = p[0] - self.o[0], p[1] - self.o[1]
        return u * self.d[0] + w * self.d[1], u * self.n[0] + w * self.n[1]


def _directions(p: ChordPiece, side: str) -> tuple[Point, Point]:
    b, k = math.radians(p.slope), -1 if side == "left" else 1
    return (k * math.cos(b), math.sin(b)), (-k * math.sin(b), math.cos(b))


def _axes(joint: SplicedChordJoint, side: str) -> _Axes:
    a = joint.chord_left
    d, n = _directions(a, "left")
    # heel line of the left piece, whose axis goes through the node
    x0, y0 = -a.y * n[0], -a.chord.e - a.y * n[1]
    heel = y0 + (joint.cut - x0) / d[0] * d[1]
    if side == "left":
        return _Axes((joint.cut, heel), d, n)
    return _Axes((joint.cut, heel + joint.shift), *_directions(joint.chord_right, "right"))


def _clip_line(poly: list[Point], p: Point, n: Point) -> list[Point]:
    """The part of a convex polygon on the side of ``n`` of the line through ``p``."""
    out: list[Point] = []
    for i, b in enumerate(poly):
        a = poly[i - 1]
        ha, hb = (((q[0] - p[0]) * n[0] + (q[1] - p[1]) * n[1]) for q in (a, b))
        if (ha >= -1e-9) != (hb >= -1e-9):
            t = ha / (ha - hb)
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        if hb >= -1e-9:
            out.append(b)
    return out


def spliced_outline(joint: SplicedChordJoint, base: GussetJoint) -> list[Point]:
    """Outline of the gusset beyond the edges of the vertical legs, or from the stems, in
    (u, w), counter-clockwise: the hull of the members and of the reach of the pieces, cut
    along the edge of each piece."""
    points: list[Point] = []
    axes = {side: _axes(joint, side) for side in joint.pieces}
    for side, p in joint.pieces.items():
        points += [axes[side].at(s, p.depth) for s in (0.0, p.reach)]
    for side, m in base.members.items():
        b = replace(m, eb=base.node)
        f, j = frame_of(b, -m.offset), joint_of(b)
        half = j.half_width + m.gusset.side
        tongue = [f.at(s, t) for s in (j.s_start + m.gusset.edge, j.s_end)
                  for t in (half, -half)]
        points += _mirror(tongue) if side == "left" else tongue
    hull = _hull(points)
    halves = {}
    for side, sign in (("left", -1.0), ("right", 1.0)):
        ax, p = axes[side], joint.pieces[side]
        half_ = _clip_line(hull, (joint.cut, 0.0), (sign, 0.0))
        halves[side] = _hull([(round(u, 6), round(w, 6))
                              for u, w in _clip_line(half_, ax.at(0.0, p.depth), ax.n)])
    out: list[Point] = []
    for side in ("left", "right"):
        poly, k = halves[side], -1 if side == "left" else 1
        at_cut = [i for i, q in enumerate(poly) if abs(q[0] - joint.cut) < 1e-4]
        # counter-clockwise: the left half starts at the top of the cut, the right at the bottom
        first = (max if k < 0 else min)(at_cut, key=lambda i: poly[i][1])
        out += poly[first:] + poly[:first]
    return [q for i, q in enumerate(out) if math.dist(q, out[i - 1]) > 1e-4]


# ---------------------------------------------------------------- forces

@dataclass(frozen=True)
class Action:
    """Force and moment of a part on the joint, at a point, in (u, w)."""

    at: Point
    H: float
    W: float
    M: float = 0.0

    def moment(self, about: Point) -> float:
        return self.M + (self.at[0] - about[0]) * self.W - (self.at[1] - about[1]) * self.H


def _member_actions(joint: SplicedChordJoint, f: GussetJointForces) -> dict[str, Action]:
    base, out = joint.base, {}
    for side in base.members:
        p, (h, w) = gj._member_force(base, side, f.of(side))
        out[side] = Action(p, h, w)
    return out


def _node(joint: SplicedChordJoint) -> Point:
    return 0.0, -joint.chord_left.chord.e


def chord_beyond(joint: SplicedChordJoint, f: GussetJointForces) -> ChordForces:
    """The right piece by equilibrium of forces, in its own axes."""
    d, n = _directions(joint.chord_right, "right")
    dl, nl = _directions(joint.chord_left, "left")
    acts = _member_actions(joint, f).values()
    H = sum(a.H for a in acts) + f.load_axial + f.chord.N * dl[0] + f.chord.V * nl[0]
    W = sum(a.W for a in acts) + f.load_normal + f.chord.N * dl[1] + f.chord.V * nl[1]
    M = f.chord.M if f.chord_moment_right is None else f.chord_moment_right
    # the action of the right piece, N d − V n, balances (H, W)
    return ChordForces(-(H * d[0] + W * d[1]), M, H * n[0] + W * n[1])


def piece_actions(joint: SplicedChordJoint,
                  f: GussetJointForces) -> tuple[dict[str, Action], float]:
    """(action of each piece on the joint, moment out of balance). The moment that the axes
    and the loads leave at the node goes by halves to the two pieces."""
    node, right = _node(joint), chord_beyond(joint, f)
    out = {}
    for side, x, k in (("left", f.chord, 1.0), ("right", right, -1.0)):
        ax, p = _axes(joint, side), joint.pieces[side]
        at = ax.at(ax.of(node)[0], p.y)
        out[side] = Action(at, x.N * ax.d[0] + k * x.V * ax.n[0],
                           x.N * ax.d[1] + k * x.V * ax.n[1], -k * x.M)
    rest = sum(a.moment(node) for a in out.values()) + sum(
        a.moment(node) for a in _member_actions(joint, f).values())
    return {s: replace(a, M=a.M - rest / 2) for s, a in out.items()}, rest


@dataclass(frozen=True)
class CutForces:
    """Section of the gusset and the plate at the cut."""

    N: float
    """Tension positive."""
    V: float
    M: float
    """About the centroid; positive compresses the side of the members."""
    A: float
    I: float  # noqa: E741
    w: float
    """Centroid."""
    low: float
    """Lower and upper edges of the gusset."""
    top: float
    free: float
    """Length of the free edge at the top of the section."""
    plate: float | None
    """Mid thickness of the plate."""

    def stress(self, w: float) -> float:
        return self.N / self.A - self.M * (w - self.w) / self.I

    def in_gusset(self, t: float, a: float, b: float) -> tuple[float, float]:
        """(force, moment about ``b``) of the stresses of the gusset between two levels, as a
        pull on the rest."""
        if b <= a:
            return 0.0, 0.0
        sa, sb = self.stress(a), self.stress(b)
        F = t * (sa + sb) / 2 * (b - a)
        return F, t * (b - a) ** 2 * (2 * sa + sb) / 6


def _cut_section(joint: SplicedChordJoint, t: float,
                 holes: bool = False) -> tuple[list[tuple[float, float, float]], float, float]:
    """([(area, own inertia, level)], lower edge, plate level) of the section at the cut."""
    axes = {s: _axes(joint, s) for s in joint.pieces}
    low = max(axes[s].at(0.0, p.low)[1] for s, p in joint.pieces.items())
    top = _middle(list(joint.base.outline or ()), joint.cut)[0]
    parts = [(t * (top - low), t * (top - low) ** 3 / 12, (top + low) / 2)]
    level = math.nan
    pl = joint.plate
    if pl is not None:
        level = min(a.o[1] for a in axes.values()) - pl.thickness / 2
        parts.append((pl.width * pl.thickness, pl.width * pl.thickness**3 / 12, level))
        if holes:
            sides = [x.bolts for x in (pl.left, pl.right) if x.bolts is not None]
            lost = max((2 * b.lines * (b.bolt.hole_dimensions[0] + SIXTEENTH) for b in sides),
                       default=0.0)
            parts.append((-lost * pl.thickness, 0.0, level))
    if holes:
        rows = []
        for side, p in joint.pieces.items():
            if isinstance(p.chord, AngleChord) and p.chord.bolts is not None:
                b = p.chord.bolts
                h = b.bolt.hole_dimensions[0] + SIXTEENTH
                rows.append([(-h * t, -t * h**3 / 12, axes[side].at(0.0, p.chord.heel
                                                                    + k * b.gage)[1])
                             for k in range(b.lines)])
        if rows:
            parts += max(rows, key=lambda r: -sum(x[0] for x in r))
    return parts, low, level


def cut_forces(joint: SplicedChordJoint, f: GussetJointForces,
               holes: bool = False) -> list[CutForces]:
    """The section at the cut, seen from its right. A member that crosses the cut and the
    load at the node may be on either side: one entry for each case."""
    base = joint.base
    parts, low, level = _cut_section(joint, base.thickness, holes)
    A = sum(a for a, _, _ in parts)
    wc = sum(a * w for a, _, w in parts) / A
    inertia = sum(i + a * (w - wc) ** 2 for a, i, w in parts)
    top, free = _middle(list(base.outline or ()), joint.cut)
    about = (joint.cut, wc)
    members = _member_actions(joint, f)
    fixed, either = [piece_actions(joint, f)[0]["right"]], []
    for side, m in placed_members(base).items():
        fr, j = frame_of(m, -m.offset), joint_of(m)
        k = -1 if side == "left" else 1
        us = [k * fr.at(s, t)[0] for s in (j.s_end, j.s_start)
              for t in (-j.half_width, j.half_width)]
        if min(us) >= joint.cut - _TOL:
            fixed.append(members[side])
        elif max(us) > joint.cut + _TOL:
            either.append(members[side])
    if f.load_axial or f.load_normal:
        either.append(Action(_node(joint), f.load_axial, f.load_normal))
    out = []
    for mask in range(2 ** len(either)):
        acts = fixed + [a for i, a in enumerate(either) if mask >> i & 1]
        out.append(CutForces(sum(a.H for a in acts), sum(a.W for a in acts),
                             sum(a.moment(about) for a in acts), A, inertia, wc, low, top, free,
                             None if joint.plate is None else level))
    return out


# ---------------------------------------------------------------- helpers

def _own(r: CheckResult, key: str, part: str = "") -> CheckResult:
    check_id = f"{PREFIX}.{part}.{key}" if part else f"{PREFIX}.{key}"
    return r.model_copy(update={"id": check_id, "text_id": f"check.{PREFIX}.{key}"})


def _before(c: Calc, r: CheckResult, clause: str = "") -> CheckResult:
    return gj._before(c, r, clause)


def _worst(results: Iterable[CheckResult]) -> list[CheckResult]:
    best: dict[str, CheckResult] = {}
    for r in results:
        old = best.get(r.id)
        if old is None or (r.applicable and (not old.applicable or r.ratio > old.ratio)):
            best[r.id] = r
    return list(best.values())


def _buckling(c: Calc, L: float, t: float, Fy: float, method: Method) -> float:
    """Available compressive stress of a plate free over ``L`` (§J4.4)."""
    clause = f"{SPEC} §J4.4 (K = {K_SPLICE})"
    lam = c.step("L_c/r", r"\frac{K L \sqrt{12}}{t}", K_SPLICE * L * math.sqrt(12) / t,
                 clause=clause, L=(L, Kind.LENGTH), t=(t, Kind.THICKNESS))
    return c.step(r"F_c", r"\text{available stress in compression}",
                  ke.compression(1.0, Fy, lam, 0.0, method).capacity, Kind.STRESS, clause)


def _free(joint: SplicedChordJoint, plate: bool) -> float:
    """Between the first fasteners of both sides of the gusset or of the plate."""
    total = 0.0
    for side, p in joint.pieces.items():
        b: BraceBolts | None = None
        if plate:
            assert joint.plate is not None
            b = getattr(joint.plate, side).bolts
        elif isinstance(p.chord, AngleChord):
            b = p.chord.bolts
        total += p.setback + (b.end if b is not None else 0.0)
    return total


# ---------------------------------------------------------------- section at the cut

def _cut_steps(x: CutForces, method: Method, combo: str) -> Calc:
    c = Calc(method, combo)
    c.step("N", r"\text{force on one side of the cut}", x.N, Kind.FORCE, STATICS)
    c.step("M", r"\text{about the centroid of the section}", x.M, Kind.MOMENT, STATICS)
    c.step("A", r"\sum A_i", x.A, Kind.AREA, NCHRP)
    c.step("w_c", r"\frac{\sum A_i w_i}{A}", x.w, Kind.LENGTH, NCHRP)
    c.step("r", r"\sqrt{I/A}", math.sqrt(x.I / x.A), Kind.LENGTH, NCHRP)
    return c


def _stress(c: Calc, x: CutForces, w: float) -> float:
    return c.step(r"\sigma", r"\frac{N}{A} - \frac{M (w - w_c)}{A r^2}", x.stress(w),
                  Kind.STRESS, NCHRP, w=(w, Kind.LENGTH))


def _cut_checks(joint: SplicedChordJoint, f: GussetJointForces, method: Method,
                combo: str) -> list[CheckResult]:
    base = joint.base
    steel, t = steel_grade(base.grade, joint.library), base.thickness
    out: list[CheckResult] = []
    for x in cut_forces(joint, f):
        for w in (x.low, x.top):
            c = _cut_steps(x, method, combo)
            s = _stress(c, x, w)
            if s >= 0:
                clause = f"{NCHRP}; {SPEC} §J4.1(a)"
                cap = c.available(steel.Fy, TENSION_YIELD, Kind.STRESS, clause, "F_y")
            elif w == x.low:
                clause = f"{NCHRP}; {SPEC} §J4.4"
                cap = _buckling(c, _free(joint, False), t, steel.Fy, method)
            else:
                clause = f"{NCHRP}; AISC Design Guide 29, Appendix C.4 (free edge buckling)"
                cap = free_edge_strength(c, x.top - x.low, x.free, t, steel.Fy) if x.free else \
                    c.available(steel.Fy, TENSION_YIELD, Kind.STRESS, clause, "F_y")
            out.append(_own(c.result("x", clause, abs(s), cap, Kind.STRESS), "cut_gusset"))
        r = ke.shear_yielding(t * (x.top - x.low), steel.Fy, abs(x.V), method, combo)
        out.append(_own(r, "cut_shear"))
        if joint.plate is not None and x.plate is not None:
            pl, ps = joint.plate, steel_grade(joint.plate.grade, joint.library)
            c = _cut_steps(x, method, combo)
            s = _stress(c, x, x.plate - pl.thickness / 2)
            clause = f"{NCHRP}; {SPEC} §J4.1(a), §J4.4"
            cap = c.available(ps.Fy, TENSION_YIELD, Kind.STRESS, clause, "F_y") if s >= 0 else \
                _buckling(c, _free(joint, True), pl.thickness, ps.Fy, method)
            out.append(_own(c.result("x", clause, abs(s), cap, Kind.STRESS), "cut_plate"))
    for x in cut_forces(joint, f, holes=True):
        clause = f"{NCHRP}; {SPEC} §J4.1(b)"
        c = _cut_steps(x, method, combo)
        s = _stress(c, x, x.low if x.stress(x.low) > x.stress(x.top) else x.top)
        cap = c.available(steel.Fu, TENSION_RUPTURE, Kind.STRESS, clause, "F_u")
        out.append(_own(c.result("x", clause, max(s, 0.0), cap, Kind.STRESS, s > 0),
                        "cut_gusset_rupture"))
        if joint.plate is not None and x.plate is not None:
            ps = steel_grade(joint.plate.grade, joint.library)
            c = _cut_steps(x, method, combo)
            s = _stress(c, x, x.plate - joint.plate.thickness / 2)
            cap = c.available(ps.Fu, TENSION_RUPTURE, Kind.STRESS, clause, "F_u")
            out.append(_own(c.result("x", clause, max(s, 0.0), cap, Kind.STRESS, s > 0),
                            "cut_plate_rupture"))
    return _worst(out)


# ---------------------------------------------------------------- pieces

@dataclass(frozen=True)
class _Split:
    """What one piece hands to the plate and to the gusset at one case of the cut."""

    plate: float
    """Force of the plate along the chord at the cut, tension positive."""
    web: Action
    """On the gusset, through the vertical legs or the stem."""
    edge: Action
    """The part of ``web`` that crosses the edge of the legs into the rest of the gusset."""


def _splits(joint: SplicedChordJoint, side: str, f: GussetJointForces) -> list[_Split]:
    p, ax = joint.pieces[side], _axes(joint, side)
    act = piece_actions(joint, f)[0][side]
    k = -1.0 if side == "left" else 1.0
    out = []
    for x in cut_forces(joint, f):
        F = 0.0
        web = act
        if joint.plate is not None and x.plate is not None:
            # the plate pulls the piece inwards at its level
            F = x.stress(x.plate) * joint.plate.width * joint.plate.thickness
            pull = Action((joint.cut, x.plate), -k * F, 0.0)
            web = replace(act, H=act.H + pull.H, M=act.M + pull.moment(act.at))
        toe = ax.at(0.0, p.depth)
        Fs, Ms = x.in_gusset(joint.base.thickness, x.low, toe[1])
        # the strip of the gusset between the legs pulls it inwards too; Ms about the toe
        strip = Action(toe, -k * Fs, 0.0, -k * Ms)
        edge = replace(web, H=web.H + strip.H, M=web.M + strip.moment(web.at))
        out.append(_Split(F, web, edge))
    return out


def _peak(points: list[tuple[Point, Point]], a: Action,
          line: bool) -> tuple[float, float, float]:
    """(largest force per unit, size of the group, radius of gyration) of a group of weld
    lines, given by their ends, or of bolts, by the elastic method."""
    sizes = [math.dist(p, q) if line else 1.0 for p, q in points]
    n = sum(sizes)
    mid = [((p[0] + q[0]) / 2, (p[1] + q[1]) / 2) for p, q in points]
    g = (sum(s * m[0] for s, m in zip(sizes, mid, strict=True)) / n,
         sum(s * m[1] for s, m in zip(sizes, mid, strict=True)) / n)
    ip = sum(s * math.dist(m, g) ** 2 + (s**3 / 12 if line else 0.0)
             for s, m in zip(sizes, mid, strict=True))
    M = a.moment(g)
    if ip <= _TOL:
        if abs(M) > 1.0:
            raise ValueError("one bolt cannot take the moment of the chord")
        ip = 1.0
    peak = max(math.hypot(a.H / n - M * (q[1] - g[1]) / ip, a.W / n + M * (q[0] - g[0]) / ip)
               for pair in points for q in pair)
    return peak, n, math.sqrt(ip / n)


def _group_steps(joint: SplicedChordJoint, side: str, x: _Split, method: Method,
                 combo: str) -> Calc:
    ax = _axes(joint, side)
    c = Calc(method, combo)
    if joint.plate is not None:
        c.step("F_{pl}", r"\sigma_{pl} A_{pl}", x.plate, Kind.FORCE, NCHRP)
    c.step("F_g", r"\text{to the gusset, along the piece}",
           x.web.H * ax.d[0] + x.web.W * ax.d[1], Kind.FORCE, STATICS)
    c.step("V_g", r"\text{across it}", x.web.H * ax.n[0] + x.web.W * ax.n[1], Kind.FORCE,
           STATICS)
    return c


def _bolt_capacity(c: Calc, b: BraceBolts, planes: int, factor: float,
                   parts: list[tuple[str, float, float, float]], clause: str) -> float:
    """Strength of the weakest bolt of a group; ``parts``: (name, thickness, F_u, least clear
    distance)."""
    d = b.bolt.diameter
    rv = c.step("r_v", r"k_{fill} n_s F_{nv} A_b", factor * planes * b.bolt.Fnv * b.bolt.area,
                Kind.FORCE, clause, n_s=(planes, D), k_fill=(factor, D))
    values = [rv]
    for name, t, Fu, lc in parts:
        values.append(c.step(f"r_{{{name}}}", r"\min(2.4 d,\ 1.2 l_c) t F_u",
                             min(2.4 * d, 1.2 * max(lc, 0.0)) * t * Fu, Kind.FORCE, clause,
                             l_c=(lc, Kind.LENGTH), t=(t, Kind.THICKNESS)))
    rn = c.step("r_n", r"\min(r_i)", min(values), Kind.FORCE, clause)
    return c.available(rn, BOLT, Kind.FORCE, clause, "r_n")


def _web_bolt_points(p: ChordPiece, ax: _Axes) -> list[tuple[Point, Point]]:
    assert isinstance(p.chord, AngleChord) and p.chord.bolts is not None
    b = p.chord.bolts
    pts = [ax.at(p.setback + b.end + i * b.pitch, p.chord.heel + k * b.gage)
           for i in range(b.rows) for k in range(b.lines)]
    return [(q, q) for q in pts]


def _web_length(p: ChordPiece) -> float:
    """Of the welds or bolts to the gusset along the piece."""
    c = p.chord
    if isinstance(c, TeeChord):
        return p.reach - p.setback
    if c.bolts is None:
        return max(c.toe_length or p.reach - p.setback, c.heel_length)
    return (c.bolts.rows - 1) * c.bolts.pitch


def _web_checks(joint: SplicedChordJoint, side: str, x: _Split, method: Method,
                combo: str) -> list[CheckResult]:
    """Welds or bolts of a piece to the gusset, and what is next to them."""
    p, ax, base = joint.pieces[side], _axes(joint, side), joint.base
    ch, name = p.chord, f"chord_{side}"
    st, gs = steel_grade(ch.grade, joint.library), steel_grade(base.grade, joint.library)
    FEXX, tg = ELECTRODES[joint.electrode].FEXX, base.thickness
    out: list[CheckResult] = []
    along = x.web.H * ax.d[0] + x.web.W * ax.d[1]
    if isinstance(ch, TeeChord) or ch.bolts is None:
        if isinstance(ch, TeeChord):
            lines, count, size = [(p.reach - p.setback, p.depth)], 1, ch.throat
        else:
            lines, count, size = [(ch.toe_length or p.reach - p.setback, p.depth)], 2, ch.weld
            if ch.heel_length > 0:
                lines.append((ch.heel_length, 0.0))
        ends = [(ax.at(p.setback, t), ax.at(p.setback + length, t)) for length, t in lines]
        peak, length, r = _peak(ends, x.web, True)
        clause = f"{SPEC} §J2.4; {MANUAL}, Part 8 (elastic method)"

        def weld_calc() -> tuple[Calc, float]:
            c = _group_steps(joint, side, x, method, combo)
            c.step("l", r"\sum l_i", count * length, Kind.LENGTH, clause)
            c.step("r_p", r"\sqrt{I_p/l}", r, Kind.LENGTH, clause)
            return c, c.step("f", r"\text{largest force per length of one weld}", peak / count,
                             Kind.FORCE_PER_LENGTH, clause)

        if isinstance(ch, AngleChord) or ch.throat > 0:
            c, q = weld_calc()
            throat = size / math.sqrt(2) if isinstance(ch, AngleChord) else size
            rn = c.step("r_n", r"0.60 F_{EXX} E", 0.6 * FEXX * throat, Kind.FORCE_PER_LENGTH,
                        clause, E=(throat, Kind.THICKNESS))
            out.append(_own(c.result("x", clause, q, c.available(
                rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n"), Kind.FORCE_PER_LENGTH),
                "web_weld", name))
        c, q = weld_calc()
        clause = f"{SPEC} §J4.2(b)"
        if isinstance(ch, AngleChord):
            rn = c.step("r_n", r"0.60 \min\left(F_{u,L} t_L,\ \frac{F_{u,g} t_g}{2}\right)",
                        0.6 * min(st.Fu * ch.t, gs.Fu * tg / 2), Kind.FORCE_PER_LENGTH, clause)
        else:
            rn = c.step("r_n", r"0.60 \min(F_{u,s} t_s,\ F_{u,g} t_g)",
                        0.6 * min(st.Fu * ch.tw, gs.Fu * tg), Kind.FORCE_PER_LENGTH, clause)
        out.append(_own(c.result("x", clause, q, c.available(
            rn, SHEAR_RUPTURE, Kind.FORCE_PER_LENGTH, clause, "r_n"), Kind.FORCE_PER_LENGTH),
            "web_base_metal", name))
    else:
        b = ch.bolts
        clause = f"{SPEC} §J3.7, §J3.11; {MANUAL}, Part 7 (elastic method)"
        c = _group_steps(joint, side, x, method, combo)
        peak, _, _ = _peak(_web_bolt_points(p, ax), x.web, False)
        peak = c.step("r_r", r"\text{most loaded bolt}", peak, Kind.FORCE, clause)
        dh = b.bolt.hole_dimensions[0]
        between = [b.pitch - dh] if b.rows > 1 else []
        between += [b.gage - dh] if b.lines > 1 else []
        toe = p.depth - ch.heel - (b.lines - 1) * b.gage
        far = p.reach - p.setback - b.end - (b.rows - 1) * b.pitch
        lg = min([far - dh / 2, ch.heel - ch.recess - dh / 2, *between])
        la = min([b.end - dh / 2, toe - dh / 2, *between])
        cap = _bolt_capacity(c, b, 2, 1.0, [("g", tg, gs.Fu, lg), ("L", 2 * ch.t, st.Fu, la)],
                             clause)
        out.append(_own(c.result("x", clause, peak, cap, Kind.FORCE), "web_bolts", name))
        # block shear when the piece is pulled out of the gusset
        hole, run = dh + SIXTEENTH, (b.rows - 1) * b.pitch
        for key, t, s, end, side_ in (("web_block_shear", 2 * ch.t, st, b.end, toe),
                                      ("gusset_block_shear", tg, gs, far,
                                       ch.heel - ch.recess)):
            gross, wide = (end + run) * t, (side_ + (b.lines - 1) * b.gage) * t
            r_ = ke.block_shear(gross, gross - (b.rows - 0.5) * hole * t,
                                wide - (b.lines - 0.5) * hole * t, s.Fy, s.Fu,
                                max(along, 0.0), method, 1.0, combo)
            out.append(_own(_before(_group_steps(joint, side, x, method, combo), r_), key, name)
                       .model_copy(update={"applicable": along > 0}))
    # the gusset, and the stem, along the edge of the piece
    mid = ax.at((p.setback + p.reach) / 2, p.depth)
    N = x.edge.H * ax.n[0] + x.edge.W * ax.n[1]
    V = x.edge.H * ax.d[0] + x.edge.W * ax.d[1]
    M, L = x.edge.moment(mid), p.reach - p.setback
    out.append(_own(interface_yield(N, V, M, L, tg, gs.Fy, method, combo, "x"), "gusset_edge",
                    name))
    if isinstance(ch, TeeChord):
        out.append(_own(interface_yield(N, V, M, L, ch.tw, st.Fy, method, combo, "x"),
                        "stem_edge", name))
    return out


def _flange_checks(joint: SplicedChordJoint, side: str, x: _Split, method: Method,
                   combo: str) -> list[CheckResult]:
    """Fasteners of the plate to a piece, the plate and the outstanding legs there."""
    pl = joint.plate
    assert pl is not None
    p, ps = joint.pieces[side], getattr(pl, side)
    ch, name = p.chord, f"chord_{side}"
    st, gs = steel_grade(ch.grade, joint.library), steel_grade(pl.grade, joint.library)
    tf, half = p.flange
    F = x.plate / _cos(p)
    # part of the push of the bend that pulls this side of the plate off the chord
    push = -x.plate * joint.kink
    off = max(push, 0.0) / 2

    def start() -> Calc:
        c = Calc(method, combo)
        c.step("F", r"\frac{\sigma_{pl} A_{pl}}{\cos\beta}", F, Kind.FORCE, NCHRP,
               beta=(p.slope, D))
        return c

    out: list[CheckResult] = []
    c = start()
    clause = f"{SPEC} §J4.1(a), §J4.4 (outstanding legs or flange)"
    legs = 2 * half * tf
    rn = c.step("R_n", "F_y A_f", st.Fy * legs, Kind.FORCE, clause, A_f=(legs, Kind.AREA))
    out.append(_own(c.result("x", clause, abs(F), c.available(
        rn, TENSION_YIELD, Kind.FORCE, clause), Kind.FORCE), "flange_yield", name))
    if ps.bolts is None:
        clause = f"{SPEC} §J2.4, §J2.2b(d)"
        c = start()
        eff = c.step("l_e", r"\beta_l l", kw.fillet_effective_length(ps.weld, ps.length, True),
                     Kind.LENGTH, clause, l=(ps.length, Kind.LENGTH))
        f = c.step("f", r"\frac{|F|}{2 l_e}", abs(F) / (2 * eff), Kind.FORCE_PER_LENGTH, clause)
        if off > 0:
            near = min(ps.length, pl.width / 2)
            f = c.step("f", r"\sqrt{f^2 + \left(\frac{q}{4 l_q}\right)^2}",
                       math.hypot(f, off / (2 * near)), Kind.FORCE_PER_LENGTH,
                       f"{clause}; bend of the plate", q=(2 * off, Kind.FORCE),
                       l_q=(near, Kind.LENGTH))
        FEXX = ELECTRODES[joint.electrode].FEXX
        rn = c.step("r_n", r"0.60 F_{EXX} (0.707 w)", 0.6 * FEXX * ps.weld / math.sqrt(2),
                    Kind.FORCE_PER_LENGTH, clause, w=(ps.weld, Kind.THICKNESS))
        out.append(_own(c.result("x", clause, f, c.available(
            rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n"), Kind.FORCE_PER_LENGTH),
            "plate_weld", name))
        base = _own(ke.shear_rupture(2 * ps.length * min(tf * st.Fu, pl.thickness * gs.Fu)
                                     / st.Fu, st.Fu, abs(F), method, combo),
                    "plate_base_metal", name)
        return [*out, _before(start(), base)]
    b, n = ps.bolts, ps.count
    filler = joint.filler[0 if side == "left" else 1]
    factor = filler_factor(filler, joint.filler_developed)
    clause = f"{SPEC} §J3.7, §J3.11" + (", §J5.2" if factor < 1 else "")
    c = start()
    r = c.step("r_r", r"\frac{|F|}{n}", abs(F) / n, Kind.FORCE, clause, n=(n, D))
    dh = b.bolt.hole_dimensions[0]
    inner = [b.pitch - dh] if b.rows > 1 else []
    lf = min([b.end - dh / 2, *inner]) if F > 0 else min([math.inf, *inner])
    lp = min([ps.edge - dh / 2, *inner]) if F > 0 else min([math.inf, *inner])
    big = 2 * b.bolt.diameter
    cap = _bolt_capacity(c, b, 1, factor, [("L", tf, st.Fu, min(lf, big)),
                                           ("p", pl.thickness, gs.Fu, min(lp, big))], clause)
    out.append(_own(c.result("x", clause, r, cap, Kind.FORCE), "plate_bolts", name))
    if off > 0:
        t_ = off / (2 * b.lines)
        r_ = kb.bolt_tension_shear(b.bolt, t_, abs(F) / n, method, combo=combo)
        out.append(_own(_before(start(), r_), "plate_bolts_tension", name))
    # block shear of the legs and of the plate
    hole, run = dh + SIXTEENTH, (b.rows - 1) * b.pitch
    span = (b.lines - 1) * b.gage
    toe = half - b.gage_heel - span
    gross = (b.end + run) * tf
    r_ = ke.block_shear(2 * gross, 2 * (gross - (b.rows - 0.5) * hole * tf),
                        2 * (toe + span - (b.lines - 0.5) * hole) * tf, st.Fy, st.Fu,
                        max(F, 0.0), method, 1.0, combo)
    out.append(_own(_before(start(), r_), "flange_block_shear", name)
               .model_copy(update={"applicable": F > 0}))
    middle = joint.base.thickness if isinstance(ch, AngleChord) else 0.0
    inside = 2 * b.gage_heel + middle
    edge = (pl.width - inside) / 2 - span
    gross = (ps.edge + run) * pl.thickness
    net = gross - (b.rows - 0.5) * hole * pl.thickness
    blocks = [2 * (edge + span - (b.lines - 0.5) * hole),
              inside + 2 * span - (2 * b.lines - 1) * hole]
    r_ = ke.block_shear(2 * gross, 2 * net, min(blocks) * pl.thickness, gs.Fy, gs.Fu,
                        max(F, 0.0), method, 1.0, combo)
    out.append(_own(_before(start(), r_), "plate_block_shear", name)
               .model_copy(update={"applicable": F > 0}))
    return out


def _plate_checks(joint: SplicedChordJoint, force: float, method: Method,
                  combo: str) -> list[CheckResult]:
    """Net section of the plate and its bend."""
    pl = joint.plate
    assert pl is not None
    steel = steel_grade(pl.grade, joint.library)
    F = force / min(_cos(p) for p in joint.pieces.values())
    Ag = pl.width * pl.thickness
    lines = [2 * s.bolts.lines * (s.bolts.bolt.hole_dimensions[0] + SIXTEENTH)
             for s in (pl.left, pl.right) if s.bolts is not None]
    out: list[CheckResult] = []
    clause = f"{SPEC} §J4.1(b)"
    c = Calc(method, combo)
    if lines:
        an = c.step("A_n", r"(b - n (d_h + 1/16)) t", (pl.width - max(lines)) * pl.thickness,
                    Kind.AREA, clause, b=(pl.width, Kind.LENGTH))
        ae = c.step("A_e", r"\min(A_n, 0.85 A_g)", min(an, 0.85 * Ag), Kind.AREA, clause)
    else:
        least = min(s.length for s in (pl.left, pl.right))
        U = c.step("U", r"\frac{3 l^2}{3 l^2 + b^2}", 3 * least**2 / (3 * least**2 + pl.width**2),
                   clause=f"{SPEC} Table D3.1, Case 4", l=(least, Kind.LENGTH),
                   b=(pl.width, Kind.LENGTH))
        ae = c.step("A_e", "U A_g", U * Ag, Kind.AREA, clause)
    r = ke.tension_rupture(ae, steel.Fu, max(F, 0.0), method, combo)
    out.append(_own(_before(c, r), "plate_rupture").model_copy(update={"applicable": F > 0}))
    if joint.kink:
        clause = f"{SPEC} §H1.1, §J4.5; {STATICS}"
        c = Calc(method, combo)
        q = c.step("q", r"|F_{pl}| |\tan\beta_l + \tan\beta_r|", abs(force * joint.kink),
                   Kind.FORCE, clause, F_pl=(force, Kind.FORCE))
        L = _free(joint, True)
        M = c.step("M_r", r"\frac{q L}{4}", q * L / 4, Kind.MOMENT, clause, L=(L, Kind.LENGTH))
        mc = c.available(c.step("M_n", r"\frac{F_y b t^2}{4}",
                                steel.Fy * pl.width * pl.thickness**2 / 4, Kind.MOMENT, clause),
                         FLEXURE, Kind.MOMENT, clause, "M_n")
        stress = steel.Fy * TENSION_YIELD.phi if method is Method.LRFD else \
            steel.Fy / TENSION_YIELD.omega
        if F < 0:
            stress = _buckling(c, L, pl.thickness, steel.Fy, method)
        pc = c.step("P_c", "F_c b t", stress * Ag, Kind.FORCE, clause)
        a = abs(F) / pc
        ratio = c.step(r"\eta", r"\frac{P_r}{P_c} + \frac{8}{9}\frac{M_r}{M_c}" if a >= 0.2 else
                       r"\frac{P_r}{2 P_c} + \frac{M_r}{M_c}",
                       a + 8 / 9 * M / mc if a >= 0.2 else a / 2 + M / mc, clause=clause)
        out.append(_own(c.result("x", clause, ratio, 1.0, D), "plate_bend"))
    return out


def _piece_checks(joint: SplicedChordJoint, side: str, x: ChordForces, rest: float,
                  method: Method, combo: str) -> list[CheckResult]:
    """Section of a piece beyond the gusset, without member buckling, and at its first bolts
    or at the end of its welds."""
    p, name = joint.pieces[side], f"chord_{side}"
    ch, st = p.chord, steel_grade(p.chord.grade, joint.library)
    out = [_own(open_section(ch, st.Fy, x, rest, method, combo), "chord_section", name)]
    clause = f"{SPEC} §G3"
    c = Calc(method, combo)
    out.append(_own(open_shear(ch, st.Fy, c, abs(x.V), clause), "chord_shear", name))
    clause = f"{SPEC} §D2(b), §D3, Table D3.1"
    c = Calc(method, combo)
    lost = 0.0
    if isinstance(ch, AngleChord) and ch.bolts is not None:
        lost += 2 * ch.bolts.lines * (ch.bolts.bolt.hole_dimensions[0] + SIXTEENTH) * ch.t
    ps: PlateSide | None = None if joint.plate is None else getattr(joint.plate, side)
    if ps is not None and ps.bolts is not None:
        lost += 2 * ps.bolts.lines * (ps.bolts.bolt.hole_dimensions[0] + SIXTEENTH) * p.flange[0]
    an = c.step("A_n", r"A_g - \sum (d_h + 1/16) t", ch.area - lost, Kind.AREA, clause,
                A_g=(ch.area, Kind.AREA))
    if ps is not None:
        U = c.step("U", r"1.0\ (\text{all elements connected, Case 1})", 1.0, clause=clause)
    else:
        xbar = ch.xbar if isinstance(ch, AngleChord) else ch.e
        lj = _web_length(p)
        U = max(1 - xbar / lj, 0.0) if lj > 0 else 0.0
        if isinstance(ch, AngleChord) and ch.bolts is None:
            U *= 3 * lj**2 / (3 * lj**2 + ch.leg**2)
        U = c.step("U", r"1 - \bar{x}/l\ (\text{welds: Case 4})", max(U, 1e-6), clause=clause,
                   x=(xbar, Kind.LENGTH), l=(lj, Kind.LENGTH))
    rn = c.step("P_n", "F_u A_n U", st.Fu * an * U, Kind.FORCE, clause)
    out.append(_own(c.result("x", clause, max(x.N, 0.0), c.available(
        rn, TENSION_RUPTURE, Kind.FORCE, clause, "P_n"), Kind.FORCE, x.N > 0), "chord_rupture",
        name))
    return out


# ---------------------------------------------------------------- gusset between members

def _between_checks(joint: SplicedChordJoint, f: GussetJointForces,
                    splits: Mapping[str, list[_Split]], method: Method,
                    combo: str) -> list[CheckResult]:
    """Gusset beyond the edge of the chord, at the sections between members that are not at
    the cut: equilibrium of the part away from the cut, with the forces on that edge as two
    blocks, one on each half."""
    base = joint.base
    steel, t = steel_grade(base.grade, joint.library), base.thickness
    acts = _member_actions(joint, f)
    names = list(base.members)
    out: list[CheckResult] = []
    for a, b, x in gj._cuts(base):
        side = "left" if x < joint.cut else "right"
        p, ax = joint.pieces[side], _axes(joint, side)
        s0 = abs(x - joint.cut) / _cos(p)
        if s0 <= p.setback or s0 >= p.reach:
            continue
        outer = names[:names.index(b)] if side == "left" else names[names.index(b):]
        top, free = _middle(list(base.outline or ()), x)
        low = ax.at(s0, p.depth)[1]
        h, about = top - low, (x, (top + low) / 2)
        k = -1.0 if side == "left" else 1.0
        L = p.reach - p.setback
        mid = p.setback + L / 2
        for sp in splits[side]:
            H, W = sum(acts[m].H for m in outer), sum(acts[m].W for m in outer)
            M = sum(acts[m].moment(about) for m in outer)
            moment = sp.edge.moment(ax.at(mid, p.depth))
            # turn of n from d: +1 on the right piece, −1 on the left one
            q = 4 * moment / L**2 * k
            for s1, s2, bend in ((s0, mid, -q), (max(s0, mid), p.reach, q)):
                if s2 <= s1:
                    continue
                n = (sp.edge.H * ax.n[0] + sp.edge.W * ax.n[1]) / L + bend
                v = (sp.edge.H * ax.d[0] + sp.edge.W * ax.d[1]) / L
                part = Action(ax.at((s1 + s2) / 2, p.depth),
                              (n * ax.n[0] + v * ax.d[0]) * (s2 - s1),
                              (n * ax.n[1] + v * ax.d[1]) * (s2 - s1))
                H, W, M = H + part.H, W + part.W, M + part.moment(about)
            c = Calc(method, combo)
            c.step("u", r"\text{section, from the node}", x, Kind.LENGTH, GEOMETRY)
            r = interface_yield(k * H, W, M, h, t, steel.Fy, method, combo, "x")
            out.append(_own(_before(c, r), "gusset_middle", f"{a}_{b}"))
            top_stress = 4 * abs(M) / (h * h * t) - k * H / (h * t)
            if top_stress > 0 and free > 0:
                c = Calc(method, combo)
                clause = "AISC Design Guide 29, Appendix C.4 (free edge buckling)"
                fa = c.step("f_a", r"\frac{4 |M|}{h^2 t} - \frac{N}{h t}", top_stress,
                            Kind.STRESS, clause, N=(k * H, Kind.FORCE), M=(M, Kind.MOMENT),
                            h=(h, Kind.LENGTH))
                cap = free_edge_strength(c, h, free, t, steel.Fy)
                out.append(_own(c.result("x", clause, fa, cap, Kind.STRESS), "gusset_free_edge",
                                f"{a}_{b}"))
    return out


# ---------------------------------------------------------------- checks

def check_spliced_chord(joint: SplicedChordJoint, forces: GussetJointForces,
                        method: Method = Method.LRFD, combo: str = "") -> list[CheckResult]:
    """Checks of the joint under one combination, without the detailing. Those of the members
    keep the identifiers of :mod:`.gusset_joint`."""
    base = joint.base
    library: Library = joint.library
    out: list[CheckResult] = []
    for side, m in placed_members(base).items():
        P = forces.of(side)
        results = check_brace_end(m, P, -m.offset, None, method, combo, library, on_axis=True)
        # the distance to the pieces is in the detailing
        out += [gj._retitled(r) for r in results if not r.id.endswith(".clearance")]
        if P < 0:
            partial = gj._partial_shear(base, side, -P, method, combo)
            if partial is not None:
                out.append(partial)
    out += _cut_checks(joint, forces, method, combo)
    actions, rest = piece_actions(joint, forces)
    chords = {"left": forces.chord, "right": chord_beyond(joint, forces)}
    splits = {side: _splits(joint, side, forces) for side in actions}
    for side, cases in splits.items():
        for x in cases:
            out += _web_checks(joint, side, x, method, combo)
            if joint.plate is not None:
                out += _flange_checks(joint, side, x, method, combo)
        out += _piece_checks(joint, side, chords[side], rest, method, combo)
    if joint.plate is not None:
        for x in splits["left"]:
            out += _plate_checks(joint, x.plate, method, combo)
    out += _between_checks(joint, forces, splits, method, combo)
    return _worst(out)


def _flag(key: str, need: float, have: float, symbols: tuple[str, str], part: str = "",
          kind: Kind = Kind.LENGTH) -> CheckResult:
    r = gj._flag(key, need, have, symbols, kind=kind)
    return _own(r, key, part)


def _bolt_details(b: BraceBolts, edges: Iterable[float], t: float, key: str,
                  part: str) -> list[CheckResult]:
    near = list(edges)
    pitch = b.pitch if b.rows > 1 else None
    out = [_own(r, f"{key}_{r.id.split('.')[-1]}", part)
           for r in kb.bolt_spacing_checks(b.bolt, pitch, min(near), t)]
    if b.lines > 1:
        out += [_own(r, f"{key}_gage_{r.id.split('.')[-1]}", part)
                for r in kb.bolt_spacing_checks(b.bolt, b.gage, None, t)]
    return out


def spliced_chord_detailing(joint: SplicedChordJoint) -> list[CheckResult]:
    """Checks that do not depend on the loads: fasteners of the pieces and of the plate, and
    parts clear of each other."""
    base, out = joint.base, []
    t = base.thickness
    outlines = {}
    pieces = {side: [_axes(joint, side).at(s, w) for s, w in (
        (p.setback, 0.0), (p.reach + 10 * p.depth, 0.0), (p.reach + 10 * p.depth, p.depth),
        (p.setback, p.depth))] for side, p in joint.pieces.items()}
    for side, m in placed_members(base).items():
        poly = _outline(m, -m.offset)
        corners = end_corners(m, -m.offset)
        outlines[side] = _mirror(poly) if side == "left" else poly
        tips = _mirror(corners) if side == "left" else corners
        # the end of the member, against the line of each piece
        gap = min(_polygon_gap(outlines[side], q) for q in pieces.values())
        if any(_axes(joint, s).of(q)[1] < p.depth for q in tips
               for s, p in joint.pieces.items() if (q[0] < joint.cut) == (s == "left")):
            gap = 0.0
        out.append(_flag("clearance", CLEARANCE, gap, ("g_{min}", "g"), side))
        if m.connector_spacing > 0:
            out.append(gj._own(gj._connectors(m, t), "connector_spacing", side))
    for a, b, _ in gj._cuts(base):
        out.append(_flag("clearance_members", CLEARANCE, _polygon_gap(outlines[a], outlines[b]),
                         ("g_{min}", "g"), f"{a}_{b}"))
    for side, p in joint.pieces.items():
        ch, name, run = p.chord, f"chord_{side}", p.reach - p.setback
        if isinstance(ch, TeeChord):
            if ch.throat > 0:
                out.append(_flag("web_weld_fit", ch.throat, min(t, ch.tw), ("E", "t"), name,
                                 Kind.THICKNESS))
        elif ch.bolts is None:
            lengths = [ch.toe_length or run] + ([ch.heel_length] if ch.heel_length else [])
            out += [_own(r, f"web_weld_{r.id.split('.')[-1]}", name)
                    for r in kw.fillet_size_checks(ch.weld, min(lengths), min(t, ch.t), ch.t)]
            out.append(_flag("web_weld_fit", max(lengths), run, ("l", "L"), name))
        else:
            b_ = ch.bolts
            out += _bolt_details(b_, (
                b_.end, run - b_.end - (b_.rows - 1) * b_.pitch, ch.heel - ch.recess,
                ch.leg - ch.heel - (b_.lines - 1) * b_.gage), min(t, ch.t), "web_bolt", name)
        if joint.plate is None:
            continue
        pl, ps = joint.plate, getattr(joint.plate, side)
        tf, half = p.flange
        middle = t if isinstance(ch, AngleChord) else 0.0
        if isinstance(ch, AngleChord):
            # the gusset between the legs does not reach the plate
            out.append(_flag("gusset_recess", ch.leg - ch.recess, ch.leg, ("h_g", "b_L"), name))
        full = 2 * half + middle
        if ps.bolts is None:
            out += [_own(r, f"plate_weld_{r.id.split('.')[-1]}", name)
                    for r in kw.fillet_size_checks(ps.weld, ps.length, min(tf, pl.thickness),
                                                   min(tf, pl.thickness))]
            # a shelf for the fillet on the plate or on the legs
            out.append(_flag("plate_weld_fit", 2 * ps.weld, abs(full - pl.width),
                             ("2w", "|b - b_f|"), name))
            continue
        b_, span = ps.bolts, (ps.bolts.lines - 1) * ps.bolts.gage
        toe = half - b_.gage_heel - span
        edge = (pl.width - middle) / 2 - b_.gage_heel - span
        out += _bolt_details(b_, (b_.end, ps.edge, toe, edge), min(tf, pl.thickness),
                             "plate_bolt", name)
        # room for the bolt head next to the vertical leg or the stem
        web = ch.t if isinstance(ch, AngleChord) else ch.tw / 2
        out.append(_flag("plate_bolt_clearance", web + 1.25 * b_.bolt.diameter, b_.gage_heel,
                         ("g_{min}", "g"), name))
    return out


def check_spliced_chord_envelope(joint: SplicedChordJoint,
                                 cases: Iterable[tuple[str, GussetJointForces]],
                                 method: Method = Method.LRFD) -> list[CheckResult]:
    """Governing result of each check over the combinations, with the detailing."""
    results = [r for name, f in cases for r in check_spliced_chord(joint, f, method, name)]
    return [*_worst(results), *spliced_chord_detailing(joint)]
