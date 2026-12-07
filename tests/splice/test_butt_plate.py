# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Butt plate between W columns of different depth, with and without stiffeners.

No published example: every value is checked against a hand calculation written here
from the formulas of AISC 360-22 (§J2.4, §J4.2, §J4.5, §J7) and Design Guide 39
(§3.7.4, §4.2.5), independent of the engine code."""

import math

import pytest

from openconex.connections.splice.welded import (
    ButtPlate,
    ButtStiffeners,
    WeldedColumnSplice,
    butt_plate_detailing,
    butt_ribs,
    check_welded_column_splice,
)
from openconex.core.loads import Method
from openconex.core.shapes import aisc_shapes
from openconex.units import Kind, to_internal


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


UPPER = aisc_shapes().get("W12X53").to_ishape("ASTM A992")
LOWER = aisc_shapes().get("W14X90").to_ishape("ASTM A992")
TP = inch(1.25)
FY, FU, FEXX = ksi(36), ksi(58), ksi(70)
M, P, V = 300e6, 2000e3, 100e3      # N·mm, N (compression +), N


def splice(stiffeners=None, upper=UPPER, lower=LOWER, finished=True):
    plate = ButtPlate(TP, inch(16), inch(18), FY, FU, FEXX, inch(5 / 16), inch(5 / 16),
                      stiffeners)
    return WeldedColumnSplice(upper=upper, lower=lower, joint="butt_plate", butt=plate,
                              finished_ends=finished)


RIBS = ButtStiffeners(inch(0.5), ksi(50), FEXX, plate_weld=inch(3 / 8),
                      member_weld=inch(3 / 8), count=3)


def by_id(results):
    return {r.id.removeprefix("splice."): r for r in results}


def flange_forces(m, p, shape):
    share = shape.bf * shape.tf / shape.area
    return m / shape.d - p * share, m / shape.d + p * share


E = ((LOWER.d - LOWER.tf) - (UPPER.d - UPPER.tf)) / 2


def test_plain_plate_is_a_cantilever_strip():
    r = by_id(check_welded_column_splice(splice(), V, M, P, Method.LRFD))
    _, C = flange_forces(M, P, UPPER)
    q = C / UPPER.bf
    flex = r["butt_plate_flexure"]
    assert flex.demand == pytest.approx(q * E, rel=1e-9)
    assert flex.capacity == pytest.approx(0.90 * FY * TP ** 2 / 4, rel=1e-9)
    shear = r["butt_plate_shear"]
    assert shear.demand == pytest.approx(q, rel=1e-9)
    assert shear.capacity == pytest.approx(1.00 * 0.6 * FY * TP, rel=1e-9)
    bearing = r["butt_plate_bearing"]
    assert bearing.demand == pytest.approx(C, rel=1e-9)
    assert bearing.capacity == pytest.approx(0.75 * 1.8 * FY * UPPER.bf * UPPER.tf, rel=1e-9)
    assert flex.ratio > 1.0     # 1 1/4 in plate alone is not enough for this load


def strip_factor(e, s, n=20000):
    """Least q e / m_n of the yield-line pattern between stiffeners (fine scan)."""
    best = min(e * ((s + 2 * x) / e + 4 * e / x) / (s - x)
               for x in (s / 2 * i / n for i in range(1, n + 1)))
    return max(best, 1.0)


def test_stiffeners_make_the_plate_work_between_them():
    plain = by_id(check_welded_column_splice(splice(), V, M, P, Method.LRFD))
    ribbed = by_id(check_welded_column_splice(splice(RIBS), V, M, P, Method.LRFD))
    s = (UPPER.bf - 3 * RIBS.thickness) / 2
    k = strip_factor(E, s)
    assert k > 1.0
    flex = ribbed["butt_plate_flexure"]
    assert flex.capacity == pytest.approx(0.90 * FY * TP ** 2 / 4 * k, rel=2e-3)
    assert flex.capacity > plain["butt_plate_flexure"].capacity
    assert flex.ratio < 1.0


def test_ribbed_strip_never_below_the_cantilever():
    wide = ButtStiffeners(inch(0.5), ksi(50), FEXX, count=2)
    r = by_id(check_welded_column_splice(splice(wide), V, M, P, Method.LRFD))
    s = UPPER.bf - 2 * wide.thickness
    assert r["butt_plate_flexure"].capacity >= 0.90 * FY * TP ** 2 / 4 * (1 - 1e-9)
    assert r["butt_plate_flexure"].capacity == pytest.approx(
        0.90 * FY * TP ** 2 / 4 * strip_factor(E, s), rel=2e-3)


def test_fillets_take_the_flange_force_and_the_shears():
    Vw, Mw = 50e3, 40e6
    T = M / UPPER.d + P / 2
    r = by_id(check_welded_column_splice(splice(), V, M, -P, Method.LRFD,
                                         V_weak=Vw, M_weak=Mw))
    Ff = T + 3 * Mw / UPPER.bf
    for key, shape in (("upper", UPPER), ("lower", LOWER)):
        L = 2 * shape.bf - shape.tw
        fn, fv = Ff / L, Vw / 2 / L
        theta = math.atan2(fn, fv)
        cap = 0.75 * 0.6 * FEXX * (1 + 0.5 * math.sin(theta) ** 1.5) * 0.707 * inch(5 / 16)
        w = r[f"butt_weld_{key}_flange"]
        assert w.demand == pytest.approx(math.hypot(fn, fv), rel=1e-9)
        assert w.capacity == pytest.approx(cap, rel=1e-3)
        web = r[f"butt_weld_{key}_web"]
        Pt = P * (UPPER.area - 2 * UPPER.bf * UPPER.tf) / UPPER.area
        Lw = 2 * (shape.d - 2 * shape.tf)
        assert web.demand == pytest.approx(math.hypot(Pt / Lw, V / Lw), rel=1e-9)
        assert f"butt_weld_{key}_min" in r
    assert r["butt_plate_bearing"].demand == 0.0


def test_compression_goes_to_the_welds_without_finished_ends():
    r = by_id(check_welded_column_splice(splice(finished=False), V, M, P, Method.LRFD))
    _, C = flange_forces(M, P, UPPER)
    L = 2 * UPPER.bf - UPPER.tw
    assert r["butt_weld_upper_flange"].demand == pytest.approx(C / L, rel=1e-9)
    assert "butt_plate_bearing" not in r


def test_rib_layout_and_detailing():
    ribs = butt_ribs(splice(RIBS))
    assert len(ribs) == 6
    h = (LOWER.d - UPPER.d) / 2
    span = UPPER.bf - RIBS.thickness
    assert sorted({round(r.y, 6) for r in ribs}) == pytest.approx([-span / 2, 0, span / 2])
    assert all(r.upper for r in ribs)
    assert all(r.height == pytest.approx(h) for r in ribs)
    assert all(r.length == pytest.approx(h / math.tan(math.radians(30))) for r in ribs)
    assert {r.z for r in ribs} == {UPPER.d / 2, -UPPER.d / 2}
    r = by_id(check_welded_column_splice(splice(RIBS), V, M, P, Method.LRFD))
    # Eq. 3-36 with the flange of the shallower column as the member
    assert r["butt_stiffener_thickness"].demand == pytest.approx(
        UPPER.tf * UPPER.material.Fy / ksi(50), rel=1e-6)
    assert r["butt_stiffener_reach"].ratio == pytest.approx(1.0)
    assert r["butt_stiffener_reach"].status.value != "ng"  # default height reaches exactly
    for key in ("slenderness", "length", "flange_shear", "weld_plate", "weld_member"):
        assert f"butt_stiffener_{key}" in r
    d = by_id(butt_plate_detailing(splice(RIBS)))
    assert d["butt_plate_width"].demand == pytest.approx(LOWER.bf + 2 * inch(5 / 16))
    assert d["butt_plate_depth"].demand == pytest.approx(
        max(LOWER.d + 2 * inch(5 / 16), UPPER.d + 2 * h))


def test_same_depth_columns_need_no_plate_flexure():
    r = by_id(check_welded_column_splice(splice(upper=LOWER), V, M, P, Method.LRFD))
    assert not r["butt_plate_flexure"].applicable
    assert not r["butt_plate_shear"].applicable
    assert butt_ribs(splice(RIBS, upper=LOWER)) == []


def test_input_validation():
    with pytest.raises(ValueError):
        WeldedColumnSplice(upper=UPPER, lower=LOWER, joint="butt_plate")
    with pytest.raises(ValueError):
        splice(ButtStiffeners(inch(0.5), ksi(50), FEXX, count=1))
