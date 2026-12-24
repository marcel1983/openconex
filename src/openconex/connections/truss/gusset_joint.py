# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss joints with a gusset plate: K, N, KT and T with a continuous chord.

One, two or three members (:class:`JointMember`: single or double angles, bolted or welded,
and HSS, slotted and welded or bolted through a plate) meet at one gusset that is joined to
a chord which runs through the joint:

* :class:`AngleChord`: two angles back to back with the gusset between them, welded along
  the toes (and the heels) of the vertical legs or bolted through them;
* :class:`TeeChord`: a WT whose stem the gusset extends, with a CJP or a PJP groove weld;
* :class:`HSSChord`: a rectangular HSS with the gusset fillet-welded to the middle of a
  face, or passing through the tube.

Coordinates, seen in elevation: ``u`` runs along the chord to the right from the node and
``w`` away from the chord, from the *edge*: the toe of the vertical legs, the edge of the
stem or the face of the tube. The axis of the chord is at ``w = −e``. Each member leaves at
its angle γ with the chord: ``right`` leans to the right, ``left`` to the left and
``middle`` is perpendicular to it. Tension is positive.

Forces. The members act on the gusset along their centroidal axes, so that axes that do not
meet at one point, or bolts that are not on the centroid of an angle, add a moment. The
gusset hands to the chord the resultant of the members, not the force of the chord:

    N = Σ P sin γ        (away from the chord positive)
    V = Σ ± P cos γ      (to the right positive)
    M = Σ [(u − u_c) P sin γ − w (± P cos γ)]   (tension on the right half positive)

The other side of the chord comes from equilibrium with the load applied at the node.

Checks: each member, its joint and the gusset around it (:mod:`..bracing.brace`); the gusset
along the chord and at the section between each two members (Manual Eq. 9-1; Design Guide 29,
Fig. 4-5 to 4-7), with its free edge (Appendix C.4); the *partial shear plane* beside each
compression diagonal; the joint of the gusset to the chord; the face of an HSS chord
(Design Guide 24, Table 8-2); and the section of the chord on each side of the joint.

Partial shear plane. In compact gussets the plate next to a compression diagonal may yield
in shear along the chord or along the adjacent member before the Whitmore section buckles
(NCHRP Project 12-84, bridge gussets). It is not in AISC 360-22 by that name; here its
strength is 0.60 F_y L t / cos θ with the factors of compression (φ = 0.90, Ω = 1.67).

Only the joint is checked: the buckling of the members and of the chord belongs to the
design of the truss. Not covered: seismic design (AISC 341) and fatigue.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Any

from openconex.connections.bracing.brace import (
    CLEARANCE,
    GEOMETRY,
    MANUAL,
    SIXTEENTH,
    Brace,
    BraceBolts,
    BraceKind,
    Library,
    Point,
    _clip,
    _hull,
    check_brace_end,
    fillet_line,
    frame_of,
    interface_yield,
    joint_of,
    steel_grade,
)
from openconex.connections.bracing.chevron import MiddleForces, _middle, _middle_checks, _mirror
from openconex.connections.bracing.corner import _outline, _polygon_gap
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL, ELECTRODES, SteelGrade
from openconex.core.model import HSSKind, HSSShape
from openconex.core.shapes import aisc_shapes
from openconex.kernel import bolts as kb
from openconex.kernel import elements as ke
from openconex.kernel import hss, hss_truss
from openconex.kernel import welds as kw
from openconex.kernel.design import (
    BOLT,
    FLEXURE,
    SHEAR_RUPTURE,
    SHEAR_YIELD,
    SPEC,
    TENSION_RUPTURE,
    TENSION_YIELD,
    WELD,
    Calc,
    Resistance,
)
from openconex.kernel.hss_section import section_interaction, tube_section
from openconex.units import Kind, to_internal

__all__ = [
    "AngleChord", "ChordForces", "EdgeForces", "GussetJoint", "GussetJointForces",
    "HSSChord", "JointMember", "TeeChord", "check_gusset_joint",
    "check_gusset_joint_envelope", "check_gusset_members", "chord_right", "edge_forces",
    "gusset_joint_detailing", "gusset_member_detailing", "gusset_outline", "open_section",
    "open_shear", "placed_members", "section_forces",
]

PREFIX = "gusset_joint"
DG24 = "AISC Design Guide 24, 2nd ed."
T82 = f"{DG24}, Table 8-2"
NCHRP = "NCHRP Project 12-84 (partial shear plane; not in AISC 360-22)"
SIDES = ("left", "middle", "right")
PLASTIFICATION = Resistance(1.00, 1.50)
COMPRESSION = Resistance(0.90, 1.67)
_TOL = 1e-6


# ---------------------------------------------------------------- data

@dataclass(frozen=True)
class JointMember(Brace):
    """A member of the truss at the joint, given like a brace
    (:class:`~openconex.connections.bracing.brace.Brace`).

    ``angle`` goes from the chord to the member, up to 90°. The joint sets ``face``, ``eb``
    and the outline of the gusset. The toe of the connected leg of an angle is on the side
    of the chord.
    """

    offset: float = 0.0
    """Along the chord, from the node to where the line of the member crosses it, positive
    to the side to which it leans."""
    connector_spacing: float = 0.0
    """Double angle: between the connectors that join both angles; 0: not checked."""

    def _check_angle(self) -> None:
        if not 0.0 < self.angle <= 90.0:
            raise ValueError("the angle between a member and the chord must be in (0, 90] "
                             "degrees")

    @property
    def prefix(self) -> str:
        return f"{PREFIX}.{self.face}"

    @property
    def across(self) -> float:
        """From the line of the member to its centroid, in the plane of the gusset, positive
        towards the toe of the leg."""
        if self.section.kind in (BraceKind.ANGLE, BraceKind.DOUBLE_ANGLE):
            return self.section.ybar - self.axis_heel
        return 0.0


@dataclass(frozen=True)
class AngleChord:
    """Two angles back to back, the gusset between their vertical legs."""

    label: str
    """Label of one angle in the AISC catalog."""
    grade: str = "ASTM A36"
    short_leg: bool = False
    """The short legs are the vertical ones, joined to the gusset."""
    weld: float = 0.0
    """Fillets to the gusset, on both of its faces."""
    toe_length: float = 0.0
    """Length of the fillets along the toes, centred on the edge of the gusset; 0: all of
    that edge."""
    heel_length: float = 0.0
    """Length of the fillets along the heels; 0: none."""
    bolts: BraceBolts | None = None
    """Bolts through both angles instead of the welds; ``rows`` along the chord, centred on
    the gusset, and ``end`` is not used."""
    recess: float = 0.0
    """From the heels to the edge of the gusset between the angles; negative: it stands
    out."""

    def __post_init__(self) -> None:
        if (self.weld > 0) == (self.bolts is not None):
            raise ValueError("the angles of the chord need welds or bolts to the gusset, not "
                             "both")

    @property
    def _shape(self) -> Mapping[str, Any]:
        s = aisc_shapes().get(self.label)
        if s.type != "L":
            raise ValueError(f"{self.label} is not an angle")
        return s.properties

    @property
    def leg(self) -> float:
        """Vertical leg."""
        p = self._shape
        return min(p["d"], p["b"]) if self.short_leg else max(p["d"], p["b"])

    @property
    def t(self) -> float:
        return self._shape["t"]

    @property
    def centroid(self) -> float:
        """From the heel to the centroid, along the vertical leg."""
        return self._shape["x" if self.short_leg else "y"]

    @property
    def xbar(self) -> float:
        """From the back of the vertical leg to the centroid."""
        return self._shape["y" if self.short_leg else "x"]

    @property
    def area(self) -> float:
        return 2 * self._shape["A"]

    @property
    def inertia(self) -> float:
        """Of both angles, for bending in the plane of the truss."""
        return 2 * self._shape["Iy" if self.short_leg else "Ix"]

    @property
    def e(self) -> float:
        return self.leg - self.centroid

    @property
    def heel(self) -> float:
        """From the heel to the first line of bolts."""
        b = self.bolts
        assert b is not None
        return b.gage_heel or (self.leg - (b.lines - 1) * b.gage) / 2


@dataclass(frozen=True)
class TeeChord:
    """WT with the gusset butt-welded to the edge of its stem."""

    label: str
    grade: str = "ASTM A992"
    throat: float = 0.0
    """Effective throat of the PJP groove welds, both sides together; 0: CJP."""

    @property
    def _shape(self) -> Mapping[str, Any]:
        s = aisc_shapes().get(self.label)
        if s.type not in ("WT", "MT", "ST"):
            raise ValueError(f"{self.label} is not a tee")
        return s.properties

    @property
    def d(self) -> float:
        return self._shape["d"]

    @property
    def tw(self) -> float:
        return self._shape["tw"]

    @property
    def tf(self) -> float:
        return self._shape["tf"]

    @property
    def bf(self) -> float:
        return self._shape["bf"]

    @property
    def area(self) -> float:
        return self._shape["A"]

    @property
    def inertia(self) -> float:
        return self._shape["Ix"]

    @property
    def e(self) -> float:
        return self.d - self._shape["y"]


@dataclass(frozen=True)
class HSSChord:
    """Rectangular or square HSS with the gusset along the middle of a face."""

    shape: HSSShape
    """``d`` in the plane of the truss, ``width`` across it, ``t`` the design thickness."""
    weld: float
    """Fillets on both faces of the gusset."""
    through: bool = False
    """The gusset passes through the tube and is welded to both faces."""
    end: float | None = None
    """From the end of the gusset to the nearest open end of the chord; None: far."""

    def __post_init__(self) -> None:
        if self.shape.kind is HSSKind.ROUND:
            raise ValueError("a round HSS chord with a gusset is not covered")
        if self.weld <= 0:
            raise ValueError("the gusset needs a fillet weld to the chord")

    @property
    def e(self) -> float:
        return self.shape.d / 2


Chord = AngleChord | TeeChord | HSSChord


@dataclass(frozen=True)
class GussetJoint:
    """Joint of one to three members to a continuous chord through one gusset.

    The members give the same thickness and steel for the gusset, whose outline is the
    convex hull of its edge at the chord and of the tongue of each member.
    """

    chord: Chord
    right_edge: float
    """From the node to the right end of the edge of the gusset, along the chord."""
    left_edge: float
    left: JointMember | None = None
    middle: JointMember | None = None
    right: JointMember | None = None
    work_point: float | None = None
    """From the edge to the node, into the chord; None: the axis of the chord."""
    outline: tuple[Point, ...] | None = None
    """Outline in (u, w) that replaces the hull."""
    electrode: str = "E70XX"
    """Welds of the gusset to the chord."""
    library: Mapping[str, SteelGrade] | None = None

    def __post_init__(self) -> None:
        members = self.members
        if not members:
            raise ValueError("a gusset joint needs at least one member")
        plates = {(m.gusset.thickness, m.gusset.grade) for m in members.values()}
        if len(plates) > 1:
            raise ValueError("all the members need the same gusset plate")
        if self.middle is not None and self.middle.angle != 90:
            raise ValueError("the middle member is perpendicular to the chord")
        if self.right_edge + self.left_edge <= 0:
            raise ValueError("the edge of the gusset has no length")
        for m in members.values():
            if m.section.kind is BraceKind.W:
                raise ValueError("W members are not covered in joints with a gusset")

    @property
    def members(self) -> dict[str, JointMember]:
        """The members from left to right."""
        return {k: m for k in SIDES if (m := getattr(self, k)) is not None}

    @property
    def thickness(self) -> float:
        return next(iter(self.members.values())).gusset.thickness

    @property
    def grade(self) -> str:
        return next(iter(self.members.values())).gusset.grade

    @property
    def length(self) -> float:
        return self.right_edge + self.left_edge

    @property
    def middle_edge(self) -> float:
        """u_c, the middle of the edge."""
        return (self.right_edge - self.left_edge) / 2

    @property
    def node(self) -> float:
        """From the edge to the node, into the chord."""
        return self.chord.e if self.work_point is None else self.work_point

    @property
    def eccentricity(self) -> float:
        """From the axis of the chord to the node, positive towards the gusset."""
        return self.chord.e - self.node


@dataclass(frozen=True)
class ChordForces:
    """Forces of the chord on one side of the joint."""

    N: float = 0.0
    """Tension positive."""
    M: float = 0.0
    """Positive when it compresses the side of the gusset."""
    V: float = 0.0
    """Sum of the forces on the left of the section, positive away from the chord towards
    the gusset."""


@dataclass(frozen=True)
class GussetJointForces:
    """Forces of one combination."""

    left: float = 0.0
    middle: float = 0.0
    right: float = 0.0
    chord: ChordForces = ChordForces()
    """On the left of the joint."""
    chord_moment_right: float | None = None
    """Moment of the chord on the right of the joint; None: the same as on the left."""
    load_normal: float = 0.0
    """Load applied to the chord at the node, positive towards the gusset."""
    load_axial: float = 0.0
    """The same along the chord, positive to the right."""

    def of(self, side: str) -> float:
        return getattr(self, side)


@dataclass(frozen=True)
class EdgeForces:
    """Resultant of the members on the edge of the gusset (see the module docstring)."""

    N: float
    V: float
    M: float
    """About the middle of the edge."""

    def moment_at(self, w: float) -> float:
        """The moment about a point ``w`` above the middle of the edge."""
        return self.M + w * self.V


# ---------------------------------------------------------------- geometry

def _side(side: str) -> int:
    return -1 if side == "left" else 1


def gusset_outline(joint: GussetJoint) -> list[Point]:
    """Outline of the gusset beyond the edge, in (u, w), counter-clockwise."""
    if joint.outline is not None:
        return list(joint.outline)
    points: list[Point] = [(-joint.left_edge, 0.0), (joint.right_edge, 0.0)]
    for side, m in joint.members.items():
        b = replace(m, eb=joint.node)
        f, j = frame_of(b, -m.offset), joint_of(b)
        half = j.half_width + m.gusset.side
        tongue = [f.at(s, t) for s in (j.s_start + m.gusset.edge, j.s_end)
                  for t in (half, -half)]
        points += _mirror(tongue) if side == "left" else tongue
    return [(round(u, 9) + 0.0, round(w, 9) + 0.0) for u, w in _clip(_hull(points), 1)]


def placed_members(joint: GussetJoint) -> dict[str, JointMember]:
    """The members by side, each with its work point and the outline of the gusset in its
    own frame, where ``u`` runs to the side to which it leans (``ec`` = −offset)."""
    poly = gusset_outline(joint)
    out = {}
    for side, m in joint.members.items():
        shown = _mirror(poly) if side == "left" else poly
        out[side] = replace(m, face=side, eb=joint.node,
                            gusset=replace(m.gusset, outline=tuple(shown)))
    return out


def _cuts(joint: GussetJoint) -> list[tuple[str, str, float]]:
    """(member on the left, member on the right, u) of the section between each two
    members: halfway between the ends of their joints."""
    ends = {}
    for side, m in placed_members(joint).items():
        f, j = frame_of(m, -m.offset), joint_of(m)
        us = [_side(side) * f.at(j.s_end, t)[0] for t in (-j.half_width, j.half_width)]
        ends[side] = (min(us), max(us))
    names = list(ends)
    return [(a, b, (ends[a][1] + ends[b][0]) / 2)
            for a, b in pairwise(names)]


# ---------------------------------------------------------------- forces

def _member_force(joint: GussetJoint, side: str, P: float) -> tuple[Point, Point]:
    """(point of its centroidal axis, force on the gusset) of a member in (u, w)."""
    m, s = joint.members[side], _side(side)
    f = frame_of(replace(m, eb=joint.node), -m.offset)
    u, w = f.at(0.0, m.across)
    return (s * u, w), (s * P * f.e[0], P * f.e[1])


def _sum(joint: GussetJoint, f: GussetJointForces, sides: Iterable[str],
         about: Point) -> tuple[float, float, float]:
    """(along the chord, normal to it, moment) of some members about a point."""
    H = N = M = 0.0
    for side in sides:
        (u, w), (h, n) = _member_force(joint, side, f.of(side))
        H += h
        N += n
        M += (u - about[0]) * n - (w - about[1]) * h
    return H, N, M


def edge_forces(joint: GussetJoint, f: GussetJointForces) -> EdgeForces:
    """Forces that the gusset hands to the chord."""
    V, N, M = _sum(joint, f, joint.members, (joint.middle_edge, 0.0))
    return EdgeForces(N, V, M)


def chord_right(joint: GussetJoint, f: GussetJointForces) -> ChordForces:
    """The chord on the right of the joint, by equilibrium."""
    e = edge_forces(joint, f)
    M = f.chord.M if f.chord_moment_right is None else f.chord_moment_right
    return ChordForces(f.chord.N - e.V - f.load_axial, M, f.chord.V + e.N + f.load_normal)


def node_moment(joint: GussetJoint, f: GussetJointForces) -> float:
    """Moment of the members about the node on the axis of the chord: zero when all the
    centroidal axes meet there."""
    return _sum(joint, f, joint.members, (0.0, -joint.chord.e))[2]


def section_forces(joint: GussetJoint, f: GussetJointForces, sides: Iterable[str],
                   x: float) -> MiddleForces:
    """Forces on the vertical section of the gusset at ``x``, from the equilibrium of the
    part on its right, with the members ``sides`` and the stresses on the edge at the chord:
    N and V uniform and M as two blocks, one on each half."""
    h, free = _middle(gusset_outline(joint), x)
    e, L, xc, b = edge_forces(joint, f), joint.length, joint.middle_edge, joint.right_edge
    H, N, M = _sum(joint, f, sides, (x, h / 2))
    part = max(b - x, 0.0) / L
    H -= e.V * part
    M -= e.V * part * h / 2
    couple = 4 * e.M / L**2
    for start, end, q in ((x, min(xc, b), e.N / L - couple),
                          (max(x, xc), b, e.N / L + couple)):
        if end > start:
            N -= q * (end - start)
            M -= q * (end - start) * ((start + end) / 2 - x)
    return MiddleForces(H, N, M, h, free)


# ---------------------------------------------------------------- helpers

def _own(r: CheckResult, key: str, part: str = "") -> CheckResult:
    check_id = f"{PREFIX}.{part}.{key}" if part else f"{PREFIX}.{key}"
    return r.model_copy(update={"id": check_id, "text_id": f"check.{PREFIX}.{key}"})


def _before(c: Calc, r: CheckResult, clause: str = "") -> CheckResult:
    update: dict[str, Any] = {"steps": tuple(c.steps) + r.steps}
    if clause:
        update["clause"] = clause
    return r.model_copy(update=update)


def _retitled(r: CheckResult) -> CheckResult:
    """A check of a brace with the title of a truss member."""
    return r.model_copy(update={"text_id": f"check.{PREFIX}.{r.id.split('.')[-1]}"})


# ---------------------------------------------------------------- gusset

def _partial_shear(joint: GussetJoint, side: str, C: float, method: Method,
                   combo: str) -> CheckResult | None:
    """Shear yielding of the gusset beside a compression diagonal, along the plane that
    makes the smaller angle with it: the chord or the section next to the adjacent member."""
    m = joint.members[side]
    gamma = m.angle
    if gamma >= 90:
        return None
    # the members of the other side of the section next to this one
    cut = None
    neighbour = 180.0
    for a, b, x in _cuts(joint):
        if side in (a, b):
            other = joint.members[b if side == a else a]
            cut, neighbour = x, 180.0 - gamma - other.angle
    end = joint.right_edge if side == "right" else -joint.left_edge
    chord = abs(end - cut) if cut is not None else joint.length
    planes = [(gamma, chord)]
    if cut is not None:
        h = _middle(gusset_outline(joint), cut)[0]
        beside = (90.0 - gamma, h)
        if neighbour < gamma - _TOL:
            planes = [beside]
        elif neighbour <= gamma + _TOL:
            planes.append(beside)
    theta, L = min(planes, key=lambda p: p[1] / math.cos(math.radians(p[0])))
    Fy = steel_grade(joint.grade, joint.library).Fy
    clause = f"{NCHRP}; {SPEC} §J4.2(a)"
    c = Calc(method, combo)
    c.step("L", r"\text{plane beside the member}", L, Kind.LENGTH, clause)
    c.step(r"\theta", r"\text{from the member to the plane}", theta, clause=clause)
    pn = c.step("P_n", r"\frac{0.60 F_y L t_g}{\cos\theta}",
                0.6 * Fy * L * joint.thickness / math.cos(math.radians(theta)), Kind.FORCE,
                clause, F_y=(Fy, Kind.STRESS), t_g=(joint.thickness, Kind.THICKNESS))
    return _own(c.result("x", clause, C, c.available(pn, COMPRESSION, Kind.FORCE, clause, "P_n"),
                         Kind.FORCE), "partial_shear", side)


def _gusset_checks(joint: GussetJoint, f: GussetJointForces, e: EdgeForces, method: Method,
                   combo: str) -> list[CheckResult]:
    steel, t = steel_grade(joint.grade, joint.library), joint.thickness
    c = Calc(method, combo)
    clause = "Statics (centroidal axes of the members)"
    c.step("N", r"\sum P \sin\gamma", e.N, Kind.FORCE, clause)
    c.step("V", r"\sum \pm P \cos\gamma", e.V, Kind.FORCE, clause)
    c.step("M", r"\sum \left[(u - u_c) P \sin\gamma - w (\pm P \cos\gamma)\right]", e.M,
           Kind.MOMENT, clause)
    r = interface_yield(e.N, e.V, e.M, joint.length, t, steel.Fy, method, combo, "x")
    out = [_own(_before(c, r), "gusset_chord_edge")]
    cuts = _cuts(joint)
    names = list(joint.members)
    for a, b, x in cuts:
        m = section_forces(joint, f, names[names.index(b):], x)
        c = Calc(method, combo)
        c.step("u", r"\text{section, from the node}", x, Kind.LENGTH, GEOMETRY)
        out += [_own(_before(c, r), r.id.split(".")[-1], f"{a}_{b}")
                for r in _middle_checks("x", m, t, steel.Fy, method, combo)]
    for side in joint.members:
        if f.of(side) < 0:
            partial = _partial_shear(joint, side, -f.of(side), method, combo)
            if partial is not None:
                out.append(partial)
    return out


# ---------------------------------------------------------------- gusset to chord

@dataclass(frozen=True)
class _Line:
    """Weld line along the chord: middle, ordinate and length."""

    u: float
    w: float
    length: float


def _weld_group(c: Calc, lines: list[_Line], count: int, joint: GussetJoint,
                e: EdgeForces, clause: str) -> float:
    """Largest force per length of a group of welds along the chord, ``count`` equal ones in
    each line, by the elastic method (Manual Part 8)."""
    L = c.step("l", r"\sum l_i", count * sum(x.length for x in lines), Kind.LENGTH, clause)
    ug = sum(x.length * x.u for x in lines) * count / L
    wg = sum(x.length * x.w for x in lines) * count / L
    M = e.moment_at(wg) - (ug - joint.middle_edge) * e.N
    M = c.step("M_g", r"\text{about the centroid of the welds}", M, Kind.MOMENT, clause)
    # polar moment of inertia of the lines, mm³; written as I_p/l to keep a known unit
    ip = count * sum(x.length**3 / 12 + x.length * ((x.u - ug)**2 + (x.w - wg)**2)
                     for x in lines)
    worst, at = 0.0, (0.0, 0.0)
    for x in lines:
        for du in (x.u - x.length / 2 - ug, x.u + x.length / 2 - ug):
            dw = x.w - wg
            r = math.hypot(e.V / L - M * dw / ip, e.N / L + M * du / ip)
            if r >= worst:
                worst, at = r, (du, dw)
    radius = c.step("r_p", r"\sqrt{I_p / l}", math.sqrt(ip / L), Kind.LENGTH, clause)
    return c.step("f", r"\sqrt{\left(\frac{V}{l} - \frac{M_g w}{r_p^2 l}\right)^2 + "
                  r"\left(\frac{N}{l} + \frac{M_g u}{r_p^2 l}\right)^2}", worst,
                  Kind.FORCE_PER_LENGTH, clause, N=(e.N, Kind.FORCE), V=(e.V, Kind.FORCE),
                  u=(at[0], Kind.LENGTH), w=(at[1], Kind.LENGTH), r_p=(radius, Kind.LENGTH))


def _angle_lines(joint: GussetJoint, chord: AngleChord) -> list[_Line]:
    xc = joint.middle_edge
    lines = [_Line(xc, 0.0, chord.toe_length or joint.length)]
    if chord.heel_length > 0:
        lines.append(_Line(xc, -chord.leg, chord.heel_length))
    return lines


def _angle_weld_checks(joint: GussetJoint, chord: AngleChord, e: EdgeForces, method: Method,
                       combo: str) -> list[CheckResult]:
    FEXX = ELECTRODES[joint.electrode].FEXX
    st, gs = steel_grade(chord.grade, joint.library), steel_grade(joint.grade, joint.library)
    clause = f"{SPEC} §J2.4; {MANUAL}, Part 8 (elastic method)"
    c = Calc(method, combo)
    f = _weld_group(c, _angle_lines(joint, chord), 2, joint, e, clause)
    rn = c.step("r_n", r"0.60 F_{EXX} (0.707 w)", 0.6 * FEXX * chord.weld / math.sqrt(2),
                Kind.FORCE_PER_LENGTH, clause, w=(chord.weld, Kind.THICKNESS))
    out = [_own(c.result("x", clause, f, c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause,
                                                     "r_n"), Kind.FORCE_PER_LENGTH),
                "chord_weld")]
    clause = f"{SPEC} §J4.2(b)"
    c = Calc(method, combo)
    rn = c.step("r_n", r"0.60 \min\left(F_{u,L} t_L,\ \frac{F_{u,g} t_g}{2}\right)",
                0.6 * min(st.Fu * chord.t, gs.Fu * joint.thickness / 2),
                Kind.FORCE_PER_LENGTH, clause, t_L=(chord.t, Kind.THICKNESS),
                t_g=(joint.thickness, Kind.THICKNESS))
    out.append(_own(c.result("x", clause, f, c.available(
        rn, SHEAR_RUPTURE, Kind.FORCE_PER_LENGTH, clause, "r_n"), Kind.FORCE_PER_LENGTH),
        "chord_base_metal"))
    return out


def _bolt_points(joint: GussetJoint, chord: AngleChord) -> list[Point]:
    b = chord.bolts
    assert b is not None
    first = joint.middle_edge - (b.rows - 1) * b.pitch / 2
    return [(first + i * b.pitch, -chord.leg + chord.heel + k * b.gage)
            for k in range(b.lines) for i in range(b.rows)]


def _bolt_edges(joint: GussetJoint, chord: AngleChord) -> tuple[float, float, float]:
    """(to the ends of the gusset, to its edge at the heels, to the toes of the legs)."""
    b = chord.bolts
    assert b is not None
    return ((joint.length - (b.rows - 1) * b.pitch) / 2, chord.heel - chord.recess,
            chord.leg - chord.heel - (b.lines - 1) * b.gage)


def _angle_bolt_checks(joint: GussetJoint, chord: AngleChord, e: EdgeForces, method: Method,
                       combo: str) -> list[CheckResult]:
    b = chord.bolts
    assert b is not None
    st, gs = steel_grade(chord.grade, joint.library), steel_grade(joint.grade, joint.library)
    pts = _bolt_points(joint, chord)
    n = len(pts)
    wg = sum(w for _, w in pts) / n
    clause = f"{SPEC} §J3.7, §J3.11; {MANUAL}, Part 7 (elastic method)"
    c = Calc(method, combo)
    M = c.step("M_g", r"\text{about the centroid of the bolts}", e.moment_at(wg), Kind.MOMENT,
               clause)
    ip = sum((u - joint.middle_edge)**2 + (w - wg)**2 for u, w in pts)
    if ip <= 0 and abs(M) > _TOL:
        raise ValueError("one bolt cannot take the moment of the gusset")
    ip = ip or 1.0
    r, at = max((math.hypot(e.V / n - M * (w - wg) / ip,
                            e.N / n + M * (u - joint.middle_edge) / ip),
                 (u - joint.middle_edge, w - wg)) for u, w in pts)
    r = c.step("r_r", r"\sqrt{\left(\frac{V}{n} - \frac{M_g w}{\Sigma r^2}\right)^2 + "
               r"\left(\frac{N}{n} + \frac{M_g u}{\Sigma r^2}\right)^2}", r, Kind.FORCE, clause,
               V=(e.V, Kind.FORCE), N=(e.N, Kind.FORCE), n=(n, Kind.DIMENSIONLESS),
               u=(at[0], Kind.LENGTH), w=(at[1], Kind.LENGTH))
    dh = b.bolt.hole_dimensions[0]
    ends, bottom, toe = _bolt_edges(joint, chord)
    between = [b.pitch - dh] if b.rows > 1 else []
    between += [b.gage - dh] if b.lines > 1 else []
    lg = c.step("l_{c,g}", r"\min(l_e - d_h/2,\ s - d_h)",
                max(min([ends - dh / 2, bottom - dh / 2, *between]), 0.0), Kind.LENGTH, clause)
    la = c.step("l_{c,L}", r"\min(l_e - d_h/2,\ s - d_h)",
                max(min([toe - dh / 2, *between]), 0.0), Kind.LENGTH, clause)
    rv = c.step("r_v", r"2 F_{nv} A_b", 2 * b.bolt.Fnv * b.bolt.area, Kind.FORCE, clause)
    d = b.bolt.diameter
    rg = c.step("r_g", r"\min(2.4 d,\ 1.2 l_{c,g}) t_g F_u",
                min(2.4 * d, 1.2 * lg) * joint.thickness * gs.Fu, Kind.FORCE, clause)
    ra = c.step("r_L", r"\min(2.4 d,\ 1.2 l_{c,L}) 2 t_L F_u",
                min(2.4 * d, 1.2 * la) * 2 * chord.t * st.Fu, Kind.FORCE, clause)
    rn = c.step("r_n", r"\min(r_v, r_g, r_L)", min(rv, rg, ra), Kind.FORCE, clause)
    out = [_own(c.result("x", clause, r, c.available(rn, BOLT, Kind.FORCE, clause, "r_n"),
                         Kind.FORCE), "chord_bolts")]
    # the gusset along the line of bolts nearest to its free part
    w = max(p[1] for p in pts)
    clause = f"{SPEC} §J4.2(b)"
    c = Calc(method, combo)
    M = c.step("M_b", r"\text{at the line of bolts}", e.moment_at(w), Kind.MOMENT, clause)
    v = c.step("V_e", r"\sqrt{V^2 + (|N| + 4|M_b|/L)^2}",
               math.hypot(e.V, abs(e.N) + 4 * abs(M) / joint.length), Kind.FORCE, clause)
    net = (joint.length - b.rows * (dh + SIXTEENTH)) * joint.thickness
    out.append(_own(_before(c, ke.shear_rupture(net, gs.Fu, v, method, combo)),
                    "gusset_chord_rupture"))
    return out


def _tee_checks(joint: GussetJoint, chord: TeeChord, e: EdgeForces, method: Method,
                combo: str) -> list[CheckResult]:
    st = steel_grade(chord.grade, joint.library)
    out = [_own(interface_yield(e.N, e.V, e.M, joint.length, chord.tw, st.Fy, method, combo,
                                "x"), "chord_stem_edge")]
    if chord.throat > 0:
        clause = f"{SPEC} §J2.4, Table J2.5 (PJP); {MANUAL}, Part 8 (elastic method)"
        c = Calc(method, combo)
        f = _weld_group(c, [_Line(joint.middle_edge, 0.0, joint.length)], 1, joint, e, clause)
        rn = c.step("r_n", "0.60 F_{EXX} E",
                    0.6 * ELECTRODES[joint.electrode].FEXX * chord.throat,
                    Kind.FORCE_PER_LENGTH, clause, E=(chord.throat, Kind.THICKNESS))
        out.append(_own(c.result("x", clause, f, c.available(
            rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n"), Kind.FORCE_PER_LENGTH),
            "chord_weld"))
    return out


def _hss_checks(joint: GussetJoint, chord: HSSChord, f: GussetJointForces, e: EdgeForces,
                method: Method, combo: str) -> list[CheckResult]:
    s, L, tp = chord.shape, joint.length, joint.thickness
    B, t, Fy = s.bf, s.t, s.material.Fy
    out = [_own(fillet_line(e.N, e.V, e.M, L, chord.weld, ELECTRODES[joint.electrode].FEXX,
                            method, combo, "x"), "chord_weld")]
    # the wall along the two sides of the gusset
    clause = f"{SPEC} §J4.2"
    c = Calc(method, combo)
    peak = c.step("f", r"\sqrt{\left(\frac{|N|}{L} + \frac{4|M|}{L^2}\right)^2 + "
                  r"\left(\frac{V}{L}\right)^2}",
                  math.hypot(abs(e.N) / L + 4 * abs(e.M) / L**2, e.V / L),
                  Kind.FORCE_PER_LENGTH, clause, N=(e.N, Kind.FORCE), V=(e.V, Kind.FORCE),
                  M=(e.M, Kind.MOMENT), L=(L, Kind.LENGTH))
    ry = c.available(c.step("r_{n,y}", r"2 \times 0.60 F_y t", 1.2 * Fy * t,
                            Kind.FORCE_PER_LENGTH, f"{clause}(a)", t=(t, Kind.THICKNESS)),
                     SHEAR_YIELD, Kind.FORCE_PER_LENGTH, clause, "r_{n,y}")
    ru = c.available(c.step("r_{n,u}", r"2 \times 0.60 F_u t", 1.2 * s.material.Fu * t,
                            Kind.FORCE_PER_LENGTH, f"{clause}(b)"),
                     SHEAR_RUPTURE, Kind.FORCE_PER_LENGTH, clause, "r_{n,u}")
    out.append(_own(c.result("x", clause, peak, min(ry, ru), Kind.FORCE_PER_LENGTH),
                    "chord_wall_shear"))
    # the face as a yield-line mechanism
    sec = tube_section(s)
    extra = abs(node_moment(joint, f)) / 2
    fc = Fy if method is Method.LRFD else 0.60 * Fy
    stress = max(-x.N / (fc * sec.A) + (x.M + extra) / (fc * sec.Sy)
                 for x in (f.chord, chord_right(joint, f)))

    def face(clause: str) -> tuple[Calc, float]:
        c = Calc(method, combo)
        c.step(r"\beta", "t_p/B", tp / B, clause=T82, t_p=(tp, Kind.THICKNESS),
               B=(B, Kind.LENGTH))
        U = c.step("U", r"\left|\frac{P_{ro}}{F_c A_g} + \frac{M_{ro}}{F_c S}\right| \le 1.0",
                   min(max(stress, 0.0), 1.0), clause=f"{SPEC} Eq. K1-6")
        return c, c.step("Q_f", r"1.0 - 0.3 U (1 + U)\ (1.0\ \text{in tension})",
                         hss.qf_longitudinal(U, stress > 0), clause=f"{SPEC} Eq. K1-3")

    beta = tp / B
    clause = f"{T82}, limit state {10 if chord.through else 7}"
    c, Qf = face(clause)
    k = 2 if chord.through else 1
    rn = c.step("R_n", (r"2 " if chord.through else "")
                + r"F_y t^2 \left[\frac{2 l_b/B}{1 - \beta} + "
                r"\frac{4}{\sqrt{1 - \beta}}\right] Q_f",
                k * Fy * t**2 * (2 * L / B / (1 - beta) + 4 / math.sqrt(1 - beta)) * Qf,
                Kind.FORCE, clause, l_b=(L, Kind.LENGTH), t=(t, Kind.THICKNESS),
                F_y=(Fy, Kind.STRESS))
    normal = c.result("x", clause, abs(e.N), c.available(rn, PLASTIFICATION, Kind.FORCE, clause),
                      Kind.FORCE)
    clause = f"{T82}; {DG24}, Eq. 2-6"
    c, Qf = face(clause)
    mn = c.step("M_n", r"F_y t^2 l_b \left[\frac{B}{2 l_b} + \frac{2}{\sqrt{1 - \beta}} + "
                r"\frac{l_b/B}{1 - \beta}\right] Q_f",
                hss_truss.rect_moment_plastification_ip(Fy, t, beta, L / B, L, Qf), Kind.MOMENT,
                clause, l_b=(L, Kind.LENGTH), t=(t, Kind.THICKNESS), F_y=(Fy, Kind.STRESS))
    moment = c.result("x", clause, abs(e.M),
                      c.available(mn, PLASTIFICATION, Kind.MOMENT, clause, "M_n"), Kind.MOMENT)
    clause = f"{T82}; {DG24}, Eq. 2-6 (linear interaction)"
    c = Calc(method, combo)
    both = c.step(r"\eta", r"\frac{N}{R_c} + \frac{M}{M_c}", normal.ratio + moment.ratio,
                  clause=clause)
    out += [_own(normal, "chord_plastification"), _own(moment, "chord_plastification_ip"),
            _own(c.result("x", clause, both, 1.0, Kind.DIMENSIONLESS), "chord_face")]
    return out


# ---------------------------------------------------------------- chord section

def _edge_stress(lam: float, Fy: float, limits: tuple[float, float],
                 middle: tuple[float, float], last: float) -> float:
    """F_cr/F_y of an outstanding leg or stem compressed at its free edge."""
    root = math.sqrt(E_STEEL / Fy)
    if lam <= limits[0] * root:
        return 1.0
    if lam <= limits[1] * root:
        return min(middle[0] - middle[1] * lam / root, 1.0)
    return min(last * E_STEEL / lam**2 / Fy, 1.0)


def _reduced_width(lam: float, lr: float, Fy: float) -> float:
    """b_e/b of an unstiffened element at F_cr = F_y (§E7.1, c1 = 0.22, c2 = 1.49)."""
    if lam <= lr:
        return 1.0
    ratio = 1.49 * lr / lam
    return min((1 - 0.22 * ratio) * ratio, 1.0)


def _open_parts(chord: AngleChord | TeeChord, Fy: float) -> tuple[float, int, float, float, str]:
    """(thickness of the web, webs, effective area, F_cr/F_y of the edge of the web, clause)."""
    root = math.sqrt(E_STEEL / Fy)
    if isinstance(chord, AngleChord):
        depth, tw, webs = chord.leg, chord.t, 2
        other = chord._shape["d"] + chord._shape["b"] - chord.leg
        lost = [(depth, tw, 0.45), (other, tw, 0.45)] * 2
        kf = _edge_stress(depth / tw, Fy, (0.54, 0.91), (1.24, 0.446), 0.71)
        flexure = f"{SPEC} §F9.4(b), §F10.3 (yield moment)"
    else:
        depth, tw, webs = chord.d, chord.tw, 1
        lost = [(depth, tw, 0.75), (chord.bf / 2, chord.tf, 0.56), (chord.bf / 2, chord.tf, 0.56)]
        kf = _edge_stress(depth / tw, Fy, (0.84, 1.52), (1.43, 0.515), 1.52)
        flexure = f"{SPEC} §F9.4(a) (yield moment)"
    Ae = chord.area - sum(b * t * (1 - _reduced_width(b / t, lr * root, Fy)) for b, t, lr in lost)
    return tw, webs, Ae, kf, flexure


def open_section(chord: AngleChord | TeeChord, Fy: float, x: ChordForces, node: float,
                 method: Method, combo: str, share: float = 0.5) -> CheckResult:
    """2L or WT chord under N and M (§H1.1), without member buckling. ``node`` is a moment of
    the joint of which the section takes the fraction ``share``."""
    _, _, Ae, kf, flexure = _open_parts(chord, Fy)
    A, S = chord.area, chord.inertia / chord.e
    clause = f"{SPEC} §H1.1"
    c = Calc(method, combo)
    if x.N >= 0:
        pn = c.step("P_n", "F_y A_g", Fy * A, Kind.FORCE, f"{SPEC} §D2(a)", A_g=(A, Kind.AREA))
    else:
        c.step("A_e", r"A_g - \sum (b - b_e) t", Ae, Kind.AREA, f"{SPEC} §E7.1",
               A_g=(A, Kind.AREA))
        pn = c.step("P_n", "F_y A_e", Fy * Ae, Kind.FORCE, f"{SPEC} §E7 (F_n = F_y)")
    pc = c.available(pn, TENSION_YIELD, Kind.FORCE, clause, "P_n")
    # the edge next to the gusset taken in compression, whatever the sign of M
    mn = c.step("M_n", r"F_{cr} \frac{I}{e}", kf * Fy * S, Kind.MOMENT, flexure,
                F_cr=(kf * Fy, Kind.STRESS), e=(chord.e, Kind.LENGTH))
    mc = c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n")
    mr = c.step("M_r", r"|M| + \frac{|M_{node}|}{2}" if share == 0.5 else
                r"|M| + k |M_{node}|", abs(x.M) + abs(node) * share, Kind.MOMENT, clause,
                M=(x.M, Kind.MOMENT), M_node=(node, Kind.MOMENT),
                **({} if share == 0.5 else {"k": (share, Kind.DIMENSIONLESS)}))
    p = abs(x.N) / pc
    ratio = c.step(r"\eta", r"\frac{P_r}{P_c} + \frac{8}{9}\frac{M_r}{M_c}" if p >= 0.2 else
                   r"\frac{P_r}{2 P_c} + \frac{M_r}{M_c}",
                   p + 8 / 9 * mr / mc if p >= 0.2 else p / 2 + mr / mc, clause=clause,
                   P_r=(x.N, Kind.FORCE))
    return c.result("x", clause, ratio, 1.0, Kind.DIMENSIONLESS)


def open_shear(chord: AngleChord | TeeChord, Fy: float, c: Calc, vr: float,
               clause: str) -> CheckResult:
    """Shear of the vertical legs or of the stem (§G3)."""
    tw, webs, _, _, _ = _open_parts(chord, Fy)
    depth = chord.leg if isinstance(chord, AngleChord) else chord.d
    lam = depth / tw
    kv = math.sqrt(1.2 * E_STEEL / Fy)
    cv = 1.0 if lam <= 1.10 * kv else 1.10 * kv / lam if lam <= 1.37 * kv else \
        1.51 * 1.2 * E_STEEL / (lam**2 * Fy)
    vn = c.step("V_n", r"0.60 F_y b t C_{v2}", 0.6 * Fy * webs * depth * tw * cv, Kind.FORCE,
                clause, b=(depth, Kind.LENGTH), t=(webs * tw, Kind.THICKNESS),
                C_v2=(cv, Kind.DIMENSIONLESS))
    return c.result("x", clause, vr, c.available(vn, FLEXURE, Kind.FORCE, clause, "V_n"),
                    Kind.FORCE)


def _open_section(joint: GussetJoint, chord: AngleChord | TeeChord, f: GussetJointForces,
                  e: EdgeForces, method: Method, combo: str) -> list[CheckResult]:
    """2L or WT chord on each side of the joint, without member buckling."""
    Fy = steel_grade(chord.grade, joint.library).Fy
    right = chord_right(joint, f)
    node = node_moment(joint, f)
    out = [_own(open_section(chord, Fy, x, node, method, combo), "chord_section", name)
           for name, x in (("chord_left", f.chord), ("chord_right", right))]
    clause = f"{SPEC} §G3"
    c = Calc(method, combo)
    vr = c.step("V_r", r"\max(|V_{left}|, |V_{right}|)", max(abs(f.chord.V), abs(right.V)),
                Kind.FORCE, clause)
    if isinstance(chord, TeeChord):
        clause = f"{SPEC} §G3; {MANUAL}, Part 13 (local shear of the gusset moment)"
        vr = c.step("V_r", r"V_r + \frac{2 |M|}{L}", vr + 2 * abs(e.M) / joint.length,
                    Kind.FORCE, clause, M=(e.M, Kind.MOMENT), L=(joint.length, Kind.LENGTH))
    out.append(_own(open_shear(chord, Fy, c, vr, clause), "chord_shear"))
    if isinstance(chord, AngleChord) and chord.bolts is not None:
        out.append(_net_chord(joint, chord, chord.bolts, f.chord.N, right.N, method, combo))
    return out


def _net_chord(joint: GussetJoint, chord: AngleChord, b: BraceBolts, left: float,
               right: float, method: Method, combo: str) -> CheckResult:
    """Rupture of the net section of a bolted 2L chord. The force that enters through the
    vertical legs has the shear lag of Table D3.1; the rest runs through the joint."""
    st = steel_grade(chord.grade, joint.library)
    clause = f"{SPEC} §D2(b), §D3, Table D3.1 Case 2"
    c = Calc(method, combo)
    big = max(left, right, 0.0)
    through = max(min(left, right), 0.0)
    an = c.step("A_n", r"A_g - 2 n_l (d_h + 1/16) t",
                chord.area - 2 * b.lines * (b.bolt.hole_dimensions[0] + SIXTEENTH) * chord.t,
                Kind.AREA, clause, A_g=(chord.area, Kind.AREA))
    lj = (b.rows - 1) * b.pitch
    U = c.step("U", r"1 - \bar{x}/l", max(1 - chord.xbar / lj, 0.0) if lj > 0 else 0.0,
               clause=clause, x=(chord.xbar, Kind.LENGTH), l=(lj, Kind.LENGTH))
    if U <= 0:
        U = 1e-6
    pr = c.step("P_e", r"P_{through} + \frac{\Delta P}{U}", through + (big - through) / U,
                Kind.FORCE, clause, P_through=(through, Kind.FORCE),
                DeltaP=(big - through, Kind.FORCE))
    rn = c.step("P_n", "F_u A_n", st.Fu * an, Kind.FORCE, clause)
    return _own(c.result("x", clause, pr, c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause,
                                                      "P_n"), Kind.FORCE), "chord_rupture")


def _hss_section(joint: GussetJoint, chord: HSSChord, f: GussetJointForces, e: EdgeForces,
                 method: Method, combo: str) -> list[CheckResult]:
    s = tube_section(chord.shape)
    extra = abs(node_moment(joint, f)) / 2
    right = chord_right(joint, f)
    out = []
    for name, x in (("chord_left", f.chord), ("chord_right", right)):
        c = Calc(method, combo)
        c.step("M_e", r"\frac{|M_{node}|}{2}", extra, Kind.MOMENT, "Statics")
        r = section_interaction(s, x.N, 0.0, x.V, 0.0, abs(x.M) + extra, 0.0, method, combo)
        out.append(_own(_before(c, r), "chord_section", name))
    clause = f"{SPEC} §G4; {MANUAL}, Part 13 (local shear of the gusset moment)"
    c = Calc(method, combo)
    vr = c.step("V_r", r"\max(|V_{left}|, |V_{right}|) + \frac{2 |M|}{L}",
                max(abs(f.chord.V), abs(right.V)) + 2 * abs(e.M) / joint.length, Kind.FORCE,
                clause, M=(e.M, Kind.MOMENT), L=(joint.length, Kind.LENGTH))
    r = section_interaction(s, 0.0, 0.0, vr, 0.0, 0.0, 0.0, method, combo)
    out.append(_own(_before(c, r, clause), "chord_shear"))
    return out


# ---------------------------------------------------------------- checks

def check_gusset_members(joint: GussetJoint, forces: GussetJointForces, method: Method,
                         combo: str = "") -> list[CheckResult]:
    """The members, their ends, and the gusset."""
    library: Library = joint.library
    out: list[CheckResult] = []
    for side, m in placed_members(joint).items():
        P = forces.of(side)
        results = check_brace_end(m, P, -m.offset, None, method, combo, library, on_axis=True)
        out += [_retitled(r) for r in results]
    return out + _gusset_checks(joint, forces, edge_forces(joint, forces), method, combo)


def check_gusset_joint(joint: GussetJoint, forces: GussetJointForces,
                       method: Method = Method.LRFD, combo: str = "") -> list[CheckResult]:
    """Checks of the joint under one combination, without the detailing."""
    e = edge_forces(joint, forces)
    out = check_gusset_members(joint, forces, method, combo)
    chord = joint.chord
    if isinstance(chord, HSSChord):
        out += _hss_checks(joint, chord, forces, e, method, combo)
        out += _hss_section(joint, chord, forces, e, method, combo)
        return out
    if isinstance(chord, TeeChord):
        out += _tee_checks(joint, chord, e, method, combo)
    elif chord.bolts is None:
        out += _angle_weld_checks(joint, chord, e, method, combo)
    else:
        out += _angle_bolt_checks(joint, chord, e, method, combo)
    return out + _open_section(joint, chord, forces, e, method, combo)


def _flag(key: str, need: float, have: float, symbols: tuple[str, str], clause: str = GEOMETRY,
          kind: Kind = Kind.LENGTH, part: str = "") -> CheckResult:
    c = Calc(Method.LRFD)
    c.step(symbols[0], r"\text{required}", need, kind, clause)
    c.step(symbols[1], r"\text{provided}", have, kind, clause)
    return _own(c.result("x", clause, need, have, kind), key, part)


def _connectors(m: JointMember, tg: float) -> CheckResult:
    """Spacing of the connectors of a double angle (§E6.2): a/r_i up to 3/4 of L_c/r."""
    clause = f"{SPEC} §E6.2"
    c = Calc(Method.LRFD)
    r = c.step("r", r"\text{both angles, } t_g \text{ apart}", m.section.radius(tg), Kind.LENGTH,
               clause)
    limit = c.step("0.75 L_c/r", r"\frac{3}{4}\frac{K L}{r}", 0.75 * m.k * m.length / r,
                   clause=clause, L=(m.length, Kind.LENGTH), K=(m.k, Kind.DIMENSIONLESS))
    ratio = c.step("a/r_i", r"\frac{a}{r_i}", m.connector_spacing / m.section.r, clause=clause,
                   a=(m.connector_spacing, Kind.LENGTH), r_i=(m.section.r, Kind.LENGTH))
    return c.result("x", clause, ratio, limit, Kind.DIMENSIONLESS)


def gusset_member_detailing(joint: GussetJoint) -> list[CheckResult]:
    """Members clear of each other and connectors of the double angles."""
    out: list[CheckResult] = []
    t = joint.thickness
    outlines = {}
    for side, m in placed_members(joint).items():
        poly = _outline(m, -m.offset)
        outlines[side] = _mirror(poly) if side == "left" else poly
        if m.section.kind is BraceKind.DOUBLE_ANGLE and m.connector_spacing > 0:
            if m.length <= 0:
                raise ValueError("the connectors of a double angle need the length of the "
                                 "member")
            out.append(_own(_connectors(m, t), "connector_spacing", side))
    for a, b, _ in _cuts(joint):
        out.append(_flag("clearance_members", CLEARANCE, _polygon_gap(outlines[a], outlines[b]),
                         ("g_{min}", "g"), part=f"{a}_{b}"))
    return out


def gusset_joint_detailing(joint: GussetJoint) -> list[CheckResult]:
    """Checks that do not depend on the loads: welds and bolts of the chord, members clear
    of each other, connectors of the double angles and limits of an HSS chord. Those of the
    end of each member are in :func:`check_gusset_joint`."""
    out = gusset_member_detailing(joint)
    t, chord = joint.thickness, joint.chord
    if isinstance(chord, HSSChord):
        out += _hss_detailing(joint, chord)
    elif isinstance(chord, AngleChord):
        if chord.bolts is None:
            lines = _angle_lines(joint, chord)
            out += [_own(r, f"chord_weld_{r.id.split('.')[-1]}") for r in kw.fillet_size_checks(
                chord.weld, min(x.length for x in lines), min(t, chord.t), chord.t)]
            out.append(_flag("chord_weld_fit", max(x.length for x in lines), joint.length,
                             ("l", "L")))
        else:
            group = chord.bolts
            ends, bottom, toe = _bolt_edges(joint, chord)
            thin = min(t, chord.t)
            pitch = group.pitch if group.rows > 1 else None
            out += [_own(r, f"chord_bolt_{r.id.split('.')[-1]}")
                    for r in kb.bolt_spacing_checks(group.bolt, pitch, min(ends, bottom, toe),
                                                    thin)]
            if group.lines > 1:
                out += [_own(r, f"chord_bolt_gage_{r.id.split('.')[-1]}")
                        for r in kb.bolt_spacing_checks(group.bolt, group.gage, None, thin)]
    elif chord.throat > 0:
        out.append(_flag("chord_weld_fit", chord.throat, min(t, chord.tw), ("E", "t"),
                         f"{SPEC} §J2.1a", Kind.THICKNESS))
    return out


def _hss_detailing(joint: GussetJoint, chord: HSSChord) -> list[CheckResult]:
    s, t = chord.shape, joint.thickness
    out = [_own(r, f"chord_weld_{r.id.split('.')[-1]}")
           for r in kw.fillet_size_checks(chord.weld, joint.length, min(t, s.t))]
    clause = f"{DG24}, Table 8-2A"
    ratio = s.material.Fy / s.material.Fu
    # A500 Gr. C (0.807) is accepted by the note of the table
    if ratio <= 0.8 or s.grade.startswith("ASTM A500"):
        ratio = min(ratio, 0.8)
    out += [_flag("limit_chord_slenderness", s.bf / s.t, 40.0, ("B/t", r"(B/t)_{max}"), clause,
                  Kind.DIMENSIONLESS),
            _flag("limit_material", max(s.material.Fy / to_internal(52, "ksi", Kind.STRESS),
                                        ratio / 0.8), 1.0,
                  (r"\max(F_y/52\ ksi,\ (F_y/F_u)/0.8)", r"\max"), clause, Kind.DIMENSIONLESS)]
    if chord.end is not None:
        out.append(_flag("chord_end_distance", hss.min_end_distance(s.bf, t / s.bf), chord.end,
                         (r"B\sqrt{1 - \beta}", "l_{end}"), f"{SPEC} Eq. K1-7"))
    return out


def check_gusset_joint_envelope(joint: GussetJoint,
                                cases: Iterable[tuple[str, GussetJointForces]],
                                method: Method = Method.LRFD) -> list[CheckResult]:
    """Governing result of each check over the combinations, with the detailing."""
    best: dict[str, CheckResult] = {}
    for name, forces in cases:
        for r in check_gusset_joint(joint, forces, method, name):
            old = best.get(r.id)
            if old is None or (r.applicable and (not old.applicable or r.ratio > old.ratio)):
                best[r.id] = r
    return [*best.values(), *gusset_joint_detailing(joint)]
