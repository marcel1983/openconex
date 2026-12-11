# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Unstiffened seated connection against AISC Design Example II.A-12A (v16.1)."""

import dataclasses

import pytest

from openconex.connections.shear.seated import SeatedAngle, check_seated
from openconex.core.loads import Method
from openconex.core.model import BoltSpec
from openconex.units import Kind, to_internal


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kip(v):
    return to_internal(v, "kip", Kind.FORCE)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


# W16x50 beam on an 8 in. long L6x4x5/8 seat (4 in. outstanding leg), A36 angle,
# bolted to a W14x90 column web (tw = 0.440 in.) with 3/4 in. Group 120-N bolts
EX = SeatedAngle(length=inch(8), thickness=inch(0.625), leg=inch(4), Fy=ksi(36),
                 bolt=BoltSpec(diameter=inch(0.75)), bolts=4, support_t=inch(0.440),
                 support_Fu=ksi(65), angle_Fu=ksi(58), beam_d=inch(16.3), beam_tw=inch(0.380),
                 beam_tf=inch(0.630), beam_kdes=inch(1.03), beam_Fy=ksi(50))


def step(check, symbol):
    return next(s.value for s in check.steps if s.symbol == symbol)


@pytest.mark.parametrize(("method", "R", "col"), [(Method.LRFD, 54.8, 0), (Method.ASD, 36.5, 1)])
def test_example_ii_a_12a(method, R, col):
    results = {r.id: r for r in check_seated(EX, kip(R), method)}
    bearing = results["seated.bearing_length"]
    assert step(bearing, r"l_{b,yielding}") == pytest.approx(inch((0.309, 0.307)[col]), rel=0.02)
    assert step(bearing, r"l_{b,crippling}") < 0  # negative: k_des governs
    assert bearing.demand == pytest.approx(inch(1.03))
    assert bearing.capacity == pytest.approx(inch(3.25))
    assert results["seated.shear_yielding"].capacity == pytest.approx(kip((108, 72)[col]),
                                                                       rel=0.01)
    # With the exact k_des the arm is 0.265 in. and the flexural capacity is
    # 95.5/63.6 kip; the example rounds lb to the 1-1/16 in. table entry (90.0/59.9).
    assert results["seated.flexural_yielding"].capacity == pytest.approx(
        kip((95.5, 63.6)[col]), rel=0.01)
    assert results["seated.top_angle_leg"].demand == pytest.approx(inch(4))
    assert results["seated.top_angle_thickness"].demand == pytest.approx(inch(1 / 4))
    assert results["seated.top_angle_bolts"].demand == 2
    assert all(r.status.value == "ok" for r in results.values())


def test_flexure_matches_table_10_5():
    # II.A-12A rounds lb,min = 1.03 in. up to the 1-1/16 in. table entry.  With
    # the A36 L6x4x5/8 angle, Table 10-5 gives 90.0 / 59.9 kip.
    seat = dataclasses.replace(EX, bearing_length=inch(1.0625))
    for method, expected in ((Method.LRFD, 90.0), (Method.ASD, 59.9)):
        flexure = {r.id: r for r in check_seated(seat, kip(30), method)}["seated.flexural_yielding"]
        assert flexure.capacity == pytest.approx(kip(expected), rel=0.01)


def test_bearing_on_thin_parts_governs_the_bolts():
    # Manual Table 10-5 footnote: t_min = 0.204 in. for bearing to exceed bolt shear
    thin = dataclasses.replace(EX, support_t=inch(0.18))
    bolts = {r.id: r for r in check_seated(thin, kip(30), Method.LRFD)}["seated.bolts"]
    full = {r.id: r for r in check_seated(EX, kip(30), Method.LRFD)}["seated.bolts"]
    assert bolts.capacity < full.capacity
    assert full.capacity == pytest.approx(kip(4 * 17.9), rel=0.01)


def test_top_angle_below_the_standard_detail_fails():
    small = dataclasses.replace(EX, top_angle_thickness=inch(3 / 16))
    check = {r.id: r for r in check_seated(small, kip(30), Method.LRFD)}
    assert check["seated.top_angle_thickness"].status.value == "ng"


# II.A-13: L8x4x5/8, 8 in. long, welded to a W14x61 column flange with 5/16 in. welds;
# W21x62 beam. II.A-16: L7x4x5/8, 6 in. long, same welds
WELDED = dataclasses.replace(EX, beam_d=inch(21.0), beam_tw=inch(0.400), beam_tf=inch(0.615),
                             beam_kdes=inch(1.12), support_weld=inch(5 / 16),
                             vertical_leg=inch(8), support_t=inch(0.645))


@pytest.mark.parametrize(("seat", "R", "expected"), [
    (WELDED, (54.8, 36.5), (66.7, 44.5)),
    (dataclasses.replace(WELDED, length=inch(6), vertical_leg=inch(7)), (51.4, 34.2),
     (53.4, 35.6)),
])
@pytest.mark.parametrize(("method", "col"), [(Method.LRFD, 0), (Method.ASD, 1)])
def test_welded_seats_ii_a_13_and_16(seat, R, expected, method, col):
    results = {r.id: r for r in check_seated(seat, kip(R[col]), method)}
    assert results["seated.weld"].capacity == pytest.approx(kip(expected[col]), rel=0.01)
    assert "seated.bolts" not in results
    assert "seated.top_angle_weld" in results
    assert "seated.top_angle_bolts" not in results
    assert results["seated.bearing_length"].demand == pytest.approx(inch(1.12))
    assert all(r.status.value == "ok" for r in results.values())


def test_tearout_between_bolt_rows():
    """With the row spacing given, lower rows check 1.2 (s - d_h) t F_u (§J3.11b)."""
    one_inch = dataclasses.replace(EX, bolt=BoltSpec(diameter=inch(1.0)), bolts=4,
                                   bolt_spacing=inch(2.5), support_t=inch(1.0))
    r = next(c for c in check_seated(one_inch, kip(50), Method.LRFD) if c.id == "seated.bolts")
    # bolt shear 31.8 kip, below bearing 2.4 x 1 x 5/8 x 58 x 0.75 = 65.3 kip
    shear = 0.75 * 54 * 0.7854
    # 1 1/8 in. hole: tearout 44.9 kip, bolt shear still governs
    tear = 0.75 * 1.2 * (2.5 - 1.125) * 0.625 * 58
    assert r.capacity == pytest.approx(kip(4 * min(shear, tear)), rel=0.005)
    thin = dataclasses.replace(one_inch, thickness=inch(0.25), bolt_spacing=inch(2.75))
    r = next(c for c in check_seated(thin, kip(50), Method.LRFD) if c.id == "seated.bolts")
    brg = 0.75 * 2.4 * 1.0 * 0.25 * 58
    tear = 0.75 * 1.2 * (2.75 - 1.125) * 0.25 * 58
    assert r.capacity == pytest.approx(kip(2 * min(shear, brg) + 2 * min(shear, brg, tear)),
                                       rel=0.005)
