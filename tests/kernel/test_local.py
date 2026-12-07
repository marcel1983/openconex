# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""AISC 360-22 §J10 checks on a W14x90 (Fy = 50 ksi), evaluated by hand in kip-in."""

import math

import pytest

from openconex.core.loads import Method
from openconex.core.model import IShape
from openconex.kernel.local import (
    flange_local_bending,
    panel_zone_shear,
    web_compression_buckling,
    web_local_crippling,
    web_local_yielding,
    web_sidesway_buckling,
)
from openconex.units import Kind, from_internal, to_internal

LRFD, ASD = Method.LRFD, Method.ASD
D, BF, TF, TW, K = 14.0, 14.5, 0.710, 0.440, 1.31
E, FY = 29000.0, 50.0


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kips(v):
    return from_internal(v, Kind.FORCE, "kip")


W14X90 = IShape(name="W14X90", d=inch(D), bf=inch(BF), tf=inch(TF), tw=inch(TW), k_des=inch(K))


def test_flange_local_bending():
    expected = 0.9 * 6.25 * FY * TF**2
    assert kips(flange_local_bending(W14X90, 0.0, LRFD).capacity) == pytest.approx(expected)
    near = flange_local_bending(W14X90, 0.0, LRFD, near_end=True).capacity
    assert kips(near) == pytest.approx(expected / 2)


@pytest.mark.parametrize(("near_end", "factor"), [(False, 5.0), (True, 2.5)])
def test_web_local_yielding(near_end, factor):
    lb = 6.0
    r = web_local_yielding(W14X90, inch(lb), 0.0, LRFD, near_end=near_end)
    assert kips(r.capacity) == pytest.approx(FY * TW * (factor * K + lb))
    asd = web_local_yielding(W14X90, inch(lb), 0.0, ASD, near_end=near_end)
    assert asd.capacity == pytest.approx(r.capacity / 1.5)


@pytest.mark.parametrize(("lb", "near_end"), [(6.0, False), (2.0, True), (6.0, True)])
def test_web_local_crippling(lb, near_end):
    root = math.sqrt(E * FY * TF / TW)
    ratio = (TW / TF) ** 1.5
    if not near_end:
        rn = 0.80 * TW**2 * (1 + 3 * lb / D * ratio) * root
    elif lb / D <= 0.2:
        rn = 0.40 * TW**2 * (1 + 3 * lb / D * ratio) * root
    else:
        rn = 0.40 * TW**2 * (1 + (4 * lb / D - 0.2) * ratio) * root
    r = web_local_crippling(W14X90, inch(lb), 0.0, LRFD, near_end=near_end)
    assert kips(r.capacity) == pytest.approx(0.75 * rn, rel=1e-6)


def test_web_compression_buckling():
    rn = 24 * TW**3 * math.sqrt(E * FY) / (D - 2 * K)
    assert kips(web_compression_buckling(W14X90, 0.0, LRFD).capacity) == \
        pytest.approx(0.9 * rn, rel=1e-6)
    assert kips(web_compression_buckling(W14X90, 0.0, LRFD, near_end=True).capacity) == \
        pytest.approx(0.45 * rn, rel=1e-6)


def test_panel_zone():
    base = 0.60 * FY * D * TW
    py = FY * (2 * BF * TF + (D - 2 * TF) * TW)
    low = panel_zone_shear(W14X90, 0.0, 0.0, LRFD)
    assert kips(low.capacity) == pytest.approx(0.9 * base)
    pr = 0.6 * py
    high = panel_zone_shear(W14X90, to_internal(pr, "kip", Kind.FORCE), 0.0, LRFD)
    assert kips(high.capacity) == pytest.approx(0.9 * base * (1.4 - 0.6), rel=1e-6)
    inel = panel_zone_shear(W14X90, 0.0, 0.0, LRFD, beam_depth=inch(18.0), inelastic=True)
    extra = 1 + 3 * BF * TF**2 / (18.0 * D * TW)
    assert kips(inel.capacity) == pytest.approx(0.9 * base * extra, rel=1e-6)
    with pytest.raises(ValueError):
        panel_zone_shear(W14X90, 0.0, 0.0, LRFD, inelastic=True)


W18X50 = IShape(name="W18X50", d=inch(18.0), bf=inch(7.50), tf=inch(0.570), tw=inch(0.355),
                k_des=inch(0.972))


def _sidesway_hand(l_in, restrained, cr=960000.0):
    """Eq. J10-6 / J10-7 by hand for the W18x50 in kip-in, h = d - 2k_des."""
    h = 18.0 - 2 * 0.972
    ratio = (h / 0.355) / (l_in / 7.50)
    base = cr * 0.355**3 * 0.570 / h**2
    return ratio, base * (1 + 0.4 * ratio**3) if restrained else base * 0.4 * ratio**3


def test_web_sidesway_buckling_restrained_flange():
    ratio, rn = _sidesway_hand(180.0, True)
    assert ratio < 2.3
    r = web_sidesway_buckling(W18X50, inch(180.0), 0.0, LRFD)
    assert r.applicable
    assert kips(r.capacity) == pytest.approx(0.85 * rn, rel=1e-3)
    assert kips(web_sidesway_buckling(W18X50, inch(180.0), 0.0, ASD).capacity) == \
        pytest.approx(rn / 1.76, rel=1e-3)
    # |M_r| >= M_y halves C_r
    half = web_sidesway_buckling(W18X50, inch(180.0), 0.0, LRFD, yielded=True)
    assert half.capacity == pytest.approx(r.capacity / 2, rel=1e-6)


def test_web_sidesway_buckling_unrestrained_flange():
    ratio, rn = _sidesway_hand(240.0, False)
    assert ratio < 1.7
    r = web_sidesway_buckling(W18X50, inch(240.0), 0.0, LRFD, flange_restrained=False)
    assert kips(r.capacity) == pytest.approx(0.85 * rn, rel=1e-3)


def test_web_sidesway_buckling_does_not_apply_beyond_the_limits():
    # short unbraced length: (h/tw)/(l/bf) above 2.3 (restrained) and 1.7 (free)
    assert _sidesway_hand(36.0, True)[0] > 2.3
    assert not web_sidesway_buckling(W18X50, inch(36.0), 1.0, LRFD).applicable
    assert _sidesway_hand(60.0, False)[0] > 1.7
    assert not web_sidesway_buckling(W18X50, inch(60.0), 1.0, LRFD,
                                     flange_restrained=False).applicable
