# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Plates and concentrated forces on rectangular HSS walls, AISC 360-22 Chapter K.

AISC 360-22 §K2.3 sends concentrated forces on rectangular HSS to the limit
states of Chapter J, with the parameters of §K1:

* effective widths of a transverse element for local yielding, B_e (Eq. K1-1),
  and of the HSS face for punching, B_ep (Eq. K1-2), used with §J4.1 and §J4.2;
* the chord-stress interaction parameter Q_f (§K1.3, Eqs. K1-3, K1-4, K1-6);
* local yielding and crippling of the two sidewalls under a load spread over
  the full HSS width (β = 1), written as §J10.2 and §J10.3 with t_w = t,
  t_f = t and d = H - 3t (the flat depth), and buckling of the sidewalls under
  equal and opposite loads (§J10.5); with Q_f from §K1.3;
* plastification of the loaded face. 360-22 no longer gives an equation for
  plates on rectangular HSS (§J3.13 asks for "rational analysis" when fasteners
  in tension load an HSS wall). The yield-line solution for T-connections of
  360-10 (Eq. K2-13), used in AISC Design Guide 24 (Examples 3.2 and 3.3) for
  bolts and studs in tension on an HSS wall, is used here.

``B`` is the width of the loaded face, ``H`` the depth of the sidewalls in the
direction of the load and ``t`` the design wall thickness.
"""

from __future__ import annotations

import math

from openconex.core.checks import CheckResult
from openconex.core.materials import E_STEEL
from openconex.kernel.design import SPEC, Calc, Method, Resistance
from openconex.units import Kind

__all__ = [
    "chord_utilization",
    "effective_width_punching",
    "effective_width_yielding",
    "flare_bevel_throat",
    "min_end_distance",
    "qf_longitudinal",
    "qf_transverse",
    "sidewall_buckling",
    "sidewall_crippling",
    "sidewall_local_yielding",
    "transverse_element_yielding",
    "wall_plastification",
    "wall_punching",
]

YIELD_TENSION = Resistance(0.90, 1.67)
SHEAR_YIELD = Resistance(1.00, 1.50)
J10_100 = Resistance(1.00, 1.50)
J10_075 = Resistance(0.75, 2.00)
J10_090 = Resistance(0.90, 1.67)
PLASTIFICATION = Resistance(1.00, 1.50)
DG24 = "AISC Design Guide 24, §3.2"
RATIONAL = f"{SPEC} §J3.13 (rational analysis): 360-10 Eq. K2-13, {DG24}"


def chord_utilization(P: float, M: float, A: float, S: float, Fy: float,
                      method: Method) -> float:
    """U = |P/(Fc A)| + |M/(Fc S)| ≤ 1.0 (Eq. K1-6); Fc = Fy (LRFD), 0.60 Fy (ASD)."""
    fc = Fy if method is Method.LRFD else 0.60 * Fy
    return min(abs(P) / (fc * A) + abs(M) / (fc * S), 1.0)


def qf_transverse(U: float, beta: float, compression: bool) -> float:
    """Q_f for T-, Y-, cross- and transverse plate connections (§K1.3(a), Eq. K1-4).

    1.0 when the connecting face is in tension; otherwise 1.3 - 0.4 U/β,
    between 0.4 and 1.0.
    """
    if not compression:
        return 1.0
    return min(max(1.3 - 0.4 * U / beta, 0.4), 1.0)


def qf_longitudinal(U: float, compression: bool) -> float:
    """Q_f for longitudinal plate connections (§K1.3(c)(3), Eq. K1-3)."""
    if not compression:
        return 1.0
    return min(1.0 - 0.3 * U * (1.0 + U), 1.0)


def effective_width_yielding(B: float, t: float, Fy: float, Bb: float, tb: float,
                             Fyb: float) -> float:
    """B_e = (10/(B/t)) (Fy t / (Fyb tb)) Bb ≤ Bb (Eq. K1-1)."""
    return min(10.0 / (B / t) * (Fy * t) / (Fyb * tb) * Bb, Bb)


def effective_width_punching(B: float, t: float, Bb: float) -> float:
    """B_ep = (10/(B/t)) Bb ≤ Bb (Eq. K1-2)."""
    return min(10.0 / (B / t) * Bb, Bb)


def min_end_distance(B: float, beta: float) -> float:
    """l_end ≥ B √(1 - β) for β ≤ 0.85 (Eq. K1-7); no requirement above."""
    return B * math.sqrt(1.0 - beta) if beta <= 0.85 else 0.0


def flare_bevel_throat(t: float, process: str = "SMAW") -> float:
    """Effective throat of a flare-bevel-groove weld on an HSS corner (Table J2.2).

    R = 2t (permitted for HSS); 5/16 R for SMAW, FCAW-S and SAW, 5/8 R for
    GMAW and FCAW-G.
    """
    R = 2.0 * t
    return (5.0 / 8.0 if process.upper() in ("GMAW", "FCAW-G") else 5.0 / 16.0) * R


def transverse_element_yielding(B: float, t: float, Fy: float, Bb: float, tb: float,
                                Fyb: float, demand: float, method: Method,
                                combo: str = "") -> CheckResult:
    """Local yielding of a transverse plate due to uneven load: Rn = Fyb tb B_e.

    Effective width from Eq. K1-1 with the tensile yielding of §J4.1(a).
    """
    clause = f"{SPEC} §K1.2a, Eq. K1-1; §J4.1(a)"
    c = Calc(method, combo)
    be = c.step("B_e", r"\frac{10}{B/t}\,\frac{F_y t}{F_{yb} t_b}\,B_b \le B_b",
                effective_width_yielding(B, t, Fy, Bb, tb, Fyb), Kind.LENGTH,
                f"{SPEC} Eq. K1-1", B=(B, Kind.LENGTH), t=(t, Kind.THICKNESS),
                B_b=(Bb, Kind.LENGTH), t_b=(tb, Kind.THICKNESS))
    rn = c.step("R_n", "F_{yb} t_b B_e", Fyb * tb * be, Kind.FORCE, clause,
                F_yb=(Fyb, Kind.STRESS))
    return c.result("hss.transverse_yielding", clause, demand,
                    c.available(rn, YIELD_TENSION, Kind.FORCE, clause), Kind.FORCE)


def wall_punching(B: float, t: float, Fy: float, Bb: float, tb: float, demand: float,
                  method: Method, combo: str = "") -> CheckResult:
    """Shear yielding (punching) of the HSS face: Rn = 0.6 Fy t (2 tb + 2 B_ep).

    §J4.2(a) on the effective perimeter of Eq. K1-2; applies when
    0.85 B ≤ Bb ≤ B - 2t (outside that range the check is not applicable).
    """
    clause = f"{SPEC} §K1.2a, Eq. K1-2; §J4.2(a)"
    c = Calc(method, combo)
    applicable = 0.85 * B <= Bb <= B - 2 * t
    bep = c.step("B_{ep}", r"\frac{10}{B/t}\,B_b \le B_b", effective_width_punching(B, t, Bb),
                 Kind.LENGTH, f"{SPEC} Eq. K1-2", B=(B, Kind.LENGTH), t=(t, Kind.THICKNESS),
                 B_b=(Bb, Kind.LENGTH))
    rn = c.step("R_n", "0.6 F_y t (2 t_b + 2 B_{ep})", 0.6 * Fy * t * (2 * tb + 2 * bep),
                Kind.FORCE, clause, F_y=(Fy, Kind.STRESS), t_b=(tb, Kind.THICKNESS))
    return c.result("hss.punching", clause, demand,
                    c.available(rn, SHEAR_YIELD, Kind.FORCE, clause), Kind.FORCE,
                    applicable=applicable)


def sidewall_local_yielding(t: float, Fy: float, lb: float, demand: float, method: Method,
                            k: float | None = None, near_end: bool = False,
                            combo: str = "") -> CheckResult:
    """Local yielding of both sidewalls: Rn = 2 Fy t (5k + lb) (§J10.2 with β = 1).

    ``k`` is the outside corner radius, 1.5 t when unknown (DG24 Example 8.3).
    Within one HSS depth of the member end: 2 Fy t (2.5k + lb) (Eq. J10-3).
    """
    k = 1.5 * t if k is None else k
    c = Calc(method, combo)
    if near_end:
        clause = f"{SPEC} §K2.3, §J10.2, Eq. J10-3"
        rn = c.step("R_n", "2 F_y t (2.5k + l_b)", 2 * Fy * t * (2.5 * k + lb), Kind.FORCE,
                    clause, F_y=(Fy, Kind.STRESS), t=(t, Kind.THICKNESS), k=(k, Kind.LENGTH),
                    l_b=(lb, Kind.LENGTH))
    else:
        clause = f"{SPEC} §K2.3, §J10.2, Eq. J10-2"
        rn = c.step("R_n", "2 F_y t (5k + l_b)", 2 * Fy * t * (5 * k + lb), Kind.FORCE,
                    clause, F_y=(Fy, Kind.STRESS), t=(t, Kind.THICKNESS), k=(k, Kind.LENGTH),
                    l_b=(lb, Kind.LENGTH))
    return c.result("hss.sidewall_yielding", clause, demand,
                    c.available(rn, J10_100, Kind.FORCE, clause), Kind.FORCE)


def sidewall_crippling(t: float, H: float, Fy: float, lb: float, Qf: float, demand: float,
                       method: Method, combo: str = "") -> CheckResult:
    """Crippling of both sidewalls under a compressive load (T-connection, β = 1).

    §J10.3 (Eq. J10-4) for two walls with t_w = t_f = t and d = H - 3t:
    Rn = 1.6 t² [1 + 3 lb/(H - 3t)] √(E Fy) Q_f.
    """
    clause = f"{SPEC} §K2.3, §J10.3, Eq. J10-4; §K1.3"
    c = Calc(method, combo)
    h = c.step("h", "H - 3t", H - 3 * t, Kind.LENGTH, clause, H=(H, Kind.LENGTH),
               t=(t, Kind.THICKNESS))
    rn = c.step("R_n", r"1.6 t^2 \left[1 + \frac{3 l_b}{h}\right]\sqrt{E F_y}\,Q_f",
                1.6 * t * t * (1 + 3 * lb / h) * math.sqrt(E_STEEL * Fy) * Qf, Kind.FORCE,
                clause, l_b=(lb, Kind.LENGTH), F_y=(Fy, Kind.STRESS), Q_f=(Qf, Kind.DIMENSIONLESS))
    return c.result("hss.sidewall_crippling", clause, demand,
                    c.available(rn, J10_075, Kind.FORCE, clause), Kind.FORCE)


def sidewall_buckling(t: float, H: float, Fy: float, Qf: float, demand: float,
                      method: Method, combo: str = "") -> CheckResult:
    """Buckling of both sidewalls under equal and opposite loads (cross-connection).

    §J10.5 (Eq. J10-8) for two walls with h = H - 3t: Rn = 48 t³ √(E Fy) Q_f / (H - 3t).
    """
    clause = f"{SPEC} §K2.3, §J10.5, Eq. J10-8; §K1.3"
    c = Calc(method, combo)
    h = c.step("h", "H - 3t", H - 3 * t, Kind.LENGTH, clause, H=(H, Kind.LENGTH),
               t=(t, Kind.THICKNESS))
    rn = c.step("R_n", r"\frac{48 t^3}{h}\sqrt{E F_y}\,Q_f",
                48 * t ** 3 / h * math.sqrt(E_STEEL * Fy) * Qf, Kind.FORCE, clause,
                F_y=(Fy, Kind.STRESS), Q_f=(Qf, Kind.DIMENSIONLESS))
    return c.result("hss.sidewall_buckling", clause, demand,
                    c.available(rn, J10_090, Kind.FORCE, clause), Kind.FORCE)


def wall_plastification(B: float, t: float, Fy: float, Bb: float, Hb: float, Qf: float,
                        demand: float, method: Method, combo: str = "") -> CheckResult:
    """Yield-line strength of the loaded HSS face (rational analysis).

    Rn = Fy t² [2η/(1 - β) + 4/√(1 - β)] Q_f with β = Bb/B ≤ 0.85 and
    η = Hb/B: the T-connection solution of 360-10 Eq. K2-13 that DG24
    (Examples 3.2 and 3.3) applies to fasteners in tension on an HSS wall.
    ``Bb`` is the footprint across the face and ``Hb`` along the HSS axis.
    For β > 0.85 the check is not applicable (the sidewall checks govern).
    """
    c = Calc(method, combo)
    beta = c.step(r"\beta", "B_b/B", Bb / B, clause=RATIONAL, B_b=(Bb, Kind.LENGTH),
                  B=(B, Kind.LENGTH))
    eta = c.step(r"\eta", "H_b/B", Hb / B, clause=RATIONAL, H_b=(Hb, Kind.LENGTH))
    applicable = beta <= 0.85
    b = min(beta, 0.85)
    rn = c.step("R_n",
                r"F_y t^2 \left[\frac{2\eta}{1-\beta} + \frac{4}{\sqrt{1-\beta}}\right] Q_f",
                Fy * t * t * (2 * eta / (1 - b) + 4 / math.sqrt(1 - b)) * Qf, Kind.FORCE,
                RATIONAL, F_y=(Fy, Kind.STRESS), t=(t, Kind.THICKNESS),
                Q_f=(Qf, Kind.DIMENSIONLESS))
    return c.result("hss.wall_plastification", RATIONAL, demand,
                    c.available(rn, PLASTIFICATION, Kind.FORCE, RATIONAL), Kind.FORCE,
                    applicable=applicable)
