# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Beam of variable depth over a column: tapered (VC-7) and haunched (VC-8), by hand."""

import math
from dataclasses import replace

import pytest

from openconex.connections.beam_on_column.support import (
    BeamAtColumn,
    BeamOnColumn,
    FlangeBrace,
    SupportForces,
    check_beam_on_column,
    detailing_checks,
)
from openconex.connections.beam_on_column.variable_depth import (
    Haunch,
    VariableDepth,
    elastic_section,
    variable_depth_checks,
)
from openconex.connections.column_on_beam.support import (
    BasePlate,
    BearingStiffeners,
    ColumnSection,
    ColumnWeld,
)
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import HSSShape, IShape

LRFD = Method.LRFD
Fy = 344.738
PLATES = IShape(name="armada", d=700, bf=200, tf=12, tw=8, k_des=18, grade="ASTM A572 Gr. 50")
W18 = IShape(name="W18X40", d=454.7, bf=152.9, tf=13.3, tw=8.0, k_des=23.5)
DEEP = IShape(name="W18X40 + cartela", d=754.7, bf=160, tf=14, tw=8, k_des=20,
              grade="ASTM A572 Gr. 50")
HSS = HSSShape(name="HSS8X8X3/8", d=203.2, width=203.2, t=8.86)
STIFF = BearingStiffeners(thickness=10, width=80, Fy=Fy, pairs=1, clip=15, weld_size=5)


def conn(shape=PLATES, end=None, **profile):
    profile = {"flat": 400.0, "web_weld": 6.0, **profile}
    beam = BeamAtColumn(shape, 3000.0, end_distance=end, profile=VariableDepth(**profile))
    return BeamOnColumn(ColumnSection(HSS), beam, ColumnWeld(size=6), 4000.0,
                        BasePlate(350, 230, 19, Fy, 448), plate_weld=6.0, milled=True,
                        brace=FlangeBrace(100e3, 20e3))


def by_id(results):
    return {r.id.removeprefix("beam_on_column."): r for r in results}


def check(c, **forces):
    return by_id(check_beam_on_column(c, SupportForces(**forces), LRFD))


def steps(r):
    return {s.symbol: s.value for s in r.steps}


def test_elastic_section_of_three_plates():
    s = elastic_section(PLATES, None)
    I = (200 * 700**3 - 192 * 676**3) / 12  # noqa: E741
    assert s.I == pytest.approx(I)
    assert s.S_top == s.S_bottom == pytest.approx(I / 350)


def test_elastic_section_with_a_haunch():
    """Parallel axis theorem about the bottom face."""
    s = elastic_section(DEEP, Haunch(W18, 1200, 1200))
    a = [160 * 14, 8 * 286, 152.9 * 13.3, 8 * (454.7 - 26.6), 152.9 * 13.3]
    y = [7, 157, 306.65, 300 + 454.7 / 2, 754.7 - 6.65]
    own = [160 * 14**3, 8 * 286**3, 152.9 * 13.3**3, 8 * 428.1**3, 152.9 * 13.3**3]
    q = sum(i * j for i, j in zip(a, y, strict=True))
    inertia = sum(i * j * j for i, j in zip(a, y, strict=True)) + sum(own) / 12
    assert s.y == pytest.approx(q / sum(a))
    assert s.I == pytest.approx(inertia - q * q / sum(a))
    assert s.S_bottom == pytest.approx(s.I / s.y)


def test_flexure_of_a_slender_web():
    """h/t_w = 84.5 is not compact: elastic moment, without reduction (5.7 root(E/F_y))."""
    r = check(conn(left=6, right=6), M_left=-200e6, M_right=-250e6)["beam_flexure"]
    lam, root = 200 / 24, math.sqrt(E_STEEL / Fy)
    assert lam < 0.38 * root
    S = elastic_section(PLATES, None).S_bottom
    assert (r.demand, r.capacity) == (250e6, pytest.approx(0.9 * Fy * S))
    thin = PLATES.model_copy(update={"tw": 4.0})
    r = check(conn(thin), M_left=-200e6, M_right=-200e6)["beam_flexure"]
    aw = 676 * 4 / 2400
    rpg = 1 - aw / (1200 + 300 * aw) * (169 - 5.7 * root)
    assert steps(r)["R_{pg}"] == pytest.approx(rpg) and rpg < 1


KIP_IN = 4448.2216 * 25.4


@pytest.mark.parametrize(("web", "S", "rpg", "Mu", "Mn"), [
    (15.8, 28.7, 1.0, 560, 1360),
    (19.5, 37.0, 0.976, 1120, 1690),
    (21.8, 42.4, 0.955, 1460, 1900),
    (24.0, 47.8, 0.932, 1800, 2090),
])
def test_flexure_of_design_guide_25(web, S, rpg, Mu, Mn):
    """AISC Design Guide 25 (2011), Example 5.3: section modulus, R_pg and strength by local
    buckling of the flange at four depths of a web-tapered beam (kip, in, F_y = 55 ksi). The
    guide rounds each step; with the noncompact web of the first section it also uses
    R_pc = 1.01, which the program leaves out."""
    shape = IShape(name="DG25", d=(web + 0.5) * 25.4, bf=6 * 25.4, tf=0.25 * 25.4,
                   tw=0.125 * 25.4, k_des=0.25 * 25.4, grade="ASTM A572 Gr. 55")
    profile = VariableDepth(flat=400.0, web_weld=5.0)

    def flexure(method, M):
        return by_id(variable_depth_checks(shape, profile, (0.0, 0.0), (-M * KIP_IN, 0.0), [],
                                           None, method))["beam_flexure"]

    r = flexure(LRFD, Mu)
    assert elastic_section(shape, None).S_bottom / 25.4**3 == pytest.approx(S, rel=0.003)
    assert steps(r)["R_{pg}"] == pytest.approx(rpg, abs=0.001)
    assert steps(r)["M_n"] / KIP_IN == pytest.approx(Mn, rel=0.015)
    if web == 24.0:
        assert r.ratio == pytest.approx(0.957, rel=0.01)
        assert flexure(Method.ASD, 1200).ratio == pytest.approx(0.959, rel=0.01)


def test_inclined_flange_takes_shear_with_negative_moment():
    c = conn(left=10, right=10)
    ho, tan = 688, math.tan(math.radians(10))
    r = check(c, V_left=150e3, V_right=150e3, M_left=-200e6, M_right=-200e6)["beam_shear"]
    assert steps(r)["V_w"] == pytest.approx(150e3 - 200e6 * tan / ho)
    assert r.demand == pytest.approx(150e3)  # next to the column the web has all of V
    r = check(c, V_left=150e3, V_right=150e3, M_left=200e6, M_right=200e6)["beam_shear"]
    assert r.demand == pytest.approx(150e3 + 200e6 * tan / ho)


def test_break_of_the_flange():
    c = conn(left=5, right=10)
    R = 200e6 / 688 * math.sin(math.radians(10))
    r = check(c, M_left=-200e6, M_right=-200e6)
    # compressed flange: it is pulled away from the web
    assert r["kink_bending"].demand == pytest.approx(R)
    assert r["kink_bending"].capacity == pytest.approx(0.9 * 6.25 * Fy * 12**2)
    assert r["kink_yielding"].demand == pytest.approx(R)
    assert r["kink_yielding"].capacity == pytest.approx(Fy * 8 * 5 * 18)
    assert r["kink_crippling"].demand == 0
    r = check(c, M_left=200e6, M_right=200e6)
    assert r["kink_bending"].demand == 0
    assert r["kink_crippling"].demand == pytest.approx(R)


def test_stiffeners_at_the_break_replace_the_web():
    c = conn(left=10, right=10, stiffeners=STIFF)
    r = check(c, M_left=-200e6, M_right=-200e6)
    R = 200e6 / 688 * math.sin(math.radians(10))
    assert not r["kink_yielding"].applicable
    assert r["kink_stiffener"].demand == pytest.approx(R)
    assert r["kink_stiffener"].capacity == pytest.approx(0.9 * Fy * 2 * 65 * 10)
    assert r["kink_stiffener_weld"].demand == pytest.approx(R / (4 * 65))
    bare = check(conn(left=10, right=10), M_left=-200e6, M_right=-200e6)
    assert r["web_flange_weld"].ratio <= bare["web_flange_weld"].ratio


def test_break_beyond_the_end_of_the_beam_does_not_count():
    r = check(conn(left=0, right=10, end=190), V_left=100e3)
    assert "kink_yielding" not in r


def test_ridge_and_straight_sloped_top_flange():
    forces = {"M_left": -200e6, "M_right": -200e6}
    ridge = check(conn(top_left=4, top_right=4), **forces)
    R = 2 * 200e6 / 688 * math.sin(math.radians(4))
    assert ridge["ridge_yielding"].demand == pytest.approx(R)
    assert ridge["ridge_bending"].demand == pytest.approx(R)
    straight = check(conn(top_left=-4, top_right=4), **forces)
    assert straight["ridge_yielding"].demand == pytest.approx(0, abs=1e-6)


def test_haunch():
    c = conn(DEEP, haunch=Haunch(W18, 1200, 1500))
    left, right = c.beam.profile.bottom(DEEP)
    assert math.tan(math.radians(left)) == pytest.approx(300 / 1000)
    assert math.tan(math.radians(right)) == pytest.approx(300 / 1300)
    r = check(c, V_left=100e3, V_right=100e3, M_left=-250e6, M_right=-250e6)
    # at its end the haunch flange pushes on the web of the beam
    M = 250e6 - 100e3 * 1200
    R = M / (454.7 - 13.3) * math.sin(math.radians(left))
    assert r["haunch_end_crippling"].demand == pytest.approx(R)
    assert r["haunch_end_yielding"].capacity == pytest.approx(Fy * 8 * (5 * 23.5 + 14), rel=1e-3)
    assert r["haunch_end_bending"].demand == 0
    assert r["beam_shear"].capacity == pytest.approx(0.9 * 0.6 * Fy * 754.7 * 8, rel=1e-3)
    one = check(conn(DEEP, end=190, haunch=Haunch(W18, 1200, 0)), M_left=-250e6)
    assert one["kink_yielding"].demand == pytest.approx(
        250e6 / 740.7 * math.sin(math.radians(left)))


def test_weld_of_the_web():
    r = check(conn(), V_left=300e3)["web_flange_weld"]
    s = steps(r)
    assert s["q"] == pytest.approx(300e3 / 688)
    assert r.demand == pytest.approx(math.hypot(s["q"], s["n"]) / 2)
    assert check(conn(web_weld=0.0), V_left=300e3)["web_flange_weld"].status.value == "ng"


def test_prismatic_built_up_beam_keeps_the_rest_of_the_joint():
    c = conn()
    plain = replace(c, beam=replace(c.beam, profile=None))
    heavy = IShape(name="x", d=700, bf=200, tf=12, tw=9.6, k_des=18, grade="ASTM A572 Gr. 50")
    c = replace(c, beam=replace(c.beam, shape=heavy))
    plain = replace(plain, beam=replace(plain.beam, shape=heavy))
    f = {"V_left": 100e3, "V_right": 90e3, "M_left": -80e6, "M_right": -100e6}
    a, b = check(c, **f), check(plain, **f)
    for key in b.keys() - {"beam_flexure", "beam_shear", "beam_flange_rupture"}:
        assert a[key].ratio == pytest.approx(b[key].ratio), key
    assert a["beam_flexure"].ratio >= b["beam_flexure"].ratio  # elastic, not plastic


def test_detailing():
    d = by_id(detailing_checks(conn(left=5)))
    assert (d["flat_length"].demand, d["flat_length"].capacity) == (350, 400)
    assert by_id(detailing_checks(conn(flat=300.0)))["flat_length"].status.value == "ng"
    assert "web_weld_min_size" in d


def test_invalid_profiles():
    for match, kw in (("30 degrees", {"left": 31}), ("deepest", {"left": -2}),
                      ("flat bottom", {"flat": 0}),
                      ("beyond", {"haunch": Haunch(W18, 150, 1200)})):
        with pytest.raises(ValueError, match=match):
            conn(DEEP, **kw)
    with pytest.raises(ValueError, match="side without"):
        conn(DEEP, haunch=Haunch(W18, 1200, 0))
    with pytest.raises(ValueError, match="deeper"):
        conn(W18, haunch=Haunch(W18, 1200, 1200))
    with pytest.raises(ValueError, match="30 degrees"):
        conn(DEEP, haunch=Haunch(W18, 500, 500))
