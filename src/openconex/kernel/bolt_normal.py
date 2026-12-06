# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Bolt groups with eccentricity normal to the plane of the faying surface.

AISC Manual 16th ed., Part 7 ("Eccentricity Normal to the Plane of the Faying
Surface"): a normal force N (tension positive) and a moment M about an axis in
the faying surface put the bolts above the neutral axis in tension and press
the plates together below it.

* :func:`elastic_tensions` is the elastic method with the neutral axis found by
  equilibrium (the Manual's Case II): the bolts act as elastic springs of area
  A_b, the contact zone as a rectangle of width ``contact_width``, with the
  same modulus and a plane strain distribution.
* :func:`pivot_tensions` puts the compression at a fixed line (for example the
  face of an HSS under a cap plate, AISC Design Guide 24 Example 4.1); the bolt
  tensions are proportional to their distance from it.

Coordinates ``z`` run along the faying surface, across the neutral axis; the
moment is about z = 0 and is positive when it puts tension on the +z side.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["BoltRow", "NormalSolution", "elastic_tensions", "pivot_tensions"]


@dataclass(frozen=True)
class BoltRow:
    z: float
    count: int
    area: float
    """Area of one bolt (A_b)."""


@dataclass(frozen=True)
class NormalSolution:
    tensions: tuple[float, ...]
    """Tension per bolt in each row, same order as the input (>= 0)."""
    compression: float
    """Resultant of the contact pressure (>= 0)."""
    compression_z: float
    """Location of that resultant."""
    contact: tuple[float, float]
    """Extent (z_from, z_to) of the contact zone; equal ends when there is none."""
    neutral_axis: float | None
    """z of zero strain; None for pure tension or compression without bending."""


def _response(rows: list[BoltRow], z0: float, z1: float, width: float, zn: float,
              ) -> tuple[float, float]:
    """Force and moment (about z = 0) per unit curvature for a neutral axis at zn.

    Tension on z > zn: bolts there carry A_b (z - zn); the plates are in contact
    on z < zn with stress (z - zn) (negative).
    """
    f = m = 0.0
    for r in rows:
        if r.z > zn:
            f += r.count * r.area * (r.z - zn)
            m += r.count * r.area * (r.z - zn) * r.z
    top = min(zn, z1)
    if top > z0:
        # ∫ (z - zn) dz and ∫ (z - zn) z dz from z0 to top, times the width
        f += width * ((top ** 2 - z0 ** 2) / 2 - zn * (top - z0))
        m += width * ((top ** 3 - z0 ** 3) / 3 - zn * (top ** 2 - z0 ** 2) / 2)
    return f, m


def _mirror(rows: list[BoltRow]) -> list[BoltRow]:
    return [BoltRow(-r.z, r.count, r.area) for r in rows]


def elastic_tensions(rows: list[BoltRow], contact_from: float, contact_to: float,
                     contact_width: float, N: float, M: float) -> NormalSolution:
    """Elastic bolt tensions with the neutral axis from equilibrium (Manual Part 7, Case II).

    ``contact_from``/``contact_to`` bound the zone where the plates can bear on
    each other (normally the plate ends); ``N`` is positive in tension.
    """
    if M < 0:
        sol = elastic_tensions(_mirror(rows), -contact_to, -contact_from, contact_width, N, -M)
        c0, c1 = sol.contact
        return NormalSolution(sol.tensions, sol.compression, -sol.compression_z, (-c1, -c0),
                              None if sol.neutral_axis is None else -sol.neutral_axis)
    n_bolts = sum(r.count for r in rows)
    if M == 0:
        if N > 0:
            # concentric tension: equal share (the plates separate)
            return NormalSolution(tuple(N / n_bolts for _ in rows), 0.0, 0.0,
                                  (contact_from, contact_from), None)
        zc = (contact_from + contact_to) / 2
        return NormalSolution(tuple(0.0 for _ in rows), -N, zc, (contact_from, contact_to), None)

    z0, z1 = contact_from, contact_to
    span = max(z1 - z0, max(abs(r.z) for r in rows) * 2, 1.0)

    def g(zn: float) -> float:
        f, m = _response(rows, z0, z1, contact_width, zn)
        return m * N - f * M  # zero when M/N = m/f, sign-safe for N = 0

    # the neutral axis lies below the top bolt row (otherwise no bolt in tension)
    hi = max(r.z for r in rows) - 1e-9 * span
    lo = min(z0, min(r.z for r in rows)) - 50 * span
    g_hi, g_lo = g(hi), g(lo)
    if g_hi * g_lo > 0:
        # no equilibrium with bolts in tension: the compression keeps the whole
        # joint in contact (the resultant falls within the contact zone)
        zc = min(max(-M / N, z0), z1) if N < 0 else (z0 + z1) / 2
        return NormalSolution(tuple(0.0 for _ in rows), max(-N, 0.0), zc, (z0, z1), None)
    for _ in range(200):
        mid = (hi + lo) / 2
        g_mid = g(mid)
        if g_mid * g_hi > 0:
            hi, g_hi = mid, g_mid
        else:
            lo, g_lo = mid, g_mid
        if hi - lo < 1e-9 * span:
            break
    zn = (hi + lo) / 2
    _, m = _response(rows, z0, z1, contact_width, zn)
    kappa = M / m
    tensions = tuple(kappa * r.area * (r.z - zn) if r.z > zn else 0.0 for r in rows)
    top = min(zn, z1)
    if top > z0:
        # resultant of the triangular/trapezoidal pressure (z - zn) on [z0, top]
        F = -contact_width * kappa * ((top ** 2 - z0 ** 2) / 2 - zn * (top - z0))
        Mz = -contact_width * kappa * ((top ** 3 - z0 ** 3) / 3 - zn * (top ** 2 - z0 ** 2) / 2)
        zc = Mz / F if F > 0 else z0
        contact = (z0, top)
    else:
        F, zc, contact = 0.0, z0, (z0, z0)
    return NormalSolution(tensions, F, zc, contact, zn)


def pivot_tensions(rows: list[BoltRow], pivot: float, N: float, M: float) -> NormalSolution:
    """Bolt tensions with the compression at a fixed line ``pivot``.

    T_i = k (z_i - pivot) for rows above the pivot, with
    k = (M - pivot N) / Σ n_i (z_i - pivot)²; the compression is C = Σ T - N.
    """
    if M < 0:
        sol = pivot_tensions(_mirror(rows), -pivot, N, -M)
        return NormalSolution(sol.tensions, sol.compression, -sol.compression_z,
                              (-pivot, -pivot), -pivot)
    arm2 = sum(r.count * (r.z - pivot) ** 2 for r in rows if r.z > pivot)
    k = max((M - pivot * N) / arm2, 0.0) if arm2 > 0 else 0.0
    tensions = tuple(k * (r.z - pivot) if r.z > pivot else 0.0 for r in rows)
    total = sum(t * r.count for t, r in zip(tensions, rows, strict=True))
    return NormalSolution(tensions, max(total - N, 0.0), pivot, (pivot, pivot), pivot)
