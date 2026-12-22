# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Uniform Force Method: interface forces of a corner gusset (AISC Manual Part 13).

The gusset of a brace at a beam-column joint has one edge on the beam and one on the
column. With the brace at the angle θ from the vertical, ``eb`` half the beam depth and
``ec`` half the column depth (zero for a column web), interface forces without moments
need the centroids α (on the beam, from the column face) and β (on the column, from the
beam flange) that satisfy α − β tan θ = eb tan θ − ec (Eq. 13-1). The actual centroids
ᾱ and β̄ seldom do, and the moment that is left goes to:

* the beam edge, when the gusset is bolted to the column, the flexible edge:
  β = β̄ (Eq. 13-20 to 13-22). On a column web (``ec = 0``) there is no normal force on
  the column edge, so α = ᾱ leaves no moment on either edge (AISC Design Guide 29,
  Example 5.5);
* both edges, when both are welded: the centroids that minimise the eccentricities
  (Eq. 13-22, 13-24 and 13-26 to 13-29).

Special cases:

* 1, work point away from the intersection of the member axes: the couple M = P e is
  added with the distribution of Design Guide 29 §4.2.2 (Eq. 4-5 to 4-8), which gives
  η M to the beam and (1 − η) M to the column. With η = 1, a column web, it matches the
  Manual;
* 2, part of the vertical force of the beam edge moved to the column edge
  (Eq. 13-13; Design Guide 29 Eq. 4-10);
* 3, gusset without connection to the column: the whole force on the beam edge
  (Eq. 13-14, with ``ec`` when it is not zero).

Forces are for a unit brace force, tension positive: multiply them by P.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

__all__ = ["GussetForces", "uniform_forces"]


@dataclass(frozen=True)
class GussetForces:
    """Interface forces for a unit brace tension.

    ``Hb``, ``Vb``, ``Mb``: shear, normal (tension positive) and moment on the edge of
    the beam; ``Vc``, ``Hc``, ``Mc``: shear, normal (tension positive) and moment on the
    edge of the column. ``M_beam`` and ``M_column`` are the couples that an eccentric
    work point leaves in the members.
    """

    Hb: float
    Vb: float
    Mb: float
    Vc: float
    Hc: float
    Mc: float
    alpha: float
    beta: float
    alpha_bar: float
    beta_bar: float
    ec: float
    eb: float
    M_beam: float = 0.0
    M_column: float = 0.0

    def scaled(self, P: float) -> dict[str, float]:
        """The forces and moments for the brace force ``P``."""
        return {k: P * getattr(self, k)
                for k in ("Hb", "Vb", "Mb", "Vc", "Hc", "Mc", "M_beam", "M_column")}


def _centroids(tan: float, ec: float, eb: float, a_bar: float, b_bar: float,
               welded_column: bool) -> tuple[float, float]:
    """(α, β) that satisfy Eq. 13-1 for the actual centroids."""
    K = eb * tan - ec
    if ec == 0.0:
        return a_bar, (a_bar - K) / tan
    if not welded_column:
        return K + b_bar * tan, b_bar
    ratio = a_bar / b_bar
    D = tan**2 + ratio**2
    Kp = a_bar * (tan + ratio)
    return (Kp * tan + K * ratio**2) / D, (Kp - K * tan) / D


def uniform_forces(theta: float, ec: float, eb: float, alpha_bar: float,
                   beta_bar: float | None, welded_column: bool = False, transfer: float = 0.0,
                   eccentricity: float = 0.0, eta: float = 1.0) -> GussetForces:
    """Interface forces for a unit brace tension.

    ``theta`` in radians from the vertical. ``beta_bar`` None: no connection to the column
    (Special Case 3). ``transfer``: fraction of V_b moved to the column edge (Special Case
    2). ``eccentricity``: e = (eb − y) sin θ − (ec − x) cos θ, the distance from the
    intersection of the member axes to the brace line, with (x, y) the work point as in
    Design Guide 29 §4.2.2 (Special Case 1); the fraction ``eta`` of P e goes to the beam.
    """
    sin, cos, tan = math.sin(theta), math.cos(theta), math.tan(theta)
    if beta_bar is None:
        if transfer:
            raise ValueError("a gusset without connection to the column has no Special Case 2")
        # moment of the brace force about the centroid of the beam edge
        m = eb * sin - (ec + alpha_bar) * cos - eccentricity
        return GussetForces(sin, cos, m, 0.0, 0.0, 0.0, eb * tan - ec, 0.0, alpha_bar, 0.0,
                            ec, eb, M_beam=eccentricity)
    alpha, beta = _centroids(tan, ec, eb, alpha_bar, beta_bar, welded_column)
    r = math.hypot(alpha + ec, beta + eb)
    Vc, Hc, Vb, Hb = beta / r, ec / r, eb / r, alpha / r
    if eccentricity:
        h = (1 - eta) * eccentricity / (beta + eb)
        v = (eccentricity - h * beta) / alpha
        Hc, Hb, Vc, Vb = Hc + h, Hb - h, Vc + v, Vb - v
    delta = transfer * Vb
    return GussetForces(
        Hb=Hb, Vb=Vb - delta, Mb=Vb * (alpha - alpha_bar) + delta * alpha_bar,
        Vc=Vc + delta, Hc=Hc, Mc=Hc * (beta - beta_bar), alpha=alpha, beta=beta,
        alpha_bar=alpha_bar, beta_bar=beta_bar, ec=ec, eb=eb,
        M_beam=eta * eccentricity, M_column=(1 - eta) * eccentricity)
