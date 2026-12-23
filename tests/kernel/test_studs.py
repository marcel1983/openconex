# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded headed studs against ACI 349.2R-07, ACI 355.3R-11 and ACI 318 Fig. R17.7.2.1.2.

Both guides use the equations of ACI 318 Chapter 17 (then Appendix D). Nominal strengths are
compared, since ACI 349 has other φ factors.
"""

import math

import pytest

from openconex.core.loads import Method
from openconex.kernel import anchors as A  # noqa: N812

from .test_anchors import in2, inch, kips, ksi, step

LRFD = Method.LRFD
B = (ksi(65), ksi(51))


def cap(d):
    """Upper limit 9λ√f'c c_a1^1.5 (Eq. 17.7.2.2.1b), newer than both guides, for l_e = 8d."""
    return min(9 / (8 * 8**0.2 * math.sqrt(d)), 1.0)


def head(d, dh):
    return A.shank_area(inch(dh)) - A.shank_area(inch(d))


@pytest.mark.parametrize(("d", "area", "strength"), [(0.5, 0.196, 12.74), (0.625, 0.307, 19.96),
                                                     (0.875, 0.601, 39.1)])
def test_steel(d, area, strength):
    """ACI 349.2R-07 Ex. A2 and A3; ACI 355.3R-11 Ex. 10: V_sa = N_sa, whole shank."""
    n = A.steel_tension(inch(d), *B, 0.0, LRFD, stud=True)
    v = A.steel_shear(inch(d), *B, 0.0, LRFD, stud=True)
    assert in2(step(n, "A_{se,N}")) == pytest.approx(area, rel=0.005)
    assert kips(step(n, "N_{sa}")) == pytest.approx(strength, rel=0.005)
    assert kips(step(v, "V_{sa}")) == pytest.approx(strength, rel=0.005)
    assert v.capacity == pytest.approx(0.65 * step(v, "V_{sa}"))


def test_rods_keep_their_strength():
    v = A.steel_shear(inch(0.75), *B, 0.0, LRFD)
    assert step(v, "V_{sa}") == pytest.approx(
        0.6 * A.tensile_stress_area(inch(0.75)) * ksi(65))


@pytest.mark.parametrize(("d", "hef", "ca1", "vcb"),
                         [(0.5, 2.5, 10, 15.62), (0.625, 6.63, 12, 25.19 * cap(0.625))])
def test_shear_breakout_one_stud(d, hef, ca1, vcb):
    """ACI 349.2R-07 Ex. A2 (l_e = 2.5 in.) and A3 (l_e = 8d)."""
    r = A.breakout_shear(inch(d), inch(hef), inch(ca1), ksi(4), 0.0, LRFD, welded=True)
    assert kips(step(r, "V_{cbg}")) == pytest.approx(vcb, rel=0.005)
    rod = A.breakout_shear(inch(d), inch(hef), inch(ca1), ksi(4), 0.0, LRFD)
    assert rod.capacity < r.capacity


def test_349_a3_tension():
    r = A.breakout_tension(inch(6.63), ksi(4), 0.0, LRFD)
    assert kips(step(r, "N_{cbg}")) == pytest.approx(25.95, rel=0.005)
    p = A.pullout(head(0.625, 1.25), ksi(4), 0.0, LRFD)
    assert kips(step(p, "N_{pn}")) == pytest.approx(29.44, rel=0.005)
    s = A.side_face_blowout(inch(12), head(0.625, 1.25), ksi(4), 0.0, LRFD, inch(6.63))
    assert kips(step(s, "N_{sb}")) == pytest.approx(116.5, rel=0.005)
    assert not s.applicable


def test_349_b1b_group():
    r = A.breakout_tension(inch(9.06), ksi(4), 0.0, LRFD, inch(6), inch(6), anchors=4)
    assert in2(step(r, "A_{Nc}")) == pytest.approx(1101, rel=0.002)
    assert kips(step(r, "N_{cbg}")) == pytest.approx(61.7, rel=0.005)


def test_349_b2a_back_row():
    """Mode 2: the back row, c_a1 = 23 in. The example (2006 code) has no ψ_h,V."""
    r = A.breakout_shear(inch(0.5), inch(6.125), inch(23), ksi(4), 0.0, LRFD, inch(5),
                         (inch(35), inch(35)), inch(18), welded=True, anchors=2)
    assert in2(step(r, "A_{Vc}")) == pytest.approx(1332, rel=0.001)
    assert kips(step(r, "V_b")) == pytest.approx(59.8, rel=0.005)
    assert kips(step(r, "V_{cbg}")) / math.sqrt(1.5 * 23 / 18) == pytest.approx(33.5, rel=0.01)


def test_355_example_10():
    """Eight 7/8 in. studs: the group in tension and the back row in shear."""
    edges = A.Edges(right=inch(6))
    # The example rounds h_ef to 9 in.
    r = A.breakout_tension(inch(9), ksi(4.5), 0.0, LRFD, inch(21), inch(10.5), edges,
                           inch(1.99), anchors=5)
    assert in2(step(r, "A_{Nc}")) == pytest.approx(1519, rel=0.001)
    assert kips(r.capacity) == pytest.approx(45.9, rel=0.01)
    # The published c_a1' = 12 in. takes the far side as a third edge.
    v = A.breakout_shear(inch(0.875), inch(9), inch(12), ksi(4.5), 0.0, LRFD, inch(21),
                         (None, inch(6)), inch(18), supplementary=True, welded=True,
                         psi_c=1.4)
    assert in2(step(v, "A_{Vc}")) == pytest.approx(810, rel=0.001)
    assert kips(step(v, "V_b")) == pytest.approx(31.6 * cap(0.875), rel=0.005)
    assert kips(v.capacity) == pytest.approx(33.2 * cap(0.875), rel=0.01)


def test_narrow_member():
    """ACI 318 Fig. R17.7.2.1.2: c_a1 is limited to h_a/1.5 = 5.33 in."""
    def run(narrow):
        return A.breakout_shear(inch(0.5), inch(4), inch(12), ksi(4), 0.0, LRFD, inch(9),
                                (inch(5), inch(7)), inch(8), narrow=narrow)

    r = run(True)
    assert step(r, "c_{a1}'") == pytest.approx(inch(8 / 1.5))
    assert in2(step(r, "A_{Vc}")) == pytest.approx(168, rel=0.002)
    assert in2(step(r, "A_{Vco}")) == pytest.approx(128, rel=0.002)
    # The figure prints 0.98 without the 1.5 of Eq. 17.7.2.4.1b: 0.7 + 0.3 (5)/8 = 0.89.
    assert step(r, r"\psi_{ed,V}") == pytest.approx(0.7 + 0.3 * 5 / 8)
    assert step(r, r"\psi_{h,V}") == pytest.approx(1.0)
    assert run(False).capacity < r.capacity
    # Only one of the sides is near: no limit.
    one = A.breakout_shear(inch(0.5), inch(4), inch(12), ksi(4), 0.0, LRFD, inch(9),
                           (inch(5), None), inch(8), narrow=True)
    assert not [s for s in one.steps if s.symbol == "c_{a1}'"]


def test_shear_parallel_to_the_edge():
    """§17.7.2.1(c): twice the strength toward the edge, with ψ_ed,V = 1."""
    args = (inch(0.75), inch(6), inch(8), ksi(4), 0.0, LRFD, inch(9))
    far = A.breakout_shear(*args)
    assert A.breakout_shear(*args, parallel=True).capacity == pytest.approx(2 * far.capacity)
    near = A.breakout_shear(*args, ca2=(inch(6), None))
    along = A.breakout_shear(*args, ca2=(inch(6), None), parallel=True)
    assert along.capacity == pytest.approx(2 * near.capacity / (0.7 + 0.3 * 6 / 12))


def test_two_eccentricities():
    """§17.6.2.3.2: ψ_ec,N is the product of both factors."""
    r = A.breakout_tension(inch(6), ksi(4), 0.0, LRFD, inch(6), inch(9),
                           eccentricity=inch(1), eccentricity_y=inch(2))
    assert step(r, r"\psi_{ec,N}") == pytest.approx(1 / (1 + 1 / 9) / (1 + 2 / 9))


def test_shear_hairpins():
    """φ A_s f_y and l_d of No. 5 bars: Eq. 25.4.2.4a by hand."""
    area = 4 * math.pi / 4 * inch(0.625) ** 2
    strength, length = A.shear_reinforcement(1.0, ksi(60), area, inch(0.625), inch(20),
                                             inch(2), ksi(4), LRFD)
    assert kips(strength.capacity) == pytest.approx(0.75 * 4 * 0.3068 * 60, rel=0.001)
    by_hand = 3 / 40 * 60_000 * 0.8 / math.sqrt(4000) * 0.625 / 2.5
    assert length.demand == pytest.approx(inch(by_hand))
