# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded beam and column splices (F7b) against the independent calculation in
docs/verificacion/calculos/empalmes.py, the tables of AISC 360-22 and behaviour."""

import dataclasses
import runpy
from pathlib import Path

import pytest

from openconex.connections.splice.splice import check_column_splice
from openconex.connections.splice.welded import (
    AccessHole,
    PlateWeld,
    WeldedBeamSplice,
    WeldedColumnSplice,
    WeldedPlate,
    check_welded_beam_splice,
    check_welded_column_splice,
    check_welded_splice_envelope,
    min_pjp_throat,
    shear_lag_welded_plate,
)
from openconex.core.loads import Forces, LoadCombination, Method
from openconex.io.project import load_project
from openconex.units import Kind, from_internal, to_internal

ROOT = Path(__file__).parents[2]
BEAM = load_project(ROOT / "examples" / "splice_beam_bolted.ocnx").splice_model()
COLUMN = load_project(ROOT / "examples" / "splice_column_fillers.ocnx").splice_model()
INDEPENDENT = runpy.run_path(str(ROOT / "docs" / "verificacion" / "calculos" / "empalmes.py"))


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kip(v):
    return to_internal(v, "kip", Kind.FORCE)


def kip_ft(v):
    return to_internal(v, "kip*ft", Kind.MOMENT)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


def by_id(results):
    return {r.id.removeprefix("splice."): r for r in results}


def us(value, kind):
    return from_internal(value, kind, {Kind.FORCE: "kip", Kind.MOMENT: "kip*ft"}.get(kind, "in"))


def cap(r):
    return us(r.capacity, r.kind)


def dem(r):
    return us(r.demand, r.kind)


CJP = WeldedBeamSplice(beam=BEAM.beam, joint="cjp",
                       access_hole=AccessHole(inch(1.5), inch(0.75)))
PLATES = WeldedBeamSplice(
    beam=BEAM.beam, joint="plates", web=BEAM.web,
    plate=WeldedPlate(inch(7), inch(0.75), ksi(50), ksi(65),
                      PlateWeld(inch(5 / 16), inch(12), ksi(70), transverse=True)))
PJP = WeldedColumnSplice(upper=COLUMN.upper, lower=COLUMN.lower, joint="pjp", FEXX=ksi(70),
                         flange_throat=inch(0.375), web_throat=inch(0.25))
SHOP = WeldedColumnSplice(upper=COLUMN.upper, lower=COLUMN.lower, joint="shop_welded",
                          flange=COLUMN.flange, web=COLUMN.web,
                          weld=PlateWeld(inch(5 / 16), inch(8), ksi(70)))


@pytest.fixture(scope="module")
def cjp():
    return by_id(check_welded_beam_splice(CJP, kip(60), kip_ft(300), kip(-20), Method.LRFD))


@pytest.fixture(scope="module")
def plates():
    return by_id(check_welded_beam_splice(PLATES, kip(60), kip_ft(300), kip(-20),
                                          Method.LRFD))


@pytest.fixture(scope="module")
def pjp():
    return by_id(check_welded_column_splice(PJP, kip(10), kip_ft(150), kip(200), Method.LRFD,
                                            M_weak=kip_ft(20)))


@pytest.fixture(scope="module")
def shop():
    return by_id(check_welded_column_splice(SHOP, kip(10), kip_ft(150), kip(200), Method.LRFD,
                                            V_weak=kip(20), M_weak=kip_ft(20)))


@pytest.mark.parametrize("key", ["cjp_flange", "cjp_web_shear", "access_hole_length",
                                 "access_hole_height"])
def test_cjp_beam_matches_the_independent_calculation(cjp, key):
    expected = INDEPENDENT["welded_beam_cjp"]()
    r = cjp[key]
    value = dem(r) if key.startswith("access") else cap(r)
    assert value == pytest.approx(expected[key], rel=0.005), key
    assert dem(cjp["cjp_flange"]) == pytest.approx(expected["T"], rel=1e-4)


@pytest.mark.parametrize("key", ["flange_weld", "flange_weld_base_metal",
                                 "flange_plate_tension_yielding",
                                 "flange_plate_tension_rupture", "flange_weld_max_size"])
def test_welded_plates_match_the_independent_calculation(plates, key):
    expected = INDEPENDENT["welded_beam_plates"]()
    assert cap(plates[key]) == pytest.approx(expected[key], rel=0.005), key


def test_welded_plates_demands_and_web(plates):
    expected = INDEPENDENT["welded_beam_plates"]()
    assert dem(plates["flange_weld"]) == pytest.approx(expected["T"], rel=1e-4)
    assert dem(plates["flange_plate_compression"]) == pytest.approx(expected["C"], rel=1e-4)
    assert dem(plates["flange_weld_min_size"]) == pytest.approx(expected["flange_weld_min_size"])
    assert "web_bolts" in plates and "beam_flexural_rupture" not in plates
    assert "flange_weld_length_vs_width" not in plates  # transverse weld
    assert all(r.status.value in ("ok", "n/a") for r in plates.values())


@pytest.mark.parametrize("key", ["flange_pjp", "flange_pjp_base_metal", "web_pjp"])
def test_pjp_column_matches_the_independent_calculation(pjp, key):
    expected = INDEPENDENT["welded_column_pjp"]()
    assert cap(pjp[key]) == pytest.approx(expected[key], rel=0.005), key


def test_pjp_column_demands_and_throats(pjp):
    expected = INDEPENDENT["welded_column_pjp"]()
    assert dem(pjp["flange_pjp"]) == pytest.approx(expected["flange_demand"], rel=1e-4)
    assert dem(pjp["flange_pjp_min_throat"]) == pytest.approx(
        expected["flange_pjp_min_throat"])
    assert dem(pjp["web_pjp_min_throat"]) == pytest.approx(expected["web_pjp_min_throat"])
    assert {"column_flange_bearing", "column_web_bearing"} <= set(pjp)


def test_shop_welded_column_matches_the_independent_calculation(shop):
    expected = INDEPENDENT["welded_column_shop"]()
    assert dem(shop["upper_flange_bolts"]) == pytest.approx(
        expected["upper_flange_bolts_demand"], rel=1e-4)
    assert dem(shop["flange_plate_tension_yielding"]) == pytest.approx(
        expected["flange_plate_demand"], rel=1e-4)
    assert dem(shop["lower_flange_weld"]) == pytest.approx(
        expected["lower_flange_weld_demand"], rel=1e-4)
    for key in ("lower_flange_weld", "lower_flange_weld_base_metal"):
        assert cap(shop[key]) == pytest.approx(expected[key], rel=0.005), key
    # two 8 in. welds 14 in. apart without a transverse weld: §J2.2b(e) fails
    assert shop["lower_flange_weld_length_vs_width"].status.value == "ng"
    assert "lower_flange_bolts" not in shop and "filler_thickness" in shop


def test_shear_lag_of_welded_plates():
    """Table D3.1, case 4."""
    w = inch(6)
    assert shear_lag_welded_plate(inch(12), w, False) == 1.0
    assert shear_lag_welded_plate(inch(10), w, False) == 0.87
    assert shear_lag_welded_plate(inch(7), w, False) == 0.75
    assert shear_lag_welded_plate(inch(3), w, True) == 1.0


@pytest.mark.parametrize(("t", "throat"), [(0.25, 1 / 8), (0.5, 3 / 16), (0.71, 1 / 4),
                                           (1.0, 5 / 16), (2.0, 3 / 8), (4.0, 1 / 2),
                                           (7.0, 5 / 8)])
def test_minimum_pjp_throat_table_j2_3(t, throat):
    assert min_pjp_throat(inch(t)) == pytest.approx(inch(throat))


def test_weak_axis_moment_on_the_bolted_column_splice():
    """M_weak/2 on each flange bolt group (elastic method) and on each flange plate."""
    expected = INDEPENDENT["welded_column_shop"]()
    r = by_id(check_column_splice(COLUMN, 0.0, kip_ft(150), kip(200), Method.LRFD,
                                  V_weak=kip(20), M_weak=kip_ft(20)))
    base = by_id(check_column_splice(COLUMN, 0.0, kip_ft(150), kip(200), Method.LRFD,
                                     V_weak=kip(20)))
    assert dem(r["upper_flange_bolts"]) == pytest.approx(
        expected["upper_flange_bolts_demand"], rel=1e-4)
    assert dem(r["flange_plate_tension_yielding"]) == pytest.approx(
        expected["flange_plate_demand"], rel=1e-4)
    assert r["upper_flange_bolts"].demand > base["upper_flange_bolts"].demand
    assert base["upper_flange_bolts"].capacity == r["upper_flange_bolts"].capacity


def test_cjp_column_and_unfinished_ends():
    cjp = dataclasses.replace(PJP, joint="cjp", web=None)
    r = by_id(check_welded_column_splice(cjp, kip(10), kip_ft(150), kip(200), Method.LRFD))
    assert {"cjp_flange", "cjp_web_shear"} <= set(r) and "flange_pjp" not in r
    open_ends = dataclasses.replace(PJP, finished_ends=False)
    r = by_id(check_welded_column_splice(open_ends, 0.0, kip_ft(50), kip(300), Method.LRFD))
    assert "column_flange_bearing" not in r
    assert dem(r["flange_pjp"]) > 50.0  # the compression goes through the welds


def test_invalid_welded_splices():
    with pytest.raises(ValueError, match="plate and web"):
        WeldedBeamSplice(beam=BEAM.beam, joint="plates")
    with pytest.raises(ValueError, match="access_hole"):
        WeldedBeamSplice(beam=BEAM.beam, joint="cjp")
    with pytest.raises(ValueError, match="deeper"):
        dataclasses.replace(SHOP, upper=COLUMN.lower, lower=COLUMN.upper)
    with pytest.raises(ValueError, match="flange_throat"):
        dataclasses.replace(PJP, flange_throat=0.0)


def test_envelope_and_asd():
    forces = {"D": Forces(P=kip(100), M3=kip_ft(40), V2=kip(5), M2=kip_ft(5))}
    combos = [LoadCombination(name="1.4D", method=Method.LRFD, factors={"D": 1.4}),
              LoadCombination(name="D", method=Method.ASD, factors={"D": 1.0})]
    for splice in (CJP, PLATES, PJP, SHOP):
        results = check_welded_splice_envelope(splice, combos, forces)
        assert {r.combo for r in results} - {""} == {"1.4D", "D"}  # "": detailing
        assert all(r.status.value in ("ok", "n/a") or "length_vs_width" in r.id
                   for r in results)
    lrfd = by_id(check_welded_beam_splice(PLATES, 0, kip_ft(150), 0, Method.LRFD))
    asd = by_id(check_welded_beam_splice(PLATES, 0, kip_ft(100), 0, Method.ASD))
    assert lrfd["flange_weld"].capacity / asd["flange_weld"].capacity == pytest.approx(1.5)
