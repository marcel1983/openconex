# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Strength of a W-shape member about its major axis, AISC 360-22 Chapters E to H.

For members that a connection loads, such as the beam of a chevron bracing connection:

* flexure: yielding, lateral-torsional buckling (§F2) and local buckling of the flange
  (§F3); with a noncompact or slender web, §F5;
* compression: flexural buckling about both axes and torsional buckling (§E3, §E4), with
  the effective area of slender flanges and webs (§E7);
* shear of the web without tension field action (§G2.1);
* flexure and axial force (§H1.1) with the second-order moment of Appendix 8.

The limits that hold only for rolled shapes (§G2.1(a) and the flanges of Tables B4.1a and
B4.1b) are not used in a built-up one (:attr:`IShape.built_up`).

The properties come from the AISC catalog when the shape is one of its W, M, S or HP
shapes, and from its plates, without fillets, otherwise.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import IShape
from openconex.core.shapes import ShapeDatabaseError, aisc_shapes
from openconex.kernel.design import (
    FLEXURE,
    SHEAR_YIELD,
    SPEC,
    TENSION_YIELD,
    Calc,
    Resistance,
    available,
)
from openconex.units import Kind, to_internal

__all__ = ["WSection", "beam_column", "compression", "flexure", "w_section", "web_shear"]

G_STEEL = to_internal(11200.0, "ksi", Kind.STRESS)
COMPRESSION = Resistance(0.90, 1.67)
SHEAR = Resistance(0.90, 1.67)


@dataclass(frozen=True)
class WSection:
    """Section properties of a doubly symmetric I-shape."""

    A: float
    Ix: float
    Sx: float
    Zx: float
    Iy: float
    rx: float
    ry: float
    J: float
    Cw: float
    rts: float
    ho: float
    web: float
    """h/t_w."""
    flange: float
    """b_f/2t_f."""


def w_section(shape: IShape) -> WSection:
    """Properties of ``shape``, from the catalog when its name and dimensions agree."""
    try:
        p = aisc_shapes().get(shape.name).properties
    except (KeyError, ShapeDatabaseError):
        p = {}
    dims = {"d": shape.d, "bf": shape.bf, "tf": shape.tf, "tw": shape.tw}
    keys = ("A", "Ix", "Sx", "Zx", "Iy", "rx", "ry", "J", "Cw", "rts", "ho", "h/tw", "bf/2tf")
    values = [p.get(k) for k in keys]
    known = all(math.isclose(p.get(k) or 0.0, v, rel_tol=5e-3) for k, v in dims.items())
    if known and all(v is not None for v in values):
        return WSection(*(float(v or 0.0) for v in values))
    d, bf, tf, tw = shape.d, shape.bf, shape.tf, shape.tw
    ho, h = d - tf, d - 2 * tf
    area = shape.area
    ix = (bf * d**3 - (bf - tw) * h**3) / 12
    iy = (2 * tf * bf**3 + h * tw**3) / 12
    sx = ix / (d / 2)
    cw = iy * ho**2 / 4
    clear = d - 2 * max(shape.k_des, tf)
    return WSection(area, ix, sx, bf * tf * ho + tw * h * h / 4, iy, math.sqrt(ix / area),
                    math.sqrt(iy / area), (2 * bf * tf**3 + ho * tw**3) / 3, cw,
                    math.sqrt(math.sqrt(iy * cw) / sx), ho, clear / tw, bf / (2 * tf))


def flexure(shape: IShape, demand: float, Lb: float, method: Method, check_id: str,
            Cb: float = 1.0, combo: str = "") -> CheckResult:
    """M_n about the major axis (§F2, §F3); ``Lb`` is the laterally unbraced length."""
    s, Fy, E = w_section(shape), shape.material.Fy, E_STEEL
    root = math.sqrt(E / Fy)
    if s.web > 3.76 * root:
        return _slender_web_flexure(shape, s, demand, Lb, method, check_id, Cb, combo)
    clause = f"{SPEC} §F2, §F3"
    c = Calc(method, combo)
    mp = c.step("M_p", "F_y Z_x", Fy * s.Zx, Kind.MOMENT, f"{SPEC} Eq. F2-1",
                F_y=(Fy, Kind.STRESS), Z_x=(s.Zx, Kind.SECTION_MODULUS))
    m07 = 0.7 * Fy * s.Sx
    lp = c.step("L_p", r"1.76 r_y \sqrt{E/F_y}", 1.76 * s.ry * root, Kind.LENGTH,
                f"{SPEC} Eq. F2-5", r_y=(s.ry, Kind.LENGTH))
    x = s.J / (s.Sx * s.ho)
    f07 = 0.7 * Fy / E
    lr = c.step("L_r", r"1.95 r_{ts} \frac{E}{0.7 F_y} \sqrt{\frac{J c}{S_x h_o} + "
                r"\sqrt{\left(\frac{J c}{S_x h_o}\right)^2 + 6.76 "
                r"\left(\frac{0.7 F_y}{E}\right)^2}}",
                1.95 * s.rts / f07 * math.sqrt(x + math.sqrt(x * x + 6.76 * f07**2)),
                Kind.LENGTH, f"{SPEC} Eq. F2-6", r_ts=(s.rts, Kind.LENGTH))
    mn = mp
    if lp < Lb <= lr:
        mn = min(mp, c.step("M_{n,LTB}", r"C_b\left[M_p - (M_p - 0.7 F_y S_x)"
                            r"\frac{L_b - L_p}{L_r - L_p}\right]",
                            Cb * (mp - (mp - m07) * (Lb - lp) / (lr - lp)), Kind.MOMENT,
                            f"{SPEC} Eq. F2-2", C_b=(Cb, Kind.DIMENSIONLESS),
                            L_b=(Lb, Kind.LENGTH)))
    elif Lb > lr:
        q = Lb / s.rts
        fcr = Cb * math.pi**2 * E / q**2 * math.sqrt(1 + 0.078 * x * q**2)
        mn = min(mp, c.step("M_{n,LTB}", r"F_{cr} S_x", fcr * s.Sx, Kind.MOMENT,
                            f"{SPEC} Eq. F2-3, F2-4", C_b=(Cb, Kind.DIMENSIONLESS),
                            L_b=(Lb, Kind.LENGTH), F_cr=(fcr, Kind.STRESS)))
    kc = min(max(4 / math.sqrt(s.web), 0.35), 0.76)
    # Table B4.1b, case 10 (rolled) and case 11 (built-up)
    lpf = 0.38 * root
    lrf = 0.95 * math.sqrt(kc * E / (0.7 * Fy)) if shape.built_up else 1.0 * root
    if lpf < s.flange <= lrf:
        mn = min(mn, c.step("M_{n,FLB}", r"M_p - (M_p - 0.7 F_y S_x)"
                            r"\frac{\lambda - \lambda_{pf}}{\lambda_{rf} - \lambda_{pf}}",
                            mp - (mp - m07) * (s.flange - lpf) / (lrf - lpf), Kind.MOMENT,
                            f"{SPEC} Eq. F3-1"))
    elif s.flange > lrf:
        mn = min(mn, c.step("M_{n,FLB}", r"\frac{0.9 E k_c S_x}{\lambda^2}",
                            0.9 * E * kc * s.Sx / s.flange**2, Kind.MOMENT,
                            f"{SPEC} Eq. F3-2"))
    c.step("M_n", r"\min(M_p,\ M_{n,LTB},\ M_{n,FLB})", mn, Kind.MOMENT, clause)
    return c.result(check_id, clause, abs(demand),
                    c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT)


def _slender_web_flexure(shape: IShape, s: WSection, demand: float, Lb: float, method: Method,
                         check_id: str, Cb: float, combo: str) -> CheckResult:
    """M_n of an I-shape with a noncompact or slender web by §F5, which §F4 allows as a
    conservative choice for the noncompact ones."""
    Fy, E = shape.material.Fy, E_STEEL
    root = math.sqrt(E / Fy)
    most = min(260.0, 0.40 * E / Fy)
    if s.web > most:
        raise ValueError(f"{shape.name}: h/t_w = {s.web:.0f} is over {most:.0f}, the limit of "
                         "AISC 360-22 §F13.2 for a web without stiffeners")
    clause = f"{SPEC} §F5"
    c = Calc(method, combo)
    h = s.web * shape.tw
    aw = min(h * shape.tw / (shape.bf * shape.tf), 10.0)
    rt = c.step("r_t", r"\frac{b_f}{\sqrt{12 (1 + a_w/6)}}",
                shape.bf / math.sqrt(12 * (1 + aw / 6)), Kind.LENGTH, f"{SPEC} Eq. F4-11",
                a_w=(aw, Kind.DIMENSIONLESS))
    rpg = 1 - aw / (1200 + 300 * aw) * (s.web - 5.7 * root)
    rpg = c.step("R_{pg}", r"1 - \frac{a_w}{1200 + 300 a_w}\left(\frac{h_c}{t_w} - "
                 r"5.7\sqrt{\frac{E}{F_y}}\right) \le 1", min(rpg, 1.0),
                 clause=f"{SPEC} Eq. F5-6")
    lp = c.step("L_p", r"1.1 r_t \sqrt{E/F_y}", 1.1 * rt * root, Kind.LENGTH,
                f"{SPEC} Eq. F4-7")
    lr = c.step("L_r", r"\pi r_t \sqrt{E/(0.7 F_y)}", math.pi * rt * root / math.sqrt(0.7),
                Kind.LENGTH, f"{SPEC} Eq. F5-5")
    fcr = Fy
    if Lb > lp:
        if Lb <= lr:
            ltb, ref = Cb * (Fy - 0.3 * Fy * (Lb - lp) / (lr - lp)), "F5-3"
        else:
            ltb, ref = Cb * math.pi**2 * E / (Lb / rt) ** 2, "F5-4"
        fcr = min(Fy, c.step("F_{cr,LTB}", "", ltb, Kind.STRESS, f"{SPEC} Eq. {ref}",
                             L_b=(Lb, Kind.LENGTH), C_b=(Cb, Kind.DIMENSIONLESS)))
    kc = min(max(4 / math.sqrt(s.web), 0.35), 0.76)
    lpf, lrf = 0.38 * root, 0.95 * math.sqrt(kc * E / (0.7 * Fy))
    if s.flange > lpf:
        if s.flange <= lrf:
            flb, ref = Fy - 0.3 * Fy * (s.flange - lpf) / (lrf - lpf), "F5-8"
        else:
            flb, ref = 0.9 * E * kc / s.flange**2, "F5-9"
        fcr = min(fcr, c.step("F_{cr,FLB}", "", flb, Kind.STRESS, f"{SPEC} Eq. {ref}",
                              k_c=(kc, Kind.DIMENSIONLESS)))
    mn = c.step("M_n", r"R_{pg} F_{cr} S_x", rpg * fcr * s.Sx, Kind.MOMENT,
                f"{SPEC} Eq. F5-1, F5-2, F5-7", F_cr=(fcr, Kind.STRESS))
    return c.result(check_id, clause, abs(demand),
                    c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT)


def compression(shape: IShape, demand: float, Lcx: float, Lcy: float, Lcz: float,
                method: Method, check_id: str, combo: str = "") -> CheckResult:
    """P_n with the effective lengths about both axes and in torsion (§E3, §E4, §E7)."""
    s, Fy, E = w_section(shape), shape.material.Fy, E_STEEL
    clause = f"{SPEC} §E3, §E4, §E7"
    c = Calc(method, combo)
    slender = c.step("L_c/r", r"\max\left(\frac{L_{cx}}{r_x},\ \frac{L_{cy}}{r_y}\right)",
                     max(Lcx / s.rx, Lcy / s.ry), clause=clause, L_cx=(Lcx, Kind.LENGTH),
                     L_cy=(Lcy, Kind.LENGTH))
    fe = c.step("F_{e,xy}", r"\frac{\pi^2 E}{(L_c/r)^2}", math.pi**2 * E / slender**2,
                Kind.STRESS, f"{SPEC} Eq. E3-4")
    fez = c.step("F_{e,z}", r"\left(\frac{\pi^2 E C_w}{L_{cz}^2} + G J\right)"
                 r"\frac{1}{I_x + I_y}",
                 (math.pi**2 * E * s.Cw / Lcz**2 + G_STEEL * s.J) / (s.Ix + s.Iy), Kind.STRESS,
                 f"{SPEC} Eq. E4-2", L_cz=(Lcz, Kind.LENGTH))
    fe = min(fe, fez)
    fn = 0.658 ** (Fy / fe) * Fy if Fy / fe <= 2.25 else 0.877 * fe
    c.step("F_n", r"0.658^{F_y/F_e} F_y\ (F_y/F_e \le 2.25),\ 0.877 F_e\ (> 2.25)", fn,
           Kind.STRESS, f"{SPEC} Eq. E3-2, E3-3")

    def lost(ratio: float, width: float, t: float, limit: float, c1: float, c2: float) -> float:
        """Area lost by one slender element (Eq. E7-2, E7-3)."""
        if ratio <= limit * math.sqrt(Fy / fn):
            return 0.0
        fel = (c2 * limit / ratio) ** 2 * Fy
        q = math.sqrt(fel / fn)
        return width * (1 - (1 - c1 * q) * q) * t

    kc = min(max(4 / math.sqrt(s.web), 0.35), 0.76)
    rolled = not shape.built_up and shape.name.upper().startswith(("W", "M", "S", "HP"))
    lrf = 0.56 * math.sqrt(E / Fy) if rolled else 0.64 * math.sqrt(kc * E / Fy)
    ae = c.step("A_e", r"A_g - \Sigma (b - b_e) t",
                s.A - lost(s.web, s.web * shape.tw, shape.tw, 1.49 * math.sqrt(E / Fy), 0.18, 1.31)
                - 4 * lost(s.flange, shape.bf / 2, shape.tf, lrf, 0.22, 1.49), Kind.AREA,
                f"{SPEC} §E7", A_g=(s.A, Kind.AREA))
    pn = c.step("P_n", "F_n A_e", fn * ae, Kind.FORCE, f"{SPEC} Eq. E7-1")
    return c.result(check_id, clause, abs(demand),
                    c.available(pn, COMPRESSION, Kind.FORCE, clause, "P_n"), Kind.FORCE)


def web_shear(shape: IShape, demand: float, method: Method, check_id: str,
              combo: str = "") -> CheckResult:
    """V_n of the web without tension field action (§G2.1)."""
    s, Fy, E = w_section(shape), shape.material.Fy, E_STEEL
    clause = f"{SPEC} §G2.1, Eq. G2-1"
    c = Calc(method, combo)
    if not shape.built_up and s.web <= 2.24 * math.sqrt(E / Fy):
        cv, factor = 1.0, SHEAR_YIELD
    else:
        limit = 1.10 * math.sqrt(5.34 * E / Fy)
        cv, factor = min(1.0, limit / s.web), SHEAR
    c.step("C_{v1}", r"\min\left(1,\ \frac{1.10 \sqrt{k_v E/F_y}}{h/t_w}\right)", cv,
           clause=clause, h=(s.web, Kind.DIMENSIONLESS))
    vn = c.step("V_n", "0.6 F_y d t_w C_{v1}", 0.6 * Fy * shape.d * shape.tw * cv, Kind.FORCE,
                clause, d=(shape.d, Kind.LENGTH), t_w=(shape.tw, Kind.THICKNESS))
    return c.result(check_id, clause, abs(demand),
                    c.available(vn, factor, Kind.FORCE, clause, "V_n"), Kind.FORCE)


def beam_column(shape: IShape, P: float, M: float, Lx: float, moment: CheckResult,
                axial: CheckResult, method: Method, check_id: str, Cm: float = 1.0,
                combo: str = "") -> CheckResult:
    """Major-axis flexure and axial force ``P``, tension positive (§H1.1, §H1.2).

    In compression the moment is multiplied by B_1 of Appendix 8.2.1 with the length ``Lx``
    in the plane of bending. ``moment`` and ``axial`` are the results of :func:`flexure` and
    :func:`compression`.
    """
    s = w_section(shape)
    clause = f"{SPEC} §H1.1, Eq. H1-1; Appendix 8.2.1"
    c = Calc(method, combo)
    mr, a = abs(M), 1.0 if method is Method.LRFD else 1.6
    if P < 0:
        pc = c.step("P_c", r"\text{compression}", axial.capacity, Kind.FORCE, f"{SPEC} §E")
        pe = c.step("P_{e1}", r"\frac{\pi^2 E I_x}{L_x^2}",
                    math.pi**2 * E_STEEL * s.Ix / Lx**2, Kind.FORCE, f"{SPEC} Eq. A-8-5",
                    L_x=(Lx, Kind.LENGTH))
        if -a * P >= pe:
            return c.result(check_id, clause, -a * P, pe, Kind.FORCE)
        b1 = c.step("B_1", r"\frac{C_m}{1 - \alpha P_r/P_{e1}} \ge 1",
                    max(Cm / (1 + a * P / pe), 1.0), clause=f"{SPEC} Eq. A-8-3",
                    C_m=(Cm, Kind.DIMENSIONLESS), P_r=(-P, Kind.FORCE))
        mr *= b1
    else:
        pc = c.step("P_c", r"\text{tension yielding, } F_y A_g",
                    available(shape.material.Fy * s.A, TENSION_YIELD, method), Kind.FORCE,
                    f"{SPEC} Eq. D2-1")
    mr = c.step("M_r", "B_1 M" if P < 0 else "M", mr, Kind.MOMENT, clause)
    mc = c.step("M_c", r"\text{flexure}", moment.capacity, Kind.MOMENT, f"{SPEC} §F")
    p = abs(P) / pc
    ratio = c.step(r"\eta", r"\frac{P_r}{P_c} + \frac{8}{9}\frac{M_r}{M_c}" if p >= 0.2 else
                   r"\frac{P_r}{2 P_c} + \frac{M_r}{M_c}",
                   p + 8 / 9 * mr / mc if p >= 0.2 else p / 2 + mr / mc,
                   clause=f"{SPEC} Eq. {'H1-1a' if p >= 0.2 else 'H1-1b'}",
                   P_r=(P, Kind.FORCE))
    return c.result(check_id, clause, ratio, 1.0, Kind.DIMENSIONLESS)
