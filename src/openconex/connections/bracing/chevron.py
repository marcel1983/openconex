# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Chevron braces at a beam: V, inverted V and two-storey X (AISC Manual Part 13).

Two braces share one gusset welded, or bolted with double angles, to a flange of the beam.
The ``lower`` gusset hangs from the bottom flange (inverted V) and the ``upper`` one stands
on the top flange (V); with both, the joint is that of a two-storey X.

Coordinates of each gusset, seen in elevation: ``u`` runs along the beam to the right from
the work point and ``w`` away from the flange. The brace force P is tension positive and γ
is its angle with the beam. The braces act on the edge of the gusset at the beam with

    N = P_R sin γ_R + P_L sin γ_L     (away from the flange positive)
    V = P_R cos γ_R − P_L cos γ_L     (to the right positive)
    M = e V − x_c N                   (positive: tension on the right half)

where ``e`` goes from the work point to the flange and ``x_c`` is the middle of the edge.

Chevron effect. The couple M goes into the beam web along the gusset and leaves a shear in
the beam between the braces that the frame analysis does not show (Fortney and Thornton):

* *uniform stress*: N/2 ± 2M/L on each half of the edge, and a shear 2M/L in the beam
  (AISC Manual 16th ed., Part 13);
* *concentrated stress*: M is a pair of forces R_z = M/(L − z) on lengths ``z`` at the ends
  of the edge and N goes to the middle, so the shear in the beam is the least that the web
  and the gusset allow (Sabelli and Saxey, *Engineering Journal*, 2021). ``z`` may be given;
  otherwise it is the one that balances the ratios of the beam shear and of the end zones.
  With stiffeners at the ends of the gusset, each zone is centred on its stiffener.

Checks: each brace, its joint and the gusset around it (:mod:`.brace`); the gusset at the
flange and at its vertical section between the braces (Design Guide 29, Figures 4-5 to
4-7), its free edge; the weld or the angles; the beam web (§J10.2, §J10.3, §J10.5) or its
stiffeners (§J10.8); and the beam as a member with the forces of the braces: shear, flexure
and axial force (Chapters E to H). The diagrams of the beam come from the statics of a
simply supported span; without ``span`` only the shear within the gusset is checked.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from openconex.connections.shear.check import ShearType
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL, ELECTRODES, SteelGrade
from openconex.core.model import IShape
from openconex.kernel import elements as ke
from openconex.kernel import local as kl
from openconex.kernel import w_member as km
from openconex.kernel import welds as kw
from openconex.kernel.design import (
    SHEAR_YIELD,
    SPEC,
    TENSION_YIELD,
    WELD,
    Calc,
    Resistance,
)
from openconex.units import Kind, from_internal

from .brace import (
    CLEARANCE,
    GEOMETRY,
    MANUAL,
    Brace,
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
from .corner import (
    DG29,
    GussetAngles,
    _angle_zone,
    _beam_angle_checks,
    _beam_angle_detailing,
    _check_shear_type,
    _free_ends,
    _length_of,
    _named,
    _outline,
    _polygon_gap,
    _worst,
)

__all__ = [
    "BeamForces", "ChevronForces", "ChevronGusset", "ChevronJoint", "EdgeForces",
    "EndStiffeners", "MiddleForces", "StressMethod", "beam_forces", "check_chevron",
    "check_chevron_envelope", "chevron_detailing", "edge_forces", "middle_forces",
    "placed_braces", "plate_outline",
]

CSM = "Sabelli and Saxey (2021), AISC Engineering Journal 58(1)"
ROLES = ("upper", "lower")
SIDES = ("right", "left")
BEARING = Resistance(0.75, 2.00)
ZONES = 200
"""Lengths of the end zones tried by the concentrated stress method."""


class StressMethod(StrEnum):
    UNIFORM = "uniform"
    CONCENTRATED = "concentrated"


@dataclass(frozen=True)
class EndStiffeners:
    """Pair of stiffeners on the beam web at each end of the gusset, both sides of the web."""

    thickness: float
    width: float
    """From the web face, b_s."""
    inset: float
    """From the end of the gusset to the middle of the stiffener."""
    weld_size: float
    """Fillets to the web and to the loaded flange, on both faces of each stiffener."""
    grade: str = "ASTM A572 Gr. 50"
    clip: float = 20.0
    full_depth: bool = True
    electrode: str = "E70XX"


@dataclass(frozen=True)
class ChevronGusset:
    """Gusset with its two braces.

    ``right`` and ``left`` lean away from the work point to each side; both give the same
    thickness and steel for the gusset. The outline is the convex hull of the edge at the
    beam and of the tongue of each brace (:class:`.brace.Gusset`).
    """

    right: Brace
    """``eb`` and ``face`` are set by the joint (:func:`placed_braces`)."""
    left: Brace
    right_edge: float
    """From the work point to the right end of the edge at the beam, along the beam."""
    left_edge: float
    weld: float = 0.0
    """Fillets to the flange, on both faces of the gusset."""
    angles: GussetAngles | None = None
    """Gusset bolted to the flange instead; ``start`` goes from the left end of the edge."""
    stiffeners: EndStiffeners | None = None
    """Concentrated stress method only."""
    zone: float | None = None
    """Length z of the concentrated stress method; None: chosen by the program."""
    work_point: float | None = None
    """From the flange to the work point, into the beam; None: the axis of the beam."""
    outline: tuple[Point, ...] | None = None
    """Outline in (u, w) that replaces the hull."""

    @property
    def length(self) -> float:
        return self.right_edge + self.left_edge

    @property
    def thickness(self) -> float:
        return self.right.gusset.thickness

    @property
    def gap(self) -> float:
        """From the flange to the edge of the gusset."""
        return self.angles.gap if self.angles is not None else 0.0

    @property
    def contact(self) -> tuple[float, float]:
        """(middle, length) of the part of the edge that is joined to the beam."""
        if self.angles is None:
            return (self.right_edge - self.left_edge) / 2, self.length
        la = _length_of(self.angles.connection)
        return self.angles.start + la / 2 - self.left_edge, la


@dataclass(frozen=True)
class ChevronJoint:
    beam: IShape
    upper: ChevronGusset | None = None
    lower: ChevronGusset | None = None
    method: str = "uniform"
    """``uniform`` or ``concentrated`` (:class:`StressMethod`)."""
    span: float | None = None
    """Span of the beam, simply supported; None: the beam is not checked as a member."""
    position: float | None = None
    """From the left support to the work point; None: midspan."""
    Lb: float | None = None
    """Laterally unbraced length for flexure; None: the span."""
    Cb: float = 1.0
    Ly: float | None = None
    """Effective length for buckling about the minor axis; None: ``Lb``."""
    Lz: float | None = None
    """Effective length in torsion; None: ``Ly``."""
    library: Mapping[str, SteelGrade] | None = None

    def __post_init__(self) -> None:
        StressMethod(self.method)
        if self.upper is None and self.lower is None:
            raise ValueError("a chevron connection needs at least one gusset")
        if self.span is not None and not 0 < self.at < self.span:
            raise ValueError("the braces meet the beam outside its span")
        for role, g in self.gussets():
            a, b = g.right.gusset, g.left.gusset
            if (a.thickness, a.grade) != (b.thickness, b.grade):
                raise ValueError(f"{role} gusset: both braces need the same gusset plate")
            if g.right_edge <= 0 or g.left_edge <= 0:
                raise ValueError(f"{role} gusset: the edge has to reach both sides of the "
                                 "work point")
            if self.concentrated and g.angles is not None:
                raise ValueError(f"{role} gusset: the concentrated stress method needs a "
                                 "gusset welded to the beam")
            if g.stiffeners is not None:
                if not self.concentrated:
                    raise ValueError(f"{role} gusset: stiffeners at its ends go with the "
                                     "concentrated stress method")
                if not 0 < g.stiffeners.inset <= g.length / 4:
                    raise ValueError(f"{role} gusset: the stiffeners must be within the end "
                                     "quarters of the gusset")
                if g.stiffeners.weld_size <= 0:
                    raise ValueError(f"{role} gusset: the stiffeners need a weld to the web")
            if g.zone is not None and not 0 < g.zone < g.length / 2:
                raise ValueError(f"{role} gusset: z must be less than half of the gusset")
            if g.angles is None:
                if g.weld <= 0:
                    raise ValueError(f"{role} gusset: it needs a weld or angles to the beam")
                continue
            conn = g.angles.connection
            _check_shear_type(conn)
            if conn.type is not ShearType.DOUBLE_ANGLE:
                raise ValueError(f"{role} gusset: it is bolted to the beam with double angles")
            if conn.element.rows < 2:  # type: ignore[union-attr]
                raise ValueError(f"{role} gusset: the angles need at least two bolts in each "
                                 "line")
            if g.angles.gap <= 0:
                raise ValueError(f"{role} gusset: bolted to the beam, it needs a gap to the "
                                 "flange")

    def gussets(self) -> list[tuple[str, ChevronGusset]]:
        return [(role, g) for role, g in zip(ROLES, (self.upper, self.lower), strict=True)
                if g is not None]

    @property
    def concentrated(self) -> bool:
        return self.method == StressMethod.CONCENTRATED

    @property
    def at(self) -> float:
        """From the left support to the work point."""
        if self.position is not None:
            return self.position
        return (self.span or 0.0) / 2

    def e(self, g: ChevronGusset) -> float:
        """From the work point to the flange."""
        return self.beam.d / 2 if g.work_point is None else g.work_point


@dataclass(frozen=True)
class ChevronForces:
    """Forces of one combination: braces, tension positive, and the rest of the beam."""

    lower_right: float = 0.0
    lower_left: float = 0.0
    upper_right: float = 0.0
    upper_left: float = 0.0
    beam_shear: float = 0.0
    """Shear at the joint from the loads on the beam, without the braces."""
    beam_moment: float = 0.0
    """Moment at the joint from the loads on the beam, sagging positive."""
    beam_axial: float | None = None
    """Axial force of the beam on the left of the joint, tension positive; None: the beam
    takes half of the horizontal force of the braces to each side."""

    def of(self, role: str) -> tuple[float, float]:
        """(right, left) brace forces of a gusset."""
        return ((self.upper_right, self.upper_left) if role == "upper"
                else (self.lower_right, self.lower_left))


@dataclass(frozen=True)
class EdgeForces:
    """Forces of the braces on the gusset edge at the flange and how they spread."""

    N: float
    V: float
    M: float
    L: float
    """Length joined to the beam."""
    xc: float
    """Middle of that length, from the work point."""
    z: float | None = None
    """End zones of the concentrated stress method; None: uniform stress."""

    @property
    def pull(self) -> float:
        """Force of the couple at each end, positive for tension on the right."""
        return self.M / (self.L - self.z) if self.z is not None else 2 * self.M / self.L

    def halves(self) -> tuple[float, float]:
        """Normal force of the right and left halves, away from the flange positive."""
        return self.N / 2 + self.pull, self.N / 2 - self.pull

    def segments(self) -> list[tuple[float, float, float]]:
        """(start, end, normal force per length) along ``u``."""
        a, b = self.xc - self.L / 2, self.xc + self.L / 2
        if self.z is None:
            right, left = self.halves()
            return [(a, self.xc, 2 * left / self.L), (self.xc, b, 2 * right / self.L)]
        z = self.z
        return [(a, a + z, -self.pull / z), (a + z, b - z, self.N / (self.L - 2 * z)),
                (b - z, b, self.pull / z)]


@dataclass(frozen=True)
class MiddleForces:
    """Forces on the vertical section of the gusset at the middle of its edge."""

    N: float
    """Horizontal, tension positive."""
    V: float
    M: float
    """Positive: compression on the free edge."""
    h: float
    """Depth of the section."""
    free: float
    """Length of the free edge that the section meets."""


@dataclass(frozen=True)
class BeamForces:
    """Largest forces of the braces on the beam."""

    V: float
    M_max: float
    """Largest sagging moment (0 without span)."""
    M_min: float
    """Largest hogging moment, negative (0 without span)."""
    N_left: float
    """Axial force on each side of the joint, tension positive."""
    N_right: float


# --------------------------------------------------------------------------- geometry
def _mirror(poly: Iterable[Point]) -> list[Point]:
    return [(-u + 0.0, w) for u, w in poly]


def plate_outline(joint: ChevronJoint, role: str) -> list[Point]:
    """Outline of the gusset in (u, w), counter-clockwise."""
    g = dict(joint.gussets())[role]
    if g.outline is not None:
        return list(g.outline)
    points: list[Point] = [(-g.left_edge, 0.0), (g.right_edge, 0.0)]
    for side, brace in zip(SIDES, (g.right, g.left), strict=True):
        b = replace(brace, eb=joint.e(g) + g.gap)
        f, j = frame_of(b, 0.0), joint_of(b)
        half = j.half_width + b.gusset.side
        tongue = [f.at(s, t) for s in (j.s_start + b.gusset.edge, j.s_end)
                  for t in (half, -half)]
        points += tongue if side == "right" else _mirror(tongue)
    return [(round(u, 9) + 0.0, round(w, 9) + 0.0) for u, w in _clip(_hull(points), 1)]


def placed_braces(joint: ChevronJoint, role: str) -> dict[str, Brace]:
    """The braces of a gusset by side, each with its work point and the outline of the
    plate in its own frame, where ``u`` runs to the side of the brace (``ec`` = 0)."""
    g = dict(joint.gussets())[role]
    poly = plate_outline(joint, role)
    out = {}
    for side, brace in zip(SIDES, (g.right, g.left), strict=True):
        shown = poly if side == "right" else _mirror(poly)
        out[side] = replace(brace, face=f"{role}.{side}", eb=joint.e(g) + g.gap,
                            gusset=replace(brace.gusset, outline=tuple(shown)))
    return out


def _middle(poly: list[Point], x: float) -> tuple[float, float]:
    """(depth of the plate at ``x``, length of the edge at its top)."""
    best, edge = 0.0, 0.0
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        if abs(x2 - x1) > 1e-9 and min(x1, x2) - 1e-9 <= x <= max(x1, x2) + 1e-9:
            y = y1 + (x - x1) * (y2 - y1) / (x2 - x1)
            if y > best:
                best, edge = y, math.dist((x1, y1), (x2, y2))
    return best, edge


# --------------------------------------------------------------------------- forces
def _resultants(joint: ChevronJoint, role: str, P: tuple[float, float]) -> EdgeForces:
    g = dict(joint.gussets())[role]
    (pr, pl), (ar, al) = P, (math.radians(g.right.angle), math.radians(g.left.angle))
    N = pr * math.sin(ar) + pl * math.sin(al)
    V = pr * math.cos(ar) - pl * math.cos(al)
    xc, L = g.contact
    return EdgeForces(N, V, joint.e(g) * V - xc * N, L, xc)


def edge_forces(joint: ChevronJoint, f: ChevronForces,
                method: Method = Method.LRFD) -> dict[str, EdgeForces]:
    """Forces at the edge of each gusset, with the end zones of the concentrated method."""
    out = {role: _resultants(joint, role, f.of(role)) for role, _ in joint.gussets()}
    if not joint.concentrated:
        return out
    couple = sum(e.M for e in _oriented(out).values())
    vn = km.web_shear(joint.beam, 0.0, method, "x").capacity
    room = vn - abs(f.beam_shear) - abs(sum(e.N if r == "upper" else -e.N
                                            for r, e in out.items())) / 2
    for role, g in joint.gussets():
        e = out[role]
        if e.M == 0:
            continue
        if g.stiffeners is not None:
            out[role] = replace(e, z=2 * g.stiffeners.inset)
        elif g.zone is not None:
            out[role] = replace(e, z=g.zone)
        else:
            # each gusset uses the beam shear in proportion to its couple
            share = room * abs(e.M) / max(abs(couple), abs(e.M))
            out[role] = _balanced(joint, g, e, share, method)
    return out


def _oriented(edges: Mapping[str, EdgeForces]) -> dict[str, EdgeForces]:
    """The couples with the sign of the shear that they leave in the beam: tension on the
    right half lifts the beam above it and pulls it down below it."""
    return {r: e if r == "upper" else replace(e, N=-e.N, M=-e.M) for r, e in edges.items()}


def _balanced(joint: ChevronJoint, g: ChevronGusset, e: EdgeForces, room: float,
              method: Method) -> EdgeForces:
    """The z with the least of the largest ratios among the shear of the beam (``room``
    is what is left for this gusset), its web, the gusset and the weld. The uniform stress
    is kept when no z does better."""
    steel = steel_grade(g.right.gusset.grade, joint.library)
    FEXX = ELECTRODES[g.right.electrode].FEXX

    def ratio(trial: EdgeForces) -> float:
        if room <= 0:
            return math.inf
        checks = [_zone_yield(trial, g.thickness, steel.Fy, method, ""),
                  _weld(trial, g.weld, FEXX, method, "")]
        checks += _web_checks(joint.beam, trial, False, False, method, "")
        return max(abs(trial.pull) / room, *(c.ratio for c in checks))

    trials = [replace(e, z=e.L / 2 * i / ZONES) for i in range(1, ZONES)]
    best = min(trials, key=ratio)
    return best if ratio(best) < ratio(e) else e


def middle_forces(joint: ChevronJoint, role: str, P: tuple[float, float],
                  e: EdgeForces) -> MiddleForces:
    """Equilibrium of the part of the gusset on the right of the middle of its edge."""
    g = dict(joint.gussets())[role]
    h, free = _middle(plate_outline(joint, role), e.xc)
    a = math.radians(g.right.angle)
    fu, fw = P[0] * math.cos(a), P[0] * math.sin(a)
    eb = joint.e(g) + g.gap
    spread = e.L if e.z is None else e.L - 2 * e.z
    M = ((eb + h / 2) * fu - e.xc * fw - e.M / 2 - e.N * spread / 8
         - (h / 2 + g.gap) * e.V / 2)
    return MiddleForces(fu - e.V / 2, fw - e.halves()[0], M, h, free)


def beam_forces(joint: ChevronJoint, f: ChevronForces,
                edges: Mapping[str, EdgeForces]) -> BeamForces:
    """Shear and moment of the beam from the braces alone, as a simply supported span that
    takes the normal forces of the gussets and the couple V d/2 of their shear along them.

    Without ``span`` the joint is at midspan and its couple does not reach the supports.
    """
    half = joint.beam.d / 2
    # upward load and clockwise couple per length, from the work point
    loads: list[tuple[float, float, float, float]] = []
    for role, e in edges.items():
        sign = 1.0 if role == "upper" else -1.0
        couple = sign * e.V * half / e.L
        loads += [(a, b, sign * n, couple) for a, b, n in e.segments()]
    total = sum(n * (b - a) for a, b, n, _ in loads)
    if joint.span is None:
        left, right = 0.0, 0.0
        r1 = -total / 2
    else:
        left, right = -joint.at, joint.span - joint.at
        about = sum(n * (b - a) * (right - (a + b) / 2) + m * (b - a) for a, b, n, m in loads)
        r1 = -about / joint.span
    cuts = sorted({x for a, b, *_ in loads for x in (a, b)})
    shears, moments = [r1], [0.0]
    x, V, M = (cuts[0] if joint.span is None else left), r1, 0.0
    for c in [*cuts, *([right] if joint.span is not None else [])]:
        n = sum(q for a, b, q, _ in loads if a <= (x + c) / 2 <= b)
        m = sum(q for a, b, _, q in loads if a <= (x + c) / 2 <= b)
        s = c - x
        # dM/dx = V + m, so the moment turns where V = -m
        if n and 0 < (at := -(V + m) / n) < s:
            moments.append(M + (V + m) * at + n * at * at / 2)
        M += (V + m) * s + n * s * s / 2
        V += n * s
        x = c
        shears.append(V)
        moments.append(M)
    H = sum(e.V for e in edges.values())
    nl = H / 2 if f.beam_axial is None else f.beam_axial
    if joint.span is None:
        moments = [0.0]
    return BeamForces(max(abs(v) for v in shears), max(moments), min(moments), nl, nl - H)


# --------------------------------------------------------------------------- checks
def _with(r: CheckResult, c: Calc, clause: str = "") -> CheckResult:
    update: dict[str, Any] = {"steps": tuple(c.steps) + r.steps}
    if clause:
        update["clause"] = clause
    return r.model_copy(update=update)


def _zone_steps(e: EdgeForces, method: Method, combo: str) -> Calc:
    """R_z and z of the concentrated stress method."""
    c = Calc(method, combo)
    c.step("R_z", r"\frac{|M|}{L - z}", abs(e.pull), Kind.FORCE, CSM, M=(e.M, Kind.MOMENT),
           L=(e.L, Kind.LENGTH), z=(e.z or 0.0, Kind.LENGTH))
    return c


def _zone_yield(e: EdgeForces, t: float, Fy: float, method: Method,
                combo: str) -> CheckResult:
    """The gusset at the flange with the stresses of the concentrated method (von Mises)."""
    if e.z is None:
        return interface_yield(e.N, e.V, e.M, e.L, t, Fy, method, combo, "x")
    clause = f"{CSM}; {SPEC} §J4.1, §J4.2"
    c = _zone_steps(e, method, combo)
    fz = c.step("f_z", r"\frac{R_z}{z t}", abs(e.pull) / (e.z * t), Kind.STRESS, clause,
                t=(t, Kind.THICKNESS))
    fc = c.step("f_c", r"\frac{|N|}{(L - 2z) t}", abs(e.N) / ((e.L - 2 * e.z) * t),
                Kind.STRESS, clause, N=(e.N, Kind.FORCE))
    fv = c.step("f_v", r"\frac{|V|}{L t}", abs(e.V) / (e.L * t), Kind.STRESS, clause,
                V=(e.V, Kind.FORCE))
    fn = c.available(Fy, TENSION_YIELD, Kind.STRESS, clause, "F_y")
    vn = c.available(0.6 * Fy, SHEAR_YIELD, Kind.STRESS, clause, r"0.6 F_y")
    ratio = c.step(r"\eta", r"\sqrt{\left(\frac{\max(f_z, f_c)}{F_{cn}}\right)^2 + "
                   r"\left(\frac{f_v}{F_{cv}}\right)^2}", math.hypot(max(fz, fc) / fn, fv / vn),
                   clause=clause)
    return c.result("x", clause, ratio, 1.0, Kind.DIMENSIONLESS)


def _weld(e: EdgeForces, size: float, FEXX: float, method: Method, combo: str) -> CheckResult:
    """Double fillet along the edge."""
    if e.z is None:
        return fillet_line(e.N, e.V, e.M, e.L, size, FEXX, method, combo, "x")
    clause = f"{CSM}; {SPEC} §J2.4; {MANUAL}, Part 13 (1.25 average)"
    c = _zone_steps(e, method, combo)
    fv = c.step("f_v", "|V|/L", abs(e.V) / e.L, Kind.FORCE_PER_LENGTH, clause,
                V=(e.V, Kind.FORCE))
    fz = c.step("f_z", "R_z/z", abs(e.pull) / e.z, Kind.FORCE_PER_LENGTH, clause)
    fc = c.step("f_c", "|N|/(L - 2z)", abs(e.N) / (e.L - 2 * e.z), Kind.FORCE_PER_LENGTH,
                clause, N=(e.N, Kind.FORCE))
    avg = c.step("f_{avg}", r"\frac{2 z \sqrt{f_z^2 + f_v^2} + (L - 2z)\sqrt{f_c^2 + f_v^2}}{L}",
                 (2 * e.z * math.hypot(fz, fv) + (e.L - 2 * e.z) * math.hypot(fc, fv)) / e.L,
                 Kind.FORCE_PER_LENGTH, clause)

    def need(fn: float, r: float) -> tuple[float, float, float]:
        th = math.degrees(math.atan2(fn, fv))
        return r / kw.directional_factor(th), r, th

    _, r, theta = max(need(fz, max(math.hypot(fz, fv), 1.25 * avg)),
                      need(fc, math.hypot(fc, fv)))
    c.step("r_r", r"\text{governing: } \max(\text{end zone},\ 1.25 f_{avg}) \text{ or middle}", r,
           Kind.FORCE_PER_LENGTH, clause)
    kd = c.step("k_{ds}", r"1.0 + 0.50 \sin^{1.5}\theta", kw.directional_factor(theta),
                clause=f"{SPEC} Eq. J2-5", theta=(theta, Kind.DIMENSIONLESS))
    rn = c.step("r_n", r"2 \times 0.60 F_{EXX} k_{ds} (0.707 w)",
                2 * 0.6 * FEXX * kd * size / math.sqrt(2), Kind.FORCE_PER_LENGTH, clause,
                w=(size, Kind.THICKNESS))
    return c.result("x", clause, r, c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n"),
                    Kind.FORCE_PER_LENGTH)


def _web_checks(beam: IShape, e: EdgeForces, near_yield: bool, near_crippling: bool,
                method: Method, combo: str, stiffened: bool = False) -> list[CheckResult]:
    """Local yielding and crippling of the beam web under each part of the edge, or only
    under the middle when stiffeners take the ends."""
    if e.z is None:
        clause = f"{MANUAL}, Part 13 (chevron effect)"
        parts = [(n, e.L / 2) for n in e.halves()]
    else:
        clause = CSM
        parts = [(e.pull, e.z), (-e.pull, e.z), (e.N, e.L - 2 * e.z)]
    if stiffened:
        parts = [(n, lb) for n, lb in parts[2:] if n]
    out: list[CheckResult] = []
    for n, lb in parts:
        c = Calc(method, combo)
        c.step("R_u", r"\frac{N}{2} \pm \frac{2M}{L}" if e.z is None else
               r"\pm R_z,\ \text{or } N \text{ in the middle}", n, Kind.FORCE, clause,
               N=(e.N, Kind.FORCE), M=(e.M, Kind.MOMENT))
        r = kl.web_local_yielding(beam, lb, abs(n), method, near_yield, combo)
        out.append(_with(r, c, f"{r.clause}; {clause}"))
        if n < 0:
            r = kl.web_local_crippling(beam, lb, -n, method, near_crippling, combo)
            out.append(_with(r, c, f"{r.clause}; {clause}"))
    return _worst(out)


def _stiffener_checks(joint: ChevronJoint, prefix: str, st: EndStiffeners, e: EdgeForces,
                      method: Method, combo: str) -> list[CheckResult]:
    """Stiffeners that take the end forces R_z out of the flange (§J10.8)."""
    beam, F = joint.beam, abs(e.pull)
    steel = steel_grade(st.grade, joint.library)
    tw, h = beam.tw, beam.d - 2 * beam.k_des
    clause = f"{SPEC} §J10.8, §J4.4; {CSM}"
    c = _zone_steps(e, method, combo)
    ag = c.step("A_g", r"2 b_s t_s + 25 t_w^2", 2 * st.width * st.thickness + 25 * tw * tw,
                Kind.AREA, clause, b_s=(st.width, Kind.LENGTH), t_s=(st.thickness, Kind.THICKNESS))
    r = c.step("r", r"\sqrt{\frac{t_s (2 b_s + t_w)^3}{12 A_g}}",
               math.sqrt(st.thickness * (2 * st.width + tw) ** 3 / 12 / ag), Kind.LENGTH, clause)
    slender = c.step("L_c/r", r"\frac{0.75 h}{r}", 0.75 * h / r, clause=clause,
                     h=(h, Kind.LENGTH))
    comp = ke.compression(ag, min(steel.Fy, beam.material.Fy), slender, F, method, combo)
    out = [_named(_with(comp, c, clause), prefix, "stiffener_compression")]
    c = _zone_steps(e, method, combo)
    clause = f"{SPEC} §J7(a), Eq. J7-1; §J10.8"
    area = c.step("A_{pb}", r"2 (b_s - clip) t_s", 2 * (st.width - st.clip) * st.thickness,
                  Kind.AREA, clause)
    rn = c.step("R_n", "1.8 F_y A_{pb}", 1.8 * steel.Fy * area, Kind.FORCE, clause)
    out.append(_named(c.result("x", clause, F, c.available(rn, BEARING, Kind.FORCE, clause),
                               Kind.FORCE), prefix, "stiffener_bearing"))
    # one end of the gusset always pulls: its stiffeners hang from the loaded flange
    c = _zone_steps(e, method, combo)
    clause = f"{SPEC} §J4.1(a), Eq. J4-1; §J10.8"
    area = c.step("A_g", r"2 (b_s - clip) t_s", area, Kind.AREA, clause)
    out.append(_named(_with(ke.tension_yielding(area, steel.Fy, F, method, combo), c, clause),
                      prefix, "stiffener_tension"))
    c = _zone_steps(e, method, combo)
    clause = f"{SPEC} §J2.4; §J10.8"
    d = c.step("f", r"\frac{R_z}{4 (b_s - clip)}", F / (4 * (st.width - st.clip)),
               Kind.FORCE_PER_LENGTH, clause)
    w = kw.fillet_weld_per_length(st.weld_size, ELECTRODES[st.electrode].FEXX, d, method, 90.0,
                                  combo)
    out.append(_named(_with(w, c), prefix, "stiffener_flange_weld"))
    c = _zone_steps(e, method, combo)
    clause = f"{SPEC} §J2.4; §J10.8"
    length = _stiffener_weld_length(beam, st)
    d = c.step("f", r"\frac{R_z}{4 l_w}", F / (4 * length), Kind.FORCE_PER_LENGTH, clause,
               l_w=(length, Kind.LENGTH))
    w = kw.fillet_weld_per_length(st.weld_size, ELECTRODES[st.electrode].FEXX, d, method, 0.0,
                                  combo)
    out.append(_named(_with(w, c), prefix, "stiffener_weld"))
    # the stiffeners hand the force to the web along their length, on both sides of it
    out.append(_named(_with(ke.shear_yielding(2 * length * tw, beam.material.Fy, F, method,
                                              combo), _zone_steps(e, method, combo)), prefix,
                      "stiffener_web_shear"))
    return out


def _stiffener_weld_length(beam: IShape, st: EndStiffeners) -> float:
    clear = beam.d - 2 * beam.tf
    return (clear if st.full_depth else clear / 2) - 2 * st.clip


def free_edge_strength(c: Calc, h: float, free: float, t: float, Fy: float) -> float:
    """Available stress of the free edge, ``free`` long, of a section of depth ``h``."""
    clause = f"{DG29}, Appendix C.4 (free edge buckling)"
    ksi = from_internal(Fy, Kind.STRESS, "ksi")
    lam = c.step(r"\lambda", r"\frac{(h/t) \sqrt{F_y}}{5 \sqrt{475 + 1120/(a/h)^2}}",
                 h / t * math.sqrt(ksi) / (5 * math.sqrt(475 + 1120 / (free / h) ** 2)),
                 clause=clause, a=(free, Kind.LENGTH))
    q = c.step("Q", r"1\ (\lambda \le 0.7),\ 1.34 - 0.486 \lambda\ (\le 1.41),\ 1.30/\lambda^2",
               1.0 if lam <= 0.7 else 1.34 - 0.486 * lam if lam <= 1.41 else 1.30 / lam**2,
               clause=clause)
    return c.available(c.step("F_{cr}", "Q F_y", q * Fy, Kind.STRESS, clause), TENSION_YIELD,
                      Kind.STRESS, clause, "F_{cr}")


def _middle_checks(prefix: str, m: MiddleForces, t: float, Fy: float, method: Method,
                   combo: str) -> list[CheckResult]:
    """Vertical section of the gusset between the braces and its free edge."""
    out = [_named(interface_yield(m.N, m.V, m.M, m.h, t, Fy, method, combo, "x"), prefix,
                  "gusset_middle")]
    # the largest compression of the section, also when it is next to the beam (DG29 Ex. 5.9)
    ne = 4 * abs(m.M) / m.h - m.N
    if ne <= 0 or m.free <= 0:
        return out
    clause = f"{DG29}, Appendix C.4 (free edge buckling)"
    c = Calc(method, combo)
    n = c.step("N_e", r"\frac{4 |M'|}{h} - N'", ne, Kind.FORCE, clause,
               N=(m.N, Kind.FORCE), M=(m.M, Kind.MOMENT), h=(m.h, Kind.LENGTH))
    f = c.step("f_a", r"\frac{N_e}{h t}", n / (m.h * t), Kind.STRESS, clause,
               t=(t, Kind.THICKNESS))
    fcr = free_edge_strength(c, m.h, m.free, t, Fy)
    out.append(_named(c.result("x", clause, f, fcr, Kind.STRESS), prefix, "gusset_free_edge"))
    return out


def _gusset_checks(joint: ChevronJoint, role: str, g: ChevronGusset, P: tuple[float, float],
                   e: EdgeForces, method: Method, combo: str) -> list[CheckResult]:
    beam, prefix = joint.beam, f"bracing.{role}"
    steel = steel_grade(g.right.gusset.grade, joint.library)
    if g.angles is not None:
        conn = g.angles.connection
        # the bolts on the gusset are farther from the work point than the flange
        M = (joint.e(g) + conn.beam_bolt_line) * e.V - e.xc * e.N
        M = math.copysign(max(abs(M), abs(e.M)), M)
        out = _beam_angle_checks(beam, prefix, g.angles, g.thickness, g.length,
                                 min(_free_ends(g.angles, 0.0, g.length)), (e.N, e.V, M),
                                 abs(M), steel, method, combo)
    else:
        FEXX = ELECTRODES[g.right.electrode].FEXX
        out = [_named(_weld(e, g.weld, FEXX, method, combo), prefix, "beam_weld"),
               _named(_zone_yield(e, g.thickness, steel.Fy, method, combo), prefix,
                      "gusset_beam_edge")]
    end = math.inf
    if joint.span is not None:
        end = min(joint.at + e.xc, joint.span - joint.at - e.xc) - e.L / 4
    stiffened = g.stiffeners is not None and e.z is not None
    web = _web_checks(beam, e, end <= beam.d, end < beam.d / 2, method, combo, stiffened)
    out += [_named(r, prefix, f"beam_{r.id.split('.')[-1]}") for r in web]
    if g.stiffeners is not None and e.z is not None:
        out += _stiffener_checks(joint, prefix, g.stiffeners, e, method, combo)
    return out + _middle_checks(prefix, middle_forces(joint, role, P, e), g.thickness, steel.Fy,
                                method, combo)


def _beam_checks(joint: ChevronJoint, f: ChevronForces, edges: Mapping[str, EdgeForces],
                 method: Method, combo: str) -> list[CheckResult]:
    beam, bf = joint.beam, beam_forces(joint, f, edges)
    out: list[CheckResult] = []
    clause = f"{MANUAL}, Part 13 (chevron effect)" if not joint.concentrated else CSM
    c = Calc(method, combo)
    for role, e in edges.items():
        name = r"\text{upper}" if role == "upper" else r"\text{lower}"
        c.step(f"V_{{{name}}}", r"\frac{2 |M|}{L}" if e.z is None else r"\frac{|M|}{L - z}",
               abs(e.pull), Kind.FORCE, clause, M=(e.M, Kind.MOMENT), L=(e.L, Kind.LENGTH),
               **({} if e.z is None else {"z": (e.z, Kind.LENGTH)}))
    V = c.step("V_r", r"\max |V_{braces}(x)| + |V_{beam}|", bf.V + abs(f.beam_shear), Kind.FORCE,
               clause, V_beam=(f.beam_shear, Kind.FORCE))
    r = km.web_shear(beam, V, method, "x", combo)
    out.append(_named(_with(r, c, f"{r.clause}; {clause}"), "bracing", "beam_shear"))
    if len(edges) == 2 and not all(g.stiffeners is not None and g.stiffeners.full_depth
                                   for _, g in joint.gussets()):
        # both flanges pushed at the same end of the gussets
        push = max(min(-h for h in pair) for pair in
                   zip(*(e.halves() for e in edges.values()), strict=True))
        if push > 0:
            out.append(_named(kl.web_compression_buckling(beam, push, method, combo=combo),
                              "bracing", "beam_web_buckling"))
    if joint.span is None:
        return out
    Lb = joint.span if joint.Lb is None else joint.Lb
    Ly = Lb if joint.Ly is None else joint.Ly
    Lz = Ly if joint.Lz is None else joint.Lz
    c = Calc(method, combo)
    M = max(abs(f.beam_moment + bf.M_max), abs(f.beam_moment + bf.M_min))
    M = c.step("M_r", r"\max |M_{beam} + M_{braces}(x)|", M, Kind.MOMENT, clause,
               M_beam=(f.beam_moment, Kind.MOMENT), M_max=(bf.M_max, Kind.MOMENT),
               M_min=(bf.M_min, Kind.MOMENT))
    flex = km.flexure(beam, M, Lb, method, "x", joint.Cb, combo)
    out.append(_named(_with(flex, c), "bracing", "beam_flexure"))
    axial = (bf.N_left, bf.N_right)
    comp = km.compression(beam, max(-min(axial), 0.0), joint.span, Ly, Lz, method, "x", combo)
    out.append(_named(comp, "bracing", "beam_compression"))
    out += _worst(_named(km.beam_column(beam, N, M, joint.span, flex, comp, method, "x",
                                        combo=combo), "bracing", "beam_interaction")
                  for N in dict.fromkeys(axial))
    return out


def check_chevron(joint: ChevronJoint, f: ChevronForces, method: Method = Method.LRFD,
                  combo: str = "",
                  steels: Mapping[str, SteelGrade] | None = None) -> list[CheckResult]:
    """All the checks of the joint for one combination, without :func:`chevron_detailing`.

    ``steels`` replaces the steel of the braces, by ``upper.right`` and so on, e.g. with
    their expected properties. The gussets buckle with the length on the axis of the brace
    when it is longer than Thornton's average, as in Design Guide 29 and the Seismic Design
    Manual.
    """
    edges = edge_forces(joint, f, method)
    out: list[CheckResult] = []
    for role, g in joint.gussets():
        P = f.of(role)
        for (side, brace), force in zip(placed_braces(joint, role).items(), P, strict=True):
            out += check_brace_end(brace, force, 0.0, None, method, combo, joint.library,
                                   (steels or {}).get(f"{role}.{side}"), True)
        out += _gusset_checks(joint, role, g, P, edges[role], method, combo)
    return out + _beam_checks(joint, f, edges, method, combo)


# --------------------------------------------------------------------------- detailing
def _flag(prefix: str, key: str, need: float, have: float, symbols: tuple[str, str],
          clause: str = GEOMETRY, kind: Kind = Kind.LENGTH) -> CheckResult:
    c = Calc(Method.LRFD)
    c.step(symbols[0], r"\text{required}", need, kind, clause)
    c.step(symbols[1], r"\text{provided}", have, kind, clause)
    return _named(c.result("x", clause, need, have, kind), prefix, key)


def chevron_detailing(joint: ChevronJoint) -> list[CheckResult]:
    """Checks that do not depend on the loads: fillet sizes, bolt spacing and edges, the
    braces clear of each other and of the angles, and the stiffeners on the beam."""
    out: list[CheckResult] = []
    beam = joint.beam
    for role, g in joint.gussets():
        prefix = f"bracing.{role}"
        braces = placed_braces(joint, role)
        right, left = _outline(braces["right"], 0.0), _mirror(_outline(braces["left"], 0.0))
        out.append(_flag(prefix, "clearance_braces", CLEARANCE, _polygon_gap(right, left),
                         ("g_{min}", "g")))
        if g.angles is None:
            out += [_named(r, prefix, f"beam_weld_{r.id.split('.')[-1]}")
                    for r in kw.fillet_size_checks(g.weld, g.length,
                                                   min(g.thickness, beam.tf))]
        else:
            # outlines measured from the left end of the edge, as the angles
            def shifted(poly: list[Point], by: float = g.left_edge) -> list[Point]:
                return [(u + by, w) for u, w in poly]

            zone = [(-g.left_edge, 0.0), (g.right_edge, 0.0)]
            ends = [u for u, _ in shifted(_angle_zone(g.angles, 0.0), -g.left_edge)]
            out.append(_flag(prefix, "angles_on_gusset", max(ends) - min(ends),
                             min(max(ends), zone[1][0]) - max(min(ends), zone[0][0]),
                             ("l_a", "l")))
            end = math.inf
            if joint.span is not None:
                end = min(joint.at - g.left_edge, joint.span - joint.at - g.right_edge)
            out += _beam_angle_detailing(beam, prefix, g.angles, 0.0, end, g.thickness,
                                         [shifted(right), shifted(left)],
                                         shifted(plate_outline(joint, role)))
        st = g.stiffeners
        if st is not None:
            Fy = steel_grade(st.grade, joint.library).Fy
            out.append(_flag(prefix, "stiffener_width", st.width, (beam.bf - beam.tw) / 2,
                             ("b_s", r"(b_f - t_w)/2")))
            out.append(_flag(prefix, "stiffener_thickness",
                             max(st.width / 16, st.width / (0.56 * math.sqrt(E_STEEL / Fy))),
                             st.thickness, (r"\max(b_s/16,\ b_s/(0.56\sqrt{E/F_y}))", "t_s"),
                             f"{SPEC} §J10.8, Table B4.1a", Kind.THICKNESS))
            out += [_named(r, prefix, f"stiffener_weld_{r.id.split('.')[-1]}")
                    for r in kw.fillet_size_checks(st.weld_size,
                                                   _stiffener_weld_length(beam, st),
                                                   min(st.thickness, beam.tw))]
    return out


def check_chevron_envelope(joint: ChevronJoint, cases: Iterable[tuple[str, ChevronForces]],
                           method: Method = Method.LRFD) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus the detailing."""
    results = [r for name, f in cases for r in check_chevron(joint, f, method, name)]
    return _worst(results) + chevron_detailing(joint)
