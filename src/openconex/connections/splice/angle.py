# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Bolted splices of single angles (L) and double angles back to back (2L).

AISC 360-22 Chapters D, H and J; AISC Manual 16th ed. Parts 7 and 9.

Typical use: truss chords, diagonals and braces. Two members (``member_a`` and
``member_b``, which may differ in thickness) meet at the joint with a gap. Each
angle has a *vertical* leg (``v``, the back-to-back leg of a 2L) and a
*horizontal* leg (``h``, the outstanding leg). Configurations
(:class:`AngleSpliceKind`):

* ``one_leg`` (L-1): one leg of a single angle spliced with a plate on its outer
  face. The plate takes the whole force with the eccentricity e between the angle
  centroid and the plate mid-plane (§H1 interaction); the angle uses U from
  Table D3.1 (larger of cases 2 and 8).
* ``both_legs`` (L-2): a plate on the outer face of each leg; U = 1.0 (case 1).
* ``nested`` (L-3): a splice angle in the inner corner of the angle, bolted
  through both legs. Fillers make up the thickness difference of the members.
* ``double_plates`` (2L-1): for each angle, a plate against the back of the
  vertical leg (inside the gap between the angles) and a plate under the
  horizontal leg; bolts in single shear. The two vertical plates must fit in the
  gap.
* ``double_central`` (2L-2): one plate between the vertical legs, bolts in double
  shear through both angles (fillers make up the rest of the gap, §J5.2), plus
  optional plates under the horizontal legs.
* ``double_nested`` (2L-3): a splice angle in the inner corner of each angle.

Force distribution (elastic, the member section at the joint): the stress
σ = N/A + a z + b y (z along the vertical leg, y along the horizontal leg, from
the centroid) gives the force of each leg, F = ∫σ dA, and its in-plane moment;
with M = 0 the axial force is shared in proportion to the leg areas (centerline
areas, the heel square half to each leg). V_z goes to the vertical legs and V_y
to the horizontal legs. The bolt group of each leg on each side takes the leg
force, the shear and the in-plane moment plus the shear times the distance from
the joint to the group (elastic method, Manual Part 7) against the sum of the
bolt strengths (shear, bearing and tearout on the member and on the splice
element, §J3.6, §J3.7, §J3.11, fillers §J5.2). With only one leg spliced, that leg
takes N and the out-of-plane moment N e goes to the plate.

Checks: bolts per leg and side; member tension yielding and rupture at the
splice (§D2, Table D3.1) and block shear of each spliced leg (§J4.3); splice
elements in tension (§J4.1, Ae ≤ 0.85 Ag), block shear, compression across the
joint (§J4.4, K = 0.65) and, with one leg spliced, tension or compression plus
flexure (§H1); fit of the plates in the gap, filler thickness (§J5.2), bolt lines
clear of the fillet (k_des) and detailing (§J3.3 to §J3.5).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.model import BoltSpec
from openconex.kernel import bolts, elements
from openconex.kernel.bolts import SlipClass, clear_distance
from openconex.kernel.design import (
    FLEXURE,
    TENSION_RUPTURE,
    TENSION_YIELD,
    Calc,
)
from openconex.units import Kind, to_internal

from .splice import _bear, _hole, filler_factor, group_demand

__all__ = ["Angle", "AngleForces", "AngleSplice", "AngleSpliceKind", "LegSplice",
           "SpliceAngle", "check_angle_splice", "check_angle_splice_envelope",
           "detailing_checks", "leg_forces"]

SPEC = "AISC 360-22"
MANUAL = "AISC Manual 16th ed."
INCH = to_internal(1.0, "in", Kind.LENGTH)
PREFIX = "angle_splice"


class AngleSpliceKind(StrEnum):
    ONE_LEG = "one_leg"
    BOTH_LEGS = "both_legs"
    NESTED = "nested"
    DOUBLE_PLATES = "double_plates"
    DOUBLE_CENTRAL = "double_central"
    DOUBLE_NESTED = "double_nested"

    @property
    def double(self) -> bool:
        return self.value.startswith("double")

    @property
    def nested(self) -> bool:
        return self.value.endswith("nested")


@dataclass(frozen=True)
class Angle:
    """One angle: vertical leg ``leg_v``, horizontal leg ``leg_h``, thickness ``t``."""

    leg_v: float
    leg_h: float
    t: float
    Fy: float
    Fu: float
    kdes: float = 0.0
    """Distance from the heel to the end of the fillet; 0: not checked."""
    name: str = ""
    A: float = 0.0
    """Catalog area (with the fillets); 0: the area of the two legs."""

    def rectangles(self) -> list[tuple[str, float, float, float, float, float]]:
        """(leg, y0, y1, z0, z1, weight): heel at the origin, v leg along +z and h leg
        along +y; the heel square is shared half and half."""
        t = self.t
        return [("v", 0.0, t, t, self.leg_v, 1.0), ("h", t, self.leg_h, 0.0, t, 1.0),
                ("v", 0.0, t, 0.0, t, 0.5), ("h", 0.0, t, 0.0, t, 0.5)]

    @property
    def legs_area(self) -> float:
        """Area of the two legs without fillets (used for the force distribution)."""
        return self.t * (self.leg_v + self.leg_h - self.t)

    @property
    def area(self) -> float:
        """Gross area for the strength checks: the catalog area if given."""
        return self.A or self.legs_area

    @property
    def centroid(self) -> tuple[float, float]:
        """(y, z) of the centroid from the heel."""
        sy = sz = 0.0
        for _, y0, y1, z0, z1, w in self.rectangles():
            a = w * (y1 - y0) * (z1 - z0)
            sy += a * (y0 + y1) / 2
            sz += a * (z0 + z1) / 2
        return sy / self.legs_area, sz / self.legs_area

    def leg_area(self, leg: str) -> float:
        return sum(w * (y1 - y0) * (z1 - z0) for k, y0, y1, z0, z1, w in self.rectangles()
                   if k == leg)

    @property
    def r_min(self) -> float:
        """Least radius of gyration (principal axis)."""
        yc, zc = self.centroid
        Iyy = Izz = Iyz = 0.0
        for _, y0, y1, z0, z1, w in self.rectangles():
            b, h = y1 - y0, z1 - z0
            a = w * b * h
            dy, dz = (y0 + y1) / 2 - yc, (z0 + z1) / 2 - zc
            Iyy += w * b * h**3 / 12 + a * dz * dz
            Izz += w * h * b**3 / 12 + a * dy * dy
            Iyz += a * dy * dz
        mean, diff = (Iyy + Izz) / 2, math.hypot((Iyy - Izz) / 2, Iyz)
        return math.sqrt((mean - diff) / self.legs_area)


@dataclass(frozen=True)
class SpliceAngle:
    """Splice angle of the nested configurations (heel rounded to fit the fillet)."""

    leg_v: float
    leg_h: float
    t: float
    Fy: float
    Fu: float

    def as_angle(self) -> Angle:
        return Angle(self.leg_v, self.leg_h, self.t, self.Fy, self.Fu)


@dataclass(frozen=True)
class LegSplice:
    """Bolts of one leg and its splice plate.

    ``lines`` gage lines of ``rows`` bolts on each side of the joint. ``gage`` is
    measured from the heel (back of the other leg) to the first line, ``gage2``
    between lines. The plate is ``width`` × ``thickness``; ``edge`` is the distance
    from its edge nearer the heel to the first line (``None``: plate centred on the
    lines). Nested configurations take the element from :class:`SpliceAngle` and
    ignore ``width``, ``thickness``, ``edge``, ``Fy`` and ``Fu``.
    """

    bolt: BoltSpec
    rows: int
    spacing: float
    gage: float
    lev_member: float
    """Member end to the nearest bolt row."""
    lev_plate: float
    """Last bolt row to the plate end."""
    lines: int = 1
    gage2: float = 0.0
    width: float = 0.0
    thickness: float = 0.0
    Fy: float = 0.0
    Fu: float = 0.0
    edge: float | None = None

    @property
    def span(self) -> float:
        return (self.lines - 1) * self.gage2

    @property
    def last_gage(self) -> float:
        return self.gage + self.span

    @property
    def plate_edge(self) -> float:
        return (self.width - self.span) / 2 if self.edge is None else self.edge

    @property
    def length(self) -> float:
        """Bolted length on one side, from the bolt nearest the joint to the plate end."""
        return (self.rows - 1) * self.spacing + self.lev_plate

    def positions(self) -> list[tuple[float, float]]:
        """Bolts on one side: x along the member, u across the leg from the first line."""
        return [(i * self.spacing, j * self.gage2) for i in range(self.rows)
                for j in range(self.lines)]


@dataclass(frozen=True)
class AngleSplice:
    kind: AngleSpliceKind
    member_a: Angle
    member_b: Angle
    v: LegSplice | None = None
    h: LegSplice | None = None
    splice_angle: SpliceAngle | None = None
    """Element of the nested configurations."""
    back_gap: float = 0.0
    """Distance between the backs of the vertical legs of a 2L."""
    joint_gap: float = INCH / 4
    """Gap between the member ends."""
    filler_developed: bool = False
    deformation_considered: bool = True
    slip_critical: bool = False
    """Pretensioned bolts in a slip-critical joint: adds the slip checks (§J3.9)."""
    slip_class: SlipClass = SlipClass.A

    def __post_init__(self) -> None:
        k = self.kind
        if k is AngleSpliceKind.ONE_LEG and (self.v is None) == (self.h is None):
            raise ValueError("one_leg splices one leg: give v or h, not both")
        if k in (AngleSpliceKind.BOTH_LEGS, AngleSpliceKind.NESTED,
                 AngleSpliceKind.DOUBLE_PLATES, AngleSpliceKind.DOUBLE_NESTED) and (
                self.v is None or self.h is None):
            raise ValueError(f"{k.value} needs bolts on both legs (v and h)")
        if k is AngleSpliceKind.DOUBLE_CENTRAL and self.v is None:
            raise ValueError("double_central needs the vertical leg bolts (v)")
        if k.nested and self.splice_angle is None:
            raise ValueError(f"{k.value} needs splice_angle")
        if k.double and self.back_gap <= 0:
            raise ValueError("a 2L needs back_gap > 0")

    @property
    def angles(self) -> int:
        return 2 if self.kind.double else 1

    def legs(self) -> list[tuple[str, LegSplice]]:
        return [(k, s) for k, s in (("v", self.v), ("h", self.h)) if s is not None]

    def element_thickness(self, leg: str) -> float:
        if self.kind.nested:
            assert self.splice_angle is not None
            return self.splice_angle.t
        s = self.v if leg == "v" else self.h
        assert s is not None
        return s.thickness

    def element_material(self, leg: str) -> tuple[float, float]:
        if self.kind.nested:
            assert self.splice_angle is not None
            return self.splice_angle.Fy, self.splice_angle.Fu
        s = self.v if leg == "v" else self.h
        assert s is not None
        return s.Fy, s.Fu

    def central(self, leg: str) -> bool:
        return self.kind is AngleSpliceKind.DOUBLE_CENTRAL and leg == "v"

    @property
    def nested_filler(self) -> float:
        """Filler on the inner faces of the thinner member (nested configurations)."""
        return abs(self.member_a.t - self.member_b.t) if self.kind.nested else 0.0

    @property
    def central_filler(self) -> float:
        """Filler on each side of the central plate (``double_central``)."""
        if self.kind is not AngleSpliceKind.DOUBLE_CENTRAL or self.v is None:
            return 0.0
        return max(0.0, (self.back_gap - self.v.thickness) / 2)

    def filler(self, side: str, leg: str) -> float:
        """Filler thickness between ``side``'s member and the element of ``leg``."""
        if self.central(leg):
            return self.central_filler
        if self.kind.nested:
            thin = "a" if self.member_a.t < self.member_b.t else "b"
            return self.nested_filler if side == thin else 0.0
        return 0.0


@dataclass(frozen=True)
class AngleForces:
    """Forces on the member at the joint: N (tension positive) and, in member axes
    (x along the member, y along the horizontal legs, z along the vertical legs),
    V_y, V_z and the moments M_y = ∫σ z dA (in the plane of the vertical legs) and
    M_z = ∫σ y dA (in the plane of the horizontal legs). All for the whole member
    (both angles of a 2L)."""

    N: float = 0.0
    Vy: float = 0.0
    Vz: float = 0.0
    My: float = 0.0
    Mz: float = 0.0


@dataclass(frozen=True)
class LegForce:
    F: float
    """Axial force of the leg (one angle), tension positive."""
    V: float
    """Shear in the plane of the leg (one angle)."""
    M: float
    """In-plane moment of the leg (one angle)."""
    M_out: float = 0.0
    """Out-of-plane moment taken by the plate (one leg spliced only)."""
    steps: tuple = field(default=(), compare=False)


def _section(s: AngleSplice, member: Angle) -> tuple[list, float, float, float, float]:
    """Rectangles of the member (all angles) in member axes, centroid at the origin;
    returns (rectangles, A, Iyy, Izz, Iyz) with y across the h legs, z along the v legs.
    Each rectangle: (angle index, leg, y0, y1, z0, z1, weight)."""
    yc, zc = member.centroid
    rects = []
    for i in range(s.angles):
        for leg, y0, y1, z0, z1, w in member.rectangles():
            if s.kind.double:
                sign = 1 if i == 0 else -1
                ya, yb = sorted((sign * (s.back_gap / 2 + y0), sign * (s.back_gap / 2 + y1)))
                rects.append((i, leg, ya, yb, z0 - zc, z1 - zc, w))
            else:
                rects.append((i, leg, y0 - yc, y1 - yc, z0 - zc, z1 - zc, w))
    A = Iyy = Izz = Iyz = 0.0
    for _, _, y0, y1, z0, z1, w in rects:
        b, h = y1 - y0, z1 - z0
        a = w * b * h
        ym, zm = (y0 + y1) / 2, (z0 + z1) / 2
        A += a
        Iyy += w * b * h**3 / 12 + a * zm * zm
        Izz += w * h * b**3 / 12 + a * ym * ym
        Iyz += a * ym * zm
    return rects, A, Iyy, Izz, Iyz


def leg_forces(s: AngleSplice, member: Angle, f: AngleForces, method: Method = Method.LRFD,
               combo: str = "") -> dict[str, LegForce]:
    """Force of each spliced leg of one angle (the most loaded angle of a 2L)."""
    c = Calc(method, combo)
    clause = "elastic stress distribution on the member section at the joint"
    legs = dict(s.legs())
    if len(legs) == 1:
        leg = next(iter(legs))
        yc, zc = member.centroid
        tp = s.element_thickness(leg)
        # distance from the angle centroid to the plate mid-plane, normal to the leg
        e = c.step("e", r"\bar{x} + t_p/2", (zc if leg == "h" else yc) + tp / 2, Kind.LENGTH,
                   clause)
        M_out_ext = f.My if leg == "h" else f.Mz
        M_out = c.step("M_{out}", r"N e + M", abs(f.N * e + M_out_ext), Kind.MOMENT, clause)
        V = f.Vy if leg == "h" else f.Vz
        M_in = f.Mz if leg == "h" else f.My
        F = c.step(f"F_{leg}", "N", f.N, Kind.FORCE, clause)
        return {leg: LegForce(F, abs(V), abs(M_in), M_out, tuple(c.steps))}
    rects, A, Iyy, Izz, Iyz = _section(s, member)
    det = Iyy * Izz - Iyz * Iyz
    a = (f.My * Izz - f.Mz * Iyz) / det
    b = (f.Mz * Iyy - f.My * Iyz) / det
    out = {}
    n_ang = s.angles
    for leg in legs:
        worst: tuple[float, float] | None = None
        for i in range(n_ang):
            F = M = 0.0
            mine = [r for r in rects if r[0] == i and r[1] == leg]
            area = sum(w * (y1 - y0) * (z1 - z0) for _, _, y0, y1, z0, z1, w in mine)
            # centroid of the leg in its own plane
            if leg == "v":
                cen = sum(w * (y1 - y0) * (z1 - z0) * (z0 + z1) / 2
                          for _, _, y0, y1, z0, z1, w in mine) / area
            else:
                cen = sum(w * (y1 - y0) * (z1 - z0) * (y0 + y1) / 2
                          for _, _, y0, y1, z0, z1, w in mine) / area
            for _, _, y0, y1, z0, z1, w in mine:
                bb, hh = y1 - y0, z1 - z0
                ar = w * bb * hh
                ym, zm = (y0 + y1) / 2, (z0 + z1) / 2
                F += f.N * ar / A + a * zm * ar + b * ym * ar
                if leg == "v":
                    M += a * (w * bb * hh**3 / 12 + ar * (zm - cen) ** 2)
                else:
                    M += b * (w * hh * bb**3 / 12 + ar * (ym - cen) ** 2)
            if worst is None or abs(F) > abs(worst[0]):
                worst = (F, M)
        assert worst is not None
        F, M = worst
        F = c.step(f"F_{leg}", r"\int \sigma\, dA", F, Kind.FORCE, clause,
                   N=(f.N, Kind.FORCE))
        V = (f.Vz if leg == "v" else f.Vy) / n_ang
        out[leg] = LegForce(F, abs(V), abs(M), 0.0, tuple(c.steps))
    return out


# -- helpers -----------------------------------------------------------------------------
def _named(check: CheckResult, key: str, **update: object) -> CheckResult:
    return check.model_copy(update={"id": f"{PREFIX}.{key}",
                                    "text_id": f"check.{PREFIX}.{key}", **update})


def _eccentric_distance(s: AngleSplice, sp: LegSplice) -> float:
    """Joint centerline to the centroid of the bolts of one side."""
    return s.joint_gap / 2 + sp.lev_member + (sp.rows - 1) * sp.spacing / 2


def _toe_edge(member: Angle, leg: str, sp: LegSplice) -> float:
    return (member.leg_v if leg == "v" else member.leg_h) - sp.last_gage


def _element_edges(s: AngleSplice, leg: str, sp: LegSplice, member: Angle
                   ) -> tuple[float, float | None]:
    """(edge beyond the last line, edge before the first line or None if not free)."""
    if s.kind.nested:
        assert s.splice_angle is not None
        length = s.splice_angle.leg_v if leg == "v" else s.splice_angle.leg_h
        # the splice angle heel sits at the inner face of the member
        return length - (sp.last_gage - member.t), None
    return sp.width - sp.plate_edge - sp.span, sp.plate_edge


# -- bolts --------------------------------------------------------------------------------
def _bolts(s: AngleSplice, side: str, leg: str, sp: LegSplice, member: Angle, lf: LegForce,
           method: Method, combo: str) -> CheckResult:
    b = sp.bolt
    deform = s.deformation_considered
    central = s.central(leg)
    planes = 2 if central else 1
    members = 2 if central else 1
    t_el = s.element_thickness(leg)
    _, Fu_el = s.element_material(leg)
    filler = s.filler(side, leg)
    factor = filler_factor(filler, s.filler_developed)
    clause = f"{SPEC} §J3.6, §J3.7, §J3.11" + (", §J5.2" if factor < 1 else "")
    c = Calc(method, combo)
    c.steps.extend(lf.steps)
    shear = c.step("r_{n,v}", "n_s F_{nv} A_b" + (r"\,(1 - 0.4(t_f - 0.25))"
                                                  if factor < 1 else ""),
                   bolts.bolt_shear(b, 0.0, method, planes).capacity * factor, Kind.FORCE,
                   clause, n_s=(planes, Kind.DIMENSIONLESS))
    n = sp.rows
    inner = clear_distance(b, sp.spacing, to_edge=False)
    member_edge = clear_distance(b, sp.lev_member, to_edge=True)
    plate_edge = clear_distance(b, sp.lev_plate, to_edge=True)
    across = clear_distance(b, s.joint_gap + 2 * sp.lev_member, to_edge=False)
    ten, com = [], []
    for i in range(n):
        m_t = members * _bear(b, member.t, member.Fu, member_edge if i == 0 else inner,
                              method, deform)
        p_t = _bear(b, t_el, Fu_el, plate_edge if i == n - 1 else inner, method, deform)
        m_c = members * _bear(b, member.t, member.Fu, None if i == n - 1 else inner, method,
                              deform)
        p_c = _bear(b, t_el, Fu_el, across if i == 0 else inner, method, deform)
        ten.append(min(shear, m_t, p_t))
        com.append(min(shear, m_c, p_c))
    k = sp.lines
    rn_t = c.step("R_{n,T}", r"\sum r_{n,i}", k * sum(ten), Kind.FORCE, clause,
                  n=(k * n, Kind.DIMENSIONLESS))
    rn_c = c.step("R_{n,C}", r"\sum r_{n,i}", k * sum(com), Kind.FORCE, clause)
    pts = sp.positions()
    e = _eccentric_distance(s, sp)
    M = lf.M + lf.V * e
    F, V = members * lf.F, members * lf.V
    demand = group_demand(pts, abs(F), members * lf.V, members * M)
    if V or M:
        c.step("e", r"g_{ap}/2 + l_{e,m} + (n-1)s/2", e, Kind.LENGTH,
               f"{MANUAL}, Part 7 (elastic method)")
        c.step("R_{eq}", r"n f_{max}", demand, Kind.FORCE, f"{MANUAL}, Part 7 (elastic method)")
    rn = rn_t if F >= 0 else rn_c
    return c.result(f"{PREFIX}.{leg}_bolts_{side}", clause, demand, rn, Kind.FORCE)


def _pretension(bolt: BoltSpec) -> float:
    """T_b of Table J3.1 (group 120 or 150 by the bolt grade)."""
    from openconex.core.bolting import min_pretension
    from openconex.units import from_internal

    group = 150 if bolt.material.Fnt > to_internal(100.0, "ksi", Kind.STRESS) else 120
    return min_pretension(from_internal(bolt.diameter, Kind.LENGTH, "in"), group)


def _slip(s: AngleSplice, side: str, leg: str, sp: LegSplice, lf: LegForce, method: Method,
          combo: str) -> CheckResult:
    """Slip of the bolts of one leg on one side: n f_max (elastic) against n φR_n."""
    central = s.central(leg)
    members = 2 if central else 1
    planes = 2 if central else 1
    fillers = 1 if s.filler(side, leg) > 0 else 0
    one = bolts.bolt_slip(sp.bolt, 0.0, method, _pretension(sp.bolt), s.slip_class, planes,
                          fillers, combo=combo)
    n = sp.rows * sp.lines
    e = _eccentric_distance(s, sp)
    demand = group_demand(sp.positions(), abs(members * lf.F), members * lf.V,
                          members * (lf.M + lf.V * e))
    c = Calc(method, combo)
    clause = f"{SPEC} §J3.9"
    cap = c.step("n R_{slip}", r"n\,\phi R_n", n * one.capacity, Kind.FORCE, clause,
                 n=(n, Kind.DIMENSIONLESS))
    out = c.result(f"{PREFIX}.{leg}_slip_{side}", clause, demand, cap, Kind.FORCE)
    return out.model_copy(update={"steps": one.steps + out.steps})


# -- member -------------------------------------------------------------------------------
def _shear_lag(s: AngleSplice, member: Angle, c: Calc) -> float:
    legs = dict(s.legs())
    clause = f"{SPEC} §D3, Table D3.1"
    if len(legs) == 2:
        return c.step("U", r"1.0\ (\text{all elements connected, case 1})", 1.0,
                      clause=clause)
    leg, sp = next(iter(legs.items()))
    yc, zc = member.centroid
    xbar = c.step(r"\bar{x}", "", zc if leg == "h" else yc, Kind.LENGTH, clause)
    length = (sp.rows - 1) * sp.spacing
    u2 = 1 - xbar / length if length > 0 else 0.0
    u8 = 0.80 if sp.rows >= 4 else 0.60 if sp.rows == 3 else 0.0
    c.step("U_2", r"1 - \bar{x}/l", u2, clause=clause + " case 2", l=(length, Kind.LENGTH))
    c.step("U_8", r"0.80\ (n \ge 4),\ 0.60\ (n = 3)", u8, clause=clause + " case 8")
    return c.step("U", r"\max(U_2, U_8)", max(u2, u8, 0.0), clause=clause)


def _member_checks(s: AngleSplice, side: str, member: Angle, f: AngleForces,
                   lfs: dict[str, LegForce], method: Method, combo: str) -> list[CheckResult]:
    out: list[CheckResult] = []
    T = max(f.N, 0.0)
    n_ang = s.angles
    Ag = n_ang * member.area
    c = Calc(method, combo)
    clause = f"{SPEC} §D2(a), Eq. D2-1"
    rn = c.step("P_n", "F_y A_g", member.Fy * Ag, Kind.FORCE, clause,
                F_y=(member.Fy, Kind.STRESS), A_g=(Ag, Kind.AREA))
    out.append(c.result(f"{PREFIX}.member_{side}_tension_yielding", clause, T,
                        c.available(rn, TENSION_YIELD, Kind.FORCE, clause, "P_n"),
                        Kind.FORCE, applicable=f.N > 0))
    c = Calc(method, combo)
    clause = f"{SPEC} §D2(b), Eq. D2-2; §D3"
    holes = sum(sp.lines for _, sp in s.legs())
    some = next(iter(s.legs()))[1]
    h = _hole(some.bolt)
    An = c.step("A_n", r"A_g - n (d_h + 1/16) t", Ag - n_ang * holes * h * member.t,
                Kind.AREA, clause, A_g=(Ag, Kind.AREA), n=(n_ang * holes, Kind.DIMENSIONLESS))
    U = _shear_lag(s, member, c)
    Ae = c.step("A_e", "U A_n", U * An, Kind.AREA, clause)
    rn = c.step("P_n", "F_u A_e", member.Fu * Ae, Kind.FORCE, clause,
                F_u=(member.Fu, Kind.STRESS))
    out.append(c.result(f"{PREFIX}.member_{side}_tension_rupture", clause, T,
                        c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause, "P_n"),
                        Kind.FORCE, applicable=f.N > 0))
    for leg, sp in s.legs():
        P = max(lfs[leg].F, 0.0)
        out.append(_named(_leg_block_shear(sp, member.t, member.Fy, member.Fu,
                                           _toe_edge(member, leg, sp), None,
                                           sp.lev_member, P, method, combo),
                          f"{leg}_block_shear_{side}", applicable=lfs[leg].F > 0))
    return out


def _leg_block_shear(sp: LegSplice, t: float, Fy: float, Fu: float, toe: float,
                     heel: float | None, lev: float, P: float, method: Method,
                     combo: str) -> CheckResult:
    """Block shear of a leg or plate: shear planes along the lines from the end at
    ``lev``, tension planes to the free edges (``toe`` beyond the last line and
    ``heel`` before the first line, ``None`` if that side is not free).

    A block that holds only k of the n lines takes k/n of the force ``P``; the
    governing block is returned with its strength referred to the whole force,
    R n/k."""
    h = _hole(sp.bolt)
    n, k = sp.rows, sp.lines
    L = lev + (n - 1) * sp.spacing
    agv = L * t
    anv = (L - (n - 0.5) * h) * t
    # (Agv, Anv, Ant, lines held)
    blocks = [(agv, anv, (toe - 0.5 * h) * t, 1)]
    if k > 1:
        blocks.append((agv, anv, (toe + sp.span - (k - 0.5) * h) * t, k))
    if heel is not None:
        blocks.append((agv, anv, (heel - 0.5 * h) * t, 1))
        if k > 1:
            blocks.append((agv, anv, (heel + sp.span - (k - 0.5) * h) * t, k))
            blocks.append((2 * agv, 2 * anv, (heel + toe - h) * t, k))
    best = None
    for gv, nv, nt, held in blocks:
        r = elements.block_shear(gv, nv, nt, Fy, Fu, P * held / k, method, 1.0, combo)
        scaled = r.capacity * k / held
        if best is None or scaled < best[1]:
            best = (r, scaled, held)
    assert best is not None
    r, scaled, held = best
    if held == k:
        return r
    c = Calc(method, combo)
    c.step(r"rac{n}{k}", r"	ext{lines in the leg / lines in the block}", k / held,
           clause=f"{SPEC} §J4.3")
    return r.model_copy(update={"demand": P, "capacity": scaled,
                                "steps": r.steps + tuple(c.steps)})


# -- splice elements ----------------------------------------------------------------------
def _element_checks(s: AngleSplice, lfs: dict[str, LegForce], N: float, method: Method,
                    combo: str) -> list[CheckResult]:
    out: list[CheckResult] = []
    thin = s.member_a if s.member_a.t <= s.member_b.t else s.member_b
    if s.kind.nested:
        assert s.splice_angle is not None and s.v is not None and s.h is not None
        sa = s.splice_angle
        F = lfs["v"].F + lfs["h"].F
        T, C = max(F, 0.0), max(-F, 0.0)
        Ag = sa.as_angle().area
        h = _hole(s.v.bolt)
        c = Calc(method, combo)
        clause = f"{SPEC} §J4.1"
        out.append(_named(elements.tension_yielding(Ag, sa.Fy, T, method, combo),
                          "nested_tension_yielding", applicable=T > 0))
        An = c.step("A_n", r"A_g - n (d_h + 1/16) t", Ag - (s.v.lines + s.h.lines) * h * sa.t,
                    Kind.AREA, clause)
        Ae = c.step("A_e", r"\min(A_n, 0.85 A_g)", min(An, 0.85 * Ag), Kind.AREA, clause)
        r = elements.tension_rupture(Ae, sa.Fu, T, method, combo)
        out.append(_named(r, "nested_tension_rupture", applicable=T > 0,
                          steps=tuple(c.steps) + r.steps))
        lev = min(s.v.lev_member, s.h.lev_member)
        c = Calc(method, combo)
        clause = f"{SPEC} §J4.4; Commentary Table C-A-7.1 (K = 0.65)"
        L = c.step("L", "g_{ap} + 2 l_{e,m}", s.joint_gap + 2 * lev, Kind.LENGTH, clause)
        rr = c.step("r_z", "", sa.as_angle().r_min, Kind.LENGTH, clause)
        kl = c.step(r"\frac{L_c}{r}", r"\frac{0.65 L}{r}", 0.65 * L / rr, clause=clause)
        r = elements.compression(Ag, sa.Fy, kl, C, method, combo)
        out.append(_named(r, "nested_compression", clause=clause,
                          steps=tuple(c.steps) + r.steps, applicable=C > 0))
    for leg, sp in s.legs():
        lf = lfs[leg]
        mult = 2 if s.central(leg) else 1
        F = mult * lf.F
        T, C = max(F, 0.0), max(-F, 0.0)
        t = s.element_thickness(leg)
        Fy, Fu = s.element_material(leg)
        toe, heel = _element_edges(s, leg, sp, thin)
        out.append(_named(_leg_block_shear(sp, t, Fy, Fu, toe, heel, sp.lev_plate, T, method,
                                           combo), f"{leg}_element_block_shear",
                          applicable=T > 0))
        if s.kind.nested:
            continue
        h = _hole(sp.bolt)
        Ag = sp.width * t
        out.append(_named(elements.tension_yielding(Ag, Fy, T, method, combo),
                          f"{leg}_element_tension_yielding", applicable=T > 0))
        c = Calc(method, combo)
        clause = f"{SPEC} §J4.1(b)"
        An = c.step("A_n", r"(w - n (d_h + 1/16)) t", (sp.width - sp.lines * h) * t, Kind.AREA,
                    clause)
        Ae = c.step("A_e", r"\min(A_n, 0.85 A_g)", min(An, 0.85 * Ag), Kind.AREA, clause)
        r = elements.tension_rupture(Ae, Fu, T, method, combo)
        out.append(_named(r, f"{leg}_element_tension_rupture", applicable=T > 0,
                          steps=tuple(c.steps) + r.steps))
        c = Calc(method, combo)
        clause = f"{SPEC} §J4.4; Commentary Table C-A-7.1 (K = 0.65)"
        L = c.step("L", "g_{ap} + 2 l_{e,m}", s.joint_gap + 2 * sp.lev_member, Kind.LENGTH,
                   clause)
        rr = c.step("r", r"t/\sqrt{12}", t / math.sqrt(12), Kind.LENGTH, clause)
        kl = c.step(r"\frac{L_c}{r}", r"\frac{0.65 L}{r}", 0.65 * L / rr, clause=clause)
        r = elements.compression(Ag, Fy, kl, C, method, combo)
        out.append(_named(r, f"{leg}_element_compression", clause=clause,
                          steps=tuple(c.steps) + r.steps, applicable=C > 0))
        if s.kind is AngleSpliceKind.ONE_LEG:
            out.append(_interaction(s, leg, sp, lf, kl, method, combo))
    return out


def _interaction(s: AngleSplice, leg: str, sp: LegSplice, lf: LegForce, kl: float,
                 method: Method, combo: str) -> CheckResult:
    """Plate of a single spliced leg: axial force plus the out-of-plane moment (§H1)."""
    t = sp.thickness
    Ag = sp.width * t
    Z = sp.width * t * t / 4
    c = Calc(method, combo)
    c.steps.extend(lf.steps)
    clause = f"{SPEC} §H1.1, Eq. H1-1a/H1-1b"
    if lf.F >= 0:
        Pc = c.step("P_c", r"\phi F_y A_g", elements.tension_yielding(
            Ag, sp.Fy, 0.0, method, combo).capacity, Kind.FORCE, clause)
    else:
        Pc = c.step("P_c", r"\phi P_n\ (§J4.4)", elements.compression(
            Ag, sp.Fy, kl, 0.0, method, combo).capacity, Kind.FORCE, clause)
    Mc = c.step("M_c", r"\phi F_y \frac{w t^2}{4}", c.available(sp.Fy * Z, FLEXURE,
                Kind.MOMENT, clause, "M_n"), Kind.MOMENT, clause)
    p = abs(lf.F) / Pc if Pc > 0 else math.inf
    m = lf.M_out / Mc if Mc > 0 else math.inf
    value = p + 8 / 9 * m if p >= 0.2 else p / 2 + m
    expr = (r"\frac{P_r}{P_c} + \frac{8}{9}\frac{M_r}{M_c}" if p >= 0.2
            else r"\frac{P_r}{2P_c} + \frac{M_r}{M_c}")
    c.step(r"\text{ratio}", expr, value, clause=clause, P_r=(abs(lf.F), Kind.FORCE),
           M_r=(lf.M_out, Kind.MOMENT))
    return c.result(f"{PREFIX}.{leg}_element_interaction", clause, value, 1.0,
                    Kind.DIMENSIONLESS)


# -- fit and detailing --------------------------------------------------------------------
def detailing_checks(s: AngleSplice) -> list[CheckResult]:
    """Load-independent checks: fit in the gap, fillers, fillet clearance and §J3.3 to
    §J3.5."""
    out: list[CheckResult] = []
    method = Method.LRFD
    if s.kind is AngleSpliceKind.DOUBLE_PLATES and s.v is not None:
        c = Calc(method)
        clause = "geometry"
        need = c.step("2 t_p", "", 2 * s.v.thickness, Kind.THICKNESS, clause)
        out.append(c.result(f"{PREFIX}.gap_fit", clause, need, s.back_gap, Kind.LENGTH))
    if s.kind is AngleSpliceKind.DOUBLE_CENTRAL and s.v is not None:
        c = Calc(method)
        need = c.step("t_p", "", s.v.thickness, Kind.THICKNESS, "geometry")
        out.append(c.result(f"{PREFIX}.gap_fit", "geometry", need, s.back_gap, Kind.LENGTH))
    filler = max(s.nested_filler, s.central_filler)
    if filler > INCH / 4 and not s.filler_developed:
        c = Calc(method)
        clause = f"{SPEC} §J5.2(b)"
        limit = c.step("t_{max}", r"3/4\ in.", 0.75 * INCH, Kind.THICKNESS, clause)
        out.append(c.result(f"{PREFIX}.filler_thickness", clause, filler, limit,
                            Kind.THICKNESS))
    for leg, sp in s.legs():
        b = sp.bolt
        h = b.hole_dimensions[0]
        for member in (s.member_a, s.member_b):
            if member.kdes > 0:
                c = Calc(method)
                clause = f"{MANUAL}, Part 1 (workable gages, fillet clearance)"
                need = c.step("g_{min}", r"k_{des} + d_h/2", member.kdes + h / 2, Kind.LENGTH,
                              clause)
                out.append(c.result(f"{PREFIX}.{leg}_gage_fillet", clause, need, sp.gage,
                                    Kind.LENGTH))
                break
        thin = s.member_a if s.member_a.t <= s.member_b.t else s.member_b
        toe, heel = _element_edges(s, leg, sp, thin)
        edges = [sp.lev_member, sp.lev_plate, toe,
                 min(_toe_edge(m, leg, sp) for m in (s.member_a, s.member_b))]
        if heel is not None:
            edges.append(heel)
        spacings = [s.joint_gap + 2 * sp.lev_member]
        if sp.rows > 1:
            spacings.append(sp.spacing)
        if sp.lines > 1:
            spacings.append(sp.gage2)
        t = min(s.element_thickness(leg), s.member_a.t, s.member_b.t)
        lo = bolts.bolt_spacing_checks(b, min(spacings), min(edges), t)
        hi = bolts.bolt_spacing_checks(b, max(spacings), max(edges), t)
        for r in lo:
            if r.id in ("bolt.min_spacing", "bolt.min_edge"):
                out.append(_named(r, f"{leg}_{r.id.removeprefix('bolt.')}"))
        for r in hi:
            if r.id in ("bolt.max_spacing", "bolt.max_edge"):
                out.append(_named(r, f"{leg}_{r.id.removeprefix('bolt.')}"))
    return out


# -- entry points -------------------------------------------------------------------------
def check_angle_splice(s: AngleSplice, f: AngleForces, method: Method, combo: str = ""
                       ) -> list[CheckResult]:
    """Load-dependent limit states of the splice for one set of forces."""
    out: list[CheckResult] = []
    per_side = {}
    for side, member in (("a", s.member_a), ("b", s.member_b)):
        lfs = leg_forces(s, member, f, method, combo)
        per_side[side] = lfs
        for leg, sp in s.legs():
            out.append(_bolts(s, side, leg, sp, member, lfs[leg], method, combo))
            if s.slip_critical:
                out.append(_slip(s, side, leg, sp, lfs[leg], method, combo))
        out += _member_checks(s, side, member, f, lfs, method, combo)
    # the elements carry the larger of the two sides' leg forces
    lfs = {leg: max((per_side["a"][leg], per_side["b"][leg]), key=lambda x: abs(x.F))
           for leg, _ in s.legs()}
    out += _element_checks(s, lfs, f.N, method, combo)
    return out


def check_angle_splice_envelope(s: AngleSplice, cases: Iterable[tuple[str, AngleForces]],
                                method: Method) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus detailing."""
    best: dict[str, CheckResult] = {}
    for name, f in cases:
        for r in check_angle_splice(s, f, method, name):
            if r.id not in best or (r.applicable and r.ratio > best[r.id].ratio) or (
                    not best[r.id].applicable and r.applicable):
                best[r.id] = r
    return list(best.values()) + detailing_checks(s)
