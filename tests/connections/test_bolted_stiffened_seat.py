# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Stiffened seat with a bolted double-angle stiffener against AISC Manual 16th ed.
Table 10-7 (F_y = 50 ksi, F_u = 65 ksi stiffener; bolts 3 in. apart, 1 3/4 in. from the
top of the angles), and the simplified column-web punching criterion of Part 10."""

import dataclasses

import pytest

from openconex.connections.shear.stiffened_seat import (
    StiffenedSeat,
    check_stiffened_seat,
    punching_columns,
)
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, Threads
from openconex.units import Kind, to_internal


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kip(v):
    return to_internal(v, "kip", Kind.FORCE)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


# W21x68 beam (II.A-15 data) on two L4x3-1/2 angles bolted to a W14x90 column flange
EX = StiffenedSeat(width=inch(4), length=inch(14), thickness=inch(0.5), stiffener_Fy=ksi(50),
                   weld=0.0, beam_d=inch(21.1), beam_tw=inch(0.430), beam_tf=inch(0.685),
                   beam_kdes=inch(1.19), beam_Fy=ksi(50), support_t=inch(0.710),
                   support_Fu=ksi(65), stiffener="angles",
                   bolt=BoltSpec(diameter=inch(0.75)), bolts_per_row=4,
                   bolt_spacing=inch(3), bolt_top=inch(1.75), angle_leg=inch(3.5),
                   angle_gage=inch(2.0), stiffener_Fu=ksi(65))


def results(ss, R, method=Method.LRFD):
    return {r.id: r for r in check_stiffened_seat(ss, kip(R), method)}


# Table 10-7, stiffener outstanding-leg bearing (LRFD, ASD) for W = 3 1/2, 4, 5 in.
OSL = {5 / 16: ((116, 77.3), (137, 91.4), (179, 120)),
       3 / 8: ((139, 92.8), (165, 110), (215, 143)),
       1 / 2: ((186, 124), (219, 146), (287, 191)),
       5 / 8: ((232, 155), (274, 183), (359, 239)),
       3 / 4: ((278, 186), (329, 219), (430, 287))}


@pytest.mark.parametrize("t", sorted(OSL))
@pytest.mark.parametrize(("w", "col"), [(3.5, 0), (4, 1), (5, 2)])
@pytest.mark.parametrize(("method", "k"), [(Method.LRFD, 0), (Method.ASD, 1)])
def test_table_10_7_outstanding_leg_bearing(t, w, col, method, k):
    ss = dataclasses.replace(EX, width=inch(w), thickness=inch(t))
    cap = results(ss, 50, method)["stiffened_seat.angle_bearing"].capacity
    assert cap == pytest.approx(kip(OSL[t][col][k]), rel=0.006)


# Table 10-7, available bolt shear for two vertical rows of n bolts (n = 3..7), LRFD/ASD
BOLTS = {(0.75, "ASTM F3125 Gr. A325", Threads.INCLUDED):
         ((107, 71.6), (143, 95.5), (179, 119), (215, 143), (251, 167)),
         (0.875, "ASTM F3125 Gr. A325", Threads.EXCLUDED):
         ((184, 123), (245, 163), (307, 204), (368, 245), (429, 286)),
         (1.0, "ASTM F3125 Gr. A490", Threads.INCLUDED):
         ((240, 160), (320, 214), (400, 267), (480, 320), (560, 374))}


@pytest.mark.parametrize("bolt", sorted(BOLTS, key=str))
@pytest.mark.parametrize("n", [3, 4, 5, 6, 7])
@pytest.mark.parametrize(("method", "k"), [(Method.LRFD, 0), (Method.ASD, 1)])
def test_table_10_7_bolt_shear_with_thick_parts(bolt, n, method, k):
    d, grade, threads = bolt
    s = 3.25 if d == 1.0 else 3.0
    ss = dataclasses.replace(EX, bolt=BoltSpec(diameter=inch(d), grade=grade, threads=threads),
                             bolts_per_row=n, thickness=inch(1.0), support_t=inch(1.0),
                             bolt_spacing=inch(s))
    cap = results(ss, 50, method)["stiffened_seat.bolts"].capacity
    assert cap == pytest.approx(kip(BOLTS[bolt][n - 3][k]), rel=0.006)


def test_thin_angles_reduce_the_bolt_transfer_by_bearing():
    thin = dataclasses.replace(EX, thickness=inch(3 / 16))
    r = results(thin, 50)["stiffened_seat.bolts"]
    # at 3/16 in. bearing, 0.75 x 2.4 x 0.75 x 0.1875 x 65 = 16.5 kip, beats the bolt shear
    # (17.9 kip), and the top bolt tears out toward the top of the angle first,
    # 0.75 x 1.2 (1.75 - 13/32) x 0.1875 x 65 = 14.7 kip
    top = 0.75 * 1.2 * (1.75 - 13 / 32) * 0.1875 * 65
    brg = 0.75 * 2.4 * 0.75 * 0.1875 * 65
    assert r.capacity == pytest.approx(kip(2 * (top + 3 * brg)), rel=0.005)


def test_flange_support_has_no_bolt_tension_and_web_support_does():
    assert "stiffened_seat.bolt_tension" not in results(EX, 100)
    web = dataclasses.replace(EX, on_web=True, support_t=inch(0.440))
    r = results(web, 100)["stiffened_seat.bolt_tension"]
    # n = 4 per row at 1.75, 4.75, 7.75, 10.75 in.: c.g. 6.25; upper 2 rows x 2 bolts;
    # d_m = 2 (6.25 - 3.25) = 6 in.; r_t = 100 x 3.2 / (4 x 6) = 13.3 kip
    assert r.demand == pytest.approx(kip(100 * 3.2 / 24), rel=1e-6)
    assert 0 < r.capacity < kip(0.75 * 90 * 0.4418)


def test_width_and_detail_checks_present():
    r = results(EX, 125)
    assert {"stiffened_seat.width", "stiffened_seat.seat_plate_thickness",
            "stiffened_seat.seat_plate_width", "seated.top_angle_bolts"} <= set(r)
    assert "stiffened_seat.weld" not in r


def test_bolted_stiffener_requires_bolts():
    with pytest.raises(ValueError):
        check_stiffened_seat(dataclasses.replace(EX, bolt=None), kip(10), Method.LRFD)
    with pytest.raises(ValueError):
        check_stiffened_seat(dataclasses.replace(EX, stiffener="tee"), kip(10), Method.LRFD)


@pytest.mark.parametrize(("label", "ok"), [("W14X90", True), ("W14X43", True),
                                           ("W14X38", False), ("W12X336", True),
                                           ("W10X33", True), ("W8X67", True), ("W8X18", False),
                                           ("W6X20", True), ("W6X15", False), ("W5X19", True),
                                           ("W21X68", False), ("HSS8X8X1/2", False)])
def test_punching_columns(label, ok):
    assert punching_columns(label) is ok


def test_column_web_punching_criterion():
    welded = StiffenedSeat(width=inch(7), length=inch(15), thickness=inch(0.625),
                           stiffener_Fy=ksi(50), weld=inch(5 / 16), beam_d=inch(21.1),
                           beam_tw=inch(0.430), beam_tf=inch(0.685), beam_kdes=inch(1.19),
                           beam_Fy=ksi(50), support_t=inch(0.440), support_Fu=ksi(65),
                           web_support="W14X90")
    r = results(welded, 125)["stiffened_seat.column_web_punching"]
    assert r.demand == pytest.approx(inch(3.5)) and r.capacity == pytest.approx(inch(3.5))
    assert r.status.value == "ok"
    far = results(dataclasses.replace(welded, beam_bolts=inch(4)), 125)
    assert far["stiffened_seat.column_web_punching"].status.value != "ok"
    referred = dataclasses.replace(welded, width=inch(9), beam_bolts=inch(4))
    assert results(referred, 125)["stiffened_seat.column_web_punching"].capacity == 0
    light = dataclasses.replace(welded, web_support="W14X43", beam_bolts=inch(3.25))
    assert results(light, 125)["stiffened_seat.column_web_punching"].capacity == 0
    thick_top = dataclasses.replace(welded, top_angle_thickness=inch(3 / 8))
    assert results(thick_top, 125)["stiffened_seat.column_web_punching"].capacity == 0
    assert "stiffened_seat.column_web_punching" not in results(
        dataclasses.replace(welded, two_sided=True), 125)
