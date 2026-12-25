# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Cast-in anchors in concrete, ACI 318-19 Chapter 17.

ACI 318 is a strength design method: the checks accept LRFD (factored)
demands only. The empirical equations of ACI 318 are written in psi and inches; they are
evaluated in those units and converted back, so results do not depend on the
unit system of the user. Inputs and outputs are in internal units (N, mm, MPa).

Headed studs welded to a plate (``stud=True``, ``welded=True``) differ from threaded rods:
the whole shank area resists (no threads), the steel shear strength has no 0.6 factor
(§17.7.1.2a) and the basic breakout strength in shear may use the coefficient 8 (§17.7.2.2.2).

Groups are rectangular: ``span_x`` and ``span_y`` are the distances between
the outermost anchors, and ``edges`` gives the distance from those anchors to
each concrete edge (left, right, bottom, top); ``None`` means no edge.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openconex.core.checks import CheckResult
from openconex.kernel.design import Calc, Method, Resistance
from openconex.units import Kind, from_internal, to_internal

__all__ = [
    "SEISMIC_FACTOR",
    "Edges",
    "HookedBarDevelopment",
    "StraightBarDevelopment",
    "anchor_reinforcement",
    "anchor_reinforcement_design",
    "breakout_shear",
    "breakout_tension",
    "futa",
    "heavy_hex_bearing_area",
    "hooked_bar_ldh",
    "projected_area_tension",
    "pryout",
    "pullout",
    "pullout_hook",
    "shank_area",
    "shear_lug_bearing",
    "shear_lug_bearing_depth",
    "shear_lug_breakout",
    "shear_reinforcement",
    "side_face_blowout",
    "steel_shear",
    "steel_tension",
    "straight_bar_ld",
    "tensile_stress_area",
    "tension_shear_interaction",
    "threads_per_inch",
]

ACI = "ACI 318-19"
SEISMIC_FACTOR = 0.75
"""Reduction of concrete-governed tension strength in SDC C-F (§17.10.5.4)."""
FC_MAX_PSI = 10_000.0
"""Largest f'c used in the Chapter 17 calculations of cast-in anchors (§17.3.1)."""

# φ factors, ACI 318-19 Table 17.5.3 (cast-in anchors, ductile steel).
STEEL_TENSION = Resistance(0.75, 2.0)
STEEL_SHEAR = Resistance(0.65, 2.0)
CONCRETE_B = Resistance(0.70, 2.0)  # Condition B: no supplementary reinforcement
CONCRETE_A = Resistance(0.75, 2.0)  # Condition A: supplementary reinforcement
PULLOUT = Resistance(0.70, 2.0)
SHEAR_LUG = Resistance(0.65, 2.0)
ANCHOR_REINFORCEMENT = Resistance(0.75, 2.0)

# UNC threads per inch by nominal diameter [in.].
_TPI = {0.5: 13, 0.625: 11, 0.75: 10, 0.875: 9, 1.0: 8, 1.125: 7, 1.25: 7, 1.375: 6, 1.5: 6,
        1.75: 5, 2.0: 4.5, 2.25: 4.5, 2.5: 4, 2.75: 4, 3.0: 4, 3.25: 4, 3.5: 4, 3.75: 4, 4.0: 4}


def _in(v: float) -> float:
    return from_internal(v, Kind.LENGTH, "in")


def _psi(v: float) -> float:
    """f'c in psi, limited to 10,000 psi for cast-in anchors (ACI 318-19 §17.3.1)."""
    return min(from_internal(v, Kind.STRESS, "psi"), FC_MAX_PSI)


def _fc(v: float) -> float:
    """f'c in internal units, limited to 10,000 psi (ACI 318-19 §17.3.1)."""
    return min(v, to_internal(FC_MAX_PSI, "psi", Kind.STRESS))


def _lbf(v: float) -> float:
    return to_internal(v, "lbf", Kind.FORCE)


def _require_lrfd(method: Method) -> None:
    if method is not Method.LRFD:
        raise ValueError("ACI 318 Chapter 17 is a strength design method: use LRFD loads")


def threads_per_inch(d: float) -> float:
    d_in = round(_in(d), 4)
    if d_in not in _TPI:
        raise ValueError(f"no UNC thread data for a {d_in} in. rod")
    return _TPI[d_in]


def tensile_stress_area(d: float) -> float:
    """Ase = π/4 (d - 0.9743/nt)² [mm²] (ASME B1.1)."""
    d_in = _in(d)
    a = math.pi / 4 * (d_in - 0.9743 / threads_per_inch(d)) ** 2
    return to_internal(a, "in**2", Kind.AREA)


def shank_area(d: float) -> float:
    """Ase = π d²/4 of a headed stud, which has no threads [mm²]."""
    return math.pi / 4 * d * d


def heavy_hex_bearing_area(d: float) -> float:
    """Net bearing area of a heavy hex nut, hexagon (F = 1.5d + 1/8 in.) minus rod [mm²]."""
    d_in = _in(d)
    f = 1.5 * d_in + 0.125
    return to_internal(math.sqrt(3) / 2 * f * f - math.pi * d_in**2 / 4, "in**2", Kind.AREA)


def futa(Fu: float, Fy: float) -> float:
    """futa ≤ min(1.9 fya, 125 ksi) (§17.6.1.2)."""
    return min(Fu, 1.9 * Fy, to_internal(125, "ksi", Kind.STRESS))


@dataclass(frozen=True)
class Edges:
    """Distances from the outermost anchors to the concrete edges [mm]; None = far."""

    left: float | None = None
    right: float | None = None
    bottom: float | None = None
    top: float | None = None

    def values(self) -> list[float]:
        return [c for c in (self.left, self.right, self.bottom, self.top) if c is not None]


NO_EDGES = Edges()


def _effective_hef(hef: float, edges: Edges, span_x: float, span_y: float) -> float:
    """hef' when three or more edges are within 1.5 hef (§17.6.2.1.2)."""
    near = [c for c in edges.values() if c < 1.5 * hef]
    if len(near) >= 3:
        return min(hef, max(max(near) / 1.5, max(span_x, span_y) / 3))
    return hef


def projected_area_tension(hef: float, span_x: float, span_y: float,
                           edges: Edges = NO_EDGES) -> float:
    """A_Nc of a rectangular anchor group (§17.6.2.1.1)."""
    r = 1.5 * hef

    def side(c: float | None) -> float:
        return r if c is None else min(c, r)

    return ((span_x + side(edges.left) + side(edges.right))
            * (span_y + side(edges.bottom) + side(edges.top)))


def _ase(c: Calc, symbol: str, d: float, stud: bool, clause: str) -> float:
    if stud:
        return c.step(symbol, r"\frac{\pi}{4} d_a^2", shank_area(d), Kind.AREA, clause)
    return c.step(symbol, r"\frac{\pi}{4}\left(d_a - \frac{0.9743}{n_t}\right)^2",
                  tensile_stress_area(d), Kind.AREA, clause)


def steel_tension(d: float, Fu: float, Fy: float, demand: float, method: Method,
                  combo: str = "", stud: bool = False) -> CheckResult:
    """Nsa = Ase,N futa of one anchor (§17.6.1, Eq. 17.6.1.2); ``stud``: headed stud."""
    clause = f"{ACI} §17.6.1.2"
    _require_lrfd(method)
    c = Calc(method, combo)
    ase = _ase(c, "A_{se,N}", d, stud, clause)
    fu = c.step("f_{uta}", r"\min(f_{uta}, 1.9 f_{ya}, 125\ ksi)", futa(Fu, Fy), Kind.STRESS,
                clause)
    rn = c.step("N_{sa}", "A_{se,N} f_{uta}", ase * fu, Kind.FORCE, clause)
    cap = c.available(rn, STEEL_TENSION, Kind.FORCE, clause, "N_{sa}")
    return c.result("anchor.steel_tension", clause, demand, cap, Kind.FORCE)


def breakout_tension(hef: float, fc: float, demand: float, method: Method, span_x: float = 0.0,
                     span_y: float = 0.0, edges: Edges = NO_EDGES, eccentricity: float = 0.0,
                     cracked: bool = True, lightweight: float = 1.0,
                     supplementary: bool = False, seismic: bool = False,
                     combo: str = "", anchors: int | None = None,
                     eccentricity_y: float = 0.0, area: float | None = None) -> CheckResult:
    """Concrete breakout of a cast-in anchor group in tension (§17.6.2).

    ``eccentricity_y`` is the eccentricity about the other axis; ψec,N is then the product
    of both factors (§17.6.2.3.2). ``area`` replaces A_Nc for a group that is not a full
    rectangle.

    ``anchors`` is the number of anchors in the group; with it, A_Nc is limited
    to n A_Nco (§17.6.2.1.1), which governs when the anchors are more than
    3 h_ef apart.
    """
    clause = f"{ACI} §17.6.2"
    _require_lrfd(method)
    c = Calc(method, combo)
    h = c.step("h_{ef}", "h_{ef}' (17.6.2.1.2)", _effective_hef(hef, edges, span_x, span_y),
               Kind.LENGTH, clause)
    anc = c.step("A_{Nc}", r"(s_x + 2c)(s_y + 2c),\ c \le 1.5h_{ef}",
                 projected_area_tension(h, span_x, span_y, edges) if area is None else area,
                 Kind.AREA,
                 f"{ACI} §17.6.2.1.1")
    anco = c.step("A_{Nco}", "9 h_{ef}^2", 9 * h * h, Kind.AREA, f"{ACI} Eq. 17.6.2.1.4")
    if anchors is not None and anc > anchors * anco:
        anc = c.step("A_{Nc}", r"n A_{Nco}", anchors * anco, Kind.AREA, f"{ACI} §17.6.2.1.1",
                     n=(anchors, Kind.DIMENSIONLESS))
    h_in, fc_psi = _in(h), _psi(fc)
    if 11 <= h_in <= 25:
        nb = 16 * lightweight * math.sqrt(fc_psi) * h_in ** (5 / 3)
        expr, eq = r"16 \lambda_a \sqrt{f'_c} h_{ef}^{5/3}", "17.6.2.2.3"
    else:
        nb = 24 * lightweight * math.sqrt(fc_psi) * h_in**1.5
        expr, eq = r"24 \lambda_a \sqrt{f'_c} h_{ef}^{1.5}", "17.6.2.2.1"
    nb = c.step("N_b", expr, _lbf(nb), Kind.FORCE, f"{ACI} Eq. {eq}")
    psi_ec = c.step(r"\psi_{ec,N}", r"\frac{1}{1 + e'_N/(1.5h_{ef})}",
                    1 / (1 + eccentricity / (1.5 * h)), clause=f"{ACI} §17.6.2.3")
    if eccentricity_y:
        psi_ec = c.step(r"\psi_{ec,N}", r"\psi_{ec,N,x}\ \psi_{ec,N,y}",
                        psi_ec / (1 + eccentricity_y / (1.5 * h)),
                        clause=f"{ACI} §17.6.2.3.2")
    ca_min = min(edges.values(), default=math.inf)
    psi_ed = c.step(r"\psi_{ed,N}", r"0.7 + 0.3\frac{c_{a,min}}{1.5h_{ef}} \le 1",
                    1.0 if ca_min >= 1.5 * h else 0.7 + 0.3 * ca_min / (1.5 * h),
                    clause=f"{ACI} §17.6.2.4")
    psi_c = c.step(r"\psi_{c,N}", "1.0 cracked / 1.25 uncracked", 1.0 if cracked else 1.25,
                   clause=f"{ACI} §17.6.2.5")
    rn = c.step("N_{cbg}", r"\frac{A_{Nc}}{A_{Nco}}\psi_{ec,N}\psi_{ed,N}\psi_{c,N}\psi_{cp,N}N_b",
                anc / anco * psi_ec * psi_ed * psi_c * nb, Kind.FORCE, f"{ACI} Eq. 17.6.2.1b")
    if seismic:
        rn = c.step("N_{cbg}", "0.75 N_{cbg}", SEISMIC_FACTOR * rn, Kind.FORCE,
                    f"{ACI} §17.10.5.4")
    cap = c.available(rn, CONCRETE_A if supplementary else CONCRETE_B, Kind.FORCE, clause,
                      "N_{cbg}")
    return c.result("anchor.concrete_breakout_tension", clause, demand, cap, Kind.FORCE)


def pullout(bearing_area: float, fc: float, demand: float, method: Method,
            cracked: bool = True, seismic: bool = False, combo: str = "") -> CheckResult:
    """Pullout of a headed anchor or nut, Np = 8 Abrg f'c (§17.6.3.2.2a), one anchor."""
    clause = f"{ACI} §17.6.3"
    _require_lrfd(method)
    c = Calc(method, combo)
    np_ = c.step("N_p", "8 A_{brg} f'_c", 8 * bearing_area * _fc(fc), Kind.FORCE,
                 f"{ACI} Eq. 17.6.3.2.2a", A_brg=(bearing_area, Kind.AREA))
    psi = 1.0 if cracked else 1.4
    rn = c.step("N_{pn}", r"\psi_{c,P} N_p", psi * np_, Kind.FORCE, f"{ACI} Eq. 17.6.3.1")
    if seismic:
        rn = c.step("N_{pn}", "0.75 N_{pn}", SEISMIC_FACTOR * rn, Kind.FORCE, f"{ACI} §17.10.5.4")
    cap = c.available(rn, PULLOUT, Kind.FORCE, clause, "N_{pn}")
    return c.result("anchor.pullout", clause, demand, cap, Kind.FORCE)


def pullout_hook(d: float, eh: float, fc: float, demand: float, method: Method,
                 cracked: bool = True, combo: str = "") -> CheckResult:
    """Pullout of a hooked anchor, Np = 0.9 f'c eh da with 3da ≤ eh ≤ 4.5da (§17.6.3.2.2b)."""
    clause = f"{ACI} §17.6.3"
    _require_lrfd(method)
    c = Calc(method, combo)
    eh_eff = c.step("e_h", r"3d_a \le e_h \le 4.5d_a", min(max(eh, 3 * d), 4.5 * d), Kind.LENGTH)
    if eh < 3 * d:
        eh_eff = 0.0  # hook too short: no pullout strength
    np_ = c.step("N_p", "0.9 f'_c e_h d_a", 0.9 * _fc(fc) * eh_eff * d, Kind.FORCE,
                 f"{ACI} Eq. 17.6.3.2.2b")
    rn = c.step("N_{pn}", r"\psi_{c,P} N_p", (1.0 if cracked else 1.4) * np_, Kind.FORCE)
    cap = c.available(rn, PULLOUT, Kind.FORCE, clause, "N_{pn}")
    return c.result("anchor.pullout", clause, demand, cap, Kind.FORCE)


def side_face_blowout(ca1: float, bearing_area: float, fc: float, demand: float,
                      method: Method, hef: float, ca2: float | None = None,
                      spacing: float = 0.0, lightweight: float = 1.0,
                      seismic: bool = False, combo: str = "") -> CheckResult:
    """Side-face blowout of a headed anchor near an edge (§17.6.4); applies if hef > 2.5 ca1.

    With ``seismic`` the strength is multiplied by 0.75 (§17.10.5.4(d)).
    """
    clause = f"{ACI} §17.6.4"
    _require_lrfd(method)
    c = Calc(method, combo)
    applicable = hef > 2.5 * ca1
    abrg_in2 = from_internal(bearing_area, Kind.AREA, "in**2")
    nsb = 160 * _in(ca1) * math.sqrt(abrg_in2) * lightweight * math.sqrt(_psi(fc))
    nsb = c.step("N_{sb}", r"160 c_{a1} \sqrt{A_{brg}} \lambda_a \sqrt{f'_c}", _lbf(nsb),
                 Kind.FORCE, f"{ACI} Eq. 17.6.4.1")
    if ca2 is not None and ca2 < 3 * ca1:
        nsb = c.step("N_{sb}", r"\frac{1 + c_{a2}/c_{a1}}{4} N_{sb}",
                     (1 + ca2 / ca1) / 4 * nsb, Kind.FORCE, f"{ACI} §17.6.4.1.1")
    if spacing:
        nsb = c.step("N_{sbg}", r"\left(1 + \frac{s}{6c_{a1}}\right) N_{sb}",
                     (1 + spacing / (6 * ca1)) * nsb, Kind.FORCE, f"{ACI} Eq. 17.6.4.2")
    if seismic:
        nsb = c.step("N_{sb}", "0.75 N_{sb}", SEISMIC_FACTOR * nsb, Kind.FORCE,
                     f"{ACI} §17.10.5.4")
    cap = c.available(nsb, CONCRETE_B, Kind.FORCE, clause, "N_{sb}")
    return c.result("anchor.side_face_blowout", clause, demand, cap, Kind.FORCE,
                    applicable=applicable)


def steel_shear(d: float, Fu: float, Fy: float, demand: float, method: Method,
                grout_pad: bool = False, combo: str = "", stud: bool = False) -> CheckResult:
    """Vsa = 0.6 Ase,V futa of one cast-in anchor (§17.7.1.2b); 0.80 with a grout pad.

    A headed stud (``stud``) has Vsa = Ase,V futa with its whole shank (§17.7.1.2a).
    """
    clause = f"{ACI} §17.7.1"
    _require_lrfd(method)
    c = Calc(method, combo)
    if stud:
        ase = _ase(c, "A_{se,V}", d, True, clause)
        rn = c.step("V_{sa}", "A_{se,V} f_{uta}", ase * futa(Fu, Fy), Kind.FORCE,
                    f"{ACI} Eq. 17.7.1.2a")
    else:
        ase = tensile_stress_area(d)
        rn = c.step("V_{sa}", "0.6 A_{se,V} f_{uta}", 0.6 * ase * futa(Fu, Fy), Kind.FORCE,
                    f"{ACI} Eq. 17.7.1.2b")
    if grout_pad:
        rn = c.step("V_{sa}", "0.80 V_{sa}", 0.80 * rn, Kind.FORCE, f"{ACI} §17.7.1.2.1")
    cap = c.available(rn, STEEL_SHEAR, Kind.FORCE, clause, "V_{sa}")
    return c.result("anchor.steel_shear", clause, demand, cap, Kind.FORCE)


def _vb(c: Calc, d: float, le: float, ca1: float, fc: float, lightweight: float,
        welded: bool = False) -> float:
    root = lightweight * math.sqrt(_psi(fc)) * _in(ca1) ** 1.5
    k = 8 if welded else 7
    v1 = k * (_in(le) / _in(d)) ** 0.2 * math.sqrt(_in(d)) * root
    v2 = 9 * root
    return c.step("V_b", rf"\min\left[{k}"
                  r"\left(\frac{l_e}{d_a}\right)^{0.2}\sqrt{d_a},\ 9\right]"
                  r"\lambda_a\sqrt{f'_c}c_{a1}^{1.5}", _lbf(min(v1, v2)), Kind.FORCE,
                  f"{ACI} Eq. {'17.7.2.2.2' if welded else '17.7.2.2.1'}")


def breakout_shear(d: float, hef: float, ca1: float, fc: float, demand: float, method: Method,
                   spacing: float = 0.0, ca2: tuple[float | None, float | None] = (None, None),
                   ha: float | None = None, eccentricity: float = 0.0, cracked: bool = True,
                   supplementary: bool = False, lightweight: float = 1.0,
                   combo: str = "", anchors: int | None = None, welded: bool = False,
                   parallel: bool = False, narrow: bool = False,
                   psi_c: float | None = None) -> CheckResult:
    """Concrete breakout in shear toward an edge at ca1 (§17.7.2).

    ``welded``: anchors welded to a plate that meet §17.7.2.2.2 (coefficient 8 in V_b).
    ``parallel``: the shear is parallel to the edge at ca1; twice the strength with
    ψed,V = 1 (§17.7.2.1(c)). ``narrow``: limit ca1 in a narrow and thin member
    (§17.7.2.1.2), where ``ca2`` and ``ha`` are all below 1.5 ca1. ``psi_c`` replaces
    ψc,V for reinforced edges (§17.7.2.5).

    ``spacing`` is the extent of the anchors parallel to the edge, ``ca2`` the
    side distances (None = far), ``ha`` the member thickness (None = deep).
    ``anchors`` is the number of anchors resisting the shear; with it, A_Vc is
    limited to n A_Vco (§17.7.2.1.1).
    """
    clause = f"{ACI} §17.7.2"
    _require_lrfd(method)
    c = Calc(method, combo)
    sides = [s for s in ca2 if s is not None]
    if (narrow and len(sides) == 2 and ha is not None
            and max(*sides, ha) < 1.5 * ca1):
        ca1 = c.step("c_{a1}'", r"\max\left(\frac{c_{a2,max}}{1.5}, \frac{h_a}{1.5}, "
                     r"\frac{s}{3}\right) \le c_{a1}",
                     min(ca1, max(max(sides) / 1.5, ha / 1.5, spacing / 3)), Kind.LENGTH,
                     f"{ACI} §17.7.2.1.2")
    r = 1.5 * ca1
    width = spacing + sum(r if s is None else min(s, r) for s in ca2)
    height = r if ha is None else min(ha, r)
    avc = c.step("A_{Vc}", "", width * height, Kind.AREA, f"{ACI} §17.7.2.1.1")
    avco = c.step("A_{Vco}", "4.5 c_{a1}^2", 4.5 * ca1 * ca1, Kind.AREA, f"{ACI} Eq. 17.7.2.1.3")
    if anchors is not None and avc > anchors * avco:
        avc = c.step("A_{Vc}", r"n A_{Vco}", anchors * avco, Kind.AREA, f"{ACI} §17.7.2.1.1",
                     n=(anchors, Kind.DIMENSIONLESS))
    vb = _vb(c, d, min(hef, 8 * d), ca1, fc, lightweight, welded)
    psi_ec = 1 / (1 + eccentricity / (1.5 * ca1))
    ca2_min = min((s for s in ca2 if s is not None), default=math.inf)
    psi_ed = c.step(r"\psi_{ed,V}", r"0.7 + 0.3\frac{c_{a2}}{1.5c_{a1}} \le 1",
                    1.0 if parallel or ca2_min >= r else 0.7 + 0.3 * ca2_min / r,
                    clause=f"{ACI} §17.7.2.4")
    if psi_c is None:
        psi_c = 1.0 if cracked else 1.4
    psi_h = c.step(r"\psi_{h,V}", r"\sqrt{1.5c_{a1}/h_a} \ge 1",
                   1.0 if ha is None else max(1.0, math.sqrt(r / ha)), clause=f"{ACI} §17.7.2.6")
    rn = c.step("V_{cbg}", r"\frac{A_{Vc}}{A_{Vco}}\psi_{ec,V}\psi_{ed,V}\psi_{c,V}\psi_{h,V}V_b",
                avc / avco * psi_ec * psi_ed * psi_c * psi_h * vb, Kind.FORCE,
                f"{ACI} Eq. 17.7.2.1b")
    if parallel:
        rn = c.step("V_{cbg}", r"2 V_{cbg,\perp}", 2 * rn, Kind.FORCE, f"{ACI} §17.7.2.1(c)")
    cap = c.available(rn, CONCRETE_A if supplementary else CONCRETE_B, Kind.FORCE, clause,
                      "V_{cbg}")
    return c.result("anchor.concrete_breakout_shear", clause, demand, cap, Kind.FORCE)


def pryout(Ncbg: float, hef: float, demand: float, method: Method,
           combo: str = "") -> CheckResult:
    """Vcpg = kcp Ncpg with Ncpg = Ncbg for cast-in anchors (§17.7.3)."""
    clause = f"{ACI} §17.7.3"
    _require_lrfd(method)
    c = Calc(method, combo)
    kcp = c.step("k_{cp}", "1.0 (h_{ef} < 2.5 in.) / 2.0",
                 1.0 if _in(hef) < 2.5 else 2.0, clause=clause)
    rn = c.step("V_{cpg}", "k_{cp} N_{cpg}", kcp * Ncbg, Kind.FORCE, f"{ACI} Eq. 17.7.3.1b")
    cap = c.available(rn, PULLOUT, Kind.FORCE, clause, "V_{cpg}")
    return c.result("anchor.pryout", clause, demand, cap, Kind.FORCE)


def tension_shear_interaction(Nua: float, phiNn: float, Vua: float, phiVn: float,
                              method: Method = Method.LRFD, combo: str = "") -> CheckResult:
    """N/φNn + V/φVn ≤ 1.2, unless either ratio ≤ 0.2 (§17.8)."""
    clause = f"{ACI} §17.8"
    _require_lrfd(method)
    c = Calc(method, combo)
    rn_ = c.step(r"N_{ua}/\phi N_n", "", Nua / phiNn if phiNn else math.inf, clause=clause)
    rv = c.step(r"V_{ua}/\phi V_n", "", Vua / phiVn if phiVn else math.inf, clause=clause)
    if rn_ <= 0.2 or rv <= 0.2:
        value = c.step("", r"\max(N/\phi N_n, V/\phi V_n)", max(rn_, rv), clause=clause)
        return c.result("anchor.interaction", clause, value, 1.0, Kind.DIMENSIONLESS)
    value = c.step("", r"\frac{N_{ua}}{\phi N_n} + \frac{V_{ua}}{\phi V_n}", rn_ + rv,
                   clause=f"{ACI} Eq. 17.8.3")
    return c.result("anchor.interaction", clause, value, 1.2, Kind.DIMENSIONLESS)


def shear_lug_bearing_depth(width: float, embedment: float, thickness: float,
                            crossed: bool = False) -> float:
    """Depth h_ef,sl that bears, so that A_ef,sl = b_sl h_ef,sl (§17.11.2.1.1) [mm].

    Only 2 t_sl below the surface of the concrete bears. In a cruciform lug
    (``crossed``) each plate stiffens the other one: below that depth, the stiffener
    and 2 t_sl at each side of it (5 t_sl in all) bear too, if the stiffener projects
    at least 0.5 h_sl from the lug (§17.11.2.3). That strip is given as the
    equivalent depth over the whole width.
    """
    depth = min(embedment, 2 * thickness)
    if crossed and (width - thickness) / 2 >= 0.5 * embedment:
        depth += (embedment - depth) * min(5 * thickness / width, 1.0)
    return depth


def shear_lug_bearing(width: float, depth: float, fc: float, demand: float, method: Method,
                      psi_brg: float = 1.0, combo: str = "") -> CheckResult:
    """Vbrg,sl = 1.7 f'c Aef,sl ψbrg,sl (§17.11.2), φ = 0.65.

    ``depth`` is the depth that bears, from :func:`shear_lug_bearing_depth`, not the
    whole embedment of the lug.
    """
    clause = f"{ACI} §17.11.2"
    _require_lrfd(method)
    c = Calc(method, combo)
    aef = c.step("A_{ef,sl}", "b_{sl} h_{ef,sl}", width * depth, Kind.AREA, clause)
    rn = c.step("V_{brg,sl}", r"1.7 f'_c A_{ef,sl} \psi_{brg,sl}", 1.7 * _fc(fc) * aef * psi_brg,
                Kind.FORCE, f"{ACI} Eq. 17.11.2.1")
    cap = c.available(rn, SHEAR_LUG, Kind.FORCE, clause, "V_{brg,sl}")
    return c.result("anchor.shear_lug_bearing", clause, demand, cap, Kind.FORCE)


def shear_lug_breakout(width: float, embedment: float, ca1: float, fc: float, demand: float,
                       method: Method, ca2: tuple[float | None, float | None] = (None, None),
                       lightweight: float = 1.0, combo: str = "") -> CheckResult:
    """Concrete breakout of a shear lug toward an edge (§17.11.3), φ = 0.65.

    A_Vc = (h_sl + 1.5ca1)(b_sl + 2·1.5ca1) - h_sl b_sl; Vb with the 9λ√f'c ca1^1.5 form.
    """
    clause = f"{ACI} §17.11.3"
    _require_lrfd(method)
    c = Calc(method, combo)
    r = 1.5 * ca1
    side = sum(r if s is None else min(s, r) for s in ca2)
    avc = c.step("A_{Vc}", r"(h_{sl} + 1.5c_{a1})(b_{sl} + 3c_{a1}) - h_{sl} b_{sl}",
                 (embedment + r) * (width + side) - embedment * width, Kind.AREA, clause)
    avco = c.step("A_{Vco}", "4.5 c_{a1}^2", 4.5 * ca1 * ca1, Kind.AREA, f"{ACI} Eq. 17.7.2.1.3")
    vb = c.step("V_b", r"9\lambda_a\sqrt{f'_c}c_{a1}^{1.5}",
                _lbf(9 * lightweight * math.sqrt(_psi(fc)) * _in(ca1) ** 1.5), Kind.FORCE,
                f"{ACI} Eq. 17.7.2.2.1b")
    ca2_min = min((s for s in ca2 if s is not None), default=math.inf)
    psi_ed = 1.0 if ca2_min >= r else 0.7 + 0.3 * ca2_min / r
    rn = c.step("V_{cb}", r"\frac{A_{Vc}}{A_{Vco}}\psi_{ed,V}V_b", avc / avco * psi_ed * vb,
                Kind.FORCE, f"{ACI} Eq. 17.7.2.1a")
    cap = c.available(rn, SHEAR_LUG, Kind.FORCE, clause, "V_{cb}")
    return c.result("anchor.shear_lug_breakout", clause, demand, cap, Kind.FORCE)


@dataclass(frozen=True)
class HookedBarDevelopment:
    ldh: float
    """Required hooked-bar development length [mm]."""
    ldh_min: float
    """Minimum hooked-bar development length, max(8 db, 6 in) [mm]."""
    psi_c: float
    """Concrete strength factor of ACI 318-19 §25.4.3.2."""
    psi_r: float = 1.0
    """Confining reinforcement factor of ACI 318-19 Table 25.4.3.2."""
    psi_o: float = 1.0
    """Location factor of ACI 318-19 Table 25.4.3.2."""


def hooked_bar_ldh(fy: float, fc: float, db: float, *, spacing: float = 0.0,
                   side_cover: float = 0.0, tied: bool = False,
                   in_core: bool = False) -> HookedBarDevelopment:
    """Hooked-bar development length, ACI 318-19 Eq. 25.4.3.1a.

    Normal-weight concrete without epoxy coating (ψ_e = λ = 1).  Table 25.4.3.2,
    No. 11 and smaller bars only:

    * ψ_r = 1.0 when the center-to-center ``spacing`` of the hooked bars is at
      least 6 d_b, or when ties give A_th ≥ 0.4 A_hs (``tied``); else 1.6.
    * ψ_o = 1.0 when the ``side_cover`` normal to the plane of the hook is at
      least 6 d_b, or at least 2.5 in with the hook ending inside the column or
      pedestal core (``in_core``); else 1.25.

    Unknown spacing or cover (0) gives the conservative factors.
    """
    fy_psi = from_internal(fy, Kind.STRESS, "psi")
    fc_psi = min(from_internal(fc, Kind.STRESS, "psi"), 10_000.0)  # √f'c ≤ 100 psi, §25.4.1.4
    db_in = from_internal(db, Kind.LENGTH, "in")
    psi_c = min(fc_psi / 15000.0 + 0.6, 1.0) if fc_psi < 6000.0 else 1.0
    small_bar = db_in <= 1.41 + 1e-6  # No. 11 and smaller, Table 25.4.3.2
    tol = 1e-6
    spacing_in = from_internal(spacing, Kind.LENGTH, "in")
    cover_in = from_internal(side_cover, Kind.LENGTH, "in")
    psi_r = 1.0 if small_bar and (tied or spacing_in >= 6.0 * db_in - tol) else 1.6
    psi_o = 1.0 if small_bar and (cover_in >= 6.0 * db_in - tol
                                  or (in_core and cover_in >= 2.5 - tol)) else 1.25
    ldh_in = fy_psi * psi_r * psi_o * psi_c / (55.0 * math.sqrt(fc_psi)) * db_in**1.5
    ldh_min_in = max(8.0 * db_in, 6.0)
    ldh_in = max(ldh_in, ldh_min_in)
    return HookedBarDevelopment(to_internal(ldh_in, "in", Kind.LENGTH),
                                to_internal(ldh_min_in, "in", Kind.LENGTH), psi_c,
                                psi_r, psi_o)


@dataclass(frozen=True)
class StraightBarDevelopment:
    ld: float
    """Required straight development length [mm]."""
    ld_min: float
    """Minimum straight development length, 12 in [mm]."""
    confinement: float
    """(cb + Ktr)/db, capped at 2.5."""
    psi_s: float
    psi_g: float


def straight_bar_ld(fy: float, fc: float, db: float, cb: float, *,
                    ktr: float = 0.0, psi_t: float = 1.0, psi_e: float = 1.0,
                    psi_s: float | None = None, psi_g: float | None = None,
                    lambda_: float = 1.0) -> StraightBarDevelopment:
    """Straight deformed-bar development length, ACI 318-19 Eq. 25.4.2.4a.

    ``cb`` is the smaller of the side cover and half the clear spacing, measured
    to the bar center. ``Ktr`` defaults to 0 because transverse reinforcement is
    not defined. The confinement term is capped at 2.5 and ``sqrt(f'c)`` at
    100 psi (ACI 318-19 §25.4.1.4). The minimum length is 12 in.
    """
    if db <= 0 or cb <= 0:
        raise ValueError("straight_bar_ld needs positive db and cb")
    fy_psi = from_internal(fy, Kind.STRESS, "psi")
    fc_psi = min(from_internal(fc, Kind.STRESS, "psi"), 10_000.0)
    db_in = from_internal(db, Kind.LENGTH, "in")
    cb_in = from_internal(cb, Kind.LENGTH, "in")
    ktr_in = from_internal(ktr, Kind.LENGTH, "in")
    if psi_s is None:
        psi_s = 0.8 if db <= to_internal(0.75, "in", Kind.LENGTH) else 1.0
    if psi_g is None:
        psi_g = 1.0 if fy_psi <= 60_000.0 else 1.15 if fy_psi <= 80_000.0 else 1.3
    confinement = min((cb_in + ktr_in) / db_in, 2.5)
    ld_in = (3.0 / 40.0) * (fy_psi * psi_t * psi_e * psi_s * psi_g
                            / (lambda_ * math.sqrt(fc_psi))) * (db_in / confinement)
    ld_min_in = 12.0
    return StraightBarDevelopment(to_internal(max(ld_in, ld_min_in), "in", Kind.LENGTH),
                                  to_internal(ld_min_in, "in", Kind.LENGTH),
                                  confinement, psi_s, psi_g)


def anchor_reinforcement(demand: float, fy: float, area: float, method: Method,
                         combo: str = "") -> CheckResult:
    """Anchor reinforcement developed on both sides of the breakout: φ As fy (§17.5.2.1), φ=0.75."""
    clause = f"{ACI} §17.5.2.1"
    _require_lrfd(method)
    c = Calc(method, combo)
    c.step("A_s", "", area, Kind.AREA, clause)
    c.step("A_{s,req}", r"\frac{N_u}{\phi f_y}",
           max(demand, 0.0) / (ANCHOR_REINFORCEMENT.phi * fy), Kind.AREA, clause)
    rn = c.step("N_n", "A_s f_y", area * fy, Kind.FORCE, clause, A_s=(area, Kind.AREA))
    cap = c.available(rn, ANCHOR_REINFORCEMENT, Kind.FORCE, clause, "N_n")
    return c.result("anchor.reinforcement", clause, demand, cap, Kind.FORCE)


def shear_reinforcement(demand: float, fy: float, area: float, db: float, le: float,
                        cb: float, fc: float, method: Method,
                        combo: str = "") -> list[CheckResult]:
    """Anchor reinforcement for shear toward an edge (§17.5.2.1.2), φ = 0.75.

    Hairpins that enclose and touch the anchors, parallel to the shear and developed
    beyond the breakout surface: ``area`` of all their legs, ``le`` straight length of a
    leg beyond that surface and ``cb`` the least of cover to the bar centre and half its
    spacing. The whole f_y is developed: the length is not reduced for excess area.
    """
    clause = f"{ACI} §17.5.2.1.2"
    _require_lrfd(method)
    c = Calc(method, combo)
    rn = c.step("V_n", "A_s f_y", area * fy, Kind.FORCE, clause, A_s=(area, Kind.AREA))
    cap = c.available(rn, ANCHOR_REINFORCEMENT, Kind.FORCE, clause, "V_n")
    strength = c.result("anchor.shear_reinforcement", clause, demand, cap, Kind.FORCE)
    bar = straight_bar_ld(fy, fc, db, cb)
    c = Calc(method, combo)
    ld = c.step("l_d", r"\frac{3}{40}\frac{f_y\psi_t\psi_e\psi_s\psi_g}"
                r"{\lambda\sqrt{f'_c}}\frac{d_b}{\frac{c_b+K_{tr}}{d_b}}",
                bar.ld, Kind.LENGTH, f"{ACI} Eq. 25.4.2.4a")
    return [strength, c.result("anchor.shear_reinforcement_development",
                               f"{ACI} §17.5.2.1.2, §25.4.2.4", ld, le, Kind.LENGTH)]


def anchor_reinforcement_design(demand: float, fy: float, area: float, db: float,
                                clear_cover: float, anchor_to_bar: float, fc: float,
                                hef: float, le: float, method: Method,
                                combo: str = "", *, spacing: float = 0.0,
                                side_cover: float = 0.0, tied: bool = False,
                                in_core: bool = False) -> list[CheckResult]:
    """Capacity, hooked development and embedment of anchor reinforcement.

    The embedment follows DG1 Example 4.7-15:
    ``h_ef,req = l_dh + g/1.5 + c_c``.
    """
    _require_lrfd(method)
    capacity = anchor_reinforcement(demand, fy, area, method, combo)
    hooked = hooked_bar_ldh(fy, fc, db, spacing=spacing, side_cover=side_cover,
                            tied=tied, in_core=in_core)

    c = Calc(method, combo)
    c.step(r"\psi_c", r"\frac{f'_c}{15000} + 0.6 \le 1",
           hooked.psi_c, clause=f"{ACI} §25.4.3.2")
    c.step("s", "", spacing, Kind.LENGTH, f"{ACI} Table 25.4.3.2")
    c.step(r"\psi_r", r"1.0\ (s \ge 6d_b;\ A_{th} \ge 0.4A_{hs})\ /\ 1.6", hooked.psi_r,
           clause=f"{ACI} Table 25.4.3.2")
    c.step("c_{side}", "", side_cover, Kind.LENGTH, f"{ACI} Table 25.4.3.2")
    c.step(r"\psi_o", r"1.0\ (c_{side} \ge 6d_b;\ core: c_{side} \ge 2.5\ in)\ /\ 1.25",
           hooked.psi_o, clause=f"{ACI} Table 25.4.3.2")
    ldh = c.step("l_{dh}", r"\frac{f_y \psi_r \psi_o \psi_c}{55\sqrt{f'_c}} d_b^{1.5}",
                 hooked.ldh, Kind.LENGTH, f"{ACI} Eq. 25.4.3.1a")
    c.step("l_{dh,min}", r"\max(8d_b,\ 6\ in)", hooked.ldh_min, Kind.LENGTH,
           f"{ACI} §25.4.3.1")
    available_above = max(hef - clear_cover - anchor_to_bar / 1.5, 0.0)
    c.step("l_{disp}", r"h_{ef} - c_c - \frac{g}{1.5}", available_above,
           Kind.LENGTH, f"{ACI} §17.5.2.1")
    development = c.result("anchor.reinforcement_development",
                           f"{ACI} §25.4.3.1", ldh, available_above, Kind.LENGTH)

    straight = straight_bar_ld(fy, fc, db, clear_cover + db / 2)
    c = Calc(method, combo)
    c.step(r"\frac{c_b + K_{tr}}{d_b}", r"\le 2.5", straight.confinement,
           clause=f"{ACI} Table 25.4.2.5")
    c.step(r"\psi_s", r"\le 19\ mm", straight.psi_s, clause=f"{ACI} Table 25.4.2.5")
    c.step(r"\psi_g", r"f_y", straight.psi_g, clause=f"{ACI} Table 25.4.2.5")
    c.step("l_d", r"\frac{3}{40}\frac{f_y\psi_t\psi_e\psi_s\psi_g}"
           r"{\lambda\sqrt{f'_c}}\frac{d_b}{\frac{c_b+K_{tr}}{d_b}}",
           straight.ld, Kind.LENGTH, f"{ACI} Eq. 25.4.2.4a")
    as_req = max(demand, 0.0) / (ANCHOR_REINFORCEMENT.phi * fy)
    reduction = min(as_req / area, 1.0) if area > 0 else 1.0
    straight_req = max(straight.ld * reduction, straight.ld_min)
    c.step("l_{d,req}", r"l_d\frac{A_{s,req}}{A_{s,prov}} \ge 12\ in",
           straight_req, Kind.LENGTH, f"{ACI} §25.4.10")
    straight_check = c.result(
        "anchor.reinforcement_straight_development",
        f"{ACI} §25.4.2.4 and §25.4.10", straight_req, le, Kind.LENGTH)

    c = Calc(method, combo)
    hef_req = c.step("h_{ef,req}", r"l_{dh} + \frac{g}{1.5} + c_c",
                     hooked.ldh + anchor_to_bar / 1.5 + clear_cover, Kind.LENGTH,
                     f"{ACI} §17.5.2.1")
    embedment = c.result("anchor.reinforcement_embedment",
                         f"{ACI} §17.5.2.1", hef_req, hef, Kind.LENGTH)
    return [capacity, development, straight_check, embedment]
