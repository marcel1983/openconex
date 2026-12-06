# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Yield-line strength of a bolted plate panel framed by stiffeners.

A bolt in tension at distance ``c`` from a support line (a welded face, a
member leg) and between two stiffeners at distances ``h1`` and ``h2``, with a
free edge beyond the bolt, forms three rigid regions: a triangle hinged on the
support line and two quadrilaterals hinged on the stiffeners, joined by
positive lines from the bolt to the panel corners and from the bolt to the
free edge. The virtual-work upper bound is

    R_n = m_p [2 (h1 + h2)/c + 2 a/h1 + 2 a/h2],   m_p = F_y t²/4,

with ``a`` the width of the panel from the support line to the free edge. It is
the stiffened counterpart of the T-stub of AISC Manual Part 9 (rational
analysis in the spirit of the yield-line patterns of AISC Design Guides 4 and
16); with one stiffener missing the panel is checked as a T-stub instead.
"""

from __future__ import annotations

from openconex.core.checks import CheckResult
from openconex.kernel.design import Calc, Method, Resistance
from openconex.units import Kind

__all__ = ["equivalent_tstub_width", "panel_strength", "stiffened_panel"]

FLEXURE = Resistance(0.90, 1.67)
CLAUSE = "Rational analysis: yield lines of a stiffened panel (AISC Manual Part 9, DG 4/16)"


def stiffened_panel(c: float, h1: float, h2: float, a: float, t: float, Fy: float) -> float:
    """Nominal yield-line strength R_n of the panel (see the module docstring)."""
    mp = Fy * t * t / 4.0
    return mp * (2 * (h1 + h2) / c + 2 * a / h1 + 2 * a / h2)


def equivalent_tstub_width(Rn: float, c: float, t: float, Fy: float) -> float:
    """Tributary width p of a Part 9 T-stub with the same plastic strength.

    A T-stub of width p yields at R = 2 m_p p / b' with hinges at the bolt and
    the support (no prying); p = R b' / (2 m_p) = 2 R b'/(F_y t²).
    """
    return 2.0 * Rn * c / (Fy * t * t)


def panel_strength(c: float, h1: float, h2: float, a: float, t: float, Fy: float,
                   demand: float, method: Method, combo: str = "") -> CheckResult:
    """Check of the bolt tension against the yield-line strength of its panel."""
    calc = Calc(method, combo)
    mp = calc.step("m_p", "F_y t^2/4", Fy * t * t / 4.0, Kind.FORCE, CLAUSE,
                   F_y=(Fy, Kind.STRESS), t=(t, Kind.THICKNESS))
    rn = calc.step("R_n", r"m_p\left[\frac{2(h_1+h_2)}{c} + \frac{2a}{h_1} + \frac{2a}{h_2}\right]",
                   mp * (2 * (h1 + h2) / c + 2 * a / h1 + 2 * a / h2), Kind.FORCE, CLAUSE,
                   c=(c, Kind.LENGTH), h_1=(h1, Kind.LENGTH), h_2=(h2, Kind.LENGTH),
                   a=(a, Kind.LENGTH))
    return calc.result("plate.yield_line", CLAUSE, demand,
                       calc.available(rn, FLEXURE, Kind.FORCE, CLAUSE), Kind.FORCE)
