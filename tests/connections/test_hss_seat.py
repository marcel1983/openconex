# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded seats on rectangular HSS columns (AISC Manual 16th ed., p. 10-97, Table 10-15)."""

import dataclasses
import json
from pathlib import Path

import pytest

from openconex.connections.shear.check import check_shear_envelope
from openconex.connections.shear.hss_seat import (
    TABLE_10_15,
    HSSWall,
    table_10_15_factor,
    weld_reduction,
)
from openconex.connections.shear.seated import SeatedAngle, check_seated
from openconex.connections.shear.stiffened_seat import StiffenedSeat, check_stiffened_seat
from openconex.core.loads import Method
from openconex.core.model import BoltSpec
from openconex.io.project import load_project
from openconex.units import Kind, from_internal, to_internal

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def kip(v):
    return to_internal(v, "kip", Kind.FORCE)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


# HSS10X10X1/2, A500 Gr. C (t_des = 0.465 in.)
WALL = HSSWall(label="HSS10X10X1/2", B=inch(10), H=inch(10), t=inch(0.465), Fy=ksi(50),
               Fu=ksi(62))
SEAT = StiffenedSeat(width=inch(6), length=inch(12), thickness=inch(0.5), stiffener_Fy=ksi(50),
                     weld=inch(5 / 16), beam_d=inch(16.3), beam_tw=inch(0.380),
                     beam_tf=inch(0.630), beam_kdes=inch(1.03), beam_Fy=ksi(50),
                     support_t=inch(0.465), support_Fu=ksi(62), hss=WALL)


def by_id(results):
    return {r.id: r for r in results}


@pytest.mark.parametrize(("B", "length", "asd", "lrfd"), [
    (5, 6, 607, 912), (6, 10, 1160, 1740), (9, 17, 2130, 3190), (10, 12, 1210, 1820),
    (14, 30, 4090, 6150), (20, 32, 3630, 5460), (16, 6, 534, 802)])
def test_table_values(B, length, asd, lrfd):
    """Spot values of Manual Table 10-15 (ASD, LRFD) and LRFD = 1.5 ASD."""
    assert TABLE_10_15[(B, length)] == (asd, lrfd)
    assert lrfd / asd == pytest.approx(1.5, rel=0.01)
    assert table_10_15_factor(B, length, Method.LRFD)[0] == lrfd


def test_table_lookup_is_not_interpolated():
    # l rounds down to the tabulated inch
    assert table_10_15_factor(10, 12.9, Method.LRFD)[0] == 1820
    # between B = 10 and 12 the smaller factor governs (l = 6: 872 and 902)
    assert table_10_15_factor(11, 6, Method.ASD)[0] == 580
    assert table_10_15_factor(11, 15, Method.ASD)[0] == 1540
    # "–" cells and values outside the table give no strength
    assert table_10_15_factor(6, 11, Method.LRFD)[0] == 0
    assert table_10_15_factor(10, 5.5, Method.LRFD)[0] == 0
    assert table_10_15_factor(4, 8, Method.LRFD)[0] == 0
    assert table_10_15_factor(22, 8, Method.LRFD)[0] == 0


@pytest.mark.parametrize(("w", "t_min"), [(1 / 4, 0.199), (5 / 16, 0.249), (3 / 8, 0.299),
                                          (7 / 16, 0.349), (1 / 2, 0.399), (5 / 8, 0.498)])
def test_minimum_wall_thickness_matches_table(w, t_min):
    """Required HSS thickness of Table 10-15 = Manual Eq. 9-6 with F_u = 62 ksi."""
    t, _ = weld_reduction(WALL, inch(w))
    assert from_internal(t, Kind.LENGTH, "in") == pytest.approx(t_min, abs=0.001)


@pytest.mark.parametrize(("method", "R", "capacity"), [
    (Method.LRFD, 52, 1820 * 0.465**2 / 6), (Method.ASD, 35, 1210 * 0.465**2 / 6)])
def test_stiffened_seat_wall_strength(method, R, capacity):
    results = by_id(check_stiffened_seat(SEAT, kip(R), method))
    wall = results["stiffened_seat.hss_wall"]
    assert wall.capacity == pytest.approx(kip(capacity), rel=1e-3)
    assert results["stiffened_seat.hss_flat_width"].demand == pytest.approx(inch(0.5 + 4.8))
    assert results["stiffened_seat.hss_flat_width"].capacity == pytest.approx(
        inch(10 - 3 * 0.465))
    assert "stiffened_seat.support_thickness" not in results
    assert "stiffened_seat.column_web_punching" not in results
    assert all(r.status.value == "ok" for r in results.values())


def test_column_compression_reduces_the_wall():
    """Q_f (AISC 360-22 Eq. K1-4) with a heavily compressed column."""
    A = WALL.area
    loaded = dataclasses.replace(SEAT, hss=dataclasses.replace(WALL, N=-0.8 * ksi(50) * A))
    wall = by_id(check_stiffened_seat(loaded, kip(40), Method.LRFD))["stiffened_seat.hss_wall"]
    beta = (0.5 + 0.4 * 12) / 10
    qf = 1.3 - 0.4 * 0.8 / beta
    assert wall.capacity == pytest.approx(kip(1820 * 0.465**2 / 6 * qf), rel=1e-3)


def test_lower_yield_scales_and_thin_wall_reduces_weld():
    thin = dataclasses.replace(WALL, t=inch(0.233), Fy=ksi(46), Fu=ksi(58))
    results = by_id(check_stiffened_seat(dataclasses.replace(SEAT, hss=thin), kip(20),
                                         Method.LRFD))
    assert results["stiffened_seat.hss_wall"].capacity == pytest.approx(
        kip(1820 * 0.233**2 / 6 * 46 / 50), rel=1e-3)
    full = by_id(check_stiffened_seat(SEAT, kip(20), Method.LRFD))["stiffened_seat.weld"]
    t_min = 3.09 * 5 / 58
    assert results["stiffened_seat.weld"].capacity == pytest.approx(
        full.capacity * 0.233 / t_min, rel=1e-3)


def test_stiffened_seat_outside_the_table_fails():
    long = dataclasses.replace(SEAT, length=inch(22))
    results = by_id(check_stiffened_seat(long, kip(20), Method.LRFD))
    assert results["stiffened_seat.hss_wall"].status.value == "ng"
    assert results["stiffened_seat.hss_flat_width"].status.value == "ng"


def test_stiffened_seat_on_hss_must_be_a_welded_plate():
    with pytest.raises(ValueError, match="welded"):
        dataclasses.replace(SEAT, stiffener="angles")
    with pytest.raises(ValueError, match="welded"):
        dataclasses.replace(SEAT, two_sided=True)


ANGLE = SeatedAngle(length=inch(6), thickness=inch(0.625), leg=inch(4), Fy=ksi(36),
                    bolt=BoltSpec(diameter=inch(0.75)), bolts=0, support_t=inch(0.465),
                    support_Fu=ksi(62), angle_Fu=ksi(58), beam_d=inch(16.3),
                    beam_tw=inch(0.380), beam_tf=inch(0.630), beam_kdes=inch(1.03),
                    beam_Fy=ksi(50), support_weld=inch(5 / 16), vertical_leg=inch(8), hss=WALL)


@pytest.mark.parametrize("method", [Method.LRFD, Method.ASD])
def test_unstiffened_seat_wall_rupture(method):
    """Manual Eq. 10-5a/b: t_min = R / (4 planes · φ 0.60 F_u l)."""
    R = 60
    results = by_id(check_seated(ANGLE, kip(R), method))
    rupture = results["seated.hss_wall_rupture"]
    planes = 4 * 0.60 * 62 * 8
    expected = R / (0.75 * planes) if method is Method.LRFD else 2.0 * R / planes
    assert from_internal(rupture.demand, Kind.LENGTH, "in") == pytest.approx(expected, rel=1e-3)
    flat = results["seated.hss_flat_width"]
    assert flat.demand == pytest.approx(inch(6 + 2 * 5 / 16))


def test_unstiffened_seat_on_hss_must_be_welded():
    with pytest.raises(ValueError, match="welded"):
        dataclasses.replace(ANGLE, support_weld=0.0)


@pytest.mark.parametrize("name", ["shear_stiffened_seat_hss.ocnx", "shear_seated_hss.ocnx"])
def test_examples(name):
    project = load_project(EXAMPLES / name)
    conn = project.shear_model()
    assert conn.support is not None and conn.support.name.startswith("HSS")
    results = list(check_shear_envelope(conn, project.load_combinations(),
                                        project.case_forces()))
    assert results and all(r.status.value != "ng" for r in results)
    ids = {r.id for r in results}
    assert ("stiffened_seat.hss_wall" in ids) or ("seated.hss_wall_rupture" in ids)


def test_hss_support_only_for_seats(tmp_path):
    data = json.loads((EXAMPLES / "shear_single_plate.ocnx").read_text())
    data["shear_connection"]["support"] = "HSS10X10X1/2"
    path = tmp_path / "sp.ocnx"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="only available for seats"):
        load_project(path).shear_model()


def test_modulus_bends_across_the_depth():
    """The column moment compresses the loaded face: the modulus is about the axis
    parallel to that face, S = I/(H/2) with the depth H (HSS12X6X1/2, t_des 0.465 in)."""
    t = inch(0.465)
    wall = HSSWall("HSS12X6X1/2", B=inch(6), H=inch(12), t=t, Fy=345.0, Fu=427.0)
    B, H = inch(6), inch(12)
    inertia = (B * H**3 - (B - 2 * t) * (H - 2 * t) ** 3) / 12
    assert wall.modulus == pytest.approx(inertia / (H / 2))
    assert wall.modulus > HSSWall("x", B=H, H=B, t=t, Fy=345.0, Fu=427.0).modulus
