# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""W-shape members against the AISC Design Examples and Manual tables (kips and feet)."""

import math

import pytest

from openconex.core.loads import Method
from openconex.core.model import IShape
from openconex.kernel.w_member import (
    beam_column,
    compression,
    flexure,
    w_section,
    web_shear,
)
from tests.bracing.test_corner import IN, KIP, shape

FT, KFT = 12 * IN, KIP * 12 * IN
LRFD, ASD = Method.LRFD, Method.ASD


@pytest.mark.parametrize("name, Lb, Cb, method, strength", [
    # Design Examples v15.0, F.1-2B and F.1-3B (W18x50), F.3B (W21x48)
    ("W18X50", 11.7, 1.01, LRFD, 305), ("W18X50", 11.7, 1.01, ASD, 203),
    ("W18X50", 17.5, 1.30, LRFD, 288), ("W18X50", 17.5, 1.30, ASD, 192),
    ("W21X48", 0.0, 1.0, LRFD, 398), ("W21X48", 0.0, 1.0, ASD, 265),
])
def test_flexure(name, Lb, Cb, method, strength):
    r = flexure(shape(name), 1.0, Lb * FT, method, "x", Cb)
    assert r.capacity / KFT == pytest.approx(strength, rel=0.01)


@pytest.mark.parametrize("name, Lcx, Lcy, method, strength", [
    # Design Examples v15.0, E.1A (W14x132) and E.1B (W14x90)
    ("W14X132", 30, 30, LRFD, 893), ("W14X132", 30, 30, ASD, 594),
    ("W14X90", 30, 15, LRFD, 928), ("W14X90", 30, 15, ASD, 618),
])
def test_compression(name, Lcx, Lcy, method, strength):
    r = compression(shape(name), 1.0, Lcx * FT, Lcy * FT, Lcy * FT, method, "x")
    assert r.capacity / KIP == pytest.approx(strength, rel=0.015)


def test_compression_with_a_slender_web():
    """W16X26: h/t_w = 56.8, more than 1.49 √(E/F_y) = 35.9."""
    s = w_section(shape("W16X26"))
    r = compression(shape("W16X26"), 1.0, 12 * FT, 6 * FT, 6 * FT, LRFD, "x")
    lcr = 6 * FT / s.ry
    fe = math.pi**2 * 29000 / lcr**2
    fn = 50 * 0.658 ** (50 / fe)
    fel = (1.31 * 35.88 / 56.8) ** 2 * 50
    ratio = math.sqrt(fel / fn)
    h, tw = 56.8 * 0.25, 0.25
    ae = 7.68 - h * (1 - ratio * (1 - 0.18 * ratio)) * tw
    assert ae < 7.68
    assert r.capacity / KIP == pytest.approx(0.9 * fn * ae, rel=2e-3)


def test_torsional_buckling():
    """Eq. E4-2 governs with a long length in torsion only."""
    s = w_section(shape("W14X132"))
    r = compression(shape("W14X132"), 1.0, 10 * FT, 10 * FT, 60 * FT, LRFD, "x")
    G, E = 11200 * KIP / IN**2, 29000 * KIP / IN**2
    fe = (math.pi**2 * E * s.Cw / (60 * FT) ** 2 + G * s.J) / (s.Ix + s.Iy)
    fy = 50 * KIP / IN**2
    assert r.capacity == pytest.approx(0.9 * s.A * fy * 0.658 ** (fy / fe), rel=1e-3)


@pytest.mark.parametrize("name, method, strength", [
    # Design Examples v15.0, G.1B (W24x62), and Manual Table 3-2 for a web over 2.24√(E/Fy)
    ("W24X62", LRFD, 306), ("W24X62", ASD, 204), ("W16X26", LRFD, 106), ("W16X26", ASD, 70.5),
])
def test_web_shear(name, method, strength):
    assert web_shear(shape(name), 1.0, method, "x").capacity / KIP == \
        pytest.approx(strength, rel=0.005)


@pytest.mark.parametrize("P, M, equation", [(600.0, 200.0, "a"), (50.0, 200.0, "b")])
def test_interaction(P, M, equation):
    s = shape("W14X132")
    m = flexure(s, 1.0, 10 * FT, LRFD, "x")
    n = compression(s, 1.0, 20 * FT, 10 * FT, 10 * FT, LRFD, "x")
    tension = beam_column(s, P * KIP, M * KFT, 20 * FT, m, n, LRFD, "x").ratio
    push = beam_column(s, -P * KIP, M * KFT, 20 * FT, m, n, LRFD, "x")
    pe = math.pi**2 * 29000 * 1530 / 240**2
    b1 = 1 / (1 - P / pe)
    mc, pc, pt = m.capacity / KFT, n.capacity / KIP, 0.9 * 50 * 38.8
    if equation == "a":
        expected = P / pc + 8 / 9 * b1 * M / mc
    else:
        expected = P / pc / 2 + b1 * M / mc
        assert tension == pytest.approx(P / pt / 2 + M / mc, rel=1e-3)
    assert push.ratio == pytest.approx(expected, rel=2e-3)
    # past the elastic buckling load there is no second-order moment to compute
    huge = beam_column(s, -40000 * KIP, M * KFT, 20 * FT, m, n, LRFD, "x")
    assert huge.ratio > 1


def test_seismic_design_manual_beam():
    """Example 5.3.4: P_u = 112 kips and M_u = 1100 kip-ft on W21x147, H1-1b = 0.820."""
    s = shape("W21X147")
    m = flexure(s, 1.0, 10 * FT, LRFD, "x")
    n = compression(s, 1.0, 25 * FT, 12.5 * FT, 12.5 * FT, LRFD, "x")
    assert m.capacity / KFT == pytest.approx(1400, rel=0.005)
    assert n.capacity / KIP == pytest.approx(1640, rel=0.02)
    # tension side: without the second-order moment
    r = beam_column(s, 112 * KIP, 1100 * KFT, 25 * FT, m, n, LRFD, "x")
    assert r.ratio == pytest.approx(0.820, rel=0.01)


@pytest.mark.parametrize("name", ["W24X55", "W14X730", "W21X147"])
def test_properties_from_the_plates(name):
    known = shape(name)
    a, b = w_section(known), w_section(known.model_copy(update={"name": "built-up"}))
    for key in ("A", "Ix", "Sx", "Zx", "Iy", "rx", "ry", "Cw", "rts", "ho", "web", "flange"):
        assert getattr(b, key) == pytest.approx(getattr(a, key), rel=0.025), key
    assert b.J < 1.1 * a.J


def test_flange_local_buckling_and_noncompact_web():
    thin = IShape(name="PL", d=600, bf=400, tf=12, tw=12, k_des=20)
    s, root = w_section(thin), math.sqrt(200000 / 345)
    assert 0.38 * root < s.flange < root
    fy, x = thin.material.Fy, (s.flange - 0.38 * root) / (0.62 * root)
    mp = fy * s.Zx
    assert flexure(thin, 1.0, 0.0, LRFD, "x").capacity == \
        pytest.approx(0.9 * (mp - (mp - 0.7 * fy * s.Sx) * x), rel=2e-3)
    slender = IShape(name="PL", d=400, bf=400, tf=7, tw=10, k_des=15)
    kc = min(max(4 / math.sqrt(37.0), 0.35), 0.76)
    q = w_section(slender)
    assert flexure(slender, 1.0, 0.0, LRFD, "x").capacity == \
        pytest.approx(0.9 * 0.9 * 199948 * kc * q.Sx / q.flange**2, rel=2e-3)
    with pytest.raises(ValueError, match="noncompact web"):
        flexure(IShape(name="PL", d=1200, bf=400, tf=20, tw=8, k_des=25), 1.0, 0.0, LRFD, "x")
