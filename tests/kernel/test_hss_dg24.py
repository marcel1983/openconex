# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Plates and concentrated forces on rectangular HSS against AISC Design Guide 24.

Numbers from AISC Design Guide 24 (1st ed.) worked examples; only the inputs and
results are used, with their citation.
"""

import math

import pytest

from openconex.kernel import hss
from openconex.kernel.design import Method
from openconex.units import Kind, from_internal, to_internal


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kips(v):
    return from_internal(v, Kind.FORCE, "kip")


def test_example_8_3_sidewall_local_yielding():
    """DG24 Ex. 8.3: Pn sinθ = 2 Fy t (5k + N) = 507 kips (k = 1.5t, N = 21.9 in.)."""
    t = inch(0.233)
    r = hss.sidewall_local_yielding(t, ksi(46), inch(21.9), 0.0, Method.LRFD)
    assert kips(r.capacity) == pytest.approx(507, rel=0.005)


def test_example_8_3_sidewall_buckling():
    """DG24 Ex. 8.3: 48 t³ √(E Fy) Qf/(H - 3t) = 96.1 kips; φ = 0.90 → 86.5 kips."""
    r = hss.sidewall_buckling(inch(0.233), inch(8.0), ksi(46), 1.0, 0.0, Method.LRFD)
    assert kips(r.capacity) == pytest.approx(0.90 * 96.1, rel=0.005)
    r = hss.sidewall_buckling(inch(0.233), inch(8.0), ksi(46), 1.0, 0.0, Method.ASD)
    assert kips(r.capacity) == pytest.approx(96.1 / 1.67, rel=0.005)


def test_example_8_3_effective_width():
    """DG24 Ex. 8.3: b_eoi = (10/(B/t)) (Fy t/(Fyb tb)) Bb = 1.56 in."""
    be = hss.effective_width_yielding(inch(8.0), inch(0.233), ksi(46), inch(8.0), inch(0.349),
                                      ksi(46))
    assert from_internal(be, Kind.LENGTH, "in") == pytest.approx(1.56, abs=0.01)


def test_example_3_2_wall_plastification():
    """DG24 Ex. 3.2 (studs in tension): Bb = 4.50 in., Hb = 0.5 in., Qf = 1 → 98.4 kips."""
    r = hss.wall_plastification(inch(8.0), inch(0.581), ksi(46), inch(4.5), inch(0.5), 1.0,
                                0.0, Method.LRFD)
    assert kips(r.capacity) == pytest.approx(98.4, rel=0.005)


@pytest.mark.parametrize(("method", "Pr", "Fc", "Qf", "expected"), [
    (Method.LRFD, 560.0, 50.0, 0.946, 106.0),
    (Method.ASD, 400.0, 30.0, 0.879, 98.9 / 1.50),
])
def test_example_3_3_wall_plastification(method, Pr, Fc, Qf, expected):
    """DG24 Ex. 3.3 (bolts in tension on an HSS18×18×5/8 column): U, Qf and Pn.

    LRFD: U = 0.271, Qf = 0.946, φRn = 106 kips. ASD: U = 0.322, Qf = 0.879,
    Rn/Ω = 98.9/1.50 kips.
    """
    A = to_internal(41.4, "in**2", Kind.AREA)
    U = hss.chord_utilization(to_internal(Pr, "kip", Kind.FORCE), 0.0, A, 1.0, ksi(50), method)
    assert U == pytest.approx(Pr / (41.4 * Fc), rel=1e-3)
    qf = hss.qf_transverse(U, 5.5 / 18.0, compression=True)
    assert qf == pytest.approx(Qf, abs=0.001)
    r = hss.wall_plastification(inch(18.0), inch(0.625), ksi(50), inch(5.5), inch(6.0), qf,
                                0.0, method)
    assert kips(r.capacity) == pytest.approx(expected, rel=0.006)


def test_qf_limits():
    assert hss.qf_transverse(0.9, 1.0, compression=False) == 1.0
    assert hss.qf_transverse(1.0, 0.2, compression=True) == 0.4
    assert hss.qf_longitudinal(0.5, compression=True) == pytest.approx(1 - 0.3 * 0.5 * 1.5)


def test_punching_range_and_end_distance():
    B, t = inch(12.0), inch(0.233)
    out = hss.wall_punching(B, t, ksi(50), inch(4.0), inch(0.375), 0.0, Method.LRFD)
    assert not out.applicable
    inside = hss.wall_punching(B, t, ksi(50), inch(11.0), inch(0.375), 0.0, Method.LRFD)
    assert inside.applicable
    # DG24 Example 9.5: 6.92 in. for B = 12 in. and β = 0.667
    assert hss.min_end_distance(B, 8 / 12) == pytest.approx(inch(6.92), rel=2e-3)
    assert hss.min_end_distance(B, 0.9) == 0.0


def test_flare_bevel_throat():
    t = inch(0.233)
    assert hss.flare_bevel_throat(t) == pytest.approx(5 / 16 * 2 * t)
    assert hss.flare_bevel_throat(t, "GMAW") == pytest.approx(5 / 8 * 2 * t)


def test_crippling_matches_j10_3_for_two_walls():
    """Two sidewalls of §J10.3 with t_w = t_f = t and d = H - 3t."""
    t, H, Fy, lb = inch(0.25), inch(12.0), ksi(50), inch(6.0)
    r = hss.sidewall_crippling(t, H, Fy, lb, 1.0, 0.0, Method.LRFD)
    from openconex.core.materials import E_STEEL
    one = 0.80 * t * t * (1 + 3 * lb / (H - 3 * t)) * math.sqrt(E_STEEL * Fy)
    assert r.capacity == pytest.approx(0.75 * 2 * one)
