# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded HSS-to-HSS truss joints: T, Y, cross and K (AISC 360-22 Chapter K, DG24).

Joints (:class:`HSSJoint`, ``kind``):

* ``"TY"``: one branch;
* ``"X"``: two branches on opposite faces of the chord;
* ``"K"``: two branches on the same face, with a gap (``gap`` > 0) or overlapped
  (``gap`` < 0). An N-joint is a K with a branch at 90°.

Chord and branches are HSS. A rectangular chord takes rectangular or round branches; a
round chord, only round ones. ``HSSShape.d`` is the dimension in the plane of the truss
(H, H_b) and ``HSSShape.bf`` the one across it (B, B_b); ``t`` is the design thickness.

Axes: x along the chord to the right, y from the chord axis to the face of the first
branch. Forces (:class:`JointForces`), at the joint:

* branch: N (tension positive), M_ip and M_op at the face of the chord (T, Y and cross
  only);
* chord, on each side of the joint: N (tension positive), M (positive when it compresses
  the face of the first branch), V and T;
* ``opposite``: force normal to the chord on the face without branches (a purlin, a
  hanger), tension positive.

Each combination is classified (§K3(b)): the components of the branch forces normal to
the chord that balance on the same face act as a K-connection, the part balanced on the
opposite face as a cross-connection and the rest, taken by shear in the chord, as a T- or
Y-connection. Within 20 % the joint is a pure K. The utilizations are added.

The strengths of rectangular T-, Y- and cross-connections come from Tables 9-2 and 10-2
of Design Guide 24, because 360-22 leaves them to Chapter J. Only the joint is checked:
the members (buckling, weld access) belong to the design of the truss.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from functools import cached_property
from typing import Literal

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import HSSKind, HSSShape
from openconex.kernel import hss, hss_truss, welds
from openconex.kernel.design import FLEXURE, SPEC, WELD, Calc, Resistance, available
from openconex.kernel.hss_section import TubeSection, section_interaction, tube_section
from openconex.units import Kind, to_internal

__all__ = [
    "BranchForces",
    "BranchWeld",
    "ChordForces",
    "HSSBranch",
    "HSSJoint",
    "JointForces",
    "Part",
    "check_hss_joint",
    "check_hss_joint_envelope",
    "chord_side_forces",
    "classify",
]

PREFIX = "hss_joint"
DG24 = "AISC Design Guide 24, 2nd ed."
T92 = f"{DG24}, Table 9-2"
T102 = f"{DG24}, Table 10-2"
R100 = Resistance(1.00, 1.50)
R095 = Resistance(0.95, 1.58)
R090 = Resistance(0.90, 1.67)
R075 = Resistance(0.75, 2.00)
ROUND_FACTOR = math.pi / 4
"""Strength of a round branch on a rectangular chord, from the square one of side D_b."""
BALANCE = 0.8
"""Ratio of the normal components from which the joint is a pure K (§K3(b), 20 %)."""
_TOL = 1e-6

Mode = Literal["k", "y", "x"]


# ---------------------------------------------------------------- data

@dataclass(frozen=True)
class BranchWeld:
    """Weld of a branch, all around it.

    ``effective``: effective length of §K5 against the branch forces. ``develop``: the
    throat develops the yield strength of the branch wall. ``cjp``: complete joint
    penetration, without check."""

    size: float = 0.0
    """Leg of the fillet; the throat is size/√2 (90° between the faces)."""
    throat: float | None = None
    """Effective throat, for PJP grooves or skewed fillets; replaces size/√2."""
    method: Literal["effective", "develop", "cjp"] = "effective"
    FEXX: float = 482.6

    def __post_init__(self) -> None:
        if self.method != "cjp" and self.effective_throat <= 0:
            raise ValueError("give the size or the throat of the branch weld")

    @property
    def effective_throat(self) -> float:
        return self.throat if self.throat is not None else self.size / math.sqrt(2)


@dataclass(frozen=True)
class HSSBranch:
    shape: HSSShape
    angle: float
    """Angle between the branch and the chord, in degrees (≤ 90)."""
    weld: BranchWeld

    def __post_init__(self) -> None:
        if not 0 < self.angle <= 90:
            raise ValueError("the angle between branch and chord must be in (0, 90] degrees")

    @property
    def is_round(self) -> bool:
        return self.shape.kind is HSSKind.ROUND

    @property
    def theta(self) -> float:
        return math.radians(self.angle)

    @property
    def sin(self) -> float:
        return math.sin(self.theta)

    @property
    def B(self) -> float:  # noqa: N802
        """Width across the chord (B_b or D_b)."""
        return self.shape.bf

    @property
    def H(self) -> float:  # noqa: N802
        """Depth in the plane of the truss (H_b or D_b)."""
        return self.shape.d

    @property
    def t(self) -> float:
        return self.shape.t

    @property
    def Fy(self) -> float:
        return self.shape.material.Fy

    @property
    def footprint(self) -> float:
        """Length on the chord, H_b/sin θ."""
        return self.H / self.sin


@dataclass(frozen=True)
class HSSJoint:
    chord: HSSShape
    kind: Literal["TY", "X", "K"]
    branches: tuple[HSSBranch, ...]
    """T/Y: one. K: the left one and the right one. X: the one on the upper face and the
    one on the lower face."""
    gap: float = 0.0
    """K: distance between the toes on the chord face; negative when they overlap."""
    overlapping: int = 1
    """K overlapped: index of the overlapping branch (the one welded on the other)."""
    end_distance: float | None = None
    """From the nearest edge of the branches to an open end of the chord; None when the
    chord is continuous."""
    lean_right: bool = True
    """T, Y and cross: the first branch leans to the right going away from the chord."""

    def __post_init__(self) -> None:
        n = 1 if self.kind == "TY" else 2
        if len(self.branches) != n:
            raise ValueError(f"a {self.kind} joint has {n} branch(es)")
        if self.overlapping not in (0, 1):
            raise ValueError("overlapping must be 0 or 1")
        for b in self.branches:
            if self.is_round and not b.is_round:
                raise ValueError("a round chord takes only round branches")
            if b.B > self.B + _TOL:
                raise ValueError("a branch is wider than the chord")
            if b.weld.method == "effective":
                if self.is_round and self.kind == "K":
                    raise ValueError("§K5 has no effective length for round K-connections: "
                                     "the weld must develop the branch wall")
                if b.is_round and not self.is_round:
                    raise ValueError("§K5 has no effective length for round branches on a "
                                     "rectangular chord: the weld must develop the wall")
        if self.kind == "K" and sum(b.angle for b in self.branches) > 170:
            raise ValueError("the branches of a K joint are parallel")

    # chord -----------------------------------------------------------------
    @property
    def is_round(self) -> bool:
        return self.chord.kind is HSSKind.ROUND

    @property
    def B(self) -> float:  # noqa: N802
        return self.chord.bf

    @property
    def H(self) -> float:  # noqa: N802
        return self.chord.d

    @property
    def t(self) -> float:
        return self.chord.t

    @property
    def Fy(self) -> float:
        return self.chord.material.Fy

    @property
    def gamma(self) -> float:
        return self.B / (2 * self.t)

    @cached_property
    def section(self) -> TubeSection:
        return tube_section(self.chord)

    # geometry --------------------------------------------------------------
    @property
    def leans(self) -> tuple[int, ...]:
        """+1 when the branch leans to the right going away from the chord axis."""
        if self.kind == "K":
            return (-1, 1)
        s = 1 if self.lean_right else -1
        return (s,) if self.kind == "TY" else (s, -s)

    def face(self, i: int) -> int:
        """+1 for a branch on the upper face, -1 on the lower one."""
        return -1 if self.kind == "X" and i == 1 else 1

    def beta(self, i: int) -> float:
        return self.branches[i].B / self.B

    @property
    def beta_eff(self) -> float:
        return hss_truss.beta_eff(self.B, [(b.B, b.H) for b in self.branches])

    @property
    def overlapped(self) -> bool:
        return self.kind == "K" and self.gap < -_TOL

    @property
    def eccentricity(self) -> float:
        """e of a K joint, positive away from the branches."""
        if self.kind != "K":
            return 0.0
        a, b = self.branches
        return hss_truss.eccentricity(self.H, a.footprint / 2, b.footprint / 2, a.theta,
                                      b.theta, self.gap)

    @staticmethod
    def gap_for_eccentricity(chord: HSSShape, left: HSSBranch, right: HSSBranch,
                             e: float) -> float:
        return hss_truss.gap_from_eccentricity(chord.d, left.footprint / 2,
                                               right.footprint / 2, left.theta, right.theta, e)

    @property
    def overlap(self) -> float:
        """O_v in percent of the footprint of the overlapping branch."""
        if not self.overlapped:
            return 0.0
        return -self.gap / self.branches[self.overlapping].footprint * 100

    @property
    def acts_as_two_y(self) -> bool:
        """The branches of a K are too far apart to balance on the face of the chord
        (Table K3.2A, note): two separate Y-connections."""
        if self.kind != "K" or self.gap < 0:
            return False
        if self.eccentricity / self.H > 0.25 + _TOL:
            return True
        return not self.is_round and self.gap / self.B > 1.5 * (1 - self.beta_eff) + _TOL

    @property
    def projected_gap(self) -> float:
        """X: distance along the chord between the footprints of the two faces."""
        if self.kind != "X":
            return 0.0
        a, b = self.branches
        offset = self.H / 2 * (1 / math.tan(a.theta) + 1 / math.tan(b.theta))
        return offset - (a.footprint + b.footprint) / 2


@dataclass(frozen=True)
class BranchForces:
    N: float = 0.0
    """Tension positive."""
    Mip: float = 0.0
    """In the plane of the truss; positive counter-clockwise on the joint."""
    Mop: float = 0.0
    """Out of the plane; both branches of an X with the same sense of rotation."""


@dataclass(frozen=True)
class ChordForces:
    N: float = 0.0
    M: float = 0.0
    """Positive when it compresses the face of the first branch."""
    V: float = 0.0
    """Resultant of the forces to the left of the section, positive towards the face of
    the first branch: a branch in tension on that face increases it."""
    T: float = 0.0


@dataclass(frozen=True)
class JointForces:
    branches: tuple[BranchForces, ...]
    left: ChordForces = field(default_factory=ChordForces)
    right: ChordForces = field(default_factory=ChordForces)
    opposite: float = 0.0
    """T/Y and K: force normal to the chord on the face without branches, tension
    positive."""
    eccentricity_moment_included: bool = False
    """The chord moments already hold the moment of the noding eccentricity."""


@dataclass(frozen=True)
class Part:
    """Fraction of the force of a branch that acts in one type of connection."""

    mode: Mode
    share: float


def chord_side_forces(joint: HSSJoint, branches: tuple[BranchForces, ...],
                      left: ChordForces, eccentric: bool = False,
                      opposite: float = 0.0) -> ChordForces:
    """N, M and V of the chord to the right of the joint by equilibrium with the left
    side. With ``eccentric`` the moment includes the noding eccentricity of a K joint. T
    is copied."""
    N = left.N - sum(f.N * s * math.cos(b.theta) for f, s, b in
                     zip(branches, joint.leans, joint.branches, strict=True))
    M = left.M - sum(f.Mip for f in branches)
    if eccentric:
        M += joint.eccentricity * (N - left.N)
    V = left.V - opposite + sum(joint.face(i) * f.N * joint.branches[i].sin
                                for i, f in enumerate(branches))
    return ChordForces(N, M, V, left.T)


# ---------------------------------------------------------------- classification

def _normal(joint: HSSJoint, forces: JointForces) -> list[float]:
    """Components of the branch forces normal to the chord (tension positive)."""
    return [f.N * b.sin for f, b in zip(forces.branches, joint.branches, strict=True)]


def _through(n: float, opposite: float) -> float:
    """Part of ``n`` balanced by a force of the same sense on the opposite face."""
    return min(abs(n), abs(opposite)) if n * opposite > 0 else 0.0


def _split(mode_parts: dict[Mode, float]) -> tuple[Part, ...]:
    return tuple(Part(m, s) for m, s in mode_parts.items() if s > _TOL)


def classify(joint: HSSJoint, forces: JointForces) -> tuple[tuple[Part, ...], ...]:
    """Types of connection in which each branch takes part, with the fraction of its
    force (§K3(b); DG24 §9.3)."""
    n = _normal(joint, forces)
    out: list[tuple[Part, ...]] = []
    if joint.kind != "K":
        for i, ni in enumerate(n):
            if ni == 0:
                out.append((Part("x" if joint.kind == "X" else "y", 1.0),))
                continue
            x = _through(ni, n[1 - i] if joint.kind == "X" else forces.opposite) / abs(ni)
            out.append(_split({"x": x, "y": 1 - x}))
        return tuple(out)
    a, b = abs(n[0]), abs(n[1])
    total = n[0] + n[1]
    if n[0] * n[1] > 0:  # both push or both pull
        x = _through(total, forces.opposite) / abs(total)
        part = _split({"x": x, "y": 1 - x})
        return (part, part)
    if joint.acts_as_two_y:
        for ni in n:
            if ni == 0:
                out.append((Part("y", 1.0),))
                continue
            x = _through(ni, forces.opposite) / abs(ni)
            out.append(_split({"x": x, "y": 1 - x}))
        return tuple(out)
    low, high = min(a, b), max(a, b)
    if low == 0:  # one branch at most is loaded: no force to balance on this face
        x = _through(total, forces.opposite) / high if high else 0.0
        loaded, idle = _split({"x": x, "y": 1 - x}), (Part("y", 1.0),)
        return (loaded, idle) if a > b else (idle, loaded)
    if low >= BALANCE * high:
        return ((Part("k", 1.0),), (Part("k", 1.0),))
    x = _through(total, forces.opposite)
    big = _split({"k": low / high, "x": x / high, "y": (high - low - x) / high})
    small = (Part("k", 1.0),)
    return (big, small) if a > b else (small, big)


# ---------------------------------------------------------------- helpers

def _result(c: Calc, key: str, suffix: str, clause: str, demand: float, capacity: float,
            kind: Kind, applicable: bool = True) -> CheckResult:
    r = c.result(f"{PREFIX}.{key}", clause, demand, capacity, kind, applicable)
    return r.model_copy(update={"id": f"{PREFIX}.{key}.{suffix}"}) if suffix else r


def _chord_stress(joint: HSSJoint, side: ChordForces, face: int, method: Method) -> float:
    """P_ro/(F_c A_g) + M_ro/(F_c S) at a face of the chord, compression positive."""
    s = joint.section
    Fc = joint.Fy if method is Method.LRFD else 0.6 * joint.Fy
    return -side.N / (Fc * s.A) + face * side.M / (Fc * s.Sy)


def _utilization(joint: HSSJoint, forces: JointForces, face: int, method: Method) -> float:
    """U of Eq. K1-6 with sign (compression positive): the side of the joint with the
    higher compression for a rectangular chord and with the lower one for a round one."""
    cases = [(forces.left, forces.right)]
    if joint.acts_as_two_y and not forces.eccentricity_moment_included:
        # inside the limits of K-connections the noding moment may be left out of U (DG24
        # §9.2); two separate Y-connections have no such limit. Its relief is not counted
        half = joint.eccentricity * (forces.right.N - forces.left.N) / 2
        cases.append((replace(forces.left, M=forces.left.M - half),
                      replace(forces.right, M=forces.right.M + half)))
    side = min if joint.is_round else max
    return max(side(_chord_stress(joint, s, face, method) for s in case) for case in cases)


def _qf(c: Calc, joint: HSSJoint, U: float, beta: float, eff: bool = False) -> float:
    """Q_f of §K1.3 (1.0 with the connecting face in tension)."""
    u = c.step("U", r"\left|\frac{P_{ro}}{F_c A_g} + \frac{M_{ro}}{F_c S}\right| \le 1.0",
               min(max(U, 0.0), 1.0), clause=f"{SPEC} Eq. K1-6",
               A_g=(joint.section.A, Kind.AREA), S=(joint.section.Sy, Kind.SECTION_MODULUS))
    if joint.is_round:
        return c.step("Q_f", r"1.0 - 0.3U(1 + U)", max(hss.qf_longitudinal(u, U > 0), 0.0),
                      clause=f"{SPEC} Eq. K1-3")
    sym, eq = (r"\beta_{eff}", "K1-5") if eff else (r"\beta", "K1-4")
    return c.step("Q_f", rf"0.4 \le 1.3 - 0.4\frac{{U}}{{{sym}}} \le 1.0",
                  hss.qf_transverse(u, beta, U > 0), clause=f"{SPEC} Eq. {eq}")


@dataclass
class _Load:
    """One combination on the joint; collects the checks and the utilization of each
    branch."""

    joint: HSSJoint
    forces: JointForces
    method: Method
    combo: str
    parts: tuple[tuple[Part, ...], ...]
    out: list[CheckResult] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.U = {f: _utilization(self.joint, self.forces, f, self.method) for f in (1, -1)}

    def calc(self) -> Calc:
        return Calc(self.method, self.combo)

    def add(self, c: Calc, key: str, suffix: str, clause: str, rn: float, res: Resistance,
            demand: float, applicable: bool = True, kind: Kind = Kind.FORCE) -> float:
        """Record a strength check; its ratio, 0 when it does not apply."""
        cap = c.available(rn, res, kind, clause, "M_n" if kind is Kind.MOMENT else "P_n")
        r = _result(c, key, suffix, clause, demand, cap, kind, applicable)
        self.out.append(r)
        return r.ratio

    def along(self, c: Calc, rn_normal: float, sin: float, expr: str, clause: str) -> float:
        """P_n = (P_n sin θ)/sin θ, with the trace of both."""
        c.step(r"P_n \sin\theta", expr, rn_normal, Kind.FORCE, clause)
        return c.step("P_n", r"\frac{P_n \sin\theta}{\sin\theta}", rn_normal / sin, Kind.FORCE,
                      clause, sin_theta=(sin, Kind.DIMENSIONLESS))


# ---------------------------------------------------------------- axial strength

def _round_part(ld: _Load, i: int, part: Part) -> float:
    """Round chord (Table K3.1): utilization of a branch in one type of connection."""
    j, b = ld.joint, ld.joint.branches[i]
    P = abs(ld.forces.branches[i].N) * part.share
    tag = f"{part.mode}{i + 1}"
    t, Fy, beta = j.t, j.Fy, j.beta(i)
    ratios = []
    c = ld.calc()
    clause = f"{SPEC} Table K3.1, Eq. K3-1"
    rn = c.step("P_n", r"0.6 F_y t \pi D_b \frac{1 + \sin\theta}{2\sin^2\theta}",
                hss_truss.round_punching(Fy, t, b.B, b.theta), Kind.FORCE, clause,
                F_y=(Fy, Kind.STRESS), t=(t, Kind.THICKNESS), D_b=(b.B, Kind.LENGTH),
                sin_theta=(b.sin, Kind.DIMENSIONLESS))
    ratios.append(ld.add(c, "chord_punching", tag, clause, rn, R095, P,
                         b.B < j.B - 2 * t and not (part.mode == "k" and j.overlapped)))
    c = ld.calc()
    U = ld.U[j.face(i)]
    if part.mode == "k":
        comp = [k for k, f in enumerate(ld.forces.branches) if f.N < 0]
        k = comp[0] if comp else max((0, 1), key=lambda m: -j.branches[m].B)
        bc = c.step(r"\beta_{comp}", r"\frac{D_{b,comp}}{D}", j.beta(k))
        Qf = _qf(c, j, U, beta)
        Qg = c.step("Q_g", r"\gamma^{0.2}\left[1 + \frac{0.024\gamma^{1.2}}"
                    r"{\exp(0.5g/t - 1.33) + 1}\right]",
                    hss_truss.round_gap_factor(j.gamma, j.gap, t), clause=f"{SPEC} Eq. K3-6",
                    g=(j.gap, Kind.LENGTH), gamma=(j.gamma, Kind.DIMENSIONLESS))
        clause = f"{SPEC} Table K3.1, Eq. K3-4, K3-5"
        rn = ld.along(c, hss_truss.round_k_plastification_n(Fy, t, bc, Qg, Qf), b.sin,
                      r"F_y t^2 (2.0 + 11.33\beta_{comp}) Q_g Q_f", clause)
    else:
        c.step(r"\beta", r"\frac{D_b}{D}", beta)
        Qf = _qf(c, j, U, beta)
        if part.mode == "y":
            clause = f"{SPEC} Table K3.1, Eq. K3-2"
            rn = ld.along(c, hss_truss.round_ty_plastification_n(Fy, t, beta, j.gamma, Qf),
                          b.sin, r"F_y t^2 (3.1 + 15.6\beta^2)\gamma^{0.2} Q_f", clause)
        else:
            clause = f"{SPEC} Table K3.1, Eq. K3-3"
            rn = ld.along(c, hss_truss.round_x_plastification_n(Fy, t, beta, Qf), b.sin,
                          r"F_y t^2 \frac{5.7}{1 - 0.81\beta} Q_f", clause)
    ratios.append(ld.add(c, "chord_plastification", tag, clause, rn, R090, P))
    return max(ratios)


def _rect_face(ld: _Load, mode: Mode, tag: str, P: float, sin: float, theta: float,
               Bb: float, lb: float, k: float, U: float, compression: bool) -> float:
    """Limit states of the chord in a rectangular T-, Y- or cross-connection (DG24 Table
    9-2, limit states 1, 2 and 4 to 6) for a footprint B_b × l_b."""
    j = ld.joint
    B, H, t, Fy = j.B, j.H, j.t, j.Fy
    beta, eta = Bb / B, lb / B
    lend = j.end_distance
    ratios = []
    c = ld.calc()
    c.step(r"\beta", r"\frac{B_b}{B}", beta, B_b=(Bb, Kind.LENGTH), B=(B, Kind.LENGTH))
    c.step(r"\eta", r"\frac{l_b}{B},\ l_b = \frac{H_b}{\sin\theta}", eta,
           l_b=(lb, Kind.LENGTH))
    Qf = _qf(c, j, U, beta)
    c.step("k", r"\pi/4\ \text{(round branch)}", k, clause=f"{DG24}, §9.7")
    near = lend is not None and lend < H
    if beta <= 0.85:
        clause = f"{T92}, Eq. 2-2"
        rn = ld.along(c, k * hss_truss.rect_plastification_n(Fy, t, beta, eta, Qf), sin,
                      r"k\,F_y t^2 \left[\frac{2\eta}{1-\beta} + \frac{4}{\sqrt{1-\beta}}"
                      r"\right] Q_f", clause)
    else:
        clause = f"{T92}, Eq. 2-2, 2-17; CIDECT Design Guide 3 (0.85 < β < 1)"
        p85 = c.step(r"R_{0.85}", r"F_y t^2 \left[\frac{2\eta}{0.15} + \frac{4}{\sqrt{0.15}}"
                     r"\right] Q_f", hss_truss.rect_plastification_n(Fy, t, 0.85, eta, Qf),
                     Kind.FORCE, clause)
        p1 = c.step("R_1", r"2 F_y t (7.5t + l_b)",
                    hss_truss.sidewall_yielding_n(Fy, t, lb, near), Kind.FORCE, clause)
        rn = ld.along(c, k * (p85 + (min(beta, 1.0) - 0.85) / 0.15 * (p1 - p85)), sin,
                      r"k\left[R_{0.85} + \frac{\beta - 0.85}{0.15}(R_1 - R_{0.85})\right]",
                      clause)
    ratios.append(ld.add(c, "chord_plastification", tag, clause, rn, R100, P,
                         beta < 1 - _TOL))
    # punching
    c = ld.calc()
    clause = f"{T92}, Eq. 2-10, 2-11"
    beop = c.step(r"\beta_{eop}", r"\frac{5\beta}{\gamma} \le \beta",
                  min(5 * beta / j.gamma, beta), clause=clause,
                  gamma=(j.gamma, Kind.DIMENSIONLESS))
    rn = ld.along(c, k * 0.6 * Fy * t * B * (2 * eta + 2 * beop), sin,
                  r"k\,0.6 F_y t B (2\eta + 2\beta_{eop})", clause)
    ratios.append(ld.add(c, "chord_punching", tag, clause, rn, R095, P,
                         beta <= 1 - 1 / j.gamma + _TOL and (B / t < 10 or beta > 0.85)))
    # sidewalls
    side = beta > 0.85
    c = ld.calc()
    clause = f"{SPEC} §J10.2; {T92}, Eq. 2-17"
    rn = ld.along(c, hss_truss.sidewall_yielding_n(Fy, t, lb, near), sin,
                  "2 F_y t (3.75t + l_b)" if near else "2 F_y t (7.5t + l_b)", clause)
    ratios.append(ld.add(c, "sidewall_yielding", tag, clause, rn, R100, P, side))
    c = ld.calc()
    Qf = _qf(c, j, U, beta)
    if mode == "y":
        clause = f"{SPEC} §J10.3; {T92}, Eq. 2-19"
        end = lend is not None and lend < H / 2
        rn = ld.along(c, hss_truss.sidewall_crippling_n(Fy, t, H, lb, Qf, end), sin,
                      r"0.8t^2\left(0.8 + \frac{4l_b}{H}\right)\sqrt{E F_y}\,Q_f"
                      if end and lb / H > 0.2 else
                      rf"{'0.8' if end else '1.6'}t^2\left(1 + \frac{{3l_b}}{{H}}\right)"
                      r"\sqrt{E F_y}\,Q_f", clause)
        ratios.append(ld.add(c, "sidewall_crippling", tag, clause, rn, R075, P,
                             side and compression))
    else:
        if lb < H:
            clause = f"{SPEC} §J10.5; {T92}, Eq. 2-23"
            half = r"0.5\," if lend is not None and lend < H / 2 else ""
            expr = half + r"\frac{48t^3}{H - 3t}\sqrt{E F_y}\,Q_f"
        else:
            clause = f"{SPEC} §E3; {DG24}, §2.8, Eq. 2-22"
            expr = rf"2 F_{{cr}} t ({'3.75' if near else '7.5'}t + l_b) Q_f"
            c.step(r"\frac{KL}{r}", r"3.46\left(\frac{H}{t} - 3\right)\sqrt{\frac{1}"
                   r"{\sin\theta}}", math.sqrt(12) * (H / t - 3) / math.sqrt(math.sin(theta)),
                   clause=clause)
        rn = ld.along(c, hss_truss.sidewall_buckling_n(Fy, t, H, lb, theta, Qf, lend), sin,
                      expr, clause)
        ratios.append(ld.add(c, "sidewall_buckling", tag, clause, rn, R090, P,
                             side and compression))
    return max(ratios)


def _branch_yielding(ld: _Load, i: int, part: Part) -> float:
    """Uneven stress in the walls of the branch: T, Y and cross (DG24 Eq. 2-15) and K with
    gap (Eq. K3-9)."""
    j, b = ld.joint, ld.joint.branches[i]
    P = abs(ld.forces.branches[i].N) * part.share
    c = ld.calc()
    Be = _step_be(c, j, b)
    k = c.step("k", r"\pi/4\ \text{(round branch)}", ROUND_FACTOR if b.is_round else 1.0,
               clause=f"{DG24}, §9.7")
    if part.mode == "k":
        clause, expr = f"{SPEC} Table K3.2, Eq. K3-9", r"k\,F_{yb} t_b (2H_b + B_b + B_e - 4t_b)"
        width = 2 * b.H + b.B + Be - 4 * b.t
        ok = not (_square(j.branches) or j.B / j.t >= 15)
    else:
        clause, expr = f"{T92}, Eq. 2-15", r"k\,F_{yb} t_b (2H_b + 2B_e - 4t_b)"
        width = 2 * b.H + 2 * Be - 4 * b.t
        ok = j.beta(i) >= 0.85 - _TOL
    rn = c.step("P_n", expr, k * b.Fy * b.t * width, Kind.FORCE, clause,
                F_yb=(b.Fy, Kind.STRESS), H_b=(b.H, Kind.LENGTH))
    return ld.add(c, "branch_yielding", f"{part.mode}{i + 1}", clause, rn, R095, P, ok)


def _step_be(c: Calc, j: HSSJoint, b: HSSBranch) -> float:
    return c.step("B_e", r"\frac{10}{B/t}\,\frac{F_y t}{F_{yb} t_b}\,B_b \le B_b",
                  hss_truss.effective_width(j.B, j.t, j.Fy, b.B, b.t, b.Fy), Kind.LENGTH,
                  f"{SPEC} Eq. K1-1", B=(j.B, Kind.LENGTH), t=(j.t, Kind.THICKNESS),
                  B_b=(b.B, Kind.LENGTH), t_b=(b.t, Kind.THICKNESS))


def _square(branches: Iterable[HSSBranch]) -> bool:
    return all(abs(b.B - b.H) < 1e-3 * b.B for b in branches)


def _chord_shear(ld: _Load) -> None:
    """Shear of the chord between the branches (DG24 Table 9-2, limit states 7 and 11),
    with the shear that the chord already carries on each side of the joint."""
    j, f = ld.joint, ld.forces
    n = [j.face(i) * v for i, v in enumerate(_normal(j, f))]
    if j.kind == "K" and not j.overlapped:
        first, applicable = 0, j.acts_as_two_y or (not j.is_round and j.H < j.B - _TOL)
    elif j.kind == "X" and j.projected_gap > 0:
        first, applicable = (1 if j.lean_right else 0), True
    else:
        return
    # Table 9-2A leaves it out for H >= B, but only with the forces of the branches
    applicable = applicable or f.left.V != 0 or f.right.V != 0
    demand = max(abs(f.left.V + n[first]), abs(f.right.V - n[1 - first]))
    c = ld.calc()
    c.step("V_g", r"\max\left(|V_l + P_1 \sin\theta_1|,\ |V_r - P_2 \sin\theta_2|\right)",
           demand, Kind.FORCE, "equilibrium", V_l=(f.left.V, Kind.FORCE),
           V_r=(f.right.V, Kind.FORCE))
    if j.is_round:
        clause = f"{SPEC} §G5"
        Fcr = c.step("F_{cr}", r"\min\left(\frac{0.78E}{(D/t)^{3/2}}, 0.6F_y\right)",
                     min(0.78 * E_STEEL / (j.B / j.t) ** 1.5, 0.6 * j.Fy), Kind.STRESS, clause)
        vn = c.step("V_n", r"F_{cr} A_g/2", Fcr * j.section.A / 2, Kind.FORCE, clause)
    else:
        clause = f"{SPEC} §G4; {T92}, Eq. 2-24"
        h = j.H - 3 * j.t
        lam = h / j.t
        root = math.sqrt(5 * E_STEEL / j.Fy)
        cv = 1.0 if lam <= 1.10 * root else (1.10 * root / lam if lam <= 1.37 * root
                                             else 1.51 * root ** 2 / lam ** 2)
        c.step("C_{v2}", "§G2.2", cv, clause=f"{SPEC} §G2.2", h_t=(lam, Kind.DIMENSIONLESS))
        vn = c.step("V_n", r"0.6 F_y [2t(H - 3t)] C_{v2}", 0.6 * j.Fy * 2 * j.t * h * cv,
                    Kind.FORCE, clause)
    cap = c.available(vn, R090, Kind.FORCE, clause, "V_n")
    ld.out.append(_result(c, "chord_shear", "", clause, demand, cap, Kind.FORCE, applicable))


def _rect_k_gap(ld: _Load, i: int, part: Part) -> float:
    """Rectangular chord, K with gap (Table K3.2)."""
    j, b = ld.joint, ld.joint.branches[i]
    P = abs(ld.forces.branches[i].N) * part.share
    tag, B, t, Fy = f"k{i + 1}", j.B, j.t, j.Fy
    k = ROUND_FACTOR if b.is_round else 1.0
    c = ld.calc()
    beff = c.step(r"\beta_{eff}", r"\frac{\sum (B_b + H_b)}{4B}", j.beta_eff,
                  clause=f"{SPEC} Eq. K3-16")
    Qf = _qf(c, j, ld.U[1], beff, eff=True)
    c.step("k", r"\pi/4\ \text{(round branch)}", k, clause=f"{DG24}, §9.7")
    clause = f"{SPEC} Table K3.2, Eq. K3-7"
    rn = ld.along(c, k * hss_truss.rect_k_plastification_n(Fy, t, beff, j.gamma, Qf), b.sin,
                  r"k\,F_y t^2 (9.8\beta_{eff}\gamma^{0.5}) Q_f", clause)
    ratios = [ld.add(c, "chord_plastification", tag, clause, rn, R090, P)]
    c = ld.calc()
    clause = f"{SPEC} Table K3.2, Eq. K3-8"
    beta, eta = j.beta(i), b.footprint / B
    beop = c.step(r"\beta_{eop}", r"\frac{5\beta}{\gamma} \le \beta",
                  min(5 * beta / j.gamma, beta), clause=f"{SPEC} Eq. K3-17")
    rn = ld.along(c, k * 0.6 * Fy * t * B * (2 * eta + beta + beop), b.sin,
                  r"k\,0.6 F_y t B (2\eta + \beta + \beta_{eop})", clause)
    ratios.append(ld.add(c, "chord_punching", tag, clause, rn, R095, P,
                         b.B <= B - 2 * t + _TOL and not _square(j.branches)))
    ratios.append(_branch_yielding(ld, i, part))
    return max(ratios)


def _step_overlap_widths(c: Calc, j: HSSJoint) -> tuple[float, float]:
    """(B_eoi, B_eov) of the overlapping branch."""
    bi, bj = j.branches[j.overlapping], j.branches[1 - j.overlapping]
    Beoi = c.step("B_{eoi}", r"\frac{10}{B/t}\,\frac{F_y t}{F_{ybi} t_{bi}}\,B_{bi} \le B_{bi}",
                  hss_truss.effective_width(j.B, j.t, j.Fy, bi.B, bi.t, bi.Fy), Kind.LENGTH,
                  f"{SPEC} Eq. K3-13")
    Beov = c.step("B_{eov}", r"\frac{10}{B_{bj}/t_{bj}}\,\frac{F_{ybj} t_{bj}}"
                  r"{F_{ybi} t_{bi}}\,B_{bi} \le B_{bi}",
                  hss_truss.effective_width(bj.B, bj.t, bj.Fy, bi.B, bi.t, bi.Fy),
                  Kind.LENGTH, f"{SPEC} Eq. K3-14")
    return Beoi, Beov


def _rect_k_overlap(ld: _Load, i: int, part: Part) -> float:
    """Rectangular chord, K overlapped (Table K3.2, Eqs. K3-10 to K3-15). It is a limit
    of the branches, so it also holds for the part of the force that is not a K."""
    j = ld.joint
    P = abs(ld.forces.branches[i].N) * part.share
    bi, bj = j.branches[j.overlapping], j.branches[1 - j.overlapping]
    c = ld.calc()
    ov = c.step("O_v", r"\frac{l_{ov}}{l_p} \times 100", j.overlap, clause=f"{SPEC} §K3")
    Beoi, Beov = _step_overlap_widths(c, j)
    k = c.step("k", r"\pi/4\ \text{(round branch)}", ROUND_FACTOR if bi.is_round else 1.0,
               clause=f"{DG24}, §9.7")
    if ov < 50:
        eq, expr = "K3-10", r"\frac{O_v}{50}(2H_{bi} - 4t_{bi}) + B_{eoi} + B_{eov}"
    elif ov < 80:
        eq, expr = "K3-11", r"2H_{bi} - 4t_{bi} + B_{eoi} + B_{eov}"
    else:
        eq, expr = "K3-12", r"2H_{bi} - 4t_{bi} + B_{bi} + B_{eov}"
    clause = f"{SPEC} Table K3.2, Eq. {eq}"
    rn = c.step("P_{n,i}", rf"k\,F_{{ybi}} t_{{bi}}\left[{expr}\right]",
                k * hss_truss.rect_overlap_yielding(bi.Fy, bi.t, bi.B, bi.H, ov, Beoi, Beov),
                Kind.FORCE, clause)
    if i != j.overlapping:
        clause = f"{SPEC} Table K3.2, Eq. K3-15"
        rn = c.step("P_{n,j}", r"P_{n,i}\frac{F_{ybj} A_{bj}}{F_{ybi} A_{bi}}",
                    rn * bj.Fy * tube_section(bj.shape).A / (bi.Fy * tube_section(bi.shape).A),
                    Kind.FORCE, clause)
    return ld.add(c, "branch_yielding", f"{part.mode}{i + 1}", clause, rn, R095, P)


def _axial(ld: _Load) -> list[float]:
    """Utilization of each branch under its axial force, adding its parts."""
    j, f = ld.joint, ld.forces
    total = []
    for i, b in enumerate(j.branches):
        P, comp = abs(f.branches[i].N), f.branches[i].N < 0
        value = 0.0
        for part in ld.parts[i]:
            if j.is_round:
                value += _round_part(ld, i, part)
            elif part.mode == "k":
                value += (_rect_k_overlap if j.overlapped else _rect_k_gap)(ld, i, part)
            else:
                ratios = [_rect_face(ld, part.mode, f"{part.mode}{i + 1}", P * part.share,
                                     b.sin, b.theta, b.B, b.footprint,
                                     ROUND_FACTOR if b.is_round else 1.0, ld.U[j.face(i)],
                                     comp),
                          (_rect_k_overlap if j.overlapped else _branch_yielding)(
                              ld, i, part)]
                value += max(ratios)
        total.append(value)
    n = _normal(j, f)
    if j.kind == "K" and n[0] * n[1] > 0:
        # both branches push or pull on the same face: their effects add up
        if j.is_round:
            return [sum(total)] * 2
        both = _pair(ld, n[0] + n[1])
        total = [max(v, both) for v in total]
    return total


def _pair(ld: _Load, n: float) -> float:
    """Two branches with forces of the same sense on a face of a rectangular chord: one
    normal force on the combined footprint (DG24 Example 9.3)."""
    j = ld.joint
    lb = sum(b.footprint for b in j.branches) + j.gap
    k = min(ROUND_FACTOR if b.is_round else 1.0 for b in j.branches)
    return sum(_rect_face(ld, p.mode, f"{p.mode}12", abs(n) * p.share, 1.0, math.pi / 2,
                          min(b.B for b in j.branches), lb, k, ld.U[1], n < 0)
               for p in ld.parts[0])


# ---------------------------------------------------------------- moments

def _round_moments(ld: _Load, i: int) -> tuple[float, float]:
    j, b, f = ld.joint, ld.joint.branches[i], ld.forces.branches[i]
    t, Fy, beta, U = j.t, j.Fy, j.beta(i), ld.U[j.face(i)]
    punch = b.B < j.B - 2 * t
    tag = str(i + 1)
    out = []
    for axis, M, plast, punching, expr in (
        ("ip", abs(f.Mip),
         lambda q: hss_truss.round_moment_plastification_ip(Fy, t, beta, j.gamma, b.B,
                                                            b.theta, q),
         hss_truss.round_moment_punching_ip,
         (r"5.39 F_y t^2 \gamma^{0.5} \beta \frac{D_b}{\sin\theta} Q_f",
          r"0.6 F_y t D_b^2 \frac{1 + 3\sin\theta}{4\sin^2\theta}", "K4-1", "K4-2")),
        ("op", abs(f.Mop),
         lambda q: hss_truss.round_moment_plastification_op(Fy, t, beta, b.B, b.theta, q),
         hss_truss.round_moment_punching_op,
         (r"F_y t^2 \frac{D_b}{\sin\theta}\,\frac{3.0}{1 - 0.81\beta} Q_f",
          r"0.6 F_y t D_b^2 \frac{3 + \sin\theta}{4\sin^2\theta}", "K4-3", "K4-4")),
    ):
        c = ld.calc()
        clause = f"{SPEC} Table K4.1, Eq. {expr[2]}"
        rn = c.step("M_n", expr[0], plast(_qf(c, j, U, beta)), Kind.MOMENT, clause)
        r1 = ld.add(c, f"chord_plastification_{axis}", tag, clause, rn, R090, M,
                    kind=Kind.MOMENT)
        c = ld.calc()
        clause = f"{SPEC} Table K4.1, Eq. {expr[3]}"
        rn = c.step("M_n", expr[1], punching(Fy, t, b.B, b.theta), Kind.MOMENT, clause)
        r2 = ld.add(c, f"chord_punching_{axis}", tag, clause, rn, R095, M, punch, Kind.MOMENT)
        out.append(max(r1, r2))
    return out[0], out[1]


def _rect_moments(ld: _Load, i: int) -> tuple[float, float]:
    """DG24 Table 10-2; the out-of-plane strengths are for branches at about 90°."""
    j, b, f = ld.joint, ld.joint.branches[i], ld.forces.branches[i]
    B, t, Fy, beta, lb = j.B, j.t, j.Fy, j.beta(i), b.footprint
    big, cross = beta > 0.85, j.kind == "X"
    tag, sec = str(i + 1), tube_section(b.shape)
    Fys = 0.8 * Fy if cross else Fy
    fstar = "0.8F_y" if cross else "F_y"
    ip: list[float] = []
    op: list[float] = []

    def add(bucket: list[float], key: str, c: Calc, clause: str, expr: str, rn: float,
            res: Resistance, demand: float, ok: bool) -> None:
        c.step("M_n", expr, rn, Kind.MOMENT, clause)
        bucket.append(ld.add(c, key, tag, clause, rn, res, demand, ok, Kind.MOMENT))

    b85 = min(beta, 0.85)
    c = ld.calc()
    Qf = _qf(c, j, ld.U[j.face(i)], beta)
    add(ip, "chord_plastification_ip", c, f"{T102}, Eq. 2-6",
        r"F_y t^2 \frac{H_b}{\sin\theta}\left[\frac{1}{2\eta} + \frac{2}{\sqrt{1-\beta}} + "
        r"\frac{\eta}{1-\beta}\right] Q_f",
        hss_truss.rect_moment_plastification_ip(Fy, t, b85, lb / B, lb, Qf), R100,
        abs(f.Mip), not big)
    add(ip, "sidewall_ip", ld.calc(), f"{SPEC} Eq. K4-8; {T102}, Eq. 10-4",
        rf"0.5 ({fstar}) t \left(\frac{{H_b}}{{\sin\theta}} + 5t\right)^2",
        0.5 * Fys * t * (lb + 5 * t) ** 2, R100, abs(f.Mip), big)
    c = ld.calc()
    Be = _step_be(c, j, b)
    # Eq. 10-3 mixes Z_b of the square cut with the lever arm of the inclined one and can
    # fall below the two walls in the plane of the truss, which are fully effective
    Zw = c.step("Z_w", r"\frac{t_b (H_b - 2t_b)^2}{2}", b.t * (b.H - 2 * b.t) ** 2 / 2,
                Kind.SECTION_MODULUS)
    add(ip, "branch_yielding_ip", c, f"{T102}, Eq. 10-3",
        r"F_{yb}\max\left[Z_b - \left(1 - \frac{B_e}{B_b}\right)\frac{B_b H_b t_b}"
        r"{\sin\theta},\ Z_w\right]",
        b.Fy * max(sec.Zy - (1 - Be / b.B) * b.B * lb * b.t, Zw), R095, abs(f.Mip), big)
    c = ld.calc()
    Qf = _qf(c, j, ld.U[j.face(i)], beta)
    add(op, "chord_plastification_op", c, f"{T102}, Eq. 10-6",
        r"F_y t^2 \left[\frac{0.5H_b(1+\beta)}{1-\beta} + "
        r"\sqrt{\frac{2BB_b(1+\beta)}{1-\beta}}\right] Q_f",
        hss_truss.rect_moment_plastification_op(Fy, t, B, b85 * B, b.H, Qf), R100,
        abs(f.Mop), not big)
    add(op, "sidewall_op", ld.calc(), f"{SPEC} Eq. K4-6",
        rf"{fstar} t (B - t)(H_b + 5t)", Fys * t * (B - t) * (b.H + 5 * t), R100,
        abs(f.Mop), big)
    c = ld.calc()
    Be = _step_be(c, j, b)
    add(op, "branch_yielding_op", c, f"{T102}, Eq. 10-9",
        r"F_{yb}\left[Z_b - 0.5\left(1 - \frac{B_e}{B_b}\right)^2 B_b^2 t_b\right]",
        b.Fy * (sec.Zz - 0.5 * (1 - Be / b.B) ** 2 * b.B ** 2 * b.t), R095,
        abs(f.Mop), big)
    unbalanced = abs(sum(m.Mop for m in ld.forces.branches))
    add(op, "chord_distortion", ld.calc(), f"{SPEC} Eq. K4-7",
        r"2 F_y t \left[H_b t + \sqrt{B H t (B + H)}\right]",
        hss_truss.rect_distortion(Fy, t, B, j.H, b.H), R095, unbalanced,
        not cross or unbalanced > 1e-3 * abs(f.Mop))
    return max(ip), max(op)


def _interaction(ld: _Load, i: int, axial: float, ip: float, op: float) -> None:
    c = ld.calc()
    c.step("U_P", r"\sum \frac{P_r}{P_c}\ (K,\ Y,\ X)", axial, clause=f"{SPEC} §K3(b)")
    if ld.joint.is_round:
        clause = f"{SPEC} §K3(b), §K4, Eq. K4-5"
        expr = (r"U_P + \left(\frac{M_{r,ip}}{M_{c,ip}}\right)^2 + "
                r"\frac{M_{r,op}}{M_{c,op}}")
        value = axial + ip ** 2 + op
    else:
        clause = f"{SPEC} §K3(b), §K4, Eq. K4-9"
        expr = r"U_P + \frac{M_{r,ip}}{M_{c,ip}} + \frac{M_{r,op}}{M_{c,op}}"
        value = axial + ip + op
    c.step(r"\Sigma", expr, value, clause=clause, U_ip=(ip, Kind.DIMENSIONLESS),
           U_op=(op, Kind.DIMENSIONLESS))
    ld.out.append(_result(c, "interaction", str(i + 1), clause, value, 1.0,
                          Kind.DIMENSIONLESS))


# ---------------------------------------------------------------- welds

def _ty_weld(c: Calc, j: HSSJoint, i: int) -> tuple[float, float, float]:
    """(l_e, S_ip/t_w, S_op/t_w) of a rectangular branch in a T-, Y- or cross-connection
    (Eqs. K5-5 to K5-7)."""
    b = j.branches[i]
    Be = _step_be(c, j, b)
    if j.beta(i) > 0.85 or b.angle > 50:
        Be = c.step("B_e", r"\min(B_e, B_b/2)", min(Be, b.B / 2), Kind.LENGTH,
                    f"{SPEC} Table K5.1")
    lb = b.footprint
    le = c.step("l_e", r"\frac{2H_b}{\sin\theta} + 2B_e", 2 * lb + 2 * Be, Kind.LENGTH,
                f"{SPEC} Eq. K5-5")
    return (le, lb ** 2 / 3 + Be * lb,
            lb * b.B + b.B ** 2 / 3 - (b.B - Be) ** 3 / (3 * b.B))


def _k_weld(c: Calc, j: HSSJoint, i: int) -> float:
    """Effective length of a rectangular branch in a K-connection (Eqs. K5-8 to K5-15)."""
    b = j.branches[i]
    if not j.overlapped:
        return c.step("l_e", r"\frac{2(H_b - 1.2t_b)}{\sin\theta} + (1\ldots2)(B_b - 1.2t_b)",
                      hss_truss.weld_length_k_gap(b.H, b.B, b.t, b.theta), Kind.LENGTH,
                      f"{SPEC} Eq. K5-8, K5-9")
    if i != j.overlapping:
        if j.beta(i) > 0.85 or b.angle > 50:
            return c.step("l_{e,j}", r"\frac{2(H_{bj} - 1.2t_{bj})}{\sin\theta_j}",
                          2 * (b.H - 1.2 * b.t) / b.sin, Kind.LENGTH, f"{SPEC} Eq. K5-15")
        Bej = _step_be(c, j, b)
        return c.step("l_{e,j}", r"\frac{2H_{bj}}{\sin\theta_j} + 2B_{ej}",
                      2 * b.footprint + 2 * Bej, Kind.LENGTH, f"{SPEC} Eq. K5-13")
    bj = j.branches[1 - i]
    Beoi, Beov = _step_overlap_widths(c, j)
    if j.beta(i) > 0.85 or b.angle > 50:
        Beoi = c.step("B_{eoi}", r"\min(B_{eoi}, B_{bi}/2)", min(Beoi, b.B / 2), Kind.LENGTH,
                      f"{SPEC} Table K5.1")
    if b.B / bj.B > 0.85 or 180 - b.angle - bj.angle > 50:
        Beov = c.step("B_{eov}", r"\min(B_{eov}, B_{bi}/2)", min(Beov, b.B / 2), Kind.LENGTH,
                      f"{SPEC} Table K5.1")
    return c.step("l_{e,i}", r"2\left[\left(1 - \frac{O_v}{100}\right)\frac{H_{bi}}"
                  r"{\sin\theta_i} + \frac{O_v}{100}\,\frac{H_{bi}}{\sin(\theta_i + "
                  r"\theta_j)}\right] + B_{eoi} + B_{eov}",
                  hss_truss.weld_length_overlapping(b.H, b.B, b.theta, bj.theta, j.overlap,
                                                    Beoi, Beov), Kind.LENGTH,
                  f"{SPEC} Eq. K5-10 to K5-12", O_v=(j.overlap, Kind.DIMENSIONLESS))


def _weld(ld: _Load, i: int) -> None:
    j, b, f = ld.joint, ld.joint.branches[i], ld.forces.branches[i]
    w = b.weld
    if w.method == "cjp":
        return
    tag, tw = str(i + 1), w.effective_throat
    c = ld.calc()
    c.step("t_w", r"\frac{w}{\sqrt{2}}" if w.throat is None else "", tw, Kind.THICKNESS)
    # §K5 gives no section moduli for round branches: the weld develops the wall
    develop = w.method == "develop" or (j.is_round and (f.Mip != 0 or f.Mop != 0))
    if develop:
        clause = f"{SPEC} §K5, §J2.4; {DG24}, §3.3, Example 3.5"
        demand = c.step("f_r", r"\phi_t F_{yb} t_b\ \text{or}\ F_{yb} t_b/\Omega_t",
                        available(b.Fy * b.t, FLEXURE, ld.method), Kind.FORCE_PER_LENGTH,
                        clause, F_yb=(b.Fy, Kind.STRESS), t_b=(b.t, Kind.THICKNESS))
    else:
        clause = f"{SPEC} §K5, Eq. K5-1 to K5-3"
        P, Mi, Mo = abs(f.N), abs(f.Mip), abs(f.Mop)
        if j.is_round:
            lw, le = hss_truss.weld_length_round(b.B, j.beta(i), j.B / j.t, b.theta)
            c.step("l_w", r"\pi D_b \frac{1 + 1/\sin\theta}{2}", lw, Kind.LENGTH,
                   f"{DG24}, Eq. 3-12")
            c.step("l_e", r"\frac{4}{\sqrt{2\beta (D/t)}}\,l_w \le l_w", le, Kind.LENGTH,
                   f"{SPEC} Eq. K5-16")
            demand = P / le
        else:
            lengths, sip, sop = [], 1.0, 1.0
            modes = {p.mode for p in ld.parts[i]}
            if "k" in modes or j.overlapped:
                lengths.append(_k_weld(c, j, i))
            if modes - {"k"}:
                le, sip, sop = _ty_weld(c, j, i)
                lengths.append(le)
            le = min(lengths)
            demand = P / le + Mi / sip + Mo / sop
        demand = c.step("f_r", r"\frac{P_r}{l_e} + \frac{M_{r,ip}}{S_{ip}/t_w} + "
                        r"\frac{M_{r,op}}{S_{op}/t_w}", demand, Kind.FORCE_PER_LENGTH, clause,
                        P_r=(P, Kind.FORCE), l_e=(le, Kind.LENGTH))
    rn = c.step("r_n", r"0.60 F_{EXX} t_w", 0.60 * w.FEXX * tw, Kind.FORCE_PER_LENGTH,
                f"{SPEC} Table J2.5", F_EXX=(w.FEXX, Kind.STRESS))
    cap = c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n")
    ld.out.append(_result(c, "weld", tag, clause, demand, cap, Kind.FORCE_PER_LENGTH))
    if w.throat is None:
        r = welds.fillet_size_checks(w.size, 1e9, min(j.t, b.t))[0]
        ld.out.append(r.model_copy(update={
            "id": f"{PREFIX}.weld_min_size.{tag}",
            "text_id": f"check.{PREFIX}.weld_min_size", "combo": ld.combo}))


# ---------------------------------------------------------------- chord and limits

def _chord_section(ld: _Load) -> None:
    """The chord on each side of the joint (§H1.1, §H3.2), without member buckling."""
    j, f = ld.joint, ld.forces
    # the moment of the noding eccentricity is shared by the two sides
    extra = 0.0 if f.eccentricity_moment_included else abs(
        j.eccentricity * (f.right.N - f.left.N)) / 2
    for name, side in (("left", f.left), ("right", f.right)):
        r = section_interaction(j.section, side.N, 0.0, side.V, side.T, abs(side.M) + extra,
                                0.0, ld.method, ld.combo)
        c = ld.calc()
        c.step("M_e", r"\frac{|e\,(N_r - N_l)|}{2}", extra, Kind.MOMENT,
               f"{DG24}, §9.2", e=(j.eccentricity, Kind.LENGTH))
        ld.out.append(r.model_copy(update={
            "id": f"{PREFIX}.chord_section.{name}", "text_id": f"check.{PREFIX}.chord_section",
            "steps": tuple(c.steps) + r.steps}))


_Item = tuple[str, float, float | None, float | None]
"""Symbol, value, minimum and maximum."""


def _limit(ld: _Load, key: str, items: list[_Item], clause: str) -> None:
    """Limits of applicability as one ratio: value/maximum or minimum/value."""
    if not items:
        return
    c = ld.calc()
    worst = 0.0
    for sym, v, low, high in items:
        text = " ".join(x for x in (rf"\ge {low:.4g}" if low is not None else "",
                                    rf"\le {high:.4g}" if high is not None else "") if x)
        c.step(sym, text, v, clause=clause)
        if high is not None:
            worst = max(worst, v / high)
        if low is not None:
            worst = max(worst, low / v if v > 0 else math.inf)
    if abs(worst - 1.0) < _TOL:  # exactly at the limit, off by the conversion of units
        worst = 1.0
    ld.out.append(_result(c, key, "", clause, worst, 1.0, Kind.DIMENSIONLESS))


def _limits(ld: _Load) -> None:
    """Tables K3.1A, K3.2A, K4.1A and K4.2A. Outside them the strengths do not apply and
    the joint fails."""
    j = ld.joint
    rnd = j.is_round
    modes = {p.mode for parts in ld.parts for p in parts}
    clause = f"{SPEC} Tables K3.1A, K4.1A" if rnd else f"{SPEC} Tables K3.2A, K4.2A"
    lap = "k" in modes and j.overlapped
    root = math.sqrt
    add: Callable[[str, list[_Item]], None] = lambda k, it: _limit(ld, k, it, clause)  # noqa: E731
    if rnd:
        add("limit_chord_slenderness", [("D/t", j.B / j.t, None, 40 if "x" in modes else 50)])
    else:
        add("limit_chord_slenderness", [("B/t", j.B / j.t, None, 30 if lap else 35),
                                        ("H/t", j.H / j.t, None, 35)])
    slender: list[_Item] = []
    width: list[_Item] = []
    aspect: list[_Item] = [] if rnd else [("H/B", j.H / j.B, 0.5, 2.0)]
    ksi = to_internal(1.0, "ksi", Kind.STRESS)
    material: list[_Item] = [(r"F_y\ (ksi)", j.Fy / ksi, None, 52.0)]
    shapes = [(j.chord, "")]
    for i, b in enumerate(j.branches):
        n = i + 1
        comp = ld.forces.branches[i].N < 0 or ld.forces.branches[i].Mip != 0 \
            or ld.forces.branches[i].Mop != 0
        gapped = any(p.mode == "k" for p in ld.parts[i]) and not j.overlapped
        shapes.append((b.shape, f"b{n}"))
        material.append((rf"F_{{yb{n}}}\ (ksi)", b.Fy / ksi, None, 52.0))
        if b.is_round:
            slender.append((rf"D_{{b{n}}}/t_{{b{n}}}", b.B / b.t, None,
                            min(50.0, 0.05 * E_STEEL / b.Fy) if comp else 50.0))
            if rnd:
                width.append((rf"D_{{b{n}}}/D", j.beta(i), 0.4 if gapped else 0.2, 1.0))
            else:
                other = any(p.mode != "k" for p in ld.parts[i])
                low = 0.1 + j.gamma / 50 if gapped else 0.25
                width.append((rf"D_{{b{n}}}/B", j.beta(i), max(low, 0.25) if other else low,
                              0.80 if other else 1.0))
            continue
        high = 35.0
        if comp:
            high = min(35.0, (1.1 if lap else 1.25) * root(E_STEEL / b.Fy))
        slender += [(rf"B_{{b{n}}}/t_{{b{n}}}", b.B / b.t, None, high),
                    (rf"H_{{b{n}}}/t_{{b{n}}}", b.H / b.t, None, high)]
        low = 0.25
        if gapped:
            low = 0.1 + j.gamma / 50
            if any(p.mode != "k" for p in ld.parts[i]):
                low = max(low, 0.25)
        width += [(rf"B_{{b{n}}}/B", j.beta(i), low, 1.0), (rf"H_{{b{n}}}/B", b.H / j.B, low, None)]
        aspect.append((rf"H_{{b{n}}}/B_{{b{n}}}", b.H / b.B, 0.5, 2.0))
    if "k" in modes and not rnd and not j.overlapped:
        width.append((r"\beta_{eff}", j.beta_eff, 0.35, None))
    for shape, sub in shapes:
        # A500 Gr. C (F_y/F_u = 0.81) is accepted by the notes of the tables
        if not shape.grade.startswith("ASTM A500"):
            material.append((rf"F_{{y{sub}}}/F_{{u{sub}}}",
                             shape.material.Fy / shape.material.Fu, None, 0.8))
    add("limit_branch_slenderness", slender)
    add("limit_width_ratio", width)
    add("limit_aspect_ratio", aspect)
    add("limit_material", material)
    if any(f.Mop != 0 for f in ld.forces.branches) and not rnd:
        _limit(ld, "limit_out_of_plane_angle",
               [(rf"\theta_{i + 1}", b.angle, 89.0, None) for i, b in enumerate(j.branches)
                if ld.forces.branches[i].Mop != 0], T102)
    if j.kind == "K":
        a, b = j.branches
        if "k" in modes:
            e = j.eccentricity / j.H
            # one-sided ratio: e/H may be negative
            add("limit_eccentricity", [("|e|/H" if e < 0 else "e/H", abs(e), None,
                                        0.55 if e < 0 else 0.25)])
        if j.overlapped:
            bi, bj = j.branches[j.overlapping], j.branches[1 - j.overlapping]
            add("limit_overlap", [(r"O_v\ (\%)", j.overlap, 25.0, 100.0)])
            # the narrower branch sits on the wider one (DG24 §9.6): a wider one would
            # have no support for its walls in the overlap
            add("limit_branch_ratio", [("t_{bi}/t_{bj}", bi.t / bj.t, None, 1.0),
                                       ("B_{bi}/B_{bj}", bi.B / bj.B, None if rnd else 0.75,
                                        1.0)])
        else:
            gap: list[_Item] = [("g/(t_{b1} + t_{b2})", j.gap / (a.t + b.t), 1.0, None)]
            if not rnd and "k" in modes:
                gap.append((r"g/[B(1 - \beta_{eff})]",
                            j.gap / (j.B * (1 - j.beta_eff)) if j.beta_eff < 1 else math.inf,
                            0.5, 1.5))
            add("limit_gap", gap)
            if not rnd and "k" in modes and _square(j.branches):
                add("limit_branch_ratio", [("B_{small}/B_{large}",
                                            min(a.B, b.B) / max(a.B, b.B), 0.63, None)])
    _end_distance(ld)


def _end_distance(ld: _Load) -> None:
    j = ld.joint
    if j.end_distance is None:
        return
    if not j.is_round and all(p.mode == "k" for parts in ld.parts for p in parts):
        return  # Table K3.2A asks for it only in T-, Y- and cross-connections
    c = ld.calc()
    if j.is_round:
        clause = f"{SPEC} Eq. K1-8"
        need = max(j.B * (1.25 - j.beta(i) / 2) for i in range(len(j.branches)))
        c.step("l_{end}", r"D\left(1.25 - \frac{\beta}{2}\right)", need, Kind.LENGTH, clause)
    else:
        clause = f"{SPEC} Eq. K1-7"
        need = max(hss.min_end_distance(j.B, j.beta(i)) for i in range(len(j.branches)))
        c.step("l_{end}", r"B\sqrt{1 - \beta}\ (\beta \le 0.85)", need, Kind.LENGTH, clause)
    ld.out.append(_result(c, "end_distance", "", clause, need, j.end_distance, Kind.LENGTH))


# ---------------------------------------------------------------- entry points

def check_hss_joint(joint: HSSJoint, forces: JointForces, method: Method,
                    combo: str = "") -> list[CheckResult]:
    """All the checks of one combination. The identifiers end with the type of connection
    and the branch: ``hss_joint.chord_plastification.k1``."""
    if len(forces.branches) != len(joint.branches):
        raise ValueError("give one set of forces for each branch")
    moments = any(f.Mip != 0 or f.Mop != 0 for f in forces.branches)
    if moments and joint.kind == "K":
        raise ValueError("§K4 has no strengths for moments in the branches of K joints")
    if moments and not joint.is_round and any(b.is_round for b in joint.branches):
        raise ValueError("§K4 has no strengths for moments in round branches on a "
                         "rectangular chord")
    if joint.kind == "X" and forces.opposite != 0:
        raise ValueError("an X joint has no free face for an opposite force")
    ld = _Load(joint, forces, method, combo, classify(joint, forces))
    axial = _axial(ld)
    for i in range(len(joint.branches)):
        ip = op = 0.0
        if moments:
            ip, op = (_round_moments if joint.is_round else _rect_moments)(ld, i)
        _interaction(ld, i, axial[i], ip, op)
        _weld(ld, i)
    _chord_shear(ld)
    _chord_section(ld)
    _limits(ld)
    return ld.out


def check_hss_joint_envelope(joint: HSSJoint, cases: list[tuple[str, JointForces]],
                             method: Method) -> list[CheckResult]:
    """Governing result of each check over the combinations."""
    best: dict[str, CheckResult] = {}
    for name, forces in cases:
        for r in check_hss_joint(joint, forces, method, name):
            old = best.get(r.id)
            if old is None or (r.applicable and (not old.applicable or r.ratio > old.ratio)):
                best[r.id] = r
    return list(best.values())
