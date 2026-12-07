# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Stiffener rules against AISC Design Guide 39, Example 5.3-2 (4ES, W24×84 beam).

Stiffener t_s = 1/2 in., A572 Gr. 50, h_st = p_ext = 4 1/2 in., L_st = 8 in., double
3/8 in. E70 fillet welds to the beam flange and to the end plate.
"""

import math

import pytest

from openconex.core.loads import Method
from openconex.kernel import stiffener as st
from openconex.kernel.stiffener import PanelSide, panel_yield_parameter
from openconex.units import Kind, from_internal, to_internal


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


def kip_in(q):
    return from_internal(q, Kind.FORCE_PER_LENGTH, "kip/in")


TS, FY, W, FEXX = inch(0.5), ksi(50), inch(0.375), ksi(70)


def test_thickness_eq_3_36():
    r = st.stiffener_thickness(TS, FY, inch(0.470), FY, Method.LRFD)
    assert from_internal(r.demand, Kind.THICKNESS, "in") == pytest.approx(0.470)
    assert r.ratio <= 1


def test_length_eq_4_4():
    r = st.stiffener_length(inch(4.5), inch(8), Method.LRFD)
    assert from_internal(r.demand, Kind.LENGTH, "in") == pytest.approx(7.79, abs=0.005)
    assert r.ratio <= 1


@pytest.mark.parametrize(("method", "need", "cap"), [(Method.LRFD, 15.0, 16.7),
                                                     (Method.ASD, 10.0, 11.2)])
def test_weld_to_beam_flange(method, need, cap):
    r = st.stiffener_weld_to_member(TS, FY, W, FEXX, method)
    assert kip_in(r.demand) == pytest.approx(need, abs=0.05)
    # the Guide divides the rounded 22.3 kips/in. by Ω = 2.00
    assert kip_in(r.capacity) == pytest.approx(cap, abs=0.07)


@pytest.mark.parametrize(("method", "need", "cap"), [(Method.LRFD, 25.0, 25.1),
                                                     (Method.ASD, 16.7, 16.7)])
def test_weld_to_end_plate(method, need, cap):
    r = st.stiffener_weld_to_plate(TS, FY, W, FEXX, method)
    assert kip_in(r.demand) == pytest.approx(need, abs=0.05)
    assert kip_in(r.capacity) == pytest.approx(cap, abs=0.06)


def test_slenderness_limit():
    r = st.stiffener_slenderness(inch(4.5), TS, FY, Method.LRFD)
    assert r.demand == pytest.approx(9.0)
    assert r.capacity == pytest.approx(0.56 * math.sqrt(29000 / 50))
    assert r.ratio <= 1


def test_wall_shear_two_planes():
    r = st.wall_shear(TS, FY, inch(0.5), FY, Method.LRFD)
    assert r.ratio == pytest.approx(0.5)


# -- panel yield-line parameter -----------------------------------------------------------
def test_panel_without_stiffeners_is_the_tee_stub():
    """No stiffener: Y = p/b', so φF_u t²Y/4 = T is the t_c of Manual Eq. 9-30a."""
    Y, mech = panel_yield_parameter(30.0, 70.0, PanelSide(40, False), PanelSide(40, False))
    assert mech == "tee"
    assert Y == pytest.approx(80 / 30)


def test_panel_between_two_stiffeners():
    b, h, c = 40.0, 80.0, 60.0
    Y, mech = panel_yield_parameter(b, h, PanelSide(c, True), PanelSide(c, True))
    assert mech == "ribs"
    assert Y == pytest.approx(2 * 2 * c / b + 2 * h * 2 / c)


def test_panel_close_stiffeners_give_the_fan():
    Y, mech = panel_yield_parameter(25.0, 70.0, PanelSide(30, True), PanelSide(30, True))
    assert mech == "fan"
    assert Y == pytest.approx(4 * math.pi)


def test_panel_one_stiffener_between_tee_and_two():
    b, h = 40.0, 80.0
    tee, _ = panel_yield_parameter(b, h, PanelSide(60, False), PanelSide(60, False))
    one, mech = panel_yield_parameter(b, h, PanelSide(60, True), PanelSide(60, False))
    two, _ = panel_yield_parameter(b, h, PanelSide(60, True), PanelSide(60, True))
    assert mech == "one rib"
    assert tee < one < two
    # symmetric in the side that carries the stiffener
    assert panel_yield_parameter(b, h, PanelSide(60, False), PanelSide(60, True))[0] == one


def test_panel_stiffener_far_away_tends_to_the_tee():
    """With far stiffeners the two-stiffener mechanism grows with c and the fan
    governs."""
    b, h = 40.0, 80.0
    for c in (400.0, 4000.0):
        two, mech = panel_yield_parameter(b, h, PanelSide(c, True), PanelSide(c, True))
        assert mech == "fan"
        assert two == pytest.approx(4 * math.pi)
