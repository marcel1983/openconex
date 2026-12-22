# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""AISC 341 for braces at a beam-column joint against published examples (kips and inches).

AISC Design Guide 29, Example 6.1a: SCBF designed to AISC 341-10, HSS8x8x5/8 brace of
A500 Gr. B, W16x100 beam and W14x283 column, gusset welded to both.

AISC Seismic Design Manual, 3rd ed. (AISC 341-16 and 360-16), numeric data only:

* Example 5.2.4, OCBF: gusset of a W18x50 beam and a W10x49 column, 53.2 kips (LRFD);
* Example 5.3.9, SCBF with the linear clearance: HSS6.875x0.500 above and HSS7.500x0.500
  below a W24x146 beam stub, W12x106 column of A913 Gr. 65, 3/4 in. gussets;
* Example 5.3.10, SCBF with the elliptical clearance: HSS6.875x0.500, W24x84 beam, W12x96
  column, 1/2 in. gusset of 40 by 34.5 in.;
* Examples 5.3.7 and 5.3.9, square bars on the net section of the round braces.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    Brace,
    BraceKind,
    BraceSection,
    Gusset,
    Reinforcement,
    axis_length,
    fillet_line,
    net_area,
    reinforcement_layout,
    section_of,
)
from openconex.connections.bracing.corner import (
    BeamColumnBrace,
    BracingForces,
    GussetSide,
    GussetWeld,
    placed_brace,
)
from openconex.connections.bracing.seismic import (
    BracedFrame,
    Clearance,
    SeismicFrame,
    alpha_s,
    capacity,
    capacity_forces,
    check_seismic_bracing,
    elliptical_clearance,
    linear_clearance,
    seismic_detailing,
)
from openconex.connections.bracing.ufm import uniform_forces
from openconex.core.loads import Method
from openconex.core.materials import STEELS
from openconex.core.model import IShape
from openconex.kernel import local as kl

from .test_corner import IN, KIP, KSI, by_id, moment_connection, shape

FRAME = SeismicFrame(clear_length=240 * IN)
THETA = math.atan(1.5)
"""Angle of the brace of Example 6.1a from the vertical."""


def example_6_1a(plates=True):
    brace = Brace(
        "", 90 - math.degrees(THETA), section_of("HSS8X8X5/8", BraceKind.HSS),
        Gusset(1.0 * IN, 35.25 * IN, 28.0 * IN, clip=1.0 * IN, k=0.60), 43.0 * IN,
        grade="ASTM A500 Gr. B (rectangular)", weld=0.625 * IN, weld_length=19.0 * IN,
        slot_gap=0.125 * IN, length=202.0 * IN,
        reinforcement=Reinforcement(1.25 * IN, 4.0 * IN, 12.0 * IN, 12.0 * IN, weld=0.5 * IN)
        if plates else None)
    beam, column = shape("W16X100"), shape("W14X283")
    return BeamColumnBrace(beam, column, moment_connection(beam, column),
                           GussetSide(brace, 0.5 * IN, GussetWeld(0.4375 * IN)))


def results(P, method):
    joint = example_6_1a()
    f = capacity_forces(joint, FRAME, BracingForces(upper=P * KIP), method=method)
    return f, by_id(check_seismic_bracing(joint, FRAME, f, method))


@pytest.mark.parametrize(("method", "tension", "compression"), [
    (Method.LRFD, 1060, 783), (Method.ASD, 704, 522)])
def test_example_6_1a_expected_strengths(method, tension, compression):
    cap = capacity(example_6_1a().upper.brace, BracedFrame.SCBF)
    assert cap.slenderness == pytest.approx(67.6, rel=0.002)
    assert cap.Fne / KSI == pytest.approx(41.9, rel=0.002)
    assert cap.tension / KIP / alpha_s(method) == pytest.approx(tension, rel=0.005)
    assert cap.compression / KIP / alpha_s(method) == pytest.approx(compression, rel=0.002)
    # the forces of the analysis, 145 kips, do not count
    assert results(145, method)[0].upper / KIP == pytest.approx(tension, rel=0.005)
    assert results(-145, method)[0].upper / KIP == pytest.approx(-compression, rel=0.002)


@pytest.mark.parametrize(("method", "block", "whitmore", "sixteenths"), [
    (Method.LRFD, 1250, 1350, 10.0), (Method.ASD, 830, 895, 9.98)])
def test_example_6_1a_brace_end(method, block, whitmore, sixteenths):
    r = results(145, method)[1]
    assert r["bracing.upper.gusset_block_shear"].capacity / KIP == pytest.approx(
        block, rel=0.005)
    assert r["bracing.upper.whitmore_yield"].capacity / KIP == pytest.approx(
        whitmore, rel=0.003)
    assert r["bracing.upper.brace_weld"].ratio * 10 == pytest.approx(sixteenths, rel=0.004)


@pytest.mark.parametrize(("method", "yielding", "crippling"), [
    (Method.LRFD, 1210, 1210), (Method.ASD, 803, 806)])
def test_example_6_1a_beam_web(method, yielding, crippling):
    r = results(-145, method)[1]
    assert r["bracing.upper.beam_web_yielding"].capacity / KIP == pytest.approx(
        yielding, rel=0.005)
    assert r["bracing.upper.beam_web_crippling"].capacity / KIP == pytest.approx(
        crippling, rel=0.005)


@pytest.mark.parametrize(("method", "strength"), [(Method.LRFD, 1060), (Method.ASD, 703)])
def test_example_6_1a_gusset_buckling(method, strength):
    brace = example_6_1a().upper.brace
    assert axis_length(*placed_brace(example_6_1a(), "upper")) / IN == pytest.approx(
        27.7, rel=0.002)
    assert brace.gusset.k == 0.60
    x = results(-145, method)[1]["bracing.upper.whitmore_buckling"]
    assert x.capacity / KIP == pytest.approx(strength, rel=0.005)


def test_example_6_1a_interface_forces():
    """The example leaves no moment on the column edge, β = β̄."""
    beam, column = shape("W16X100"), shape("W14X283")
    f = uniform_forces(THETA, column.d / 2, beam.d / 2, 18.1 * IN, 14.5 * IN).scaled(1060)
    assert (f["Vc"], f["Hc"], f["Vb"], f["Hb"]) == pytest.approx((371, 214, 218, 668), rel=0.005)
    assert (f["Mb"] / IN, f["Mc"]) == (pytest.approx(1740, rel=0.01), pytest.approx(0, abs=1e-9))


@pytest.mark.parametrize("method", list(Method))
def test_example_6_1a_detailing(method):
    joint = example_6_1a()
    r = by_id(seismic_detailing(joint, FRAME, method))
    x = r["bracing.upper.ductility"]
    # 0.65 sqrt(E/(R_y F_y)) of 341-22 is, with R_y = 1.4, the 0.55 sqrt(E/F_y) of 341-10
    assert (x.demand, x.capacity) == pytest.approx((10.8, 13.8), rel=0.005)
    # the brace ends 2 t past the restraint line, 41.0 in. from the work point
    gap, line = linear_clearance(joint, "upper")
    assert (gap / IN, line / IN) == pytest.approx((2.0, 41.0), rel=0.005)
    assert r["bracing.upper.hinge_clearance"].ratio == pytest.approx(1.0, abs=0.005)
    # expected strength of each reinforcing plate
    assert r["bracing.upper.reinforcement_weld_near"].demand / KIP == pytest.approx(
        275 / alpha_s(method), rel=0.002)


def test_example_6_1a_net_area():
    an, ae = net_area(example_6_1a(plates=False).upper.brace)
    assert an / IN**2 == pytest.approx(15.1, rel=0.002)
    # x̄ = 3.00 in. in the example (Table D3.1 of 360-10), less in 360-22
    assert ae / IN**2 == pytest.approx(12.7, rel=0.015)
    an, ae = net_area(example_6_1a().upper.brace)
    assert an / IN**2 == pytest.approx(25.1, rel=0.002)
    assert ae / IN**2 == pytest.approx(20.7, rel=0.015)


# --------------------------------------------------- Seismic Design Manual, 5.2.4 (OCBF)
@pytest.mark.parametrize(("P", "expected"), [
    (53.2, (14.3, 19.5, 18.2, 23.4, 41.0)), (37.2, (9.98, 13.6, 12.7, 16.3, 28.5))])
def test_example_5_2_4_interface_forces(P, expected):
    """Bolted to the column; its vertical plane is the bolt line, e_c = 7.50 in."""
    f = uniform_forces(math.pi / 4, 7.5 * IN, 9.0 * IN, 8.75 * IN, 5.5 * IN).scaled(P)
    assert (f["Vc"], f["Hc"], f["Hb"], f["Vb"], abs(f["Mb"]) / IN) == pytest.approx(
        expected, rel=0.007)


@pytest.mark.parametrize(("method", "forces", "sixteenths", "yielding", "crippling"), [
    (Method.LRFD, (23.4, 18.2, 41.0), 0.823, 265, 131),
    (Method.ASD, (16.3, 12.7, 28.5), 0.860, 177, 87.2)])
def test_example_5_2_4_gusset_to_beam(method, forces, sixteenths, yielding, crippling):
    N, V, M = forces
    w = fillet_line(N * KIP, V * KIP, M * KIP * IN, 12.5 * IN, IN / 16, 70 * KSI, method, "", "x")
    assert w.ratio == pytest.approx(sixteenths, rel=0.01)
    beam = shape("W18X50")
    r = kl.web_local_yielding(beam, 12.5 * IN, KIP, method, near_end=True)
    assert r.capacity / KIP == pytest.approx(yielding, rel=0.005)
    r = kl.web_local_crippling(beam, 12.5 * IN, KIP, method, near_end=True)
    assert r.capacity / KIP == pytest.approx(crippling, rel=0.005)


# --------------------------------------------- Seismic Design Manual, 5.3.9 and 5.3.10
ROUND = "ASTM A500 Gr. C (round)"
HSS_6875 = BraceSection("HSS6.875X0.500", BraceKind.HSS, 9.36 * IN**2, 0.465 * IN, 6.875 * IN,
                        6.875 * IN, round=True, r=2.27 * IN)
"""Not in the 16th edition of the Manual."""
STEEL = {ROUND: STEELS[ROUND].model_copy(update={"Fy": 46 * KSI})}
"""Round HSS had F_y = 46 ksi in the 15th edition of the Manual, used by the examples."""


def sdm_brace(section, t, a, b, tip, weld_length, clip=1.0):
    return Brace("", 45.0, section, Gusset(t * IN, a * IN, b * IN, clip=clip * IN, k=0.60),
                 tip * IN, grade=ROUND, weld=0.25 * IN, weld_length=weld_length * IN,
                 slot_gap=0.125 * IN, length=144.0 * IN)


def example_5_3_9():
    """The brace ends 2.50 in. past the restraint line, instead of 2 t = 1.50 in."""
    beam = shape("W24X146")
    column = IShape(**{**shape("W12X106").model_dump(), "grade": "ASTM A913 Gr. 65"})
    upper = sdm_brace(HSS_6875, 0.75, 27.0, 18.25, 32.3 + 2.5, 26.0)
    lower = sdm_brace(section_of("HSS7.500X0.500", BraceKind.HSS), 0.75, 28.5, 19.75,
                      33.4 + 2.5, 28.0)
    weld = 0.4375 * IN
    return BeamColumnBrace(beam, column, moment_connection(beam, column),
                           GussetSide(upper, weld, GussetWeld(weld)),
                           GussetSide(lower, weld, GussetWeld(weld)), library=STEEL)


def example_5_3_10(clip=1.5):
    """The end of the brace is 32.3 in. from the free corner of the gusset."""
    beam, column = shape("W24X84"), shape("W12X96")
    corner = ((40.0 + 34.5) * IN + (beam.d + column.d) / 2) / math.sqrt(2)
    brace = sdm_brace(HSS_6875, 0.5, 40.0, 34.5, corner / IN - 32.3, 26.0, clip)
    weld = 0.4375 * IN
    return BeamColumnBrace(beam, column, moment_connection(beam, column),
                           GussetSide(brace, weld, GussetWeld(weld)), library=STEEL)


def sdm_results(joint, upper, lower=0.0, method=Method.LRFD):
    f = capacity_forces(joint, FRAME, BracingForces(upper=upper, lower=lower), method=method)
    return by_id(check_seismic_bracing(joint, FRAME, f, method))


@pytest.mark.parametrize(("role", "slenderness", "Fcre", "lrfd", "asd"), [
    ("upper", 63.4, 42.1, (560, 449, 135), (373, 299, 90)),
    ("lower", 57.8, 44.6, (616, 524, 157), (411, 349, 105))])
def test_example_5_3_9_expected_strengths(role, slenderness, Fcre, lrfd, asd):
    cap = capacity(dict(example_5_3_9().sides())[role].brace, BracedFrame.SCBF, STEEL)
    assert cap.slenderness == pytest.approx(slenderness, rel=0.002)
    assert cap.Fne / KSI == pytest.approx(Fcre, rel=0.002)
    for method, expected in ((Method.LRFD, lrfd), (Method.ASD, asd)):
        a = alpha_s(method) * KIP
        assert (cap.tension / a, cap.compression / a, cap.post_buckling / a) == pytest.approx(
            expected, rel=0.004)


@pytest.mark.parametrize("post", [False, True])
def test_example_5_3_9_forces_of_the_two_cases(post):
    """Tension above with compression below, and the other way round."""
    joint = example_5_3_9()
    for sign, upper, lower in ((1, 560, -524), (-1, -449, 616)):
        f = capacity_forces(joint, FRAME, BracingForces(upper=sign * KIP, lower=-sign * KIP),
                            post=post)
        k = 0.3 if post else 1.0
        got = f.upper / KIP, f.lower / KIP
        assert got == pytest.approx((upper * (k if upper < 0 else 1),
                                     lower * (k if lower < 0 else 1)), rel=0.003)


@pytest.mark.parametrize(("role", "block", "length", "buckling", "beam", "column"), [
    ("upper", 1130, 17.3, 735, (975, 968), (1000, 1150)),
    ("lower", 1220, 18.4, 778, (None, 1010), (1060, 1220))])
def test_example_5_3_9_gusset_and_webs(role, block, length, buckling, beam, column):
    joint = example_5_3_9()
    sign = -1.0 if role == "upper" else 1.0
    r = sdm_results(joint, sign, -sign)
    pre = f"bracing.{role}."
    assert r[pre + "gusset_block_shear"].capacity / KIP == pytest.approx(block, rel=0.005)
    assert axis_length(*placed_brace(joint, role)) / IN == pytest.approx(length, rel=0.005)
    # the Manual opens the Whitmore section 20° and the program 30°, inside the gusset:
    # the buckling stress is the same and the width 9 % larger
    x = r[pre + "whitmore_buckling"]
    width = {s.symbol: s.value for s in r[pre + "whitmore_yield"].steps}["l_{w,e}"]
    book = {"upper": 25.8, "lower": 27.9}[role] * IN
    assert x.capacity / KIP * book / width == pytest.approx(buckling, rel=0.005)
    assert 1.0 < width / book < 1.10
    if beam[0]:
        assert r[pre + "beam_web_yielding"].capacity / KIP == pytest.approx(beam[0], rel=0.005)
    assert r[pre + "beam_web_crippling"].capacity / KIP == pytest.approx(beam[1], rel=0.008)
    assert (r[pre + "column_web_yielding"].capacity / KIP,
            r[pre + "column_web_crippling"].capacity / KIP) == pytest.approx(column, rel=0.006)


def test_example_5_3_9_joint_of_the_brace():
    """Lengths for the welds (25.1 in.) and the rupture of the walls (9.00 and 9.90 in.)."""
    r = sdm_results(example_5_3_9(), 1.0, -1.0)
    s = sdm_results(example_5_3_9(), -1.0, 1.0)
    assert r["bracing.upper.hss_wall_shear"].ratio * 26 == pytest.approx(9.00, rel=0.005)
    assert s["bracing.lower.hss_wall_shear"].ratio * 28 == pytest.approx(9.90, rel=0.005)
    # with the reduction for welds longer than 100 w, which the Manual leaves out
    for x, length, need in ((r["bracing.upper.brace_weld"], 26, 25.1),
                            (s["bracing.lower.brace_weld"], 28, 27.7)):
        beta = 1.2 - 0.002 * length / 0.25
        assert x.ratio * length * beta == pytest.approx(need, rel=0.005)


def test_example_5_3_9_detailing():
    joint = example_5_3_9()
    for role, line in (("upper", 32.3), ("lower", 33.4)):
        assert linear_clearance(joint, role)[1] / IN == pytest.approx(line, rel=0.004)
    r = by_id(seismic_detailing(joint, FRAME))
    assert r["bracing.upper.hinge_clearance"].demand / IN == pytest.approx(1.50)
    # 8.89 sixteenths to develop the gusset
    x = r["bracing.upper.beam_weld_ductility"]
    assert x.ratio * 7 == pytest.approx(8.89, rel=0.002)
    # net areas: 9.49 in.², and 8.08 in.² with the slot for a 1 1/4 in. gusset
    lower = joint.lower.brace
    assert net_area(lower)[0] / IN**2 == pytest.approx(9.49, rel=0.001)
    assert net_area(lower)[1] / IN**2 == pytest.approx(9.49, rel=0.004)
    assert r["bracing.lower.net_area"].ratio > 1
    upper = joint.upper.brace
    thick = replace(upper, gusset=replace(upper.gusset, thickness=1.25 * IN))
    assert net_area(thick)[0] / IN**2 == pytest.approx(8.08, rel=0.001)


@pytest.mark.parametrize(("section", "t", "bar", "lw", "leg", "area", "x", "U", "ae"), [
    (HSS_6875, 1.25, 1.25, 26, 5, 11.2, 2.61, 0.900, 10.1),
    (section_of("HSS7.500X0.500", BraceKind.HSS), 0.75, 1.5, 28, 4, 14.0, 2.96, 0.894, 12.5)])
def test_examples_5_3_7_and_5_3_9_reinforced_net_area(section, t, bar, lw, leg, area, x, U, ae):
    """Two square bars, 90° from the slot. The Manual takes the half tube without the slot
    for its centroid; the program, only the net section (1 % less effective area)."""
    brace = replace(sdm_brace(section, t, 30.0, 20.0, 35.0, lw),
                    reinforcement=Reinforcement(bar * IN, bar * IN, 11.5 * IN, 11.5 * IN,
                                                weld=leg * IN / 16))
    an, eff = net_area(brace)
    assert an / IN**2 == pytest.approx(area, rel=0.003)
    assert eff / an == pytest.approx(U, rel=0.01)
    assert (1 - eff / an) * lw == pytest.approx(x, rel=0.08)
    assert eff / IN**2 == pytest.approx(ae, rel=0.012)
    assert eff > section.area


@pytest.mark.parametrize(("bar", "leg", "method", "force", "length"), [
    (1.25, 5, Method.LRFD, 85.8, 6.16), (1.25, 5, Method.ASD, 57.2, 6.16),
    (1.5, 4, Method.LRFD, 124, 11.1), (1.5, 4, Method.ASD, 82.5, 11.1)])
def test_examples_5_3_7_and_5_3_9_welds_of_the_bars(bar, leg, method, force, length):
    joint = example_5_3_9()
    bars = Reinforcement(bar * IN, bar * IN, 11.5 * IN, 11.5 * IN, weld=leg * IN / 16)
    brace = replace(joint.lower.brace, reinforcement=bars)
    joint = replace(joint, lower=replace(joint.lower, brace=brace))
    r = by_id(seismic_detailing(joint, FRAME, method))
    assert r["bracing.lower.net_area"].ratio < 1
    for end in ("near", "far"):
        x = r[f"bracing.lower.reinforcement_weld_{end}"]
        assert x.demand / KIP == pytest.approx(force, rel=0.003)
        # the Manual takes the throat 0.707 w; the program takes off the gap over 1/16 in.
        # and the angle that the tube opens at the edge of the bar
        throat = reinforcement_layout(brace).throat(bars.weld) / (bars.weld / math.sqrt(2))
        assert throat < 1
        assert x.ratio * 11.5 * throat == pytest.approx(length, rel=0.004)


@pytest.mark.parametrize(("P", "alpha", "beta", "beta_bar", "expected"), [
    (560, 14.0, 8.05, 9.63, (125, 271, 156, 240, 198)),
    (524, 14.8, 8.85, 10.4, (112, 258, 154, 216, 174)),
    (616, 14.8, 8.85, 10.4, (132, 303, 181, 254, 205))])
def test_example_5_3_9_interface_forces(P, alpha, beta, beta_bar, expected):
    """With the centroids of the Manual, which leaves the whole moment to the column."""
    f = uniform_forces(math.pi / 4, 6.45 * IN, 12.4 * IN, alpha * IN, beta * IN).scaled(P)
    assert (f["Hc"], f["Hb"], f["Vc"], f["Vb"]) == pytest.approx(expected[:4], rel=0.007)
    assert f["Hc"] * (beta_bar - beta) == pytest.approx(expected[4], rel=0.01)
    assert f["Mb"] == pytest.approx(0.0, abs=0.01 * P * IN)


def test_example_5_3_10_elliptical_clearance():
    joint = example_5_3_10()
    # the Manual places the end of the brace 8 t = 4.0 in. off the ellipse with an
    # approximate correction for its width, 0.15 in. from the exact position
    assert elliptical_clearance(joint, "upper") / IN == pytest.approx(4.0, abs=0.2)
    side = joint.upper
    moved = replace(joint, upper=replace(side, brace=replace(
        side.brace, tip=side.brace.tip + 0.2 * IN)))
    frame = SeismicFrame(clearance=Clearance.ELLIPTICAL)
    assert by_id(seismic_detailing(moved, frame))["bracing.upper.hinge_clearance"].ratio <= 1


@pytest.mark.parametrize(("method", "block", "buckling"), [
    (Method.LRFD, 750, 589), (Method.ASD, 500, 391)])
def test_example_5_3_10_gusset(method, block, buckling):
    joint = example_5_3_10()
    assert axis_length(*placed_brace(joint, "upper")) / IN == pytest.approx(16.5, rel=0.012)
    r = sdm_results(joint, -1.0, method=method)
    assert r["bracing.upper.gusset_block_shear"].capacity / KIP == pytest.approx(
        block, rel=0.006)
    x = r["bracing.upper.whitmore_buckling"]
    # the program keeps the part of the 36.9 in. inside the gusset
    steps = {s.symbol: s.value for s in r["bracing.upper.whitmore_yield"].steps}
    assert steps["l_w"] / IN == pytest.approx(36.9, rel=0.002)
    assert x.capacity / KIP * steps["l_w"] / steps["l_{w,e}"] == pytest.approx(
        buckling, rel=0.012)


def test_example_5_3_10_webs():
    """The Manual does not discount the corner clip from the length of the edges."""
    r = sdm_results(example_5_3_10(clip=0.0), -1.0)
    got = [r[f"bracing.upper.{k}"].capacity / KIP for k in (
        "column_web_yielding", "column_web_crippling", "beam_web_yielding",
        "beam_web_crippling")]
    assert got == pytest.approx((1150, 1370, 1010, 689), rel=0.008)
