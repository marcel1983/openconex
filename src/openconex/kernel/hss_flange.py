# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Bolted end plates (flanges) of HSS, AISC Design Guide 24, 2nd ed., §7.3.

* Round HSS (§7.3.1): flange plastification and bolt fracture with prying by the
  method of Igarashi et al. as recalibrated with F_u by Fidalgo and Packer
  (φ = 0.75, Ω = 2.00, DG24 Eqs. 7-9 to 7-16).
* Rectangular HSS with bolts on four sides (§7.3.2): the prying model of AISC
  Manual Part 9 with F_u and the tributary length per bolt p = 2(B + H + πb)/n of
  Thornton (2017), b' = b - d_b/2, p ≤ p_max = 4√(b'(a + b)) and α' ≤ 1.5.
* Rectangular HSS with bolts on two sides (§7.3.3): the same model with
  b' = b - d_b/2 + t (Packer and Henderson) and F_y in place of F_u; p is the plate
  width along the bolt line divided by the bolts on that line.

DG24 develops these methods for axial tension (a small moment is accepted while
the joint has no net compression). For a joint with moment, :func:`bolt_tensions`
finds the tension of each bolt with the elastic method (bolts as springs, contact
between the plates where they are pressed together) and the prying model is
applied to the most loaded bolt: for the round flange through the equivalent axial
force n T_max. This goes beyond the range validated in DG24 and is reported as such.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from openconex.core.checks import CheckResult
from openconex.kernel.design import Calc, Method, Resistance
from openconex.units import Kind

__all__ = ["BoltTensions", "RoundFlange", "bolt_tensions", "round_flange",
           "round_flange_plate", "tee_stub_prying"]

DG24 = "AISC Design Guide 24, 2nd ed."
ROUND = Resistance(0.75, 2.00)
FLANGE = Resistance(0.90, 1.67)


@dataclass(frozen=True)
class RoundFlange:
    r1: float
    r2: float
    r3: float
    k1: float
    k3: float
    f3: float

    @property
    def prying_factor(self) -> float:
        """Bolt force / (P/n): 1 - 1/f3 + 1/(f3 ln(r1/r2)), from DG24 Eq. 7-10."""
        return 1 - 1 / self.f3 + 1 / (self.f3 * math.log(self.r1 / self.r2))


def round_flange(c: Calc, D: float, t: float, b: float, a: float) -> RoundFlange:
    """Parameters of DG24 Eqs. 7-11 to 7-16. DG24 takes the edge distance a equal to
    b; a larger plate is not counted (r1 = D/2 + b + min(a, b))."""
    r1 = c.step("r_1", r"\frac{D}{2} + b + \min(a, b)", D / 2 + b + min(a, b), Kind.LENGTH,
                f"{DG24} Eq. 7-14", D=(D, Kind.LENGTH), b=(b, Kind.LENGTH),
                a=(a, Kind.LENGTH))
    r2 = c.step("r_2", r"\frac{D}{2} + b", D / 2 + b, Kind.LENGTH, f"{DG24} Eq. 7-15")
    r3 = c.step("r_3", r"\frac{D - t}{2}", (D - t) / 2, Kind.LENGTH, f"{DG24} Eq. 7-16",
                t=(t, Kind.THICKNESS))
    k1 = c.step("k_1", r"\ln(r_2/r_3)", math.log(r2 / r3), clause=f"{DG24} Eq. 7-12")
    k3 = c.step("k_3", "k_1 + 2", k1 + 2, clause=f"{DG24} Eq. 7-13")
    f3 = c.step("f_3", r"\frac{1}{2k_1}\left(k_3 + \sqrt{k_3^2 - 4k_1}\right)",
                (k3 + math.sqrt(k3 * k3 - 4 * k1)) / (2 * k1), clause=f"{DG24} Eq. 7-11")
    return RoundFlange(r1, r2, r3, k1, k3, f3)


def round_flange_plate(D: float, t: float, b: float, a: float, tp: float, Fup: float,
                       P: float, method: Method, combo: str = "",
                       steps: Sequence = ()) -> CheckResult:
    """End-plate plastification of a round flange, DG24 Eq. 7-9: P_n = 0.5 F_up t_p² π f3.

    ``P`` is the tension of the joint (or the equivalent n T_max with moment)."""
    c = Calc(method, combo)
    c.steps.extend(steps)
    rf = round_flange(c, D, t, b, a)
    clause = f"{DG24} §7.3.1, Eq. 7-9"
    pn = c.step("P_n", r"0.5 F_{up} t_p^2 \pi f_3", 0.5 * Fup * tp * tp * math.pi * rf.f3,
                Kind.FORCE, clause, F_up=(Fup, Kind.STRESS), t_p=(tp, Kind.THICKNESS))
    cap = c.available(pn, ROUND, Kind.FORCE, clause, "P_n")
    return c.result("hss_flange.round_plate", clause, max(P, 0.0), cap, Kind.FORCE)


def tee_stub_prying(Tc: float, Tr: float, t: float, bp: float, a: float, b: float,
                    db: float, p: float, hole: float, F: float, method: Method,
                    combo: str = "", two_sides: bool = False) -> tuple[CheckResult, float]:
    """Bolt tension with prying in a rectangular HSS end plate (DG24 §7.3.2, §7.3.3).

    ``Tc`` is the available tension per bolt (already reduced for shear, §J3.8),
    ``Tr`` the required tension per bolt without prying, ``bp`` the distance b'
    (b - d_b/2 on four sides; b - d_b/2 + t on two sides), ``F`` the plate F_u (four
    sides) or F_y (two sides). Returns the check (T_r against Q T_c) and α'.
    """
    clause = f"{DG24} §7.3.3" if two_sides else f"{DG24} §7.3.2"
    manual = "AISC Manual 16th ed., Part 9"
    c = Calc(method, combo)
    ap = c.step("a'", r"\min(a, 1.25b) + \frac{d_b}{2}", min(a, 1.25 * b) + db / 2,
                Kind.LENGTH, manual + ", Eq. 9-23", a=(a, Kind.LENGTH), b=(b, Kind.LENGTH))
    bp = c.step("b'", r"b - \frac{d_b}{2} + t" if two_sides else r"b - \frac{d_b}{2}", bp,
                Kind.LENGTH, f"{DG24} Eq. 7-21" if two_sides else manual + ", Eq. 9-24")
    rho = c.step(r"\rho", "b'/a'", bp / ap, clause=manual + ", Eq. 9-29")
    delta = c.step(r"\delta", "1 - d_h/p", 1 - hole / p, clause=manual + ", Eq. 9-28",
                   p=(p, Kind.LENGTH), d_h=(hole, Kind.LENGTH))
    if method is Method.LRFD:
        tc = c.step("t_c", r"\sqrt{\frac{4 T_c b'}{\phi_b p F}}",
                    math.sqrt(4 * Tc * bp / (FLANGE.phi * p * F)), Kind.THICKNESS,
                    manual + ", Eq. 9-30a", T_c=(Tc, Kind.FORCE), F=(F, Kind.STRESS))
    else:
        tc = c.step("t_c", r"\sqrt{\frac{\Omega_b 4 T_c b'}{p F}}",
                    math.sqrt(FLANGE.omega * 4 * Tc * bp / (p * F)), Kind.THICKNESS,
                    manual + ", Eq. 9-30b", T_c=(Tc, Kind.FORCE), F=(F, Kind.STRESS))
    alpha = c.step(r"\alpha'", r"\frac{1}{\delta(1+\rho)}\left[\left(\frac{t_c}{t}\right)^2"
                   r" - 1\right]", ((tc / t) ** 2 - 1) / (delta * (1 + rho)),
                   clause=manual + ", Eq. 9-38", t=(t, Kind.THICKNESS))
    if alpha <= 0:
        q = 1.0
    elif alpha <= 1:
        q = (t / tc) ** 2 * (1 + delta * alpha)
    else:
        q = (t / tc) ** 2 * (1 + delta)
    q = c.step("Q", r"(t/t_c)^2(1 + \delta\min(\alpha', 1)) \le 1", min(q, 1.0),
               clause=manual + ", Eq. 9-39")
    cap = c.step("T_{c,adj}", "Q T_c", q * Tc, Kind.FORCE, manual + ", Eq. 9-40")
    return c.result("hss_flange.prying", clause, max(Tr, 0.0), cap, Kind.FORCE), alpha


@dataclass(frozen=True)
class BoltTensions:
    tensions: tuple[float, ...]
    """Tension of each bolt (≥ 0), same order as the input."""
    compression: float
    """Resultant of the contact pressure between the plates (≥ 0)."""
    plane: tuple[float, float, float]
    """Strain plane (ε0, κ_y, κ_z): ε = ε0 + κ_y z + κ_z y (arbitrary scale)."""


def bolt_tensions(bolts: Sequence[tuple[float, float]], area: float,
                  contact: Sequence[tuple[float, float, float]], N: float, My: float,
                  Mz: float) -> BoltTensions:
    """Elastic bolt tensions in a flange under N (tension positive), M_y (tension on
    +z) and M_z (tension on +y), AISC Manual Part 7 extended to two axes.

    The bolts are springs of area ``area`` that only take tension; the plates bear
    on each other through the ``contact`` cells (y, z, area) that only take
    compression; both with the same modulus and a plane strain distribution
    ε = ε0 + κ_y z + κ_z y. Newton iteration on the active cells.
    """
    if not bolts:
        raise ValueError("no bolts")
    n = len(bolts)
    if My == 0 and Mz == 0 and N >= 0:
        return BoltTensions(tuple(N / n for _ in bolts), 0.0, (1.0, 0.0, 0.0))
    fibers = [(y, z, area, True) for y, z in bolts] + [(y, z, a, False) for y, z, a in contact]
    target = (N, My, Mz)
    span = max(max(abs(y), abs(z)) for y, z, *_ in fibers) or 1.0
    ref = abs(N) + (abs(My) + abs(Mz)) / span
    e = [0.0, 0.0, 0.0]
    first = True
    for _ in range(100):
        K = [[0.0] * 3 for _ in range(3)]
        R = [0.0, 0.0, 0.0]
        for y, z, a, bolt in fibers:
            eps = e[0] + e[1] * z + e[2] * y
            # first pass: the whole section active (uncracked); then bolts only in
            # tension and contact cells only in compression
            if not first and ((bolt and eps <= 0) or (not bolt and eps >= 0)):
                continue
            g = (1.0, z, y)
            for i in range(3):
                R[i] += a * eps * g[i]
                for j in range(3):
                    K[i][j] += a * g[i] * g[j]
        res = [target[i] - R[i] for i in range(3)]
        if not first and abs(res[0]) + (abs(res[1]) + abs(res[2])) / span <= 1e-9 * max(ref, 1e-9):
            break
        first = False
        d = _solve3(K, res)
        e = [e[i] + d[i] for i in range(3)]
    else:
        raise ArithmeticError("flange bolt tensions did not converge")
    tensions = tuple(max(0.0, area * (e[0] + e[1] * z + e[2] * y)) for y, z in bolts)
    comp = sum(-a * min(0.0, e[0] + e[1] * z + e[2] * y) for y, z, a in contact)
    return BoltTensions(tensions, comp, (e[0], e[1], e[2]))


def _solve3(K: list[list[float]], r: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting for a 3x3 system."""
    a = [[*row, r[i]] for i, row in enumerate(K)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda i: abs(a[i][col]))
        a[col], a[piv] = a[piv], a[col]
        if abs(a[col][col]) < 1e-300:
            continue
        for i in range(col + 1, 3):
            f = a[i][col] / a[col][col]
            for j in range(col, 4):
                a[i][j] -= f * a[col][j]
    x = [0.0, 0.0, 0.0]
    for i in (2, 1, 0):
        s = a[i][3] - sum(a[i][j] * x[j] for j in range(i + 1, 3))
        x[i] = s / a[i][i] if abs(a[i][i]) > 1e-300 else 0.0
    return x
