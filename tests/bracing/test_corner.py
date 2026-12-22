# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Braces at a beam-column joint against AISC Design Guide 29 (kips and inches)."""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import Brace, BraceBolts, BraceKind, Gusset, section_of
from openconex.connections.bracing.corner import (
    BeamColumnBrace,
    BracingForces,
    GussetShear,
    GussetSide,
    GussetWeld,
    beam_axial_from_transfer,
    check_bracing,
    check_bracing_envelope,
    column_web_yield_line,
    detailing_checks,
    interface_forces,
    joint_forces,
)
from openconex.connections.moment.fr_moment import FlangeDetail, MomentConnection, WebPlate
from openconex.connections.shear.check import ShearConnection, ShearType
from openconex.connections.shear.double_angle import DoubleAngle
from openconex.connections.shear.end_plate import EndPlate
from openconex.connections.shear.extended_single_plate import ExtendedSinglePlate
from openconex.connections.shear.single_plate import SinglePlate
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, IShape, Threads
from openconex.core.shapes import aisc_shapes
from openconex.i18n import catalog

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
BOLT = BoltSpec(diameter=0.875 * IN, threads=Threads.EXCLUDED)

END_PLATE = ShearConnection(ShearType.END_PLATE, EndPlate(
    BOLT, 4, 75.0, 300.0, 10.0, 37.5, 37.5, 250.0, 400.0, 6.0, 9.0, 450.0, 15.0, 450.0))


def shape(label):
    p = aisc_shapes().get(label).properties
    return IShape(name=label, d=p["d"], bf=p["bf"], tf=p["tf"], tw=p["tw"], k_des=p["kdes"])


def plate(rows, t=0.5):
    return ShearConnection(ShearType.SINGLE_PLATE, SinglePlate(
        BOLT, rows, 3 * IN, 3 * rows * IN, t * IN, 1.5 * IN, 1.75 * IN, 3 * IN,
        50 * KSI, 65 * KSI, 1.0, 1.0, 0.3125 * IN, 1.0, 1.0))


def extended(rows, a=9.0):
    return ShearConnection(ShearType.EXTENDED_SINGLE_PLATE, ExtendedSinglePlate(
        BOLT, rows, 3 * IN, 3 * rows * IN, 0.5 * IN, 1.5 * IN, 1.75 * IN, a * IN,
        50 * KSI, 65 * KSI, 1.0, 1.0, 0.3125 * IN, 1.0, 1.0, lines=2, gage=3 * IN))


def angles(rows, t=0.5, bolt=BOLT, end=1.5, Fy=50.0, Fu=65.0):
    return ShearConnection(ShearType.DOUBLE_ANGLE, DoubleAngle(
        bolt, rows, 3 * IN, (3 * (rows - 1) + 2 * end) * IN, t * IN, end * IN, 1.5 * IN,
        1.5 * IN, Fy * KSI, Fu * KSI, 1.0, 1.0, 1.0, 1.0),
        gage=5.5 * IN, outstanding_leg=4 * IN, beam_bolt_line=2.5 * IN)


def moment_connection(beam, column, support="flange"):
    return MomentConnection(FlangeDetail.WELDED_FLANGE, beam, 1.0, column, WebPlate(
        BOLT, 4, 3 * IN, 12 * IN, 0.5 * IN, 1.5 * IN, 1.75 * IN, 0.3125 * IN,
        50 * KSI, 65 * KSI))


def brace(tan, gusset, tip=26.0):
    """Brace whose tangent to the vertical is ``tan``."""
    return Brace("", 90 - math.degrees(math.atan(tan)), section_of("HSS7X7X1/2", BraceKind.HSS),
                 gusset, tip * IN, weld=0.3125 * IN, weld_length=16 * IN)


def example_5_1(**kwargs):
    """ᾱ = 17.5 and β̄ = 12 in.; plates instead of the end plate of the example."""
    side = GussetSide(
        brace(math.tan(math.radians(47.2)), Gusset(1.0 * IN, 32.3 * IN, 24 * IN, clip=0.75 * IN)),
        0.4375 * IN, GussetShear(plate(6), 3 * IN), 1.0 * IN, **kwargs)
    return BeamColumnBrace(shape("W21X83"), shape("W14X90"), plate(5), side, beam_setback=IN)


def example_5_5(beam="W18X97", a_bar=16.2, column=None, setback=0.5, **kwargs):
    """Column web: ᾱ measured from the column axis, gusset without clip."""
    col = shape("W14X233")
    length = 2 * (a_bar * IN - col.tw / 2 - setback * IN)
    side = GussetSide(brace(12 / 9, Gusset(0.75 * IN, length, 20 * IN, clip=0.0), 24.0),
                      0.3125 * IN, column or GussetShear(angles(4), 3 * IN), setback * IN,
                      **kwargs)
    return BeamColumnBrace(shape(beam), col, angles(5), side, support="web",
                           beam_setback=0.5 * IN)


def by_id(results):
    return {r.id: r for r in results}


# ------------------------------------------------------------------ Design Guide 29
def test_example_5_1_forces():
    joint = example_5_1()
    N = beam_axial_from_transfer(joint, -100 * KIP, upper=840 * KIP)
    jf = joint_forces(joint, BracingForces(upper=840 * KIP, R_beam=-50 * KIP, N_beam=N))
    u = jf.interfaces["upper"]
    assert u["Vc"] / KIP == pytest.approx(302, rel=0.005)
    assert u["Hc"] / KIP == pytest.approx(176, rel=0.005)
    assert u["Vb"] / KIP == pytest.approx(269, rel=0.005)
    assert u["Hb"] / KIP == pytest.approx(440, rel=0.005)
    assert abs(jf.V) / KIP == pytest.approx(319, rel=0.005)
    assert jf.T / KIP == pytest.approx(-276, rel=0.005)
    assert (jf.member_beam, jf.member_column) == (0.0, 0.0)


@pytest.mark.parametrize(("method", "P", "yielding", "crippling"), [
    (Method.LRFD, 840, 897, 766), (Method.ASD, 560, 598, 511)])
def test_example_5_1_beam_checks(method, P, yielding, crippling):
    r = by_id(check_bracing(example_5_1(), BracingForces(upper=-P * KIP), method))
    assert r["bracing.upper.beam_web_yielding"].capacity / KIP == pytest.approx(
        yielding, rel=0.005)
    assert r["bracing.upper.beam_web_crippling"].capacity / KIP == pytest.approx(
        crippling, rel=0.005)
    weld = r["bracing.upper.beam_weld"]
    assert weld.ratio * 7 == pytest.approx(6.2, rel=0.01)  # sixteenths, of 7/16 in.
    if method is Method.LRFD:
        assert r["bracing.upper.gusset_beam_edge"].demand == pytest.approx(0.0829, rel=0.015)


def test_example_5_3_special_case_2():
    jf = joint_forces(example_5_1(transfer=102 / 269),
                      BracingForces(upper=840 * KIP, R_beam=-50 * KIP))
    u = jf.interfaces["upper"]
    assert u["Vc"] / KIP == pytest.approx(404, rel=0.005)
    assert u["Mb"] / KIP / IN == pytest.approx(1790, rel=0.01)
    assert abs(jf.V) / KIP == pytest.approx(217, rel=0.005)


def test_example_5_2_work_point_at_the_corner():
    """Special Case 1: the couples of the members, for the η of the example."""
    joint = replace(example_5_1(work_point=(0.0, 0.0)), eta=0.384)
    jf = joint_forces(joint, BracingForces(upper=840 * KIP))
    assert jf.member_beam / KIP / IN == pytest.approx(998, rel=0.01)
    assert jf.member_column / 2 / KIP / IN == pytest.approx(801, rel=0.01)
    own = replace(joint, eta=None)  # from the plastic moduli
    zb, zc = 196.0, 157.0
    assert own.beam_share == pytest.approx(zb / (zb + 2 * zc), rel=0.02)


def test_example_5_4_gusset_only_on_the_beam():
    """Special Case 3 at a column flange: the moment of V_b goes through the connection."""
    beam, column = shape("W18X35"), shape("W12X58")
    side = GussetSide(brace(12 / 7, Gusset(0.625 * IN, 22 * IN, 14 * IN, clip=0.0)),
                      0.25 * IN, None, 0.5 * IN)
    joint = BeamColumnBrace(beam, column, moment_connection(beam, column), side)
    jf = joint_forces(joint, BracingForces(upper=100 * KIP, R_beam=-30 * KIP))
    u = jf.interfaces["upper"]
    assert (u["Hb"] / KIP, u["Vb"] / KIP) == pytest.approx((86.3, 50.5), rel=0.005)
    assert abs(u["Mb"]) / KIP / IN == pytest.approx(123, rel=0.02)
    assert abs(jf.V) / KIP == pytest.approx(80.5, rel=0.005)
    assert jf.M / KIP / IN == pytest.approx(308, rel=0.005)
    ids = by_id(check_bracing(joint, BracingForces(upper=100 * KIP, R_beam=-30 * KIP)))
    assert not any(i.startswith("bracing.upper.column") for i in ids)
    with pytest.raises(ValueError, match="moment connection"):
        replace(joint, beam_column=plate(4))


def test_example_5_5_column_web():
    joint = example_5_5()
    N = beam_axial_from_transfer(joint, 37.5 * KIP, upper=270 * KIP)
    f = BracingForces(upper=270 * KIP, R_beam=-60 * KIP, N_beam=N)
    jf = joint_forces(joint, f)
    u = jf.interfaces["upper"]
    assert u["Vb"] / KIP == pytest.approx(124, rel=0.005)
    assert u["Vc"] / KIP == pytest.approx(38.3, rel=0.01)
    assert u["Hc"] == 0.0
    assert abs(jf.V) / KIP == pytest.approx(184, rel=0.005)
    assert jf.T / KIP == pytest.approx(37.5)
    r = by_id(check_bracing(joint, f))
    web = r["bracing.beam_column.column_web_yield_line"]
    assert web.capacity / KIP == pytest.approx(307, rel=0.02)
    thin = r["bracing.beam_column.angles_without_prying"]
    assert thin.applicable
    # column web backed by a matching connection: no yield lines
    backed = by_id(check_bracing(replace(joint, web_backed=True), f))
    assert "bracing.beam_column.column_web_yield_line" not in backed
    assert "bracing.column_web_shear" not in r


@pytest.mark.parametrize(("method", "capacity"), [(Method.LRFD, 307), (Method.ASD, 204)])
def test_example_5_5_column_web_yield_lines(method, capacity):
    r = column_web_yield_line(shape("W14X233"), 12 * IN, 5.5 * IN, 37.5 * KIP, method)
    assert r.capacity / KIP == pytest.approx(capacity, rel=0.01)
    assert column_web_yield_line(shape("W14X90"), 1, 400, 1.0, method).ratio == math.inf


def test_example_5_6_special_case_1_on_the_web():
    """Work point 7.44 in. off the brace line of the axes, all of it in the beam."""
    e, th = 7.44 * IN, math.atan(12 / 9)
    joint = example_5_5()
    side = replace(joint.upper, work_point=(joint.ec, joint.eb - e / math.sin(th)))
    joint = replace(joint, upper=side)
    jf = joint_forces(joint, BracingForces(upper=270 * KIP))
    u = jf.interfaces["upper"]
    assert u["Vb"] / KIP == pytest.approx(0, abs=1)
    assert u["Vc"] / KIP == pytest.approx(162, rel=0.01)
    assert jf.member_beam / KIP / IN == pytest.approx(2010, rel=0.005)


def test_example_5_7_special_case_2_on_the_web():
    joint = example_5_5("W18X35", 16.285, setback=0.0, transfer=48 / 117)
    f = BracingForces(upper=-270 * KIP)
    u = joint_forces(joint, f).interfaces["upper"]
    assert u["Vc"] / KIP == pytest.approx(-93, rel=0.01)
    assert u["Vb"] / KIP == pytest.approx(-69, rel=0.01)
    assert u["Mb"] / KIP / IN == pytest.approx(-782, rel=0.01)
    r = by_id(check_bracing(joint, f))
    yielding = r["bracing.upper.beam_web_yielding"]
    assert yielding.demand / KIP == pytest.approx(168, rel=0.01)
    assert yielding.capacity / KIP == pytest.approx(504, rel=0.005)
    assert r["bracing.upper.beam_web_crippling"].capacity / KIP == pytest.approx(322, rel=0.005)


# ------------------------------------------------------------------ statics
@pytest.mark.parametrize("support", ["flange", "web"])
@pytest.mark.parametrize("column", ["shear", "weld"])
def test_two_gussets_balance_the_beam_end(support, column):
    """The column gets back the braces, the reaction and the axial force of the beam."""
    edge = GussetShear(plate(4), 2 * IN) if column == "shear" else GussetWeld(0.3125 * IN)
    def side(tan):
        return GussetSide(brace(tan, Gusset(0.75 * IN, 22 * IN, 18 * IN)), 0.3125 * IN, edge,
                          0.0 if column == "weld" else 0.5 * IN)
    joint = BeamColumnBrace(shape("W21X83"), shape("W14X90"), plate(5), side(1.1), side(0.9),
                            support=support, beam_setback=0.5 * IN)
    f = BracingForces(upper=300e3, lower=-250e3, R_beam=80e3, N_beam=-20e3)
    jf = joint_forces(joint, f)
    up, low = jf.interfaces["upper"], jf.interfaces["lower"]
    tu, tl = math.atan(1.1), math.atan(0.9)
    vertical = jf.V - up["Vc"] + low["Vc"]
    assert vertical == pytest.approx(80e3 - 300e3 * math.cos(tu) - 250e3 * math.cos(tl))
    horizontal = jf.T + up["Hc"] + low["Hc"]
    assert horizontal == pytest.approx(-20e3 + 300e3 * math.sin(tu) - 250e3 * math.sin(tl))


# ------------------------------------------------------------------ whole joints
def side_of(column, setback=0.5, thickness=0.625, **kwargs):
    b = Brace("", 48, section_of("HSS5X5X3/8", "hss"),
              Gusset(thickness * IN, 16 * IN, 14 * IN, clip=0.75 * IN), 24 * IN,
              weld=0.3125 * IN, weld_length=10 * IN)
    return GussetSide(b, 0.3125 * IN, column, setback * IN, **kwargs)


def joints():
    beam, col = shape("W18X50"), shape("W12X96")
    welded = side_of(GussetWeld(0.3125 * IN), 0.0)
    bolted = [GussetShear(plate(3), 3 * IN), GussetShear(angles(3), 3 * IN)]
    l_brace = GussetSide(
        Brace("", 45, section_of("L6X4X1/2", "double_angle"),
              Gusset(0.5 * IN, 16 * IN, 16 * IN, edge=32.0, side=32.0), 24 * IN,
              grade="ASTM A572 Gr. 50", bolts=BraceBolts(BOLT, 4, pitch=3 * IN)),
        0.25 * IN, bolted[0], 0.5 * IN)
    return {
        "plates": BeamColumnBrace(beam, col, plate(4), side_of(bolted[0]), side_of(bolted[0]),
                                  beam_setback=0.5 * IN),
        "angles": BeamColumnBrace(beam, col, angles(4), l_brace, side_of(bolted[1]),
                                  beam_setback=0.5 * IN),
        "welded": BeamColumnBrace(beam, col, moment_connection(beam, col), welded, welded),
        "web_angles": BeamColumnBrace(beam, col, angles(4), side_of(bolted[1]), support="web",
                                      beam_setback=0.5 * IN),
        "web_plates": BeamColumnBrace(
            beam, col, extended(4), side_of(GussetShear(extended(3), 3 * IN), 6.5),
            support="web", beam_setback=6.5 * IN),
        "web_welded": BeamColumnBrace(beam, col, angles(4), welded, support="web",
                                      beam_setback=0.5 * IN),
        "reinforced": BeamColumnBrace(beam, col, plate(4), side_of(bolted[0]),
                                      beam_setback=0.5 * IN, column_near_end=True),
    }


@pytest.mark.parametrize("name", list(joints()))
@pytest.mark.parametrize("method", list(Method))
def test_whole_joints_give_titled_and_finite_results(name, method):
    joint = joints()[name]
    cases = [("C1", BracingForces(150e3, -120e3, 60e3, 10e3, column_shear=20e3)),
             ("C2", BracingForces(-150e3, -120e3, 60e3, -10e3, column_axial=400e3)),
             ("C3", BracingForces())]
    results = check_bracing_envelope(joint, cases, method)
    ids = [r.id for r in results]
    assert len(ids) == len(set(ids))
    assert all(r.id.startswith("bracing.") and math.isfinite(r.ratio) for r in results)
    for lang in ("es", "en"):
        assert {r.text_id for r in results} <= set(catalog(lang))


def test_axial_force_reaches_the_single_plates_with_its_sign():
    joint = joints()["plates"]
    pull = by_id(check_bracing(joint, BracingForces(upper=300e3)))
    push = by_id(check_bracing(joint, BracingForces(upper=-300e3)))
    key = "bracing.upper.gusset_column_block_shear_axial"
    assert key in pull and key not in push
    assert "bracing.upper.column_web_crippling" in push
    assert "bracing.upper.column_web_crippling" not in pull


def test_gussets_that_push_from_both_sides_check_web_buckling():
    joint = joints()["plates"]
    both = by_id(check_bracing(joint, BracingForces(upper=-300e3, lower=-300e3)))
    assert both["bracing.beam_web_buckling"].applicable
    # the lower gusset is pulled up by a tension brace and pushed by a compression one
    assert "bracing.beam_web_buckling" not in by_id(
        check_bracing(replace(joint, lower=None), BracingForces(upper=-300e3)))


def test_column_shear_adds_to_the_gusset_force():
    joint = joints()["plates"]
    hc = abs(interface_forces(joint, "upper").scaled(300e3)["Hc"])
    r = by_id(check_bracing(joint, BracingForces(upper=300e3, column_shear=-50e3)))
    assert r["bracing.column_web_shear"].demand == pytest.approx(hc + 50e3)


def test_geometry_is_checked():
    joint = joints()["plates"]
    assert all(r.status.value != "ng" for r in detailing_checks(joint)
               if "clearance" in r.id or "inside" in r.id or "fits" in r.id)
    long = replace(joint, upper=side_of(GussetShear(plate(6), 3 * IN)))
    r = by_id(detailing_checks(long))
    assert r["bracing.upper.column_bolts_inside"].status.value == "ng"
    near = replace(joint.upper, brace=replace(joint.upper.brace, tip=15 * IN))
    r = by_id(detailing_checks(replace(joint, upper=near)))
    assert r["bracing.upper.clearance_connection"].status.value == "ng"
    r = by_id(detailing_checks(replace(joint, beam_column=plate(7))))
    assert r["bracing.beam_column.fits_beam_web"].status.value == "ng"


def test_impossible_joints_are_rejected():
    joint = joints()["plates"]
    beam, col = joint.beam, joint.column
    mc = moment_connection(beam, col)
    for change, message in [
        ({"upper": None, "lower": None}, "at least one"),
        ({"beam_column": replace(mc, detail=FlangeDetail.END_PLATE)}, "end plates"),
        ({"beam_column": replace(mc, web=None)}, "web plate"),
        ({"beam_column": mc, "support": "web"}, "other face"),
        ({"beam_column": END_PLATE}, "not available"),
        ({"beam_column": replace(plate(4), cope=object())}, "copes"),
        ({"beam_column": replace(angles(4), gage=0.0)}, "need gage"),
        ({"upper": side_of(GussetWeld(8.0), 0.5)}, "no setback"),
        ({"upper": side_of(GussetShear(plate(3), -1.0))}, "beyond the beam"),
        ({"upper": side_of(GussetShear(plate(3), 1.0), transfer=1.5)}, "between 0 and 1"),
    ]:
        with pytest.raises(ValueError, match=message):
            replace(joint, **change)
