# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Column supported on the top face of a rectangular HSS beam (B-1, AISC 360-22 Ch. K).

The column (W, rectangular or round HSS) is welded either directly to the top face of
a rectangular or square HSS beam, or to a cap plate that is welded to the tube
(:class:`CapPlate`). There are no bolts: the inside of the tube cannot be reached.

Axes as in :mod:`openconex.connections.column_on_beam.support`: x along the beam, y
across it, z up; origin on the top face of the beam on its axis. The forces
(:class:`~openconex.connections.column_on_beam.support.ColumnBaseForces`) are the
column end forces at the top of the plate (or at the face of the tube when welded
directly), in these axes, tension positive.

Load path and checks:

1. Column weld: elastic fillet weld group on the column outline. Welded directly to
   the tube, only the effective length of §K5 counts on the walls that cross the beam
   (b_eoi of Eq. K1-1 on each, at the corners): 2H_b + 2b_eoi for a rectangular HSS
   column. A W or round column keeps its whole outline (the FEM model checks the
   distribution).
2. Cap plate (optional): fillet welds on the plate edges where they lie on the flat of
   the face, or flare-bevel-groove welds on the corners of the tube when the plate
   reaches them (Table J2.2, R = 2t); the part of the column outside the tube loads the
   plate as a cantilever from the tube wall (§J4.5).
3. Face of the tube: the column is a branch of a T-connection with the footprint
   B_b × H_b (column; through a plate, the column footprint spread 1:1 through the
   plate thickness, up to the plate and the tube). 360-22 no longer lists the T-connection
   of rectangular HSS under axial force in Table K3.2 (User Note of Table K3.1A: Chapter J
   and Manual Part 9) and keeps only Eqs. K4-6 to K4-8 in Table K4.2. Face plastification,
   punching and uneven load of the branch use the equations of 360-16 Tables K3.2 and
   K4.2, which are the yield-line, punching and effective-section models of 360-22
   Commentary Table C-K1.1; sidewalls under N use §J10.2/§J10.3 (Commentary §J10: two
   walls, k = 1.5t, d = H - 3t). M_y bends the branch in the plane of the beam (in-plane)
   and M_x about the beam axis (out-of-plane).
   For 0.85 < β < 1 the plastification strength is interpolated linearly between
   β = 0.85 and the sidewall strength at β = 1 (CIDECT Design Guide 3, 2nd ed.). A W
   column is an equivalent rectangular branch of the same footprint; a round column is
   a square one of side D with the face strengths multiplied by π/4 (CIDECT DG3, CHS
   branches on RHS chords). Interaction P_r/P_c + M_ip/M_c,ip + M_op/M_c,op ≤ 1.0 (Eq. K4-9).
   Q_f from the beam stress at the joint (§K1.3), always with the face in compression.
4. Beam at the joint: cross-section strength (§H1.1, §H3.2) with the beam moment and
   axial force given in :class:`~openconex.connections.column_on_beam.support.BeamForces`,
   half of each column force component (and of M_y) to each side, and the full torque
   T_b = M_x - (H/2) V_y about the tube axis.

The inclined column (OpenFEMConex) passes the footprint of the cut as ``column``; the
true section and the sine of the angle between column axis and face (``true_column``,
``branch_sin``) only enter the local yielding of the branch.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openconex.connections.column_on_beam.support import (
    PREFIX,
    BeamForces,
    ColumnBaseForces,
    ColumnSection,
    ColumnWeld,
)
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.model import HSSKind, HSSShape
from openconex.kernel import hss, welds
from openconex.kernel.design import SPEC, WELD, Calc, Resistance
from openconex.kernel.hss_section import section_interaction, tube_section
from openconex.units import Kind, to_internal

__all__ = [
    "CapPlate",
    "ColumnOnHSSBeam",
    "HSSBeamSide",
    "check_column_on_hss_beam",
    "check_column_on_hss_beam_envelope",
    "hss_beam_detailing_checks",
]

CIDECT = "CIDECT Design Guide 3, 2nd ed."
# 360-22 dropped the axial T/Y limit states of rectangular HSS from Table K3.2 and kept
# only Eqs. K4-6 to K4-8 in Table K4.2 (User Note of Table K3.1A: Chapter J and Manual
# Part 9).  The yield-line, punching and uneven-load equations used here are those of
# 360-16 Tables K3.2/K4.2, which are the models of 360-22 Commentary Table C-K1.1.
COMM = f"{SPEC} Commentary Table C-K1.1"
K3 = f"{COMM}; AISC 360-16 Table K3.2 (T-connection)"
K4 = f"{COMM}; AISC 360-16 Table K4.2 (T-connection)"
K5 = f"{SPEC} §K5, Eq. K5-5 (effective weld length)"
K4_6 = f"{SPEC} §K4, Table K4.2, Eq. K4-6"
K4_7 = f"{SPEC} §K4, Table K4.2, Eq. K4-7"
K4_8 = f"{SPEC} §K4, Table K4.2, Eq. K4-8"
J10 = f"{SPEC} §J10, Commentary §K1.2"
R100 = Resistance(1.00, 1.50)
R095 = Resistance(0.95, 1.58)
R075 = Resistance(0.75, 2.00)
FLEXURE = Resistance(0.90, 1.67)
_CELL = 5.0


@dataclass(frozen=True)
class HSSBeamSide:
    """Rectangular or square HSS beam: ``shape.bf`` is the width of the loaded (top)
    face, ``shape.d`` the depth."""

    shape: HSSShape
    end_distance: float | None = None
    """Distance from the column axis to the end of the beam; None in the span."""

    def __post_init__(self) -> None:
        if self.shape.kind is HSSKind.ROUND:
            raise ValueError("the HSS beam must be rectangular or square")

    @property
    def B(self) -> float:  # noqa: N802
        return float(self.shape.bf)

    @property
    def H(self) -> float:  # noqa: N802
        return float(self.shape.d)

    @property
    def t(self) -> float:
        return float(self.shape.t)

    @property
    def Fy(self) -> float:
        return self.shape.material.Fy


@dataclass(frozen=True)
class CapPlate:
    """Plate between the column and the tube, welded to the top face of the tube."""

    length: float
    """Along the beam."""
    width: float
    """Across the beam."""
    thickness: float
    Fy: float
    Fu: float
    weld_size: float
    """Fillet weld of the plate to the tube (leg w)."""
    FEXX: float = 482.6


@dataclass(frozen=True)
class ColumnOnHSSBeam:
    column: ColumnSection
    beam: HSSBeamSide
    weld: ColumnWeld
    plate: CapPlate | None = None
    milled: bool = False
    """Column end finished to bear (§J1.4, §M2.6)."""
    true_column: ColumnSection | None = None
    """The column section itself when ``column`` is the footprint of an inclined one."""
    branch_sin: float = 1.0
    """Sine of the angle between the column axis and the face of the tube."""

    def __post_init__(self) -> None:
        col, plate = self.column, self.plate
        if plate is not None:
            if col.length > plate.length + 1e-9 or col.width > plate.width + 1e-9:
                raise ValueError("the column does not fit on the base plate")
            if plate.weld_size <= 0:
                raise ValueError("give the weld of the plate to the tube")

    @property
    def configuration(self) -> str:
        return "B-1"

    @property
    def plate_thickness(self) -> float:
        return self.plate.thickness if self.plate is not None else 0.0

    # the attributes of a support on a W beam that do not exist here (callers that
    # handle both, such as the OpenFEMConex model and scene, read them)
    bolts = None
    stiffeners = None
    through = False
    lower_column = None
    eccentricity = 0.0

    @property
    def round_branch(self) -> bool:
        return self.plate is None and self.column.is_round

    def footprint(self) -> tuple[float, float]:
        """(B_b, H_b): the equivalent branch across and along the beam."""
        col, B = self.column, self.beam.B
        if self.plate is None:
            return min(col.width, B), col.length
        tp = self.plate.thickness
        return (min(col.width + 2 * tp, self.plate.width, B),
                min(col.length + 2 * tp, self.plate.length))


# ---------------------------------------------------------------- helpers

def _tag(check: CheckResult, key: str) -> CheckResult:
    return check.model_copy(update={"id": f"{PREFIX}.{key}", "text_id": f"check.{PREFIX}.{key}"})


def _faying(conn: ColumnOnHSSBeam, f: ColumnBaseForces) -> ColumnBaseForces:
    tp = conn.plate_thickness
    return ColumnBaseForces(f.N, f.Vx, f.Vy, f.Mx - tp * f.Vy, f.My + tp * f.Vx, f.T)


def _beoi(conn: ColumnOnHSSBeam, Bb: float, tb: float, Fyb: float) -> float:
    b = conn.beam
    return hss.effective_width_yielding(b.B, b.t, b.Fy, Bb, tb, Fyb)


def _rects(col: ColumnSection) -> list[tuple[float, float, float, float, bool]]:
    """Walls of the column (x0, x1, y0, y1, crosses_beam) in beam axes; a round column
    as the square tube of side D (CIDECT)."""
    s = col.shape
    out = []
    if isinstance(s, HSSShape) and s.kind is HSSKind.ROUND:
        D, t = s.d, s.t
        a = D / 2
        return [(a - t, a, -a, a, True), (-a, -a + t, -a, a, True),
                (-a + t, a - t, a - t, a, False), (-a + t, a - t, -a, -a + t, False)]
    for x0, x1, y0, y1 in col._rects():
        if col.web_along_beam:
            out.append((x0, x1, y0, y1, (y1 - y0) > (x1 - x0)))
        else:
            out.append((y0, y1, x0, x1, (x1 - x0) > (y1 - y0)))
    return out


def _effective_branch(col: ColumnSection, Bb: float, beoi: float, tb: float
                      ) -> tuple[float, float, float]:
    """(A, Z_ip, Z_op) of the branch with only b_eoi of each wall that crosses the beam
    (centred on its ends) and the walls along the beam that lie on the edges of the
    footprint. Z_ip about y (bending in the plane of the beam), Z_op about x."""
    A = Zi = Zo = 0.0
    gap = (Bb - beoi) / 2
    for x0, x1, y0, y1, crosses in _rects(col):
        nx = max(1, math.ceil((x1 - x0) / _CELL))
        ny = max(1, math.ceil((y1 - y0) / _CELL))
        dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
        yc = (y0 + y1) / 2
        if not crosses and abs(yc) < Bb / 2 - 2 * tb:
            continue  # wall along the beam over the flexible middle of the face
        for i in range(nx):
            for j in range(ny):
                x = x0 + (i + 0.5) * dx
                y = y0 + (j + 0.5) * dy
                if crosses and abs(y) < gap:
                    continue
                a = dx * dy
                A += a
                Zi += abs(x) * a
                Zo += abs(y) * a
    return A, Zi, Zo


@dataclass
class _Face:
    """Parameters of the T-connection on the face of the tube."""

    Bb: float
    Hb: float
    beta: float
    eta: float
    gamma: float
    Qf: float
    factor: float
    """π/4 for a round branch, else 1."""


def _face(conn: ColumnOnHSSBeam, bf: BeamForces, method: Method) -> _Face:
    b = conn.beam
    tube = tube_section(b.shape)
    Bb, Hb = conn.footprint()
    beta = Bb / b.B
    U = hss.chord_utilization(bf.N, bf.M, tube.A, tube.Sy, b.Fy, method)
    return _Face(Bb, Hb, beta, Hb / b.B, b.B / (2 * b.t),
                 hss.qf_transverse(U, beta, True), math.pi / 4 if conn.round_branch else 1.0)


def _plast_axial(B: float, t: float, Fy: float, beta: float, eta: float, Qf: float) -> float:
    return Fy * t * t * (2 * eta / (1 - beta) + 4 / math.sqrt(1 - beta)) * Qf


def _sidewall_axial(t: float, Fy: float, Hb: float) -> float:
    """2 F_y t (5k + H_b) with k = 1.5t (outside corner radius)."""
    return 2 * Fy * t * (7.5 * t + Hb)


# ---------------------------------------------------------------- checks

def _axial_checks(conn: ColumnOnHSSBeam, face: _Face, f: ColumnBaseForces, method: Method,
                  combo: str) -> tuple[list[CheckResult], float]:
    """Limit states of the T-connection under N (normal to the face): 360-16 Table K3.2,
    Commentary C-K1.1 and §J10. Returns the checks and the governing strength P_c."""
    b = conn.beam
    B, t, Fy = b.B, b.t, b.Fy
    P = abs(f.N)
    comp = f.N < 0
    beta, eta, Qf, k = face.beta, face.eta, face.Qf, face.factor
    params = dict(B=(B, Kind.LENGTH), t=(t, Kind.THICKNESS), F_y=(Fy, Kind.STRESS),
                  Q_f=(Qf, Kind.DIMENSIONLESS))
    out: list[CheckResult] = []
    caps: list[float] = []
    near = b.end_distance is not None and b.end_distance < b.H
    # chord wall plastification
    c = Calc(method, combo)
    c.step(r"\beta", "B_b/B", beta, clause=K3, B_b=(face.Bb, Kind.LENGTH), B=(B, Kind.LENGTH))
    c.step(r"\eta", "H_b/B", eta, clause=K3, H_b=(face.Hb, Kind.LENGTH))
    if beta <= 0.85:
        rn = c.step("R_n", r"k\,F_y t^2 \left[\frac{2\eta}{1-\beta} + "
                    r"\frac{4}{\sqrt{1-\beta}}\right] Q_f",
                    k * _plast_axial(B, t, Fy, beta, eta, Qf), Kind.FORCE, K3,
                    k=(k, Kind.DIMENSIONLESS),
                    **params)
        clause = K3
    else:
        p85 = c.step(r"R_{n,0.85}",
                     r"F_y t^2 \left[\frac{2\eta}{0.15} + \frac{4}{\sqrt{0.15}}\right] Q_f",
                     _plast_axial(B, t, Fy, 0.85, eta, Qf), Kind.FORCE, K3, **params)
        p1 = c.step(r"R_{n,1}", r"2 F_y t (5k + H_b),\ k = 1.5t",
                    _sidewall_axial(t, Fy, face.Hb),
                    Kind.FORCE, K3)
        rn = c.step("R_n", r"k\left[R_{n,0.85} + \frac{\beta - 0.85}{0.15}"
                    r"(R_{n,1} - R_{n,0.85})\right]",
                    k * (p85 + (min(beta, 1.0) - 0.85) / 0.15 * (p1 - p85)), Kind.FORCE,
                    f"{K3}; {CIDECT} (0.85 < β < 1)", k=(k, Kind.DIMENSIONLESS))
        clause = f"{K3}; {CIDECT}"
    cap = c.available(rn, R100, Kind.FORCE, clause)
    r = c.result(f"{PREFIX}.chord_plastification", clause, P, cap, Kind.FORCE,
                 applicable=beta < 1.0 - 1e-9)
    out.append(r)
    if r.applicable:
        caps.append(cap)
    # punching (shear yielding) of the face
    c = Calc(method, combo)
    beop = c.step(r"\beta_{eop}", r"\frac{5\beta}{\gamma} \le \beta",
                  min(5 * beta / face.gamma, beta),
                  clause=K3, gamma=(face.gamma, Kind.DIMENSIONLESS))
    rn = c.step("R_n", r"k\,0.6 F_y t B (2\eta + 2\beta_{eop})",
                k * 0.6 * Fy * t * B * (2 * eta + 2 * beop), Kind.FORCE, K3, **params)
    cap = c.available(rn, R095, Kind.FORCE, K3)
    applicable = 0.85 < beta <= 1 - 1 / face.gamma or (beta > 0.85 and B / t < 10)
    out.append(c.result(f"{PREFIX}.chord_punching", K3, P, cap, Kind.FORCE, applicable))
    if applicable:
        caps.append(cap)
    # sidewalls (β > 0.85: the branch walls reach the sidewalls)
    side = beta > 0.85
    sy = hss.sidewall_local_yielding(t, Fy, face.Hb, P, method, near_end=near, combo=combo)
    sy = sy.model_copy(update={"applicable": side, "clause": f"{J10}; {sy.clause}"})
    out.append(_tag(sy, "chord_sidewall_yielding"))
    if side:
        caps.append(sy.capacity)
    cr = hss.sidewall_crippling(t, b.H, Fy, face.Hb, Qf, P, method, combo)
    cr = cr.model_copy(update={"applicable": side and comp, "clause": f"{J10}; {cr.clause}"})
    out.append(_tag(cr, "chord_sidewall_crippling"))
    if side and comp:
        caps.append(cr.capacity)
    # local yielding of the branch due to uneven load distribution
    if conn.plate is None:
        col = conn.true_column or conn.column
        tb = col.face_thickness
        Fyb = col.Fy
        beoi = _beoi(conn, face.Bb, tb, Fyb)
        A, _, _ = _effective_branch(col, face.Bb, beoi, tb)
        c = Calc(method, combo)
        c.step("b_{eoi}", r"\frac{10}{B/t}\,\frac{F_y t}{F_{yb} t_b}\,B_b \le B_b", beoi,
               Kind.LENGTH, f"{SPEC} Eq. K1-1", t_b=(tb, Kind.THICKNESS), F_yb=(Fyb, Kind.STRESS))
        Ae = c.step("A_e", r"k\,\sum A\ (\text{walls along the beam} + b_{eoi}\ "
                    r"\text{of the walls across})", k * A, Kind.AREA, K3)
        rn = c.step("P_n", "F_{yb} A_e", Fyb * Ae, Kind.FORCE, K3)
        cap = c.available(rn, R095, Kind.FORCE, K3, "P_n")
        Pb = c.step("P_r", r"\frac{|N|}{\sin\theta}", P / conn.branch_sin, Kind.FORCE, K3)
        out.append(c.result(f"{PREFIX}.branch_yielding", K3, Pb, cap, Kind.FORCE,
                            applicable=beta > 0.85))
        if beta > 0.85:
            caps.append(cap * conn.branch_sin)
    return out, min(caps) if caps else math.inf


def _moment_checks(conn: ColumnOnHSSBeam, face: _Face, f: ColumnBaseForces, method: Method,
                   combo: str) -> tuple[list[CheckResult], float, float]:
    """Limit states of Table K4.2, in-plane (M_y) and out-of-plane (M_x): 360-22
    Eqs. K4-6 to K4-8, the rest from 360-16 (Commentary C-K1.1)."""
    b = conn.beam
    B, H, t, Fy = b.B, b.H, b.t, b.Fy
    beta, eta, Qf, k, Hb, Bb = face.beta, face.eta, face.Qf, face.factor, face.Hb, face.Bb
    Mip, Mop = abs(f.My), abs(f.Mx)
    big = beta > 0.85
    out: list[CheckResult] = []
    ip: list[float] = []
    op: list[float] = []

    def add(key: str, c: Calc, rn: float, res: Resistance, demand: float, ok: bool,
            bucket: list[float], clause: str = K4) -> None:
        cap = c.available(rn, res, Kind.MOMENT, clause, "M_n")
        out.append(c.result(f"{PREFIX}.{key}", clause, demand, cap, Kind.MOMENT, ok))
        if ok:
            bucket.append(cap)

    bb = min(beta, 0.85)
    c = Calc(method, combo)
    rn = c.step("M_n", r"k\,F_y t^2 H_b \left[\frac{1}{2\eta} + \frac{2}{\sqrt{1-\beta}} + "
                r"\frac{\eta}{1-\beta}\right] Q_f",
                k * Fy * t * t * Hb * (1 / (2 * eta) + 2 / math.sqrt(1 - bb) + eta / (1 - bb)) * Qf,
                Kind.MOMENT, K4, beta=(beta, Kind.DIMENSIONLESS), eta=(eta, Kind.DIMENSIONLESS),
                Q_f=(Qf, Kind.DIMENSIONLESS))
    add("chord_plastification_ip", c, rn, R100, Mip, not big, ip)
    c = Calc(method, combo)
    rn = c.step("M_n", r"k\,0.5 F_y t (H_b + 5t)^2", k * 0.5 * Fy * t * (Hb + 5 * t) ** 2,
                Kind.MOMENT, K4_8, H_b=(Hb, Kind.LENGTH))
    add("chord_sidewall_ip", c, rn, R100, Mip, big, ip, K4_8)
    c = Calc(method, combo)
    rn = c.step("M_n", r"k\,F_y t^2 \left[\frac{0.5 H_b (1+\beta)}{1-\beta} + "
                r"\sqrt{\frac{2 B B_b (1+\beta)}{1-\beta}}\right] Q_f",
                k * Fy * t * t * (0.5 * Hb * (1 + bb) / (1 - bb)
                                  + math.sqrt(2 * B * Bb * (1 + bb) / (1 - bb))) * Qf,
                Kind.MOMENT, K4, B_b=(Bb, Kind.LENGTH))
    add("chord_plastification_op", c, rn, R100, Mop, not big, op)
    c = Calc(method, combo)
    rn = c.step("M_n", r"k\,F_y t (B - t)(H_b + 5t)", k * Fy * t * (B - t) * (Hb + 5 * t),
                Kind.MOMENT, K4_6)
    add("chord_sidewall_op", c, rn, R100, Mop, big, op, K4_6)
    c = Calc(method, combo)
    rn = c.step("M_n", r"2 F_y t \left[H_b t + \sqrt{B H t (B + H)}\right]",
                2 * Fy * t * (Hb * t + math.sqrt(B * H * t * (B + H))), Kind.MOMENT, K4_7,
                H=(H, Kind.LENGTH))
    add("chord_distortion", c, rn, R095, Mop, True, op, K4_7)
    if conn.plate is None:
        col = conn.true_column or conn.column
        tb, Fyb = col.face_thickness, col.Fy
        beoi = _beoi(conn, Bb, tb, Fyb)
        _, Zi, Zo = _effective_branch(col, Bb, beoi, tb)
        for key, Z, demand, bucket in (("branch_yielding_ip", Zi, Mip, ip),
                                       ("branch_yielding_op", Zo, Mop, op)):
            c = Calc(method, combo)
            c.step("b_{eoi}", r"\frac{10}{B/t}\,\frac{F_y t}{F_{yb} t_b}\,B_b \le B_b", beoi,
                   Kind.LENGTH, f"{SPEC} Eq. K1-1")
            Ze = c.step("Z_e", r"k\,\sum |d|\,A\ (\text{effective walls})", k * Z,
                        Kind.SECTION_MODULUS, K4)
            rn = c.step("M_n", "F_{yb} Z_e", Fyb * Ze, Kind.MOMENT, K4, F_yb=(Fyb, Kind.STRESS))
            add(key, c, rn, R095, demand, big, bucket)
    return out, min(ip) if ip else math.inf, min(op) if op else math.inf


def _interaction(Pr: float, Pc: float, Mi: float, Mci: float, Mo: float, Mco: float,
                 method: Method, combo: str) -> CheckResult:
    c = Calc(method, combo)
    clause = f"{SPEC} §K4, Eq. K4-9 (rectangular HSS)"
    v = c.step(r"\Sigma", r"\frac{P_r}{P_c} + \frac{M_{r,ip}}{M_{c,ip}} + "
               r"\frac{M_{r,op}}{M_{c,op}}", Pr / Pc + Mi / Mci + Mo / Mco, clause=clause,
               P_r=(Pr, Kind.FORCE), P_c=(Pc, Kind.FORCE), M_rip=(Mi, Kind.MOMENT),
               M_cip=(Mci, Kind.MOMENT), M_rop=(Mo, Kind.MOMENT), M_cop=(Mco, Kind.MOMENT))
    return c.result(f"{PREFIX}.chord_interaction", clause, v, 1.0, Kind.DIMENSIONLESS)


def _weld_points(conn: ColumnOnHSSBeam, face: _Face | None) -> list[tuple[float, float, float]]:
    """Weld outline of the column; welded directly to the tube, only b_eoi of the walls
    that cross the beam (§K5)."""
    col = conn.column
    pts = col.weld_points()
    if conn.plate is not None or face is None or col.is_round or col.is_w:
        return pts
    tb, Fyb = col.face_thickness, col.Fy
    beoi = _beoi(conn, face.Bb, tb, Fyb)
    gap = (face.Bb - beoi) / 2
    half = col.length / 2
    out = []
    for x, y, ds in pts:
        crosses = abs(abs(x) - half) < 1e-6
        if crosses and abs(y) < gap:
            continue
        out.append((x, y, ds))
    return out


def _column_weld(conn: ColumnOnHSSBeam, face: _Face, f: ColumnBaseForces, method: Method,
                 combo: str) -> CheckResult | None:
    w = conn.weld
    if w.kind != "fillet":
        return None
    pts = _weld_points(conn, face)
    L = sum(ds for _, _, ds in pts)
    Ix = sum(y * y * ds for _, y, ds in pts)
    Iy = sum(x * x * ds for x, _, ds in pts)
    J = Ix + Iy
    worst = 0.0
    for x, y, _ in pts:
        fn = f.N / L + f.Mx * y / Ix - f.My * x / Iy
        fn = max(fn, 0.0) if conn.milled else abs(fn)
        fx = f.Vx / L - f.T * y / J
        fy = f.Vy / L + f.T * x / J
        worst = max(worst, math.sqrt(fn * fn + fx * fx + fy * fy))
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-4 (elastic method)"
    if conn.plate is None:
        clause += f"; {K5}"
    d = c.step("f", r"\max\sqrt{\left(\frac{N}{L_w} + \frac{M_x y}{I_x} - \frac{M_y x}{I_y}"
               r"\right)^2 + f_x^2 + f_y^2}", worst, Kind.FORCE_PER_LENGTH, clause,
               L_w=(L, Kind.LENGTH))
    r = welds.fillet_weld_per_length(w.size, w.FEXX, d, method, 0.0, combo)
    return _tag(r.model_copy(update={"steps": tuple(c.steps) + r.steps, "clause": clause}),
                "column_weld")


def _plate_weld(conn: ColumnOnHSSBeam, f: ColumnBaseForces, method: Method,
                combo: str) -> CheckResult:
    """Plate to tube: fillets on the plate edges on the flat of the face; flare-bevel
    grooves on the corners where the plate reaches them (each point against its own
    strength per length)."""
    p, b = conn.plate, conn.beam
    assert p is not None
    flat = b.B - 4 * b.t
    reach = p.width > flat
    te_flare = hss.flare_bevel_throat(b.t)
    te_fil = p.weld_size / math.sqrt(2)
    y_long = b.B / 2 if reach else p.width / 2
    across = min(p.width, flat)
    pts: list[tuple[float, float, float, float]] = []  # x, y, ds, throat
    n = max(2, math.ceil(p.length / _CELL))
    for s in (-1, 1):
        for i in range(n):
            pts.append((-p.length / 2 + (i + 0.5) * p.length / n, s * y_long, p.length / n,
                        te_flare if reach else te_fil))
    m = max(2, math.ceil(across / _CELL))
    for s in (-1, 1):
        for j in range(m):
            pts.append((s * p.length / 2, -across / 2 + (j + 0.5) * across / m, across / m,
                        te_fil))
    L = sum(q[2] for q in pts)
    Ix = sum(q[1] ** 2 * q[2] for q in pts)
    Iy = sum(q[0] ** 2 * q[2] for q in pts)
    J = Ix + Iy
    worst, f_gov, te_gov = -1.0, 0.0, te_fil
    for x, y, _, te in pts:
        fn = f.N / L + f.Mx * y / Ix - f.My * x / Iy
        fx = f.Vx / L - f.T * y / J
        fy = f.Vy / L + f.T * x / J
        fr = math.sqrt(fn * fn + fx * fx + fy * fy)
        if fr / te > worst:
            worst, f_gov, te_gov = fr / te, fr, te
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-4; Table J2.2 (flare-bevel, R = 2t)"
    c.step("l_w", r"2 L_p + 2\min(B_p, B - 4t)", L, Kind.LENGTH, clause)
    d = c.step("f", r"\max \sqrt{f_n^2 + f_x^2 + f_y^2}", f_gov, Kind.FORCE_PER_LENGTH,
               clause, N=(f.N, Kind.FORCE), M_x=(f.Mx, Kind.MOMENT), M_y=(f.My, Kind.MOMENT))
    te = c.step("t_e", r"\frac{w}{\sqrt{2}}\ \text{or}\ \frac{5}{16}(2t)", te_gov, Kind.THICKNESS,
                clause)
    rn = c.step("R_n", "0.60 F_{EXX} t_e", 0.60 * p.FEXX * te, Kind.FORCE_PER_LENGTH, clause,
                F_EXX=(p.FEXX, Kind.STRESS))
    cap = c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause)
    return c.result(f"{PREFIX}.plate_weld", clause, d, cap, Kind.FORCE_PER_LENGTH)


def _plate_overhang(conn: ColumnOnHSSBeam, f: ColumnBaseForces, method: Method,
                    combo: str) -> CheckResult:
    """The part of the column outside the tube loads the plate as a cantilever from the
    sidewall (§J4.5); not applicable when the column is within the tube width."""
    plate, col = conn.plate, conn.column
    assert plate is not None
    cells = col.cells()
    A = sum(a for *_, a in cells)
    Ix = sum(y * y * a for _, y, a in cells)
    Iy = sum(x * x * a for x, _, a in cells)
    sigma = (max(-f.N, 0.0) / A + abs(f.Mx) * col.width / 2 / Ix
             + abs(f.My) * col.length / 2 / Iy)
    half = conn.beam.B / 2
    worst = 0.0
    for sign in (1, -1):
        out = [(sign * y - half, a) for _, y, a in cells if sign * y > half]
        worst = max(worst, sigma * sum(d * a for d, a in out))
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.5"
    c.step(r"\sigma_c", r"\frac{N_c}{A} + \frac{|M_x| y}{I_x} + \frac{|M_y| x}{I_y}", sigma,
           Kind.STRESS, clause)
    Mu = c.step("M_o", r"\sigma_c \sum A_o\,e_o", worst, Kind.MOMENT, clause,
                B=(conn.beam.B, Kind.LENGTH))
    bw = min(plate.length, col.length)
    Z = c.step("Z", r"\frac{b\,t_p^2}{4}", bw * plate.thickness ** 2 / 4, Kind.SECTION_MODULUS,
               clause, b=(bw, Kind.LENGTH), t_p=(plate.thickness, Kind.THICKNESS))
    rn = c.step("M_n", "F_y Z", plate.Fy * Z, Kind.MOMENT, clause)
    return c.result(f"{PREFIX}.plate_overhang", clause, Mu,
                    c.available(rn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT,
                    applicable=col.width > conn.beam.B + 1e-9)


def _bearing(conn: ColumnOnHSSBeam, f: ColumnBaseForces, method: Method,
             combo: str) -> CheckResult:
    col = conn.column
    A = sum(a for *_, a in col.cells())
    Fy = min(col.Fy, conn.plate.Fy if conn.plate else conn.beam.Fy)
    clause = f"{SPEC} §J1.4, §J7(a), Eq. J7-1"
    c = Calc(method, combo)
    rn = c.step("R_n", "1.8 F_y A_{pb}", 1.8 * Fy * A, Kind.FORCE, clause,
                A_pb=(A, Kind.AREA), F_y=(Fy, Kind.STRESS))
    return c.result(f"{PREFIX}.column_bearing", clause, max(-f.N, 0.0),
                    c.available(rn, R075, Kind.FORCE, clause), Kind.FORCE)


def _beam_section(conn: ColumnOnHSSBeam, f: ColumnBaseForces, bf: BeamForces, method: Method,
                  combo: str) -> CheckResult:
    b = conn.beam
    tube = tube_section(b.shape)
    Tb = f.Mx - b.H / 2 * f.Vy
    N = bf.N + math.copysign(abs(f.Vx) / 2, bf.N if bf.N else 1.0)
    r = section_interaction(tube, N, abs(f.Vy) / 2, abs(f.N) / 2, Tb,
                            abs(bf.M) + abs(f.My) / 2, 0.0, method, combo)
    c = Calc(method, combo)
    clause = f"{SPEC} §H1.1, §H3.2 (beam at the joint)"
    c.step("T_b", r"M_x - \frac{H}{2} V_y", Tb, Kind.MOMENT, clause, H=(b.H, Kind.LENGTH),
           V_y=(f.Vy, Kind.FORCE))
    c.step("M_r", r"|M_b| + \frac{|M_y|}{2}", abs(bf.M) + abs(f.My) / 2, Kind.MOMENT, clause)
    c.step("V_r", r"\frac{|N|}{2}", abs(f.N) / 2, Kind.FORCE, clause)
    return _tag(r.model_copy(update={"steps": tuple(c.steps) + r.steps, "clause": clause}),
                "hss_beam_section")


def check_column_on_hss_beam(conn: ColumnOnHSSBeam, forces: ColumnBaseForces, method: Method,
                             combo: str = "", beam: BeamForces | None = None
                             ) -> list[CheckResult]:
    """All load-dependent checks for one combination."""
    bf = beam or BeamForces()
    face = _face(conn, bf, method)
    f = _faying(conn, forces)
    out: list[CheckResult] = []
    w = _column_weld(conn, face, forces, method, combo)
    if w is not None:
        out.append(w)
    if conn.milled:
        out.append(_bearing(conn, forces, method, combo))
    if conn.plate is not None:
        out.append(_plate_weld(conn, f, method, combo))
        out.append(_plate_overhang(conn, forces, method, combo))
    axial, Pc = _axial_checks(conn, face, f, method, combo)
    moments, Mci, Mco = _moment_checks(conn, face, f, method, combo)
    out += axial + moments
    out.append(_interaction(abs(f.N), Pc, abs(f.My), Mci, abs(f.Mx), Mco, method, combo))
    out.append(_beam_section(conn, f, bf, method, combo))
    return out


def hss_beam_detailing_checks(conn: ColumnOnHSSBeam) -> list[CheckResult]:
    """Limits of applicability of Tables K3.2A and K4.2A (T-connection) and the end distance of
    §K1 (Eq. K1-7); the column on the face (direct weld)."""
    b = conn.beam
    Bb, Hb = conn.footprint()
    beta = Bb / b.B
    out: list[CheckResult] = []
    c = Calc(Method.LRFD)
    clause = f"{SPEC} §K1.3, Tables K3.2A and K4.2A"
    ksi52 = to_internal(52.0, "ksi", Kind.STRESS)
    items = [("B/t", b.B / b.t / 35), ("H/t", b.H / b.t / 35), (r"0.25/\beta", 0.25 / beta),
             (r"F_y/52\,ksi", b.Fy / ksi52), ("H/(2B)", b.H / (2 * b.B)),
             ("B/(2H)", b.B / (2 * b.H))]
    if not b.shape.grade.startswith("ASTM A500"):  # A500 Gr. C is accepted by the table
        items.append((r"F_y/(0.8F_u)", b.Fy / (0.8 * b.shape.material.Fu)))
    col = conn.column
    if conn.plate is None and not col.is_w and not col.is_round:
        items += [(r"0.5 B_b/H_b", 0.5 * Bb / Hb), (r"H_b/(2 B_b)", Hb / (2 * Bb)),
                  ("B_b/(35 t_b)", max(col.shape.bf, col.shape.d) / col.face_thickness / 35)]
    for sym, v in items:
        c.step(sym, "", v, clause=clause)
    out.append(c.result(f"{PREFIX}.hss_applicability", clause, max(v for _, v in items), 1.0,
                        Kind.DIMENSIONLESS))
    if b.end_distance is not None:
        c = Calc(Method.LRFD)
        clause = f"{SPEC} §K1, Eq. K1-7"
        need = c.step("l_{end}", r"\frac{H_b}{2} + B\sqrt{1 - \beta}",
                      Hb / 2 + hss.min_end_distance(b.B, beta), Kind.LENGTH, clause)
        out.append(c.result(f"{PREFIX}.hss_end_distance", clause, need, b.end_distance,
                            Kind.LENGTH))
    if conn.plate is None:
        c = Calc(Method.LRFD)
        need = c.step("b_c", "", col.width, Kind.LENGTH, "geometry")
        out.append(c.result(f"{PREFIX}.footprint_on_face", "geometry", need, b.B, Kind.LENGTH))
    return out


def check_column_on_hss_beam_envelope(
    conn: ColumnOnHSSBeam, cases: list[tuple[str, ColumnBaseForces, BeamForces | None]],
    method: Method,
) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus detailing."""
    best: dict[str, CheckResult] = {}
    for name, forces, bf in cases:
        for r in check_column_on_hss_beam(conn, forces, method, name, bf):
            if r.id not in best or (r.applicable and r.ratio > best[r.id].ratio):
                best[r.id] = r
    return list(best.values()) + hss_beam_detailing_checks(conn)

