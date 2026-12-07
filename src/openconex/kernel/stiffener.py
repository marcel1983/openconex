# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Stiffeners (ribs) between a member and an end plate or flange.

The stiffener is a plate welded to the face of the member (beam flange or HSS wall)
and to the plate that the member is welded to. It is detailed and checked as the
end-plate stiffener of AISC Design Guide 39 (DG39), so that it develops its own
strength and no force distribution is needed:

* thickness t_s ≥ t F_y / F_ys of the connected wall or web (DG39 Eq. 3-36);
* outstand slenderness h_st / t_s ≤ 0.56 √(E/F_ys) (DG39 Eq. 3-37);
* length along the member L_st ≥ h_st / tan 30° (DG39 Eq. 4-4);
* the weld to the plate develops the tensile yield strength F_ys t_s per unit length
  (normal to the weld, k_ds = 1.5) and the weld to the member its shear yield
  strength 0.60 F_ys t_s (LRFD; ASD F_ys t_s / 1.5 and 0.40 F_ys t_s), DG39 §3.7.5
  as in its Example 5.3-2;
* the wall of an HSS takes that shear on the two planes beside the weld
  (§J4.2(a) applied per unit length; program interpretation).

The plate between stiffeners is a panel supported on the member face and on the
stiffeners: :func:`panel_yield_parameter` gives its yield-line parameter Y for a
bolt (lowest of the mechanisms checked), used as the effective p/b' of the tee stub
of AISC Manual Part 9 (program interpretation, see ``connections/splice/hss.py``).

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openconex.core.checks import CheckResult
from openconex.core.materials import E_STEEL
from openconex.kernel.design import SPEC, WELD, Calc, Method, Resistance
from openconex.kernel.welds import directional_factor
from openconex.units import Kind

__all__ = ["DG39", "PanelSide", "panel_yield_parameter", "stiffener_length",
           "stiffener_slenderness", "stiffener_thickness", "stiffener_weld_to_member",
           "stiffener_weld_to_plate", "wall_shear"]

DG39 = "AISC Design Guide 39"
SHEAR_YIELD = Resistance(1.00, 1.50)
D, T, F_L = Kind.DIMENSIONLESS, Kind.THICKNESS, Kind.FORCE_PER_LENGTH


def stiffener_thickness(ts: float, Fys: float, t: float, Fy: float, method: Method,
                        combo: str = "", what: str = "t_w") -> CheckResult:
    """t_s ≥ t F_y / F_ys (``t`` and ``F_y`` of the web or wall the stiffener
    continues)."""
    clause = f"{DG39} §3.7.4, Eq. 3-36"
    c = Calc(method, combo)
    need = c.step("t_{s,min}", rf"{what} F_y / F_{{ys}}", t * Fy / Fys, T, clause,
                  **{what: (t, T)}, F_y=(Fy, Kind.STRESS), F_ys=(Fys, Kind.STRESS))
    return c.result("stiffener.thickness", clause, need, ts, T)


def stiffener_slenderness(hst: float, ts: float, Fys: float, method: Method,
                          combo: str = "") -> CheckResult:
    """h_st / t_s ≤ 0.56 √(E/F_ys)."""
    clause = f"{DG39} §3.7.4, Eq. 3-37"
    c = Calc(method, combo)
    lam = c.step(r"h_{st}/t_s", "", hst / ts if ts > 0 else math.inf, D, clause,
                 h_st=(hst, Kind.LENGTH), t_s=(ts, T))
    lim = c.step(r"0.56\sqrt{E/F_{ys}}", "", 0.56 * math.sqrt(E_STEEL / Fys), D, clause)
    return c.result("stiffener.slenderness", clause, lam, lim, D)


def stiffener_length(hst: float, Lst: float, method: Method, combo: str = ""
                     ) -> CheckResult:
    """L_st ≥ h_st / tan 30°."""
    clause = f"{DG39} §4.2.5, Eq. 4-4"
    c = Calc(method, combo)
    need = c.step("L_{st,min}", r"h_{st}/\tan 30^\circ", hst / math.tan(math.radians(30)),
                  Kind.LENGTH, clause, h_st=(hst, Kind.LENGTH))
    return c.result("stiffener.length", clause, need, Lst, Kind.LENGTH)


def _fillet_pair(c: Calc, w: float, FEXX: float, theta: float, clause: str) -> float:
    kds = c.step("k_{ds}", r"1.0 + 0.50\sin^{1.5}\theta", directional_factor(theta),
                 clause=f"{SPEC} Eq. J2-5")
    rn = c.step("R_n", r"2 \times 0.60 F_{EXX} k_{ds} \frac{w}{\sqrt{2}}",
                2 * 0.60 * FEXX * kds * w / math.sqrt(2), F_L, clause,
                F_EXX=(FEXX, Kind.STRESS), w=(w, T))
    return c.available(rn, WELD, F_L, clause)


def stiffener_weld_to_plate(ts: float, Fys: float, w: float, FEXX: float, method: Method,
                            combo: str = "") -> CheckResult:
    """Two fillets of size ``w`` develop the tensile yield strength of the stiffener:
    F_ys t_s (LRFD) or F_ys t_s / 1.5 (ASD) per unit length, k_ds = 1.5."""
    clause = f"{DG39} §3.7.5; {SPEC} §J2.4"
    c = Calc(method, combo)
    if method is Method.LRFD:
        need = c.step("T_u", r"F_{ys} t_s", Fys * ts, F_L, clause, F_ys=(Fys, Kind.STRESS),
                      t_s=(ts, T))
    else:
        need = c.step("T_a", r"F_{ys} t_s / 1.50", Fys * ts / 1.5, F_L, clause,
                      F_ys=(Fys, Kind.STRESS), t_s=(ts, T))
    cap = _fillet_pair(c, w, FEXX, 90.0, clause)
    return c.result("stiffener.weld_plate", clause, need, cap, F_L)


def stiffener_weld_to_member(ts: float, Fys: float, w: float, FEXX: float, method: Method,
                             combo: str = "") -> CheckResult:
    """Two fillets of size ``w`` develop the shear yield strength of the stiffener:
    0.60 F_ys t_s (LRFD) or 0.40 F_ys t_s (ASD) per unit length, k_ds = 1.0."""
    clause = f"{DG39} §3.7.5; {SPEC} §J2.4"
    c = Calc(method, combo)
    k = 0.60 if method is Method.LRFD else 0.40
    need = c.step("V_u" if method is Method.LRFD else "V_a", rf"{k:.2f} F_{{ys}} t_s",
                  k * Fys * ts, F_L, clause, F_ys=(Fys, Kind.STRESS), t_s=(ts, T))
    cap = _fillet_pair(c, w, FEXX, 0.0, clause)
    return c.result("stiffener.weld_member", clause, need, cap, F_L)


def wall_shear(ts: float, Fys: float, t: float, Fy: float, method: Method, combo: str = ""
               ) -> CheckResult:
    """The HSS wall takes the shear yield strength of the stiffener on the two planes
    beside its weld: 0.60 F_ys t_s (LRFD) against φ 0.60 F_y t × 2 (φ = 1.00)."""
    clause = f"{SPEC} §J4.2(a) (per unit length, two planes)"
    c = Calc(method, combo)
    k = 0.60 if method is Method.LRFD else 0.40
    need = c.step("V_u" if method is Method.LRFD else "V_a", rf"{k:.2f} F_{{ys}} t_s",
                  k * Fys * ts, F_L, clause, F_ys=(Fys, Kind.STRESS), t_s=(ts, T))
    rn = c.step("R_n", r"2 \times 0.60 F_y t", 2 * 0.60 * Fy * t, F_L, clause,
                F_y=(Fy, Kind.STRESS), t=(t, T))
    cap = c.available(rn, SHEAR_YIELD, F_L, clause)
    return c.result("stiffener.wall_shear", clause, need, cap, F_L)


@dataclass(frozen=True)
class PanelSide:
    """One side of the panel of a bolt, along the bolt line: ``distance`` from the
    bolt centre to the face of a stiffener (``rib``) or, without a stiffener, to the
    line of symmetry with the next bolt or to the edge of the plate."""

    distance: float
    rib: bool


def panel_yield_parameter(b: float, h: float, left: PanelSide, right: PanelSide
                          ) -> tuple[float, str]:
    """Yield-line parameter Y of the plate around one bolt (P_n = m_p Y, m_p = F t²/4).

    ``b`` is the distance from the member face to the bolt (b' of the tee stub), ``h``
    the outstand of the plate from the member face to its free edge. The plate is
    fixed along the member face and along the stiffeners, which reach the free edge.
    The mechanisms (upper bounds, the lowest governs):

    * ``tee``: no stiffener on either side, the strip of width c_1 + c_2 turns about
      the member face: Y = (c_1 + c_2)/b (Manual Part 9 tee stub without prying);
    * ``ribs``: stiffeners on both sides; the panel splits into the triangle on the
      face and the two parts on the stiffeners, which meet along the line from the
      bolt to the free edge: Y = 2(c_1 + c_2)/b + 2h(1/c_1 + 1/c_2);
    * ``one rib``: a stiffener on one side (c_1); the part on the stiffener and the
      rest of the strip, turning about the face, meet on the line from the corner of
      the stiffener through the bolt, which ends at x_e = min(h, b(c_1 + c_2)/c_1):
      Y = (h + x_e)/c_1 + (c_1 + c_2 + x_e c_1/b)/b;
    * ``fan``: the circular fan about the bolt, radius r = min(b, c_i at the
      stiffeners) with the hogging circle cut by the free edge at a = h - b:
      Y = 2π + (2π - 2 arccos(a/r)) for r > a, else 4π. Only with a stiffener.

    Returns (Y, name of the governing mechanism)."""
    if b <= 0 or h <= b:
        raise ValueError("panel: needs 0 < b < h")
    c1, c2 = left.distance, right.distance
    if not (left.rib or right.rib):
        return (c1 + c2) / b, "tee"
    options: list[tuple[float, str]] = []
    if left.rib and right.rib:
        options.append((2 * (c1 + c2) / b + 2 * h * (1 / c1 + 1 / c2), "ribs"))
    else:
        cr, cf = (c1, c2) if left.rib else (c2, c1)
        # the line from the stiffener corner through the bolt meets the free edge, or
        # the far side of the strip first
        x_end = min(h, b * (cr + cf) / cr)
        options.append(((h + x_end) / cr + (cr + cf + x_end * cr / b) / b, "one rib"))
    r = min([b] + [s.distance for s in (left, right) if s.rib])
    a = h - b
    fan = 4 * math.pi if r <= a else 2 * math.pi + 2 * math.pi - 2 * math.acos(a / r)
    options.append((fan, "fan"))
    return min(options)
