# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Bolt groups with eccentricity normal to the faying surface, and stiffened panels."""

import math

import pytest

from openconex.kernel.bolt_normal import BoltRow, elastic_tensions, pivot_tensions
from openconex.kernel.design import Method
from openconex.kernel.yield_line import equivalent_tstub_width, panel_strength, stiffened_panel
from openconex.units import Kind, from_internal, to_internal


def test_dg24_example_4_1_pivot_at_hss_face():
    """DG24 Ex. 4.1: Pu = 45.0 kips (compression), Mu = 324 kip-in, bolts 5.50 in. from
    the column axis, compression at the HSS face 4.00 in. from it: 2Tu = 15.2 kips."""
    kip = lambda v: to_internal(v, "kip", Kind.FORCE)  # noqa: E731
    inch = lambda v: to_internal(v, "in", Kind.LENGTH)  # noqa: E731
    rows = [BoltRow(inch(5.5), 2, 1.0)]
    sol = pivot_tensions(rows, inch(-4.0), -kip(45.0), kip(324.0) * inch(1.0))
    assert from_internal(2 * sol.tensions[0], Kind.FORCE, "kip") == pytest.approx(15.2, abs=0.05)
    # Cu = Pu + 2Tu = 60.2 kips (DG24)
    assert from_internal(sol.compression, Kind.FORCE, "kip") == pytest.approx(60.2, abs=0.1)


def _equilibrium(rows, b, z0, z1, N, M, sol):
    F = sum(t * r.count for t, r in zip(sol.tensions, rows, strict=True)) - sol.compression
    Mo = sum(t * r.count * r.z for t, r in zip(sol.tensions, rows, strict=True)) \
        - sol.compression * sol.compression_z
    return F, Mo


@pytest.mark.parametrize(("N", "M"), [(0.0, 5e8), (-4e5, 8e8), (2e5, 3e8), (-2e5, -6e8)])
def test_elastic_equilibrium(N, M):
    Ab = 792.0
    rows = [BoltRow(z, 2, Ab) for z in (-1080.0, -810.0, -540.0, -270.0, 0.0, 270.0, 540.0,
                                         810.0, 1080.0)]
    sol = elastic_tensions(rows, -1140.0, 1140.0, 800.0, N, M)
    F, Mo = _equilibrium(rows, 800.0, -1140.0, 1140.0, N, M, sol)
    assert F == pytest.approx(N, abs=1e-6 * abs(M) / 1000 + 1e-3)
    assert Mo == pytest.approx(M, rel=1e-6)
    assert all(t >= 0 for t in sol.tensions)


def test_elastic_single_row_closed_form():
    """Pure moment, one row at d above the bottom of a rectangular contact b × L.

    With the neutral axis at x above the bottom (x < d): b x²/2 = n A (d - x)
    (force) gives x; then T = M / (d - x/3).
    """
    n, A, b, d = 2, 792.0, 300.0, 400.0
    rows = [BoltRow(d, n, A)]
    M = 2.0e8
    sol = elastic_tensions(rows, 0.0, 500.0, b, 0.0, M)
    x = (-n * A + math.sqrt((n * A) ** 2 + 2 * b * n * A * d)) / b
    assert sol.neutral_axis == pytest.approx(x, rel=1e-6)
    assert n * sol.tensions[0] == pytest.approx(M / (d - x / 3), rel=1e-6)
    assert sol.compression == pytest.approx(n * sol.tensions[0], rel=1e-6)


def test_elastic_compression_without_tension():
    rows = [BoltRow(z, 2, 792.0) for z in (-500.0, 0.0, 500.0)]
    sol = elastic_tensions(rows, -600.0, 600.0, 800.0, -1e6, 1e7)
    assert sol.tensions == (0.0, 0.0, 0.0)
    assert sol.compression == pytest.approx(1e6)


def test_concentric_tension_equal_share():
    rows = [BoltRow(z, 2, 792.0) for z in (-500.0, 0.0, 500.0)]
    sol = elastic_tensions(rows, -600.0, 600.0, 800.0, 6e5, 0.0)
    assert sol.tensions == pytest.approx((1e5, 1e5, 1e5))


def test_stiffened_panel_hand_calc_and_tstub_equivalence():
    """Symmetric panel: R_n = m_p (4h/c + 4a/h); the equivalent T-stub has that strength."""
    Fy, t, c, h, a = 345.0, 19.05, 148.0, 130.0, 248.0
    mp = Fy * t * t / 4
    rn = stiffened_panel(c, h, h, a, t, Fy)
    assert rn == pytest.approx(mp * (4 * h / c + 4 * a / h))
    p = equivalent_tstub_width(rn, c, t, Fy)
    assert 2 * mp * p / c == pytest.approx(rn)
    r = panel_strength(c, h, h, a, t, Fy, 1.0e5, Method.LRFD)
    assert r.capacity == pytest.approx(0.9 * rn)
    # closer stiffeners make the panel stronger
    assert stiffened_panel(c, 0.5 * h, 0.5 * h, a, t, Fy) > rn
