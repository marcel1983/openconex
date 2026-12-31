# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Wall of a rectangular HSS under a gusset welded along its axis.

The edge of the gusset, of length L and thickness t_p, brings a shear V along the tube, a
normal force N and a moment M in its plane. Limit states of the face (AISC Design Guide 24,
2nd ed., Table 8-2 and Eq. 2-6; AISC 360-22 §K1.3, §J4.2):

* shear of the wall along both sides of the gusset, with the peak force per length;
* yield lines of the face under N, with Q_f (Eq. K1-3); twice for a gusset that goes
  through the tube and is welded to its two faces;
* yield lines under M, on one face, and the linear interaction of both.

Used by the gussets of truss joints on an HSS chord and of braces on an HSS column.
"""

from __future__ import annotations

import math

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import SteelGrade
from openconex.kernel import hss, hss_truss
from openconex.kernel.design import SHEAR_RUPTURE, SHEAR_YIELD, SPEC, Calc
from openconex.kernel.hss import PLASTIFICATION
from openconex.units import Kind

__all__ = ["WALL_KEYS", "gusset_on_wall"]

DG24 = "AISC Design Guide 24, 2nd ed."
T82 = f"{DG24}, Table 8-2"
WALL_KEYS = ("shear", "plastification", "plastification_ip", "face")
"""Keys of :func:`gusset_on_wall`, in its order."""


def gusset_on_wall(B: float, t: float, steel: SteelGrade, tp: float, L: float, N: float,
                   V: float, M: float, stress: float, through: bool, method: Method,
                   combo: str = "", front: float = 1.0) -> dict[str, CheckResult]:
    """Limit states of the face of width ``B`` by key of :data:`WALL_KEYS`.

    ``stress`` is the compression of the loaded face over F_c, negative in tension, and
    ``front`` the fraction of N in the welds of the front face, for the shear of the wall.
    """
    Fy = steel.Fy
    out: dict[str, CheckResult] = {}
    clause = f"{SPEC} §J4.2"
    c = Calc(method, combo)
    Nf = front * abs(N)
    peak = c.step("f", r"\sqrt{\left(\frac{|N|}{L} + \frac{4|M|}{L^2}\right)^2 + "
                  r"\left(\frac{V}{L}\right)^2}", math.hypot(Nf / L + 4 * abs(M) / L**2, V / L),
                  Kind.FORCE_PER_LENGTH, clause, N=(Nf if front != 1.0 else N, Kind.FORCE),
                  V=(V, Kind.FORCE), M=(M, Kind.MOMENT), L=(L, Kind.LENGTH))
    ry = c.available(c.step("r_{n,y}", r"2 \times 0.60 F_y t", 1.2 * Fy * t,
                            Kind.FORCE_PER_LENGTH, f"{clause}(a)", t=(t, Kind.THICKNESS)),
                     SHEAR_YIELD, Kind.FORCE_PER_LENGTH, clause, "r_{n,y}")
    ru = c.available(c.step("r_{n,u}", r"2 \times 0.60 F_u t", 1.2 * steel.Fu * t,
                            Kind.FORCE_PER_LENGTH, f"{clause}(b)"),
                     SHEAR_RUPTURE, Kind.FORCE_PER_LENGTH, clause, "r_{n,u}")
    out["shear"] = c.result("x", clause, peak, min(ry, ru), Kind.FORCE_PER_LENGTH)

    def face(clause: str) -> tuple[Calc, float]:
        c = Calc(method, combo)
        c.step(r"\beta", "t_p/B", tp / B, clause=T82, t_p=(tp, Kind.THICKNESS),
               B=(B, Kind.LENGTH))
        U = c.step("U", r"\left|\frac{P_{ro}}{F_c A_g} + \frac{M_{ro}}{F_c S}\right| \le 1.0",
                   min(max(stress, 0.0), 1.0), clause=f"{SPEC} Eq. K1-6")
        return c, c.step("Q_f", r"1.0 - 0.3 U (1 + U)\ (1.0\ \text{in tension})",
                         hss.qf_longitudinal(U, stress > 0), clause=f"{SPEC} Eq. K1-3")

    beta = tp / B
    clause = f"{T82}, limit state {10 if through else 7}"
    c, Qf = face(clause)
    k = 2 if through else 1
    rn = c.step("R_n", (r"2 " if through else "")
                + r"F_y t^2 \left[\frac{2 l_b/B}{1 - \beta} + "
                r"\frac{4}{\sqrt{1 - \beta}}\right] Q_f",
                k * Fy * t**2 * (2 * L / B / (1 - beta) + 4 / math.sqrt(1 - beta)) * Qf,
                Kind.FORCE, clause, l_b=(L, Kind.LENGTH), t=(t, Kind.THICKNESS),
                F_y=(Fy, Kind.STRESS))
    normal = c.result("x", clause, abs(N), c.available(rn, PLASTIFICATION, Kind.FORCE, clause),
                      Kind.FORCE)
    clause = f"{T82}; {DG24}, Eq. 2-6"
    c, Qf = face(clause)
    mn = c.step("M_n", r"F_y t^2 l_b \left[\frac{B}{2 l_b} + \frac{2}{\sqrt{1 - \beta}} + "
                r"\frac{l_b/B}{1 - \beta}\right] Q_f",
                hss_truss.rect_moment_plastification_ip(Fy, t, beta, L / B, L, Qf), Kind.MOMENT,
                clause, l_b=(L, Kind.LENGTH), t=(t, Kind.THICKNESS), F_y=(Fy, Kind.STRESS))
    moment = c.result("x", clause, abs(M),
                      c.available(mn, PLASTIFICATION, Kind.MOMENT, clause, "M_n"), Kind.MOMENT)
    clause = f"{T82}; {DG24}, Eq. 2-6 (linear interaction)"
    c = Calc(method, combo)
    both = c.step(r"\eta", r"\frac{N}{R_c} + \frac{M}{M_c}", normal.ratio + moment.ratio,
                  clause=clause)
    out["plastification"], out["plastification_ip"] = normal, moment
    out["face"] = c.result("x", clause, both, 1.0, Kind.DIMENSIONLESS)
    return out
