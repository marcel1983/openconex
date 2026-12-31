# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Shear connections to the face of an HSS column against AISC Design Guide 24, 2nd ed.

Only numeric values of Examples 5.1 (single plate), 5.2 (double angle), 5.3 (through plate)
and 8.1 (longitudinal plate with an axial force) [kip, in., ksi].
"""

from dataclasses import replace

import pytest

from openconex.connections.shear.check import ShearConnection, ShearType, check_shear_connection
from openconex.connections.shear.double_angle import DoubleAngle, check_double_angle
from openconex.connections.shear.hss_face import plate_on_face_checks, through_plate_checks
from openconex.connections.shear.hss_seat import HSSWall
from openconex.connections.shear.single_plate import SinglePlate, check_single_plate
from openconex.connections.shear.single_plate_axial import check_single_plate_axial
from openconex.core.bolting import HoleType
from openconex.core.loads import Forces, Method
from openconex.core.model import BoltSpec
from openconex.kernel.bolt_group import icr_coefficient
from openconex.units import Kind, to_internal

METHODS = [(Method.LRFD, 0), (Method.ASD, 1)]


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kip(v):
    return to_internal(v, "kip", Kind.FORCE)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


def wall(B, H, t, Fy=50, Fu=62, **forces):
    return HSSWall(label="HSS", B=inch(B), H=inch(H), t=inch(t), Fy=ksi(Fy), Fu=ksi(Fu), **forces)


W21X44 = dict(beam_tw=inch(0.350), beam_Fu=ksi(65))
PLATE = SinglePlate(
    bolt=BoltSpec(diameter=inch(0.75), hole=HoleType.SHORT_SLOT), rows=5, spacing=inch(3),
    length=inch(14.5), thickness=inch(0.375), lev=inch(1.25), leh=inch(1.5), a=inch(2),
    plate_Fy=ksi(50), plate_Fu=ksi(65), weld=inch(0.25), support_t=inch(0.465),
    support_Fu=ksi(62), hss=wall(8, 8, 0.465), **W21X44)
THROUGH = replace(PLATE, hss=wall(10, 4, 0.233), support_t=inch(0.233), through=True,
                  weld=inch(3 / 16))
ANGLES = DoubleAngle(
    bolt=BoltSpec(diameter=inch(0.875)), rows=4, spacing=inch(3), length=inch(11.5),
    thickness=inch(0.375), lev=inch(1.25), leh_beam=inch(1.25), leh_support=inch(1.25),
    angle_Fy=ksi(50), angle_Fu=ksi(65), beam_tw=inch(0.395), beam_Fu=ksi(65),
    support_t=inch(0.349), support_Fu=ksi(62), support_weld=inch(0.25), weld_e=inch(2.25),
    support_leg=inch(3.5), hss=wall(6, 6, 0.349), flare_process="SMAW")


def by_id(results):
    return {r.id.split(".", 1)[1]: r for r in results}


@pytest.mark.parametrize(("method", "k"), METHODS)
def test_example_5_1_single_plate(method, k):
    r = by_id(check_single_plate(PLATE, kip((75, 50)[k]), method))
    for key, values in {"bolts": (85.4, 56.8), "shear_yielding": (163, 109),
                        "shear_rupture": (111, 74.0), "block_shear": (122, 81.0)}.items():
        assert r[key].capacity == pytest.approx(kip(values[k]), rel=0.01), key
    # the guide divides the strength by e = 2 in.
    assert r["hss_wall_punching"].capacity / inch(2) == pytest.approx(kip((455, 303)[k]), rel=0.01)
    assert r["hss_wall_slenderness"].demand == pytest.approx(14.2, abs=0.01)
    assert r["hss_wall_slenderness"].capacity == pytest.approx(33.7, abs=0.05)
    assert r["support_thickness"].demand == pytest.approx(inch(0.200), rel=0.01)
    assert all(c.status.value == "ok" for c in r.values())


@pytest.mark.parametrize(("method", "k"), METHODS)
def test_example_5_2_double_angle(method, k):
    r = by_id(check_double_angle(ANGLES, kip((120, 80)[k]), method))
    for key, values in {"angle_shear_yielding": (258, 172), "angle_shear_rupture": (165, 110),
                        "block_shear_beam": (176, 117), "weld_support": (150, 100)}.items():
        assert r[key].capacity == pytest.approx(kip(values[k]), rel=0.01), key
    assert r["support_thickness"].demand == pytest.approx(inch(0.246), rel=0.01)
    assert "weld_max_size" not in r and r["hss_corner_reach"].status.value == "ok"
    assert all(c.status.value == "ok" for c in r.values())


@pytest.mark.parametrize(("method", "k"), METHODS)
def test_example_5_3_through_plate(method, k):
    """The plate enters by the 10 in. face, slender, so the couple has an arm of 4 in."""
    r = by_id(check_single_plate(THROUGH, kip((75, 50)[k]), method))
    for key, values in {"hss_wall_shear_yielding": (203, 135),
                        "hss_wall_shear_rupture": (188, 126)}.items():
        assert r[key].capacity == pytest.approx(kip(values[k]), rel=0.01), key
        assert r[key].demand == pytest.approx(kip((113, 75)[k]), rel=0.01)
    D = 3 * r["through_weld"].ratio  # sixteenths that the front welds need
    assert D == pytest.approx(2.80, rel=0.01)
    assert "weld_size" not in r and "hss_wall_slenderness" not in r


def test_example_5_3_takes_the_whole_eccentricity_for_its_bolts():
    """The guide uses e = a there and a/2 in Example 5.1. Table 10-9 gives a/2, used here."""
    group = [(0.0, inch(3) * i) for i in range(5)]
    assert icr_coefficient(group, (inch(2), inch(6))).C == pytest.approx(4.39, rel=0.01)
    assert icr_coefficient(group, (inch(1), inch(6))).C == pytest.approx(4.77, rel=0.01)


@pytest.mark.parametrize(("method", "k"), METHODS)
def test_example_8_1_axial_force_on_the_face(method, k):
    """HSS8X8X1/4 (A1085): plate at 45°, so its normal strength is that of the guide · sin 45°."""
    w = wall(8, 8, 0.250, Fu=65, N=-kip((148, 97.7)[k]))
    args = dict(thickness=inch(0.25), length=inch(11.3), weld=inch(3 / 16), e=inch(2),
                method=method)
    N = kip((40, 25)[k]) * 0.5**0.5
    face = by_id(plate_on_face_checks(w, 0.0, N, **args))["hss_wall_plastification"]
    assert face.capacity == pytest.approx(kip((25.8, 16.8)[k]) * 0.5**0.5, rel=0.01)
    assert face.status.value == "ng"
    both = by_id(through_plate_checks(w, 0.0, N, FEXX=ksi(70), **args))["hss_wall_plastification"]
    assert both.ratio == pytest.approx(face.ratio / 2)
    assert both.status.value == "ok"


def test_a_slender_wall_needs_a_through_plate():
    thin = wall(12, 12, 0.233)
    r = by_id(check_single_plate(replace(PLATE, hss=thin, support_t=thin.t), kip(40),
                                 Method.LRFD))
    assert r["hss_wall_slenderness"].status.value == "ng"
    through = by_id(check_single_plate(
        replace(PLATE, hss=thin, support_t=thin.t, through=True), kip(40), Method.LRFD))
    assert all(c.status.value == "ok" for c in through.values())


def test_punching_grows_with_the_eccentricity():
    small = wall(8, 8, 0.174)
    near, far = (by_id(check_single_plate(replace(PLATE, hss=small, a=inch(a)), kip(60),
                                          Method.LRFD))["hss_wall_punching"] for a in (2, 3))
    assert far.ratio == pytest.approx(1.5 * near.ratio)


@pytest.mark.parametrize("compression", [False, True])
def test_axial_force_adds_the_plastification_of_the_face(compression):
    args = (kip(40), kip(10), Method.LRFD)
    r = by_id(check_single_plate_axial(PLATE, *args, compression=compression))
    assert r["hss_wall_interaction"].demand == pytest.approx(
        r["hss_wall_punching"].ratio + r["hss_wall_plastification"].ratio)
    t = by_id(check_single_plate_axial(THROUGH, *args, compression=compression))
    assert "hss_wall_interaction" not in t and "support_shear_rupture" not in t
    assert t["hss_wall_plastification"].demand == pytest.approx(kip(5))
    alone = by_id(check_single_plate(THROUGH, kip(40), Method.LRFD))
    assert t["through_weld"].ratio > alone["through_weld"].ratio


def test_a_deep_groove_counts_up_to_the_wall():
    smaw = by_id(check_double_angle(ANGLES, kip(80), Method.LRFD))["weld_support"]
    gmaw = by_id(check_double_angle(replace(ANGLES, flare_process="GMAW"), kip(80),
                                    Method.LRFD))["weld_support"]
    # throats: 5/16 (2t) with SMAW; with GMAW the wall, t F_u / F_EXX, under 5/8 (2t)
    assert gmaw.capacity / smaw.capacity == pytest.approx(62 / 70 / 0.625, rel=0.01)


def test_fillets_of_the_angles_go_on_the_flat():
    r = by_id(check_double_angle(replace(ANGLES, flare_process="", weld_e=inch(3.5)), kip(80),
                                 Method.LRFD))
    assert r["hss_flat_width"].status.value == "ng" and "weld_max_size" in r
    wide = replace(ANGLES, flare_process="", weld_e=inch(3.5), hss=wall(12, 12, 0.349))
    assert by_id(check_double_angle(wide, kip(80), Method.LRFD))[
        "hss_flat_width"].status.value == "ok"
    short = replace(ANGLES, hss=wall(8, 8, 0.349))  # the toes do not reach the corners
    assert by_id(check_double_angle(short, kip(80), Method.LRFD))[
        "hss_corner_reach"].status.value == "ng"


# Manual 16th ed., Table 10-12a: rows and strengths [kip] of the 3/8 in. angle with 3/4 in.
# bolts and of the weld of 1/4 in. (LRFD), half web of 1/4 in., welded leg of 3 in.
@pytest.mark.parametrize(("rows", "angle", "weld"), [
    (2, 41.1, 33.8), (4, 87.8, 75.5), (6, 134, 113), (8, 181, 148), (12, 274, 214)])
def test_single_angle_against_table_10_12a(rows, angle, weld):
    one = single_angle(rows)
    r = by_id(check_double_angle(one, kip(20), Method.LRFD))
    assert min(r[k].capacity for k in ("angle_shear_rupture", "block_shear_beam")) == (
        pytest.approx(kip(angle), rel=0.01))
    assert r["weld_support"].capacity == pytest.approx(kip(weld), rel=0.015)


def single_angle(rows, **changes):
    return replace(ANGLES, **{**dict(
        single=True, flare_process="", rows=rows, length=inch(3 * rows - 0.5),
        bolt=BoltSpec(diameter=inch(0.75), hole=HoleType.SHORT_SLOT), beam_tw=inch(0.5),
        support_leg=inch(3), bolt_e=inch(2.25), hss=None), **changes})


def test_single_angle_on_an_hss():
    """Manual p. 10-99: half of the flat; B = 10 in. works and B = 6 in. does not."""
    for B, status in ((10, "ok"), (6, "ng")):
        r = by_id(check_double_angle(single_angle(4, hss=wall(B, B, 0.349)), kip(20),
                                     Method.LRFD))
        assert r["hss_flat_width"].status.value == status
    near, far = (by_id(check_double_angle(single_angle(4, bolt_e=inch(e)), kip(20),
                                          Method.LRFD))["bolts_beam"].capacity for e in (3, 3.5))
    assert near == pytest.approx(kip(4 * 17.9), rel=0.01)  # single shear
    assert far < 0.8 * near
    for wrong in ({"support_weld": 0.0}, {"bolt_e": 0.0}, {"beam_weld": inch(0.25)}):
        with pytest.raises(ValueError, match="single angle"):
            single_angle(4, **wrong)


def test_wrong_data():
    with pytest.raises(ValueError, match="hss"):
        replace(PLATE, hss=None, through=True)
    with pytest.raises(ValueError, match="welded"):
        replace(ANGLES, support_weld=0.0, flare_process="")
    with pytest.raises(ValueError, match="hss"):
        replace(ANGLES, hss=None)


def test_axial_force_on_welded_angles_does_not_pass():
    conn = ShearConnection(ShearType.DOUBLE_ANGLE, ANGLES)
    found = check_shear_connection(conn, Forces(V2=kip(50), P=-kip(5)), Method.LRFD)
    assert any(r.id == "shear_connection.axial_unsupported" for r in found)
