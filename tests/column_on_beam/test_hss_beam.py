# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Column on a rectangular HSS beam (B-1): Chapter K limit states against hand calculations.

Hand values in kips and inches with the formulas of AISC 360-22 Tables K3.2 and K4.2
(T-connection, rectangular chord), HSS12X8X1/2 beam (t = 0.465 in., F_y = 50 ksi).
"""

import math

import pytest

from openconex.connections.column_on_beam.hss_beam import (
    CapPlate,
    ColumnOnHSSBeam,
    HSSBeamSide,
    check_column_on_hss_beam,
    check_column_on_hss_beam_envelope,
    hss_beam_detailing_checks,
)
from openconex.connections.column_on_beam.support import (
    BeamForces,
    ColumnBaseForces,
    ColumnSection,
    ColumnWeld,
)
from openconex.core.loads import Method
from openconex.core.model import HSSKind, HSSShape, IShape

IN = 25.4
KIP = 4448.2216
KIPIN = KIP * IN
LRFD = Method.LRFD
BEAM = HSSShape(name="HSS12X8X1/2", d=12 * IN, width=8 * IN, t=0.465 * IN)
HSS6 = HSSShape(name="HSS6X6X1/2", d=6 * IN, width=6 * IN, t=0.465 * IN)
HSS8 = HSSShape(name="HSS8X8X1/2", d=8 * IN, width=8 * IN, t=0.465 * IN)
PIPE = HSSShape(name="HSS6.000X0.500", kind=HSSKind.ROUND, d=6 * IN, t=0.465 * IN)
W10 = IShape(name="W10X49", d=9.98 * IN, bf=10.0 * IN, tf=0.560 * IN, tw=0.340 * IN,
             k_des=1.06 * IN)
FY = 50.0
T = 0.465


def conn(column=HSS6, plate=None, **kw):
    return ColumnOnHSSBeam(ColumnSection(column), HSSBeamSide(BEAM, kw.pop("end", None)),
                           ColumnWeld(size=kw.pop("weld", 10.0)), plate, **kw)


def by_id(results):
    return {r.id.removeprefix("column_on_beam."): r for r in results}


def run(c, N=-400e3, Mx=0.0, My=0.0, Mb=0.0, **kw):
    return by_id(check_column_on_hss_beam(c, ColumnBaseForces(N=N, Mx=Mx, My=My, **kw), LRFD,
                                          "LRFD", BeamForces(M=Mb)))


def test_round_beam_rejected():
    with pytest.raises(ValueError):
        HSSBeamSide(PIPE)


def test_plastification_beta_075():
    r = run(conn())
    beta = eta = 0.75
    pn = FY * T**2 * (2 * eta / (1 - beta) + 4 / math.sqrt(1 - beta))  # 151.4 kips
    assert r["chord_plastification"].capacity == pytest.approx(pn * KIP, rel=1e-3)
    mip = FY * T**2 * 6 * (1 / (2 * eta) + 2 / math.sqrt(1 - beta) + eta / (1 - beta))
    assert r["chord_plastification_ip"].capacity == pytest.approx(mip * KIPIN, rel=1e-3)
    mop = FY * T**2 * (0.5 * 6 * (1 + beta) / (1 - beta)
                       + math.sqrt(2 * 8 * 6 * (1 + beta) / (1 - beta)))
    assert r["chord_plastification_op"].capacity == pytest.approx(mop * KIPIN, rel=1e-3)
    dist = 0.95 * 2 * FY * T * (6 * T + math.sqrt(8 * 12 * T * 20))  # φ = 0.95 (Eq. K4-7)
    assert r["chord_distortion"].capacity == pytest.approx(dist * KIPIN, rel=1e-3)
    for key in ("chord_punching", "chord_sidewall_yielding", "branch_yielding",
                "chord_sidewall_ip", "branch_yielding_op"):
        assert not r[key].applicable


def test_qf_reduces_plastification_with_beam_moment():
    r0 = run(conn())["chord_plastification"].capacity
    r1 = run(conn(), Mb=250e6)["chord_plastification"].capacity
    assert r1 < r0


def test_matched_width_sidewalls_and_branch():
    r = run(conn(HSS8))
    assert not r["chord_plastification"].applicable
    side = 2 * FY * T * (5 * 1.5 * T + 8)
    assert r["chord_sidewall_yielding"].capacity == pytest.approx(side * KIP, rel=1e-3)
    beoi = 10 / (8 / T) * 8
    branch = 0.95 * FY * T * (2 * 8 + 2 * beoi - 4 * T)
    assert r["branch_yielding"].capacity == pytest.approx(branch * KIP, rel=0.01)
    mip = 0.5 * FY * T * (8 + 5 * T) ** 2
    assert r["chord_sidewall_ip"].capacity == pytest.approx(mip * KIPIN, rel=1e-3)
    mop = FY * T * (8 - T) * (8 + 5 * T)
    assert r["chord_sidewall_op"].capacity == pytest.approx(mop * KIPIN, rel=1e-3)
    assert r["chord_sidewall_crippling"].applicable
    assert not run(conn(HSS8), N=300e3)["chord_sidewall_crippling"].applicable


def test_interpolation_between_085_and_1():
    shape = HSSShape(name="HSS7X7X1/2", d=7 * IN, width=7 * IN, t=0.465 * IN)
    r = run(conn(shape))["chord_plastification"]
    beta, eta = 7 / 8, 7 / 8
    p85 = FY * T**2 * (2 * eta / 0.15 + 4 / math.sqrt(0.15))
    p1 = 2 * FY * T * (7.5 * T + 7)
    assert r.capacity == pytest.approx((p85 + (beta - 0.85) / 0.15 * (p1 - p85)) * KIP,
                                       rel=1e-3)


def test_round_column_is_square_times_pi_over_4():
    sq = run(conn(HSS6))["chord_plastification"].capacity
    rd = run(conn(PIPE))["chord_plastification"].capacity
    assert rd == pytest.approx(sq * math.pi / 4, rel=1e-6)


def test_interaction_is_linear_sum():
    r = run(conn(), N=-200e3, My=10e6, Mx=5e6)
    expected = (200e3 / r["chord_plastification"].capacity
                + 10e6 / r["chord_plastification_ip"].capacity
                + 5e6 / min(r["chord_plastification_op"].capacity,
                            r["chord_distortion"].capacity))
    assert r["chord_interaction"].demand == pytest.approx(expected, rel=1e-6)


def test_effective_weld_length_k5():
    # HSS column on the face: only b_eoi of the walls across the beam count
    c = conn(HSS6)
    w = run(c, N=200e3)["column_weld"]
    beoi = 10 / (8 / T) * 6  # F_y t = F_yb t_b
    le = 2 * 6 + 2 * min(beoi, 6)
    assert w.demand == pytest.approx(200e3 / (le * IN), rel=0.02)


def test_plate_option_spreads_the_footprint():
    plate = CapPlate(14 * IN, 12 * IN, 1.0 * IN, 345.0, 450.0, weld_size=8.0)
    c = conn(W10, plate)
    assert c.footprint() == pytest.approx((8 * IN, 11.98 * IN))
    r = run(c, N=-600e3, My=20e6)
    assert "branch_yielding" not in r
    assert r["plate_overhang"].applicable  # the W10 is wider than the tube
    assert r["plate_weld"].ratio > 0
    flat = conn(HSS6, CapPlate(8 * IN, 6.5 * IN, 0.75 * IN, 345.0, 450.0, weld_size=8.0))
    assert not run(flat)["plate_overhang"].applicable


def test_column_must_fit():
    with pytest.raises(ValueError):
        conn(W10, CapPlate(8 * IN, 8 * IN, 1.0 * IN, 345.0, 450.0, weld_size=8.0))
    d = by_id(hss_beam_detailing_checks(conn(W10)))
    assert d["footprint_on_face"].ratio > 1.0


def test_applicability_and_end_distance():
    d = by_id(hss_beam_detailing_checks(conn(end=100.0)))
    assert d["hss_applicability"].ratio == pytest.approx(max(12 / T / 35, 50 / 52), rel=1e-6)
    need = 3 * IN + 8 * IN * math.sqrt(1 - 0.75)
    assert d["hss_end_distance"].demand == pytest.approx(need)
    assert d["hss_end_distance"].ratio > 1.0


def test_beam_section_takes_torque():
    r = run(conn(), N=-100e3, Mx=20e6, Vy=10e3)
    steps = {s.symbol: s.value for s in r["hss_beam_section"].steps}
    assert steps["T_b"] == pytest.approx(20e6 - 6 * IN * 10e3)


def test_envelope():
    cases = [("A", ColumnBaseForces(N=-100e3), None), ("B", ColumnBaseForces(N=-400e3), None)]
    out = by_id(check_column_on_hss_beam_envelope(conn(), cases, LRFD))
    assert out["chord_plastification"].combo == "B"
    assert "hss_applicability" in out
