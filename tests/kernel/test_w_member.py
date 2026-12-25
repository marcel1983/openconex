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


# -- built-up I-shapes, against the equations written out in kips and inches ------------------
def built_up(d, bf, tf, tw):
    from openconex.core.shapes import aisc_shapes

    return aisc_shapes().get(f"PL{d}X{bf}X{tf}X{tw}in").to_ishape("ASTM A572 Gr. 50")


@pytest.mark.parametrize("Lb", [5.0, 15.0, 40.0])
def test_flexure_of_a_slender_web(Lb):
    """§F5: web 48 x 1/4 (h/t_w = 192), flanges 12 x 3/4; yielding, inelastic and elastic LTB."""
    aw = 48 * 0.25 / (12 * 0.75)
    rt = 12 / math.sqrt(12 * (1 + aw / 6))
    rpg = 1 - aw / (1200 + 300 * aw) * (192 - 5.7 * math.sqrt(29000 / 50))
    sx = (12 * 49.5**3 - 11.75 * 48**3) / 12 / 24.75
    lp, lr = 1.1 * rt * math.sqrt(580), math.pi * rt * math.sqrt(580 / 0.7)
    x = 12 * Lb
    fcr = 50 if x <= lp else 50 - 15 * (x - lp) / (lr - lp) if x <= lr else \
        math.pi**2 * 29000 / (x / rt) ** 2
    assert (x <= lp, x > lr) == {5.0: (True, False), 15.0: (False, False), 40.0: (False, True)}[Lb]
    r = flexure(built_up(49.5, 12, "3/4", "1/4"), 1.0, Lb * FT, LRFD, "x")
    assert r.capacity / (KIP * IN) == pytest.approx(0.9 * rpg * fcr * sx, rel=1e-3)
    assert "F5" in r.clause


def test_flange_of_a_built_up_shape():
    """Table B4.1b, case 11: the limit of a noncompact flange depends on k_c."""
    s = built_up(24, 16, "1/2", "3/8")  # λ = 16, h/t_w = 61.3
    kc = 4 / math.sqrt(23 / 0.375)
    lp, lr = 0.38 * math.sqrt(580), 0.95 * math.sqrt(kc * 29000 / 35)
    assert lp < 16 < lr
    zx = 16 * 0.5 * 23.5 + 0.375 * 23**2 / 4
    sx = (16 * 24**3 - 15.625 * 23**3) / 12 / 12
    mn = 50 * zx - (50 * zx - 35 * sx) * (16 - lp) / (lr - lp)
    assert flexure(s, 1.0, 0.0, LRFD, "x").capacity / (KIP * IN) == \
        pytest.approx(0.9 * mn, rel=1e-3)


@pytest.mark.parametrize("tw, slender", [("1/2", False), ("1/4", True)])
def test_shear_of_a_built_up_web(tw, slender):
    """§G2.1(b): φ = 0.90 whatever the web, and C_v1 over 1.10 √(k_v E/F_y)."""
    t = 0.5 if tw == "1/2" else 0.25
    lam = 24 / t
    limit = 1.10 * math.sqrt(5.34 * 580)
    assert (lam > limit) == slender
    vn = 0.9 * 0.6 * 50 * 25 * t * (limit / lam if slender else 1.0)
    assert web_shear(built_up(25, 10, "1/2", tw), 1.0, LRFD, "x").capacity / KIP == \
        pytest.approx(vn, rel=1e-3)


def test_compression_of_a_built_up_shape():
    """Slender flanges by Table B4.1a, case 2: 14 x 3/8 (λ = 18.7), web 12 x 3/8."""
    r = compression(built_up(12.75, 14, "3/8", "3/8"), 1.0, FT, FT, FT, LRFD, "x")
    kc = 4 / math.sqrt(32)
    lr, lam, area = 0.64 * math.sqrt(kc * 580), 7 / 0.375, 28 * 0.375 + 12 * 0.375
    assert lam > lr
    fel = (1.49 * lr / lam) ** 2 * 50
    q = math.sqrt(fel / 50)  # a stub: F_n is F_y but for 0.1 %
    ae = area - 4 * 7 * (1 - q * (1 - 0.22 * q)) * 0.375
    assert r.capacity / KIP == pytest.approx(0.9 * 50 * ae, rel=3e-3)


def test_web_too_slender_without_stiffeners():
    with pytest.raises(ValueError, match="limit of AISC"):
        flexure(built_up(61, 12, "1/2", "1/4"), 1.0, 0.0, LRFD, "x")
