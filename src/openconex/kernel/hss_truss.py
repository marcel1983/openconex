# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Nominal strengths of welded HSS-to-HSS joints (T, Y, cross and K).

Plain formulas without trace; :mod:`openconex.connections.truss.hss_joint` builds the
checks with them. Sources:

* AISC 360-22 Tables K3.1 (round), K3.2 (rectangular K), K4.1 and K4.2 (moments) and
  K5.1 and K5.2 (weld effective lengths);
* AISC Design Guide 24, 2nd ed., Tables 9-2 and 10-2 for the limit states of
  rectangular T-, Y- and cross-connections that 360-22 sends to Chapter J.

Axial strengths with ``_n`` in the name are components normal to the chord (P_n sin θ);
the others are along the branch. ``theta`` is in radians.
"""

from __future__ import annotations

import math

from openconex.core.materials import E_STEEL

__all__ = [
    "beta_eff",
    "eccentricity",
    "effective_width",
    "gap_from_eccentricity",
    "rect_distortion",
    "rect_k_plastification_n",
    "rect_moment_plastification_ip",
    "rect_moment_plastification_op",
    "rect_overlap_yielding",
    "rect_plastification_n",
    "round_gap_factor",
    "round_k_plastification_n",
    "round_moment_plastification_ip",
    "round_moment_plastification_op",
    "round_moment_punching_ip",
    "round_moment_punching_op",
    "round_punching",
    "round_ty_plastification_n",
    "round_x_plastification_n",
    "sidewall_buckling_n",
    "sidewall_crippling_n",
    "sidewall_yielding_n",
    "weld_length_k_gap",
    "weld_length_overlapping",
    "weld_length_round",
]


# ---------------------------------------------------------------- geometry

def _node(theta1: float, theta2: float) -> float:
    return math.sin(theta1) * math.sin(theta2) / math.sin(theta1 + theta2)


def eccentricity(H: float, half1: float, half2: float, theta1: float, theta2: float,
                 gap: float) -> float:
    """Noding eccentricity e of a K-joint (DG24 Eq. 9-2), positive away from the branches.

    ``half1`` and ``half2`` are half the footprint lengths H_b/(2 sin θ); ``gap`` is
    negative when the branches overlap."""
    return (half1 + half2 + gap) * _node(theta1, theta2) - H / 2


def gap_from_eccentricity(H: float, half1: float, half2: float, theta1: float,
                          theta2: float, e: float) -> float:
    """Gap (positive) or overlap (negative) between the branch toes (DG24 Eq. 9-1)."""
    return (e + H / 2) / _node(theta1, theta2) - (half1 + half2)


# ---------------------------------------------------------------- round chord

def round_punching(Fy: float, t: float, Db: float, theta: float) -> float:
    """Shear yielding of the chord wall (Eq. K3-1), along the branch."""
    s = math.sin(theta)
    return 0.6 * Fy * t * math.pi * Db * (1 + s) / (2 * s * s)


def round_ty_plastification_n(Fy: float, t: float, beta: float, gamma: float,
                              Qf: float) -> float:
    """T- and Y-connections (Eq. K3-2)."""
    return Fy * t * t * (3.1 + 15.6 * beta ** 2) * gamma ** 0.2 * Qf


def round_x_plastification_n(Fy: float, t: float, beta: float, Qf: float) -> float:
    """Cross-connections (Eq. K3-3)."""
    return Fy * t * t * 5.7 / (1 - 0.81 * beta) * Qf


def round_gap_factor(gamma: float, gap: float, t: float) -> float:
    """Q_g (Eq. K3-6); ``gap`` is negative for an overlap."""
    return gamma ** 0.2 * (1 + 0.024 * gamma ** 1.2 / (math.exp(0.5 * gap / t - 1.33) + 1))


def round_k_plastification_n(Fy: float, t: float, beta_comp: float, Qg: float,
                             Qf: float) -> float:
    """K-connections with gap or overlap (Eq. K3-4), for both branches (Eq. K3-5)."""
    return Fy * t * t * (2.0 + 11.33 * beta_comp) * Qg * Qf


def round_moment_plastification_ip(Fy: float, t: float, beta: float, gamma: float, Db: float,
                                   theta: float, Qf: float) -> float:
    """Eq. K4-1."""
    return 5.39 * Fy * t * t * math.sqrt(gamma) * beta * Db / math.sin(theta) * Qf


def round_moment_punching_ip(Fy: float, t: float, Db: float, theta: float) -> float:
    """Eq. K4-2."""
    s = math.sin(theta)
    return 0.6 * Fy * t * Db ** 2 * (1 + 3 * s) / (4 * s * s)


def round_moment_plastification_op(Fy: float, t: float, beta: float, Db: float,
                                   theta: float, Qf: float) -> float:
    """Eq. K4-3."""
    return Fy * t * t * Db / math.sin(theta) * 3.0 / (1 - 0.81 * beta) * Qf


def round_moment_punching_op(Fy: float, t: float, Db: float, theta: float) -> float:
    """Eq. K4-4."""
    s = math.sin(theta)
    return 0.6 * Fy * t * Db ** 2 * (3 + s) / (4 * s * s)


# ---------------------------------------------------------------- rectangular chord

def beta_eff(B: float, branches: list[tuple[float, float]]) -> float:
    """Effective width ratio of a K-connection (Eq. K3-16); ``branches`` as (B_b, H_b)."""
    return sum(b + h for b, h in branches) / (4 * B)


def effective_width(B: float, t: float, Fy: float, Bb: float, tb: float,
                    Fyb: float) -> float:
    """Width of a transverse branch wall that is effective on a wall of width B and
    thickness t (Eqs. K1-1, K3-13 and K3-14)."""
    return min(10 / (B / t) * Fy * t / (Fyb * tb) * Bb, Bb)


def rect_plastification_n(Fy: float, t: float, beta: float, eta: float, Qf: float) -> float:
    """Yield lines of the connecting face (DG24 Eq. 2-2), β < 1."""
    return Fy * t * t * (2 * eta / (1 - beta) + 4 / math.sqrt(1 - beta)) * Qf


def rect_k_plastification_n(Fy: float, t: float, beff: float, gamma: float,
                            Qf: float) -> float:
    """K-connections with gap (Eq. K3-7)."""
    return Fy * t * t * 9.8 * beff * math.sqrt(gamma) * Qf


def sidewall_yielding_n(Fy: float, t: float, lb: float, near_end: bool = False) -> float:
    """Both sidewalls, 2 F_y t (5k + l_b) with k = 1.5t (DG24 Eq. 2-17); 2.5k within H of
    the chord end (Eq. 2-18)."""
    return 2 * Fy * t * ((3.75 if near_end else 7.5) * t + lb)


def sidewall_crippling_n(Fy: float, t: float, H: float, lb: float, Qf: float,
                         near_end: bool = False) -> float:
    """Both sidewalls (DG24 Eq. 2-19), with the full depth H; within H/2 of the chord end,
    Eqs. 2-20 and 2-21."""
    root = math.sqrt(E_STEEL * Fy) * Qf
    if not near_end:
        return 1.6 * t * t * (1 + 3 * lb / H) * root
    if lb / H <= 0.2:
        return 0.8 * t * t * (1 + 3 * lb / H) * root
    return 0.8 * t * t * (0.8 + 4 * lb / H) * root


def sidewall_buckling_n(Fy: float, t: float, H: float, lb: float, theta: float, Qf: float,
                        lend: float | None = None) -> float:
    """Both sidewalls of a cross-connection in compression (DG24 §2.8).

    Eq. 2-23 for l_b < H (halved within H/2 of the chord end); for longer bearing
    lengths each wall is a pinned column of length H - 3t (Eq. 2-22, §E3)."""
    if lb < H:
        rn = 48 * t ** 3 / (H - 3 * t) * math.sqrt(E_STEEL * Fy) * Qf
        return rn / 2 if lend is not None and lend < H / 2 else rn
    slender = math.sqrt(12) * (H / t - 3) / math.sqrt(math.sin(theta))
    Fe = math.pi ** 2 * E_STEEL / slender ** 2
    Fcr = 0.658 ** (Fy / Fe) * Fy if Fy / Fe <= 2.25 else 0.877 * Fe
    k = 3.75 if lend is not None and lend < H else 7.5
    return 2 * Fcr * t * (k * t + lb) * Qf


def rect_overlap_yielding(Fyb: float, tb: float, Bb: float, Hb: float, overlap: float,
                          Beoi: float, Beov: float) -> float:
    """Local yielding of the overlapping branch (Eqs. K3-10 to K3-12), along the branch;
    ``overlap`` in percent."""
    side = 2 * Hb - 4 * tb
    if overlap < 50:
        return Fyb * tb * (overlap / 50 * side + Beoi + Beov)
    if overlap < 80:
        return Fyb * tb * (side + Beoi + Beov)
    return Fyb * tb * (side + Bb + Beov)


def rect_moment_plastification_ip(Fy: float, t: float, beta: float, eta: float,
                                  length: float, Qf: float) -> float:
    """DG24 Eq. 2-6; ``length`` = H_b/sin θ and η = length/B."""
    return Fy * t * t * length * (1 / (2 * eta) + 2 / math.sqrt(1 - beta)
                                  + eta / (1 - beta)) * Qf


def rect_moment_plastification_op(Fy: float, t: float, B: float, Bb: float, Hb: float,
                                  Qf: float) -> float:
    """DG24 Eq. 10-6."""
    r = (1 + Bb / B) / (1 - Bb / B)
    return Fy * t * t * (0.5 * Hb * r + math.sqrt(2 * B * Bb * r)) * Qf


def rect_distortion(Fy: float, t: float, B: float, H: float, Hb: float) -> float:
    """Distortion of the chord cross-section under an unbalanced M_op (Eq. K4-7)."""
    return 2 * Fy * t * (Hb * t + math.sqrt(B * H * t * (B + H)))


# ---------------------------------------------------------------- welds

def weld_length_k_gap(Hb: float, Bb: float, tb: float, theta: float) -> float:
    """Gapped K-connections (Eqs. K5-8 and K5-9), linear between 50° and 60°."""
    deg = math.degrees(theta)
    long = 2 * (Hb - 1.2 * tb) / math.sin(theta)
    short = Bb - 1.2 * tb
    return long + short * (2 - min(max((deg - 50) / 10, 0.0), 1.0))


def weld_length_overlapping(Hb: float, Bb: float, theta_i: float, theta_j: float,
                            overlap: float, Beoi: float, Beov: float) -> float:
    """Overlapping branch (Eqs. K5-10 to K5-12); ``overlap`` in percent. ``Beoi`` and
    ``Beov`` already with the limit of B_b/2 of Table K5.1."""
    ov = overlap / 100
    side = 2 * ((1 - ov) * Hb / math.sin(theta_i) + ov * Hb / math.sin(theta_i + theta_j))
    if overlap < 50:
        return overlap / 50 * side + Beoi + Beov
    if overlap < 80:
        return side + Beoi + Beov
    return side + Bb + Beov


def weld_length_round(Db: float, beta: float, D_t: float, theta: float) -> tuple[float, float]:
    """(l_w, l_e) of a round branch in a T-, Y- or cross-connection: DG24 Eq. 3-12 and
    Eq. K5-16."""
    lw = math.pi * Db * (1 + 1 / math.sin(theta)) / 2
    return lw, min(4 / math.sqrt(2 * beta * D_t), 1.0) * lw
