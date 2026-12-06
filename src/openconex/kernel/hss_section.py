# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Cross-section of round and rectangular HSS: properties and available strengths.

Properties are integrated along the wall centerline (thin wall), with the corners
of rectangular HSS rounded to an outside radius of 2t (AISC Manual Part 1), so the
area matches the Manual tables (HSS6×6×3/8: 7.58 in.²).

Axes: x along the member, y along the width ``B`` (``HSSShape.bf``) and z along the
depth ``H`` (``HSSShape.d``). M_y = ∫σ z dA puts tension on +z and M_z = ∫σ y dA on
+y.

Available strengths of the cross-section at the joint (no member buckling, which
belongs to the frame analysis): axial (§D2, §E7 local buckling with effective
widths, no flexural buckling), flexure (§F7 compact/noncompact/slender flanges,
§F8), shear (§G4, §G5 without the length term), torsion (§H3.1 without the length
term) and the interaction of §H1.1 / §H3.2 (Eq. H3-6 when T_r > 0.2 T_c).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openconex.core.checks import CheckResult
from openconex.core.materials import E_STEEL
from openconex.core.model import HSSKind, HSSShape
from openconex.kernel.design import SPEC, Calc, Method, Resistance
from openconex.units import Kind

__all__ = ["TubeSection", "section_interaction", "tube_section"]

PHI_09 = Resistance(0.90, 1.67)
_ARC = 8
"""Segments per rounded corner."""


@dataclass(frozen=True)
class TubeSection:
    """Centerline discretization and properties of an HSS cross-section."""

    round: bool
    B: float
    """Outside width (along y); the diameter for round HSS."""
    H: float
    """Outside depth (along z); the diameter for round HSS."""
    t: float
    Fy: float
    Fu: float
    points: tuple[tuple[float, float, float], ...]
    """Centerline points (y, z, ds): midpoints of the wall segments and their length."""
    A: float
    Iy: float
    """∫ z² dA."""
    Iz: float
    """∫ y² dA."""
    Zy: float
    Zz: float
    C: float
    """Torsional constant (§H3.1 User Note)."""

    @property
    def Sy(self) -> float:  # noqa: N802
        return self.Iy / (self.H / 2)

    @property
    def Sz(self) -> float:  # noqa: N802
        return self.Iz / (self.B / 2)

    @property
    def flat_width(self) -> float:
        """b = B - 3t (§B4.1b(d))."""
        return self.B - 3 * self.t

    @property
    def flat_depth(self) -> float:
        """h = H - 3t."""
        return self.H - 3 * self.t

    def outer_perimeter(self, n: int = 96) -> list[tuple[float, float, float, float, float]]:
        """Points on the outer face (y, z, ds, ty, tz): position, length and unit tangent.

        Used for fillet welds around the tube; rectangular HSS with sharp corners."""
        if self.round:
            R = self.B / 2
            out = []
            for i in range(n):
                a = 2 * math.pi * (i + 0.5) / n
                out.append((R * math.cos(a), R * math.sin(a), 2 * math.pi * R / n,
                            -math.sin(a), math.cos(a)))
            return out
        # sharp corners, as DG24 Ex. 7.4 (l_w = 2(B + H))
        return _rounded_rectangle(self.B, self.H, 0.0, n // 4)

    def wall_stress(self, N: float, My: float, Mz: float, y: float, z: float) -> float:
        """Elastic normal stress σ = N/A + M_y z/I_y + M_z y/I_z (tension positive)."""
        return N / self.A + My * z / self.Iy + Mz * y / self.Iz

    def peak_stress(self, N: float, My: float, Mz: float) -> tuple[float, float]:
        """(max, min) of the elastic normal stress on the centerline."""
        values = [self.wall_stress(N, My, Mz, y, z) for y, z, _ in self.points]
        return max(values), min(values)


def _rounded_rectangle(B: float, H: float, r: float, n_side: int
                       ) -> list[tuple[float, float, float, float, float]]:
    """Points along a B×H rectangle with corner radius r: (y, z, ds, ty, tz), counter-
    clockwise."""
    pts: list[tuple[float, float, float, float, float]] = []
    r = min(r, B / 2, H / 2)
    flats = ((B - 2 * r, (0.0, -H / 2), (1.0, 0.0)), (H - 2 * r, (B / 2, 0.0), (0.0, 1.0)),
             (B - 2 * r, (0.0, H / 2), (-1.0, 0.0)), (H - 2 * r, (-B / 2, 0.0), (0.0, -1.0)))
    centers = ((B / 2 - r, -H / 2 + r), (B / 2 - r, H / 2 - r), (-B / 2 + r, H / 2 - r),
               (-B / 2 + r, -H / 2 + r))
    for k, (length, (cy, cz), (ty, tz)) in enumerate(flats):
        m = max(1, n_side)
        for i in range(m):
            s = -length / 2 + (i + 0.5) * length / m
            pts.append((cy + s * ty, cz + s * tz, length / m, ty, tz))
        # corner after this flat
        oy, oz = centers[k]
        a0 = -math.pi / 2 + k * math.pi / 2
        for i in range(_ARC):
            a = a0 + (i + 0.5) * (math.pi / 2) / _ARC
            pts.append((oy + r * math.cos(a), oz + r * math.sin(a), r * math.pi / 2 / _ARC,
                        -math.sin(a), math.cos(a)))
    return pts


def tube_section(shape: HSSShape) -> TubeSection:
    """Properties of ``shape`` with its wall thickness ``t`` taken as the design
    thickness."""
    t = shape.t
    mat = shape.material
    if shape.kind is HSSKind.ROUND:
        D = shape.d
        Rm = (D - t) / 2
        n = 144
        pts = tuple((Rm * math.cos(2 * math.pi * (i + 0.5) / n),
                     Rm * math.sin(2 * math.pi * (i + 0.5) / n), 2 * math.pi * Rm / n)
                    for i in range(n))
        A = math.pi / 4 * (D ** 2 - (D - 2 * t) ** 2)
        Ix = math.pi / 64 * (D ** 4 - (D - 2 * t) ** 4)
        Z = (D ** 3 - (D - 2 * t) ** 3) / 6
        C = math.pi * (D - t) ** 2 * t / 2
        return TubeSection(True, D, D, t, mat.Fy, mat.Fu, pts, A, Ix, Ix, Z, Z, C)
    B, H = shape.bf, shape.d
    mid = _rounded_rectangle(B - t, H - t, 1.5 * t, 24)
    pts = tuple((y, z, ds) for y, z, ds, _, _ in mid)
    A = sum(ds for *_, ds in pts) * t
    Iy = sum(z * z * ds for _, z, ds in pts) * t
    Iz = sum(y * y * ds for y, _, ds in pts) * t
    Zy = sum(abs(z) * ds for _, z, ds in pts) * t
    Zz = sum(abs(y) * ds for y, _, ds in pts) * t
    C = 2 * (B - t) * (H - t) * t - 4.5 * (4 - math.pi) * t ** 3
    return TubeSection(False, B, H, t, mat.Fy, mat.Fu, pts, A, Iy, Iz, Zy, Zz, C)


# -- available strengths -----------------------------------------------------------------
def _axial(c: Calc, s: TubeSection, tension: bool) -> float:
    """φP_n of the cross-section: F_y A_g in tension; F_y A_e in compression (§E7
    effective area, Lc = 0)."""
    E, Fy, t = E_STEEL, s.Fy, s.t
    if tension:
        pn = c.step("P_n", "F_y A_g", Fy * s.A, Kind.FORCE, f"{SPEC} §D2(a)")
        return c.available(pn, PHI_09, Kind.FORCE, f"{SPEC} §D2", "P_n")
    clause = f"{SPEC} §E7 (F_cr = F_y)"
    if s.round:
        Dt = s.B / t
        if Dt <= 0.11 * E / Fy:
            Ae = s.A
        else:
            Ae = s.A * min(1.0, 0.038 * E / (Fy * Dt) + 2 / 3)
        Ae = c.step("A_e", r"A_g\left(\frac{0.038E}{F_y D/t} + \frac{2}{3}\right) \le A_g",
                    Ae, Kind.AREA, f"{SPEC} §E7.2", D_t=(Dt, Kind.DIMENSIONLESS))
    else:
        lost = 0.0
        for b in (s.flat_width, s.flat_depth):
            lam = b / t
            lam_r = 1.40 * math.sqrt(E / Fy)
            if lam > lam_r:
                Fel = (1.38 * lam_r / lam) ** 2 * Fy
                be = b * (1 - 0.20 * math.sqrt(Fel / Fy)) * math.sqrt(Fel / Fy)
                lost += 2 * (b - be) * t
        Ae = c.step("A_e", r"A_g - \sum (b - b_e) t", s.A - lost, Kind.AREA,
                    f"{SPEC} §E7.1, Table E7.1 (c_1 = 0.20, c_2 = 1.38)")
    pn = c.step("P_n", "F_y A_e", Fy * Ae, Kind.FORCE, clause)
    return c.available(pn, PHI_09, Kind.FORCE, clause, "P_n")


def _rect_flexure(c: Calc, s: TubeSection, axis: str) -> float:
    """φM_n about y (flanges are the walls normal to z, width B) or z (§F7.1 to §F7.3)."""
    E, Fy, t = E_STEEL, s.Fy, s.t
    if axis == "y":
        Z, S, b, h = s.Zy, s.Sy, s.flat_width, s.flat_depth
    else:
        Z, S, b, h = s.Zz, s.Sz, s.flat_depth, s.flat_width
    clause = f"{SPEC} §F7"
    Mp = c.step(rf"M_{{p,{axis}}}", "F_y Z", Fy * Z, Kind.MOMENT, f"{SPEC} §F7.1")
    mn = Mp
    lam, lp, lr = b / t, 1.12 * math.sqrt(E / Fy), 1.40 * math.sqrt(E / Fy)
    if lam > lp:
        if lam <= lr:
            m = Mp - (Mp - Fy * S) * (3.57 * lam * math.sqrt(Fy / E) - 4.0)
            mn = min(mn, c.step(rf"M_{{n,FLB,{axis}}}",
                                r"M_p - (M_p - F_y S)(3.57 \frac{b}{t}\sqrt{F_y/E} - 4.0)",
                                m, Kind.MOMENT, f"{SPEC} §F7.2(b)"))
        else:
            be = min(b, 1.92 * t * math.sqrt(E / Fy) * (1 - 0.38 / lam * math.sqrt(E / Fy)))
            Se = _effective_modulus(s, axis, b, be)
            mn = min(mn, c.step(rf"M_{{n,FLB,{axis}}}", "F_y S_e", Fy * Se, Kind.MOMENT,
                                f"{SPEC} §F7.2(c)", b_e=(be, Kind.LENGTH)))
    lam_w, lpw, lrw = h / t, 2.42 * math.sqrt(E / Fy), 5.70 * math.sqrt(E / Fy)
    if lam_w > lpw:
        m = Mp - (Mp - Fy * S) * (0.305 * lam_w * math.sqrt(Fy / E) - 0.738)
        mn = min(mn, c.step(rf"M_{{n,WLB,{axis}}}",
                            r"M_p - (M_p - F_y S)(0.305 \frac{h}{t}\sqrt{F_y/E} - 0.738)",
                            m, Kind.MOMENT, f"{SPEC} §F7.3(b)" + (
                                " (h/t > λ_r: slender web outside this check)"
                                if lam_w > lrw else "")))
    mn = c.step(rf"M_{{n,{axis}}}", r"\min", mn, Kind.MOMENT, clause)
    return c.available(mn, PHI_09, Kind.MOMENT, clause, f"M_{{n,{axis}}}")


def _effective_modulus(s: TubeSection, axis: str, b: float, be: float) -> float:
    """S_e with the compression flange reduced to b_e (centered loss), §F7.2(c)."""
    loss = (b - be) * s.t
    if axis == "y":
        zf = (s.H - s.t) / 2
        A, In = s.A - loss, s.Iy
        zc = -loss * zf / A  # the centroid moves away from the compression flange
        I_e = In - loss * zf ** 2 - A * zc ** 2
        return I_e / (s.H / 2 + abs(zc))
    yf = (s.B - s.t) / 2
    A, In = s.A - loss, s.Iz
    yc = -loss * yf / A
    I_e = In - loss * yf ** 2 - A * yc ** 2
    return I_e / (s.B / 2 + abs(yc))


def _round_flexure(c: Calc, s: TubeSection) -> float:
    E, Fy = E_STEEL, s.Fy
    Dt = s.B / s.t
    clause = f"{SPEC} §F8"
    Mp = c.step("M_p", "F_y Z", Fy * s.Zy, Kind.MOMENT, f"{SPEC} §F8.1")
    if Dt <= 0.07 * E / Fy:
        mn = Mp
    elif Dt <= 0.31 * E / Fy:
        mn = c.step("M_n", r"\left(\frac{0.021E}{D/t} + F_y\right) S",
                    (0.021 * E / Dt + Fy) * s.Sy, Kind.MOMENT, f"{SPEC} §F8.2(b)")
    else:
        mn = c.step("M_n", r"\frac{0.33E}{D/t} S", 0.33 * E / Dt * s.Sy, Kind.MOMENT,
                    f"{SPEC} §F8.2(c)" + (" (D/t > 0.45E/F_y: outside §F8)"
                                          if Dt > 0.45 * E / Fy else ""))
    return c.available(min(mn, Mp), PHI_09, Kind.MOMENT, clause, "M_n")


def _shear(c: Calc, s: TubeSection, axis: str) -> float:
    """φV_n along y or z (§G4 with k_v = 5, §G5 without the length term)."""
    E, Fy, t = E_STEEL, s.Fy, s.t
    if s.round:
        Dt = s.B / t
        Fcr = c.step("F_{cr}", r"\min\left(\frac{0.78E}{(D/t)^{3/2}}, 0.6F_y\right)",
                     min(0.78 * E / Dt ** 1.5, 0.6 * Fy), Kind.STRESS, f"{SPEC} §G5")
        vn = c.step("V_n", "F_{cr} A_g/2", Fcr * s.A / 2, Kind.FORCE, f"{SPEC} Eq. G5-1")
        return c.available(vn, PHI_09, Kind.FORCE, f"{SPEC} §G5", "V_n")
    # shear along z is taken by the two webs of depth H (normal to y)
    h = s.flat_depth if axis == "z" else s.flat_width
    lam, kv = h / t, 5.0
    if lam <= 1.10 * math.sqrt(kv * E / Fy):
        cv = 1.0
    elif lam <= 1.37 * math.sqrt(kv * E / Fy):
        cv = 1.10 * math.sqrt(kv * E / Fy) / lam
    else:
        cv = 1.51 * kv * E / (lam ** 2 * Fy)
    cv = c.step("C_{v2}", "§G2.2", cv, clause=f"{SPEC} §G2.2", h_t=(lam, Kind.DIMENSIONLESS))
    vn = c.step(rf"V_{{n,{axis}}}", r"0.6 F_y (2 h t) C_{v2}", 0.6 * Fy * 2 * h * t * cv,
                Kind.FORCE, f"{SPEC} §G4")
    return c.available(vn, PHI_09, Kind.FORCE, f"{SPEC} §G4", f"V_{{n,{axis}}}")


def _torsion(c: Calc, s: TubeSection) -> float:
    E, Fy, t = E_STEEL, s.Fy, s.t
    if s.round:
        Dt = s.B / t
        Fcr = min(0.6 * E / Dt ** 1.5, 0.6 * Fy)
        expr = r"\min\left(\frac{0.60E}{(D/t)^{3/2}}, 0.6F_y\right)"
    else:
        h = max(s.flat_width, s.flat_depth)
        lam = h / t
        if lam <= 2.45 * math.sqrt(E / Fy):
            Fcr = 0.6 * Fy
        elif lam <= 3.07 * math.sqrt(E / Fy):
            Fcr = 0.6 * Fy * 2.45 * math.sqrt(E / Fy) / lam
        else:
            Fcr = 0.458 * math.pi ** 2 * E / lam ** 2
        expr = r"§H3.1(b)"
    Fcr = c.step("F_{cr,T}", expr, Fcr, Kind.STRESS, f"{SPEC} §H3.1")
    tn = c.step("T_n", "F_{cr} C", Fcr * s.C, Kind.MOMENT, f"{SPEC} Eq. H3-1",
                C=(s.C, Kind.SECTION_MODULUS))
    return c.available(tn, PHI_09, Kind.MOMENT, f"{SPEC} §H3.1", "T_n")


def section_interaction(s: TubeSection, N: float, Vy: float, Vz: float, T: float,
                        My: float, Mz: float, method: Method, combo: str = ""
                        ) -> CheckResult:
    """Combined forces on the HSS cross-section at the joint (§H1.1, §H3.2).

    ``N`` is positive in tension. The result is the interaction value against 1.0.
    """
    c = Calc(method, combo)
    clause = f"{SPEC} §H1.1, §H3.2"
    Pc = _axial(c, s, N >= 0)
    if s.round:
        Mr = c.step("M_r", r"\sqrt{M_y^2 + M_z^2}", math.hypot(My, Mz), Kind.MOMENT)
        Vr = c.step("V_r", r"\sqrt{V_y^2 + V_z^2}", math.hypot(Vy, Vz), Kind.FORCE)
        Mc = _round_flexure(c, s)
        Vc = _shear(c, s, "z")
        m_ratio = Mr / Mc
        v_ratio = Vr / Vc
    else:
        Mcy = _rect_flexure(c, s, "y")
        Mcz = _rect_flexure(c, s, "z")
        Vcy = _shear(c, s, "y")
        Vcz = _shear(c, s, "z")
        m_ratio = c.step(r"\frac{M_r}{M_c}", r"\frac{M_y}{M_{c,y}} + \frac{M_z}{M_{c,z}}",
                         abs(My) / Mcy + abs(Mz) / Mcz, clause=f"{SPEC} §H1.1")
        v_ratio = c.step(r"\frac{V_r}{V_c}", r"\max(V_y/V_{c,y}, V_z/V_{c,z})",
                         max(abs(Vy) / Vcy, abs(Vz) / Vcz))
    Tc = _torsion(c, s)
    p_ratio = abs(N) / Pc
    if abs(T) > 0.2 * Tc:
        value = c.step(r"\eta", r"\frac{P_r}{P_c} + \frac{M_r}{M_c} + "
                       r"\left(\frac{V_r}{V_c} + \frac{T_r}{T_c}\right)^2",
                       p_ratio + m_ratio + (v_ratio + abs(T) / Tc) ** 2,
                       clause=f"{SPEC} Eq. H3-6", T_r=(abs(T), Kind.MOMENT))
    else:
        if p_ratio >= 0.2:
            value = p_ratio + 8 / 9 * m_ratio
            expr = r"\frac{P_r}{P_c} + \frac{8}{9}\frac{M_r}{M_c}"
        else:
            value = p_ratio / 2 + m_ratio
            expr = r"\frac{P_r}{2P_c} + \frac{M_r}{M_c}"
        # shear does not enter Eq. H1-1; it is added when it governs alone
        value = c.step(r"\eta", expr + r";\ \ge V_r/V_c", max(value, v_ratio),
                       clause=f"{SPEC} Eq. H1-1, §G")
    return c.result("hss.section_interaction", clause, value, 1.0, Kind.DIMENSIONLESS)
