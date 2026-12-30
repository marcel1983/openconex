# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Moment connections to HSS columns against AISC Design Guide 24, 2nd ed., Examples 6.2 to
6.5, and against the test of a W16x36 on an HSS12x12x1/2 (UAM-A, SMIE 2010). Only numbers.

Where the guide differs from AISC 360-22 or misprints a value, the test says so."""

import dataclasses

import pytest

from openconex.connections.moment.fr_moment import FlangePlate, WebPlate
from openconex.connections.moment.hss_column import (
    OMF,
    BeamJoint,
    ColumnForces,
    DiaphragmMethod,
    HSSDetail,
    HSSMomentConnection,
    HSSMomentForces,
    OMFRestraint,
    Tee,
    check_hss_moment,
    check_hss_moment_envelope,
    external_diaphragm_strength,
    hss_moment_detailing,
    omf_checks,
    omf_forces,
    omf_pr_strength,
)
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSShape
from openconex.core.shapes import aisc_shapes
from openconex.i18n import catalog
from openconex.kernel.hss_section import tube_section
from openconex.units import Kind, to_internal

LRFD, ASD = Method.LRFD, Method.ASD
METHODS = [(LRFD, 0), (ASD, 1)]


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kip(v):
    return to_internal(v, "kip", Kind.FORCE)


def kip_ft(v):
    return to_internal(v, "kip*ft", Kind.MOMENT)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


def beam(label):
    shape = aisc_shapes().get(label)
    return {"beam": shape.to_ishape("ASTM A992"), "beam_Sx": shape["Sx"]}


def tube(H, B, t):
    return HSSShape(name=f"HSS{H}X{B}", d=inch(H), width=inch(B), t=inch(t))


def by_id(results):
    found = {r.id.removeprefix("hss_moment."): r for r in results}
    assert len(found) == len(results)
    return found


def expect(results, table, col, rel=0.01):
    for key, lrfd, asd in table:
        assert results[key].capacity == pytest.approx(kip((lrfd, asd)[col]), rel=rel), key


# 6.2: W18x35 on both faces of an HSS10x10x1/2, PL3/4 with 4 in. strips, ten 3/4 in. bolts
E62 = HSSMomentConnection(
    detail=HSSDetail.EXTERNAL_DIAPHRAGM, **beam("W18X35"), column=tube(10, 10, 0.465),
    plate_Fy=ksi(50), plate_Fu=ksi(65),
    top=FlangePlate(width=inch(18), thickness=inch(0.75), weld_to_column=inch(0.25),
                    unbraced_length=inch(4)),
    strip=inch(4), bolt=BoltSpec(diameter=inch(0.75)), rows=5, spacing=inch(3), gage=inch(3.5),
    plate_lev=inch(1.25), beam_lev=inch(3.5), two_sided=True)


@pytest.mark.parametrize(("method", "col"), METHODS)
def test_example_6_2_external_diaphragm(method, col):
    M = kip_ft((2660 / 12, 1590 / 12)[col])  # the guide takes M_n, not φM_n, in LRFD
    r = by_id(check_hss_moment(E62, HSSMomentForces(V=0, M=M, M_opposite=M), method))
    expect(r, [("diaphragm_compression", 135, 89.8), ("diaphragm_yielding", 270, 180),
               ("diaphragm_rupture", 293, 195), ("flange_bolts", 179, 119),
               ("flange_plate_block_shear", 506, 337), ("beam_flange_block_shear", 322, 215)],
           col)
    assert r["diaphragm_yielding"].demand == pytest.approx(kip((144, 86.2)[col]), rel=0.01)
    assert r["beam_flexural_rupture"].capacity == pytest.approx(
        kip_ft((199, 133)[col]), rel=0.01)
    # equal moments on both faces: nothing goes into the tube
    assert r["column_weld"].demand == pytest.approx(0)
    assert r["panel_zone"].demand == pytest.approx(0)


# 6.3: W16x57 welded to an HSS10x10x1/2
E63 = HSSMomentConnection(detail=HSSDetail.WELDED_DIRECTLY, **beam("W16X57"),
                          column=tube(10, 10, 0.465))


@pytest.mark.parametrize(("method", "col"), METHODS)
def test_example_6_3_welded_directly(method, col):
    column = ColumnForces(P=kip((390, 260)[col]), M=kip_ft((90, 60)[col]))
    r = by_id(check_hss_moment(E63, HSSMomentForces(V=0, M=kip_ft(50), column=column), method))
    expect(r, [("wall_plastification", 69.4, 43.1), ("wall_punching", 112, 74.7),
               ("sidewall_yielding", 195, 130)], col)
    # φ = 0.90 of §J4.1(a), not the 0.95 of DG24 (73.1 and 48.7 kips)
    expect(r, [("flange_yielding", 0.90 * 76.9, 76.9 / 1.67)], col)
    # DG24 Eq. 2-19 has 3 l_b/H where the kernel has 3 l_b/(H − 3t): a little higher here
    guide = kip((307, 191)[col])
    assert guide < r["sidewall_crippling"].capacity < 1.05 * guide
    # M_n = R (d − t_f): 90.8 and 56.4 kip-ft with the plastification of the face
    ratio = r["wall_plastification"].ratio
    assert kip_ft(50) / ratio == pytest.approx(kip_ft((90.8, 56.4)[col]), rel=0.01)


# 6.4: W18x71 beams on an HSS20x12x1/2, PL1/2x14 through it, eight 1 in. bolts, 1/2 in. fillets
E64 = HSSMomentConnection(
    detail=HSSDetail.THROUGH_PLATE, **beam("W18X71"), column=tube(20, 12, 0.465),
    plate_Fy=ksi(50), plate_Fu=ksi(65),
    top=FlangePlate(width=inch(14), thickness=inch(0.5), weld_to_column=inch(0.5),
                    unbraced_length=inch(3)),
    bolt=BoltSpec(diameter=inch(1)), rows=4, spacing=inch(3), gage=inch(3.5),
    plate_lev=inch(1.75), beam_lev=inch(2), two_sided=True)


@pytest.mark.parametrize(("method", "col"), METHODS)
def test_example_6_4_through_plate(method, col):
    f = HSSMomentForces(V=kip((48, 32)[col]), M=kip_ft((360, 240)[col]),
                        V_opposite=kip((9.6, 8)[col]), M_opposite=kip_ft((72, 60)[col]),
                        column=ColumnForces(P=kip((288, 192)[col])))
    r = by_id(check_hss_moment(E64, f, method))
    # the guide does not reduce the width to the Whitmore section, 13.9 in. of the 14 in.
    expect(r, [("flange_plate_tension_yielding", 315, 210), ("flange_bolts", 254, 170),
               ("flange_plate_tension_rupture", 284, 189), ("flange_plate_block_shear", 249, 166),
               ("beam_flange_block_shear", 441, 294)], col, rel=0.012)
    assert r["flange_plate_tension_yielding"].demand == pytest.approx(
        kip((227, 152)[col]), rel=0.01)
    steps = {s.symbol: s.value for s in r["column_weld"].steps}
    per_length = (10.6, 6.84)[col]
    assert steps["r_n"] == pytest.approx(kip(per_length) / inch(1), rel=0.01)
    assert steps["M"] == pytest.approx(kip_ft((160, 100)[col]), rel=0.01)
    assert steps["r"] > steps["r_n"]  # the difference between flange forces is added here
    assert r["column_weld"].ratio < 1
    wall = {s.symbol: s.value for s in r["column_wall_thickness"].steps}
    assert wall["t_{min}"] == pytest.approx(inch(0.399), rel=0.01)


# 6.5: W16x36 with WT8x28.5 x 10 in. on an HSS12x8x1/2, four 7/8 in. bolts per flange
WT8 = Tee(d=inch(8.22), tw=inch(0.43), bf=inch(7.12), tf=inch(0.715), k=inch(1.12),
          k1=inch(0.875), length=inch(10), Fy=ksi(50), Fu=ksi(65))
E65 = HSSMomentConnection(
    detail=HSSDetail.WT, **beam("W16X36"), column=tube(12, 8, 0.465), tee=WT8,
    bolt=BoltSpec(diameter=inch(0.875)), rows=2, spacing=inch(3), gage=inch(3.5),
    plate_lev=inch(2), beam_lev=inch(2))


@pytest.mark.parametrize(("method", "col"), METHODS)
def test_example_6_5_wt(method, col):
    M = kip_ft((120, 80)[col])
    column = ColumnForces(P=kip((200, 133)[col]), M=M)
    r = by_id(check_hss_moment(E65, HSSMomentForces(V=0, M=M, column=column), method))
    expect(r, [("tee_flange_bending", 101, 67.1), ("tee_stem_yielding", 160, 107),
               ("sidewall_yielding", 410, 273), ("column_weld", 139, 92.6),
               ("flange_bolts", 97.2, 64.8), ("stem_yielding", 136, 90.4),
               ("stem_rupture", 105, 70.0), ("stem_block_shear", 141, 94.0),
               ("beam_flange_block_shear", 141, 94.0)], col)
    assert r["tee_flange_bending"].demand == pytest.approx(kip((88.2, 58.8)[col]), rel=0.01)
    assert r["flange_bolts"].demand == pytest.approx(kip((90.6, 60.4)[col]), rel=0.01)
    assert max(r.values(), key=lambda x: x.ratio if x.id.split(".")[1] != "panel_zone" else 0
               ).id == "hss_moment.flange_bolts"
    # two walls once: 1.6 t² is already both walls (the guide prints twice this value);
    # Q_f with β = 1 for a WT as wide as the face
    crippling = {s.symbol: s.value for s in r["sidewall_crippling"].steps}
    assert crippling["Q_f"] == pytest.approx(1.3 - 0.4 * crippling["U"])
    assert crippling["R_n"] / crippling["Q_f"] == pytest.approx(kip(509 / 0.850), rel=0.05)


# UAM-A tests: W16x36 on an HSS12x12x1/2; nominal steels (the paper gives none)
def test_tests_of_the_uam():
    column = HSSShape(name="HSS12X12X1/2", d=inch(12), width=inch(12), t=inch(0.465),
                      grade="ASTM A500 Gr. B (rectangular)")
    tonne_m = 9.80665e6
    direct = HSSMomentConnection(detail=HSSDetail.WELDED_DIRECTLY, **beam("W16X36"),
                                 column=column)
    M = 10 * tonne_m
    r = by_id(check_hss_moment(direct, HSSMomentForces(V=0, M=M), LRFD))
    strength = {k: M / r[k].ratio / tonne_m for k in ("flange_yielding", "wall_plastification",
                                                      "wall_punching")}
    assert strength["flange_yielding"] == pytest.approx(9.29, rel=0.02)
    assert max(strength.values()) < 14.6  # tested moment
    # external diaphragm: PL1/2, 100 mm beside the tube; 53.2 t·m tested
    P = external_diaphragm_strength(304.8, 12.7, 100, 12.7, 400)
    assert P * (403.9 + 12.7) / tonne_m == pytest.approx(53.2, rel=0.05)


def test_cidect_strength_of_a_hollow_column():
    # HSS14x14x1/2, strips of 3 in., PL7/8, F_u = 4360 kgf/cm²: 188.0 t by hand
    P = external_diaphragm_strength(355.6, 12.7, 76.2, 22.2, 4360 * 0.0980665)
    assert P / 9806.65 == pytest.approx(188.0, rel=0.005)


def test_diaphragm_methods_are_exclusive():
    f = HSSMomentForces(V=0, M=kip_ft(150))
    aisc = by_id(check_hss_moment(E62, f, LRFD))
    other = dataclasses.replace(E62, diaphragm_method=DiaphragmMethod.CIDECT,
                                diaphragm_angle=30)
    cidect = by_id(check_hss_moment(other, f, LRFD))
    strips = {"diaphragm_yielding", "diaphragm_rupture", "diaphragm_compression"}
    assert strips <= set(aisc) and "diaphragm_cidect" not in aisc
    assert not strips & set(cidect)
    assert "not AISC" in cidect["diaphragm_cidect"].clause
    limits = by_id(hss_moment_detailing(other))
    assert limits["cidect_strip"].ratio == pytest.approx(1.0)  # h_d/b = 0.4, the upper end
    assert limits["cidect_thickness"].status.value == "ok"
    assert "diaphragm_slenderness" not in limits
    wide = by_id(hss_moment_detailing(dataclasses.replace(other, diaphragm_angle=45)))
    assert wide["cidect_angle"].status.value == "ng"


def test_one_sided_beam_loads_the_weld_and_the_panel():
    one = dataclasses.replace(E62, two_sided=False)
    M = kip_ft(150)
    r = by_id(check_hss_moment(one, HSSMomentForces(V=0, M=M), LRFD))
    force = M / inch(17.7 + 0.75)
    assert r["panel_zone"].demand == pytest.approx(force, rel=0.001)
    assert r["column_weld"].demand == pytest.approx(force, rel=0.001)
    # 2t(H − 3t) of §G4
    Aw = 2 * inch(0.465) * (inch(10) - 3 * inch(0.465))
    assert r["panel_zone"].capacity == pytest.approx(0.9 * 0.6 * ksi(50) * Aw)
    s = tube_section(one.column)
    loaded = by_id(check_hss_moment(one, HSSMomentForces(
        V=0, M=M, column=ColumnForces(P=0.6 * s.Fy * s.A, V=kip(10))), LRFD))
    assert loaded["panel_zone"].capacity == pytest.approx(0.8 * r["panel_zone"].capacity)
    assert loaded["panel_zone"].demand == pytest.approx(force - kip(10), rel=0.001)


def test_opposite_moments_add_in_the_panel():
    r = by_id(check_hss_moment(E62, HSSMomentForces(V=0, M=kip_ft(100), M_opposite=-kip_ft(80)),
                               LRFD))
    assert r["panel_zone"].demand == pytest.approx(kip_ft(180) / inch(18.45), rel=0.001)


def test_joints_of_the_diaphragm_to_the_flange():
    f = HSSMomentForces(V=0, M=kip_ft(100))
    butt = dataclasses.replace(E62, joint=BeamJoint.BUTT, bolt=None, rows=0)
    r = by_id(check_hss_moment(butt, f, LRFD))
    assert "flange_bolts" not in r
    assert r["diaphragm_yielding"].demand == pytest.approx(kip_ft(100) / inch(17.7 - 0.425),
                                                           rel=0.001)
    plate = dataclasses.replace(E62.top, width=inch(5), weld_to_beam=inch(0.25),
                                weld_length=inch(10))
    fillet = dataclasses.replace(E62, joint=BeamJoint.FILLET, bolt=None, rows=0, top=plate)
    r = by_id(check_hss_moment(fillet, f, LRFD))
    assert {"top_plate_weld_to_beam", "bottom_plate_weld_to_beam"} <= set(r)
    assert not any(k.endswith("weld_to_column") for k in r)


def test_flange_weld_uses_the_effective_length():
    welded = dataclasses.replace(E63, flange_weld=inch(0.375))
    r = by_id(check_hss_moment(welded, HSSMomentForces(V=0, M=kip_ft(50)), LRFD))
    # 1.392 D l_e with l_e = 2 B_e = 4.30 in.
    assert r["flange_weld"].capacity == pytest.approx(kip(1.392 * 6 * 4.30), rel=0.01)


def test_flange_as_wide_as_the_face_has_no_plastification():
    wide = dataclasses.replace(E63, column=tube(7.12, 7.12, 0.465))
    r = by_id(check_hss_moment(wide, HSSMomentForces(V=0, M=kip_ft(50)), LRFD))
    assert not r["wall_plastification"].applicable
    assert not r["wall_punching"].applicable
    assert r["sidewall_yielding"].applicable
    # wider than the face: the detail is rejected
    narrow = dataclasses.replace(E63, column=tube(6, 6, 0.465))
    assert by_id(hss_moment_detailing(narrow))["flange_width"].status.value == "ng"


def test_joint_near_the_end_of_the_column():
    f = HSSMomentForces(V=0, M=kip_ft(50))
    far = by_id(check_hss_moment(E63, f, LRFD))
    # l_end = 10 √(1 − 0.712) = 5.37 in.
    near = by_id(check_hss_moment(dataclasses.replace(E63, end_distance=inch(5)), f, LRFD))
    enough = by_id(check_hss_moment(dataclasses.replace(E63, end_distance=inch(6)), f, LRFD))
    assert near["wall_plastification"].capacity == pytest.approx(
        far["wall_plastification"].capacity / 2)
    assert enough["wall_plastification"].capacity == far["wall_plastification"].capacity


WEB = WebPlate(bolt=BoltSpec(diameter=inch(0.75)), rows=4, spacing=inch(3), length=inch(11.5),
               thickness=inch(0.375), lev=inch(1.25), leh=inch(1.5), weld=inch(0.25),
               Fy=ksi(50), Fu=ksi(65))


def test_web_plate_on_the_wall():
    mc = dataclasses.replace(E63, web=WEB, web_eccentricity=inch(2))
    r = by_id(check_hss_moment(mc, HSSMomentForces(V=kip(40), M=kip_ft(50)), LRFD))
    # φ F_u t l²/5 = 0.75 · 62 · 0.465 · 11.5²/5 kip-in, against 40 · 2
    assert r["web_wall_punching"].ratio == pytest.approx(80 / (0.75 * 62 * 0.465 * 11.5**2 / 5),
                                                         rel=0.001)
    assert r["web_support_rupture"].capacity == pytest.approx(
        kip(0.75 * 0.6 * 62 * 2 * 11.5 * 0.465), rel=0.001)
    thin = dataclasses.replace(mc, column=tube(10, 10, 0.233))
    assert by_id(hss_moment_detailing(thin))["web_wall_slenderness"].status.value == "ng"
    assert "web_wall_punching" not in by_id(check_hss_moment(
        dataclasses.replace(mc, web_eccentricity=0.0), HSSMomentForces(V=kip(40), M=0), LRFD))


def test_detailing_of_the_examples_is_ok():
    for mc in (E63, E64, E65):
        assert all(r.status.value == "ok" for r in hss_moment_detailing(mc)), mc.detail
    # 6.2 may carry warnings, but nothing fails
    r = by_id(hss_moment_detailing(E62))
    assert [k for k, v in r.items() if v.status.value == "ng"] == []


def test_wrong_data_is_rejected():
    for change in ({"strip": 0.0}, {"rows": 0}, {"bolt": None}, {"plate_Fy": 0.0},
                   {"diaphragm_weld_sides": 3},
                   {"top": dataclasses.replace(E62.top, weld_to_column=0.0)}):
        with pytest.raises(ValueError):
            dataclasses.replace(E62, **change)
    with pytest.raises(ValueError):
        dataclasses.replace(E64, joint=BeamJoint.BUTT)
    with pytest.raises(ValueError):
        dataclasses.replace(E63, column=HSSShape(name="r", kind="round", d=inch(10),
                                                 t=inch(0.465)))


# The connection of the UAM with a plate inside the tube at each flange (ECS3)
INTERNAL = HSSMomentConnection(
    detail=HSSDetail.INTERNAL_DIAPHRAGM, **beam("W16X36"), column=tube(12, 12, 0.465),
    plate_Fy=ksi(50), plate_Fu=ksi(65), web=WEB, flange_weld=inch(0.375),
    top=FlangePlate(width=0, thickness=inch(0.5), weld_to_column=inch(0.375),
                    unbraced_length=0))


def test_internal_diaphragm_by_hand():
    M = kip_ft(150)
    P = 150 * 12 / (15.9 - 0.43)
    r = by_id(check_hss_moment(INTERNAL, HSSMomentForces(V=kip(30), M=M), LRFD))
    b = min(12 - 3 * 0.465, 6.99 + 5 * 0.465)  # flange plus 5t
    L = 12 - 3 * 0.465
    weld = 1.392 * 6  # kip/in of a 3/8 in. fillet
    expect(r, [("internal_yielding", 0.9 * 50 * b * 0.5, 0),
               ("internal_rupture", 0.75 * 65 * b * 0.5, 0),
               ("internal_front_weld", 2 * weld * b, 0),
               ("internal_shear_yielding", 0.6 * 50 * 2 * L * 0.5, 0),
               ("internal_shear_rupture", 0.75 * 0.6 * 65 * 2 * L * 0.5, 0),
               ("column_weld", 2 * weld * 2 * L, 0),
               ("column_wall_rupture", 0.75 * 0.6 * 62 * 2 * 0.465 * 2 * L, 0),
               ("beam_flange_yielding", 0.9 * 50 * 6.99 * 0.43, 0),
               ("flange_weld", 2 * weld * 6.99, 0)], 0, rel=0.002)
    # Lc/r = 0.65 · 10.6/(0.5/√12) = 47.8, F_e = 125 ksi
    assert r["internal_compression"].capacity / r["internal_yielding"].capacity == pytest.approx(
        0.658 ** (50 / 125.4), rel=0.002)
    for key in ("internal_yielding", "internal_front_weld", "column_weld", "panel_zone"):
        assert r[key].demand == pytest.approx(kip(P), rel=0.001), key
    # the plate replaces the limit states of the wall
    assert not {"wall_plastification", "wall_punching", "sidewall_yielding"} & set(r)


def test_internal_diaphragm_with_balanced_beams_does_not_load_the_walls():
    both = dataclasses.replace(INTERNAL, two_sided=True)
    M = kip_ft(150)
    r = by_id(check_hss_moment(both, HSSMomentForces(V=0, M=M, M_opposite=M), LRFD))
    assert r["column_weld"].demand == r["internal_shear_yielding"].demand == 0
    assert r["internal_yielding"].demand > 0


def test_internal_diaphragm_with_groove_welds_and_its_limits():
    cjp = dataclasses.replace(INTERNAL, top=dataclasses.replace(INTERNAL.top,
                                                                weld_to_column=0.0))
    r = by_id(check_hss_moment(cjp, HSSMomentForces(V=0, M=kip_ft(100)), LRFD))
    assert not {"internal_front_weld", "column_weld"} & set(r)
    limits = by_id(hss_moment_detailing(INTERNAL))
    assert all(v.status.value == "ok" for v in limits.values())
    # b/16 with half the flat width: 10.6/2/16 = 0.331 in. rules over t_f/2 = 0.215
    assert limits["internal_thickness"].demand == pytest.approx(inch(10.605 / 32), rel=0.001)
    thin = dataclasses.replace(INTERNAL, top=dataclasses.replace(INTERNAL.top,
                                                                 thickness=inch(0.25)))
    assert by_id(hss_moment_detailing(thin))["internal_thickness"].status.value == "ng"


def test_the_internal_plate_beats_the_test_of_the_face_alone():
    """UAM: 43.9 t·m with the plates inside against 14.6 without them; the beam has cover
    plates there and its steels are not reported, so only the order is compared."""
    M = 10 * 9.80665e6
    f = HSSMomentForces(V=0, M=M)
    r = by_id(check_hss_moment(dataclasses.replace(INTERNAL, web=None), f, LRFD))
    joint = M / max(v.ratio for k, v in r.items() if k != "beam_flange_yielding") / 9.80665e6
    assert 14.6 < joint < 43.9


def omf(mc, restraint, **kwargs):
    Zx = aisc_shapes().get(mc.beam.name)["Zx"]
    return OMF(restraint=restraint, beam_Zx=Zx, Ry=1.1, Rt=1.1, clear_length=inch(336),
               **kwargs)


@pytest.mark.parametrize(("method", "a"), [(LRFD, 1.0), (ASD, 1.5)])
def test_omf_required_strength(method, a):
    """1.1 R_y M_p/α_s and 2(1.1 R_y M_p)/L_cf: W18x35, Z = 66.5 in.³, L_cf = 28 ft."""
    s = omf(E62, OMFRestraint.FR, V_gravity=kip(10))
    f = omf_forces(E62, s, method)
    Mpr = 1.1 * 1.1 * 50 * 66.5
    assert f.M == pytest.approx(kip_ft(Mpr / 12 / a), rel=0.001)
    assert f.V == pytest.approx(kip(10 + 2 * Mpr / 336 / a), rel=0.001)
    assert f.M_opposite == -f.M  # both beams add in the tube
    r = by_id(omf_checks(E62, s, method))
    assert "panel_zone" not in r
    assert r["column_weld"].demand == pytest.approx(kip(2 * Mpr / 18.45 / a), rel=0.001)
    # the holes of the beam with its expected F_u; its own yielding is not a limit
    usual = by_id(check_hss_moment(E62, f, method))
    assert r["beam_flexural_rupture"].capacity > usual["beam_flexural_rupture"].capacity
    butt = dataclasses.replace(E62, joint=BeamJoint.BUTT, bolt=None, rows=0)
    r = by_id(omf_checks(butt, s, method))
    assert "beam_flange_yielding" not in r and "flange_plate_tension_yielding" in r
    assert all("AISC 341-22" in v.clause for v in r.values())


def test_omf_partially_restrained():
    """The face of Example 6.3: M_n = 69.4 kip · (16.4 − 0.715) in., below 0.5 M_p."""
    s = omf(E63, OMFRestraint.PR)
    Mn = omf_pr_strength(E63, s)
    # no load in the column: Q_f = 1, and the smallest of the nominal strengths
    f = HSSMomentForces(V=0, M=kip_ft(50))
    r = by_id(check_hss_moment(E63, f, LRFD))
    assert Mn == pytest.approx(min(
        kip_ft(50) / r["wall_plastification"].ratio,
        kip_ft(50) / r["flange_yielding"].ratio / 0.9), rel=0.001)
    mc = dataclasses.replace(E63, web=WEB)
    r = by_id(omf_checks(mc, s, LRFD))
    assert r["omf_pr_strength"].demand == pytest.approx(kip_ft(0.5 * 50 * 105 / 12), rel=0.001)
    assert r["omf_pr_strength"].status.value == "ng"
    assert r["web_bolts"].demand == pytest.approx(2 * 1.1 * 1.1 * Mn / inch(336), rel=0.001)
    assert "wall_plastification" not in r  # its moments are those of the analysis
    with pytest.raises(ValueError):
        omf_checks(mc, dataclasses.replace(s, clear_length=0.0), LRFD)


def test_every_check_has_a_title():
    f = HSSMomentForces(V=kip(40), M=kip_ft(50), M_opposite=kip_ft(40))
    details = [E62, dataclasses.replace(E62, diaphragm_method=DiaphragmMethod.CIDECT),
               dataclasses.replace(E63, web=WEB, web_eccentricity=inch(2), two_sided=True,
                                   flange_weld=inch(0.25)), E64, E65,
               dataclasses.replace(E63, column=E63.column.model_copy(
                   update={"grade": "ASTM A1085"})),
               dataclasses.replace(E62, joint=BeamJoint.FILLET, bolt=None, rows=0,
                                   top=dataclasses.replace(E62.top, weld_to_beam=inch(0.25),
                                                           weld_length=inch(10))),
               INTERNAL]
    ids = {r.text_id for mc in details
           for r in check_hss_moment_envelope(mc, [("U1", LRFD, f)])}
    ids |= {r.text_id for r in omf_checks(E63, omf(E63, OMFRestraint.PR), LRFD)}
    for lang in ("es", "en"):
        titles = {k for k in catalog(lang) if k.startswith("check.hss_moment.")}
        assert titles == ids, lang
