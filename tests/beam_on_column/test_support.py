# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Beam continuous over a column: AISC Design Guide 24 (2nd ed.) Example 6.1 and hand checks.

Only the inputs and results of the example are used, with their citation.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.beam_on_column.support import (
    BeamAtColumn,
    BeamOnColumn,
    CapBolts,
    FlangeBrace,
    SupportForces,
    check_beam_on_column,
    check_beam_on_column_envelope,
    column_forces,
    detailing_checks,
    from_vertical,
)
from openconex.connections.column_on_beam.support import (
    BasePlate,
    BearingStiffeners,
    ColumnSection,
    ColumnWeld,
)
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import BoltSpec, HSSKind, HSSShape, IShape
from openconex.kernel.bolt_normal import BoltRow, elastic_tensions

IN = 25.4
KIP = 4448.2216
KSI = KIP / IN**2
LRFD, ASD = Method.LRFD, Method.ASD
W18 = IShape(name="W18X40", d=17.9 * IN, bf=6.02 * IN, tf=0.525 * IN, tw=0.315 * IN,
             k_des=0.927 * IN)
W10 = IShape(name="W10X49", d=9.98 * IN, bf=10.0 * IN, tf=0.560 * IN, tw=0.340 * IN,
             k_des=1.06 * IN)
HSS8 = HSSShape(name="HSS8X8X1/4", d=8 * IN, width=8 * IN, t=0.233 * IN)
PIPE = HSSShape(name="HSS8.625X0.322", kind=HSSKind.ROUND, d=8.625 * IN, t=0.300 * IN)
BOLTS = CapBolts(BoltSpec(diameter=0.75 * IN, grade="ASTM F3125 Gr. A490"), 11 * IN, 3.5 * IN)
PLATE = BasePlate(14 * IN, 9 * IN, 0.5 * IN, 50 * KSI, 65 * KSI)
BEAM = BeamAtColumn(W18, 3000.0, k1=13 / 16 * IN)
BRACE = FlangeBrace(100e3, 10e3)
STIFF = BearingStiffeners(thickness=9.5, width=70.0, Fy=345.0, pairs=1, clip=15.0,
                          weld_size=5.0)


def dg24(**kw):
    kw = {"brace": BRACE, "milled": True, **kw}
    column = ColumnSection(kw.pop("column", HSS8), kw.pop("along", True))
    return BeamOnColumn(column, kw.pop("beam", BEAM), ColumnWeld(size=IN / 8), 4000.0,
                        kw.pop("plate", PLATE), kw.pop("bolts", BOLTS), **kw)


def loads(P, M):
    """P [kip] shared by both sides and M [kip-in] from the unbalance of the right side."""
    return SupportForces(V_left=P / 2 * KIP, V_right=P / 2 * KIP, M_right=-M * KIP * IN)


def by_id(results):
    return {r.id.removeprefix("beam_on_column."): r for r in results}


# ---------------------------------------------------------------- DG24 Example 6.1

@pytest.mark.parametrize(("method", "P", "M", "T", "C", "cap"), [
    (LRFD, 45.0, 324.0, 7.60, 60.2, {"web_yielding": 116, "web_crippling": 113,
                                     "column_wall_yielding": 78.6,
                                     "column_wall_crippling": 79.5}),
    (ASD, 30.0, 216.0, 5.05, 40.1, {"web_yielding": 77.3, "web_crippling": 75.0,
                                    "column_wall_yielding": 52.4,
                                    "column_wall_crippling": 53.0}),
])
def test_dg24_example_6_1(method, P, M, T, C, cap):
    r = by_id(check_beam_on_column(dg24(), loads(P, M), method))
    assert r["bolt_tension"].demand / KIP == pytest.approx(T, rel=0.005)
    for key, value in cap.items():
        assert r[key].demand / KIP == pytest.approx(C, rel=0.005)
        assert r[key].capacity / KIP == pytest.approx(value, rel=0.01)


def test_dg24_example_6_1_prying_and_weld():
    r = by_id(check_beam_on_column(dg24(), loads(45, 324), LRFD))
    # no prying is needed with t_np = 0.338 in. (flange) and 0.366 in. (cap plate)
    B = r["bolt_tension"].capacity
    for key, tnp, t in (("flange_prying", 0.338, 0.525), ("plate_prying", 0.366, 0.5)):
        steps = {s.symbol: s.value for s in r[key].steps}
        # t_c is the thickness without prying for the full bolt strength B
        assert steps["t_c"] / IN * math.sqrt(7.60 * KIP / B) == pytest.approx(tnp, rel=0.01)
        assert t > tnp and r[key].ratio < 1
    # 2.17 kip/in on the weld, 1.56 sixteenths needed; 1/8 in. provided
    weld = {s.symbol: s.value for s in r["column_weld"].steps}
    assert weld["f_2"] / (KIP / IN) == pytest.approx(2.17, rel=0.005)
    assert weld["f_2"] / r["column_weld"].capacity == pytest.approx(1.56 / 2, rel=0.01)
    # the elastic distribution of P and M on the outline asks for a little more
    assert weld["f_1"] > weld["f_2"] and r["column_weld"].ratio < 0.9


def test_elastic_neutral_axis_is_not_used():
    """A rigid plate in contact up to its edge would give less than half of the tension."""
    sol = elastic_tensions([BoltRow(-5.5, 2, 0.442), BoltRow(5.5, 2, 0.442)], -7, 7, 6.02,
                           -45, 324)
    assert max(sol.tensions) < 0.5 * 7.60


def test_compression_must_reach_the_weld_without_a_milled_end():
    r = by_id(check_beam_on_column(dg24(milled=False), loads(45, 324), LRFD))
    f3 = {s.symbol: s.value for s in r["column_weld"].steps}["f_3"]
    assert f3 / (KIP / IN) == pytest.approx(60.16 / 6.75, rel=0.005)


# ---------------------------------------------------------------- equilibrium

def test_column_forces():
    f = SupportForces(V_left=60e3, V_right=80e3, M_left=-50e6, M_right=-70e6, P_top=10e3,
                      Hx=5e3, Hy=-4e3)
    t = column_forces(dg24(eccentricity=10.0), f)
    assert t.P == 150e3
    assert t.My == pytest.approx(20e6 + 5e3 * W18.d / 2)
    assert t.Mx == pytest.approx(4e3 * W18.d + 150e3 * 10)


@pytest.mark.parametrize("M", [0.0, 100.0, 179.9, 180.1, 400.0])
def test_in_plane_equilibrium(M):
    """Column faces and bolts balance P and M; continuous when the bolts start to pull."""
    P = 45.0
    r = by_id(check_beam_on_column(dg24(), loads(P, M), LRFD))
    C = r["column_wall_yielding"].demand / KIP
    if M <= P * 4:
        assert r["bolt_tension"].demand == pytest.approx(0.0, abs=1.0)
        assert C == pytest.approx(min(P / 2 + M / (8 - 0.233), P), rel=1e-6)
    else:
        row = 2 * r["bolt_tension"].demand / KIP
        assert C == pytest.approx(P + row, rel=1e-6)
        assert row * 5.5 + C * 4 == pytest.approx(M, rel=1e-6)


def test_uplift():
    r = by_id(check_beam_on_column(dg24(), loads(-40, 110), LRFD))
    assert r["bolt_tension"].demand / KIP == pytest.approx(40 / 4 + 110 / 11 / 2, rel=1e-6)
    assert r["web_yielding"].demand == 0.0
    assert r["brace_strength"].demand / KIP == pytest.approx(0.02 * 110 / (17.9 - 0.525),
                                                             rel=1e-6)


# ---------------------------------------------------------------- lateral restraint

def test_support_without_restraint_does_not_comply():
    f = loads(45, 0)
    for conn in (dg24(brace=None),
                 dg24(brace=None, stiffeners=replace(STIFF, full_depth=False)),
                 dg24(beam=replace(BEAM, top_flange_braced=False))):
        r = by_id(check_beam_on_column(conn, f, LRFD))
        assert r["support_restraint"].ratio > 1
    assert by_id(check_beam_on_column(dg24(), f, LRFD))["support_restraint"].ratio == 0.0


@pytest.mark.parametrize(("method", "factor"), [(LRFD, 1 / 0.75), (ASD, 2.0)])
def test_required_bracing(method, factor):
    P, M, ho = 45 * KIP, 324 * KIP * IN, 17.375 * IN
    r = by_id(check_beam_on_column(dg24(), loads(45, 324), method))
    assert r["brace_strength"].demand == pytest.approx(0.01 * P + 0.02 * M / ho)
    assert r["brace_stiffness"].demand == pytest.approx(
        factor * (8 * P / 4000 + 10 * M / (3000 * ho)))


def test_stiffeners_as_restraint():
    conn = dg24(brace=None, stiffeners=STIFF, stiffener_flange_weld=6.0)
    r = by_id(check_beam_on_column(conn, loads(45, 0), LRFD))
    d, tw = W18.d, W18.tw
    ist = 9.5 * (140 + tw) ** 3 / 12
    a, b = 8 * IN, (8 - 2 * 0.233) * IN
    ic = (a**4 - b**4) / 12
    beta = 1 / (d**3 / (3 * E_STEEL * ist) + d**2 * 4000 / (3 * E_STEEL * ic))
    assert r["joint_stiffness"].capacity == pytest.approx(beta, rel=0.01)
    # the bracing force bends the stiffeners and the column; the closed joint has no tension
    M = 0.01 * 45 * KIP * d
    steps = {s.symbol: s.value for s in r["stiffener_flexure"].steps}
    assert r["stiffener_flexure"].demand == pytest.approx(M / steps[r"\phi M_n"])
    assert r["bolt_tension"].demand == 0.0
    assert "web_bending" not in r


def test_brace_that_complies_relieves_the_joint():
    kw = {"stiffeners": STIFF, "stiffener_flange_weld": 6.0}
    ok = by_id(check_beam_on_column(dg24(**kw), loads(45, 0), LRFD))
    assert ok["stiffener_flexure"].demand == 0.0 and not ok["joint_stiffness"].applicable
    weak = by_id(check_beam_on_column(dg24(brace=FlangeBrace(1.0, 1.0), **kw), loads(45, 0),
                                      LRFD))
    assert weak["stiffener_flexure"].demand > 0 and not weak["brace_strength"].applicable
    alone = by_id(check_beam_on_column(dg24(brace=FlangeBrace(1.0, 1.0)), loads(45, 0), LRFD))
    assert alone["brace_strength"].ratio > 1


def test_stiffeners_fitted_without_weld_cannot_take_the_moment():
    r = by_id(check_beam_on_column(dg24(brace=None, stiffeners=STIFF), loads(45, 0), LRFD))
    assert r["stiffener_flange_weld"].ratio > 1


# ---------------------------------------------------------------- stiffeners and column

def test_only_aligned_stiffeners_replace_the_web():
    """One pair on the axis of an HSS stands between its walls; two pairs over them."""
    one = by_id(check_beam_on_column(dg24(stiffeners=STIFF), loads(45, 0), LRFD))
    two = by_id(check_beam_on_column(dg24(stiffeners=replace(STIFF, pairs=2)), loads(45, 0),
                                     LRFD))
    assert one["web_yielding"].applicable and one["stiffener_compression"].demand == 0
    assert not two["web_yielding"].applicable
    assert two["stiffener_compression"].demand / KIP == pytest.approx(45 / 2)
    assert two["column_wall_yielding"].capacity > one["column_wall_yielding"].capacity


def test_turned_w_column():
    """Web across the beam: only a strip of the web works until stiffeners reach the
    flanges."""
    plate = replace(PLATE, width=11 * IN)
    bolts_ = replace(BOLTS, spacing=13 * IN)
    plate = replace(plate, length=16 * IN)
    f = loads(45, 0)
    bare = by_id(check_beam_on_column(dg24(column=W10, along=False, plate=plate, bolts=bolts_),
                                      f, LRFD))
    strip = (2 * 13 / 16 + 5 * 0.525 + 2.5) * IN
    assert bare["column_wall_yielding"].capacity == pytest.approx(345 * strip * W10.tw, rel=0.01)
    along = by_id(check_beam_on_column(dg24(column=W10, plate=plate, bolts=bolts_), f, LRFD))
    assert along["column_wall_yielding"].demand < bare["column_wall_yielding"].demand


def test_round_column():
    r = by_id(check_beam_on_column(dg24(column=PIPE, plate=replace(PLATE, width=10 * IN)),
                                   loads(45, 0), LRFD))
    assert "column_wall_crippling" not in r
    assert r["column_wall_yielding"].demand / KIP == pytest.approx(45 / 2)


def test_eccentric_column_must_fit_under_the_plate():
    with pytest.raises(ValueError, match="does not fit"):
        dg24(eccentricity=1.0 * IN)


def test_eccentric_column_loses_strip():
    wide = BasePlate(14 * IN, 10 * IN, 0.5 * IN, 50 * KSI, 65 * KSI)
    # the strip is held by the nearer edge of the column: 2 (4 - 1) in.
    conn = dg24(eccentricity=1.0 * IN, plate=wide)
    r = by_id(check_beam_on_column(conn, loads(45, 0), LRFD))
    assert r["column_wall_yielding"].capacity / KIP == pytest.approx(50 * 0.233 * 6.0, rel=0.005)


def test_end_of_beam():
    beam = replace(BEAM, end_distance=8 * IN)
    conn = dg24(beam=beam)
    assert conn.configuration == "VC-4"
    end = by_id(check_beam_on_column(conn, loads(45, 0), LRFD))
    mid = by_id(check_beam_on_column(dg24(), loads(45, 0), LRFD))
    for key in ("web_yielding", "web_crippling"):
        assert end[key].capacity < mid[key].capacity


# ---------------------------------------------------------------- welded, others

def test_welded_support():
    conn = dg24(bolts=None, plate=None)
    assert conn.configuration == "VC-3"
    r = by_id(check_beam_on_column(conn, loads(45, 324), LRFD))
    pull = 324 / (8 - 0.233) - 45 / 2
    assert r["web_tension"].demand / KIP == pytest.approx(pull, rel=1e-3)
    assert r["column_wall_yielding"].demand / KIP == pytest.approx(45 + pull, rel=1e-3)
    assert "bolt_tension" not in r and "plate_weld" not in r
    r = by_id(check_beam_on_column(dg24(bolts=None, plate_weld=5.0), loads(-40, 0), LRFD))
    assert r["plate_weld"].demand / (KIP / IN) == pytest.approx(
        math.hypot(40 / 28, 0.0), rel=1e-6)


def test_load_over_the_column():
    f = SupportForces(P_top=30 * KIP, V_left=10 * KIP)
    r = by_id(check_beam_on_column(dg24(), f, LRFD))
    assert r["web_compression_buckling"].demand / KIP == pytest.approx(30)


def test_holes_in_the_flange_with_uplift():
    f = replace(loads(-40, 0), M_left=50e6, M_right=50e6)
    r = by_id(check_beam_on_column(dg24(), f, LRFD))["beam_flange_rupture"]
    dn = (13 / 16 + 1 / 16) * IN
    net = 1 - 2 * dn / W18.bf
    m = W18.material
    assert r.applicable == (m.Fu * net < m.Fy)
    assert r.demand == 50e6
    assert r.capacity == pytest.approx(0.9 * m.Fu * net * 68.4 * IN**3, rel=0.005)


def test_built_up_section():
    beam = replace(BEAM, k1=None, shape=IShape(name="built-up", d=600, bf=200, tf=12, tw=8,
                                               k_des=18, grade="ASTM A992"))
    assert beam.half_web == pytest.approx(10)
    r = check_beam_on_column(dg24(beam=beam), loads(45, 324), LRFD)
    assert all(math.isfinite(x.ratio) for x in r)


# ---------------------------------------------------------------- sloped beam (VC-5)

@pytest.mark.parametrize("slope", [-15.0, -6.0, 10.0])
def test_vertical_reaction_on_a_sloped_beam(slope):
    """A vertical reaction goes down the column axis: no shear and no moment in it, and
    R sin(theta) along the plate."""
    f = from_vertical(SupportForces(V_left=60e3, V_right=80e3, P_top=10e3), slope)
    t = column_forces(dg24(slope=slope), f)
    a = math.radians(slope)
    assert t.N == pytest.approx(150e3)
    assert t.V == pytest.approx(0, abs=1e-6)
    assert t.My == pytest.approx(0, abs=1e-3)
    assert t.P == pytest.approx(150e3 * math.cos(a))
    assert t.Vx == pytest.approx(-150e3 * math.sin(a))


def test_horizontal_force_on_a_sloped_beam():
    """The lever arm is the height of the beam axis over the plate, along the column."""
    slope, H = 12.0, 9e3
    t = column_forces(dg24(slope=slope), from_vertical(SupportForces(Hx=H), slope))
    assert (t.N, t.V) == (pytest.approx(0, abs=1e-6), pytest.approx(H))
    assert t.My == pytest.approx(H * W18.d / 2 / math.cos(math.radians(slope)))


def test_slope_changes_the_joint_by_hand():
    slope, cos = 15.0, math.cos(math.radians(15))
    flat, tilt = dg24(milled=False), dg24(milled=False, slope=slope)
    assert tilt.footprint.length == pytest.approx(8 * IN / cos)
    assert tilt.footprint.width == pytest.approx(8 * IN)
    # HSS welded from outside: throat of the obtuse side, 105 degrees between faces
    assert tilt.weld_throat == pytest.approx(IN / 8 * math.cos(math.radians(105 / 2)))
    assert flat.weld_throat == pytest.approx(IN / 8 / math.sqrt(2))
    f = SupportForces(V_left=100e3, V_right=100e3, M_left=-20e6, M_right=-20e6)
    r = by_id(check_beam_on_column(tilt, from_vertical(f, slope), LRFD))
    assert r["bolt_shear"].demand == pytest.approx(
        math.hypot(200e3 * math.sin(math.radians(slope)), 0.01 * 200e3) / 4)
    # each wall takes half of the vertical reaction
    assert r["column_wall_yielding"].demand == pytest.approx(100e3)
    s = {x.symbol: x.value for x in r["column_section"].steps}
    assert s["P"] == pytest.approx(200e3)
    base = by_id(check_beam_on_column(flat, f, LRFD))
    assert r["column_weld"].ratio > base["column_weld"].ratio


@pytest.mark.parametrize("column", [W10, HSS8, PIPE])
@pytest.mark.parametrize("along", [True, False])
def test_slope_tends_to_the_level_beam(column, along):
    kw = {"column": column, "along": along, "stiffeners": STIFF, "stiffener_flange_weld": 6.0,
          "plate": replace(PLATE, width=11 * IN)}
    f = SupportForces(V_left=60e3, V_right=90e3, M_left=-50e6, M_right=-30e6, Hx=4e3, Hy=2e3)
    flat = by_id(check_beam_on_column(dg24(**kw), f, LRFD))
    tiny = by_id(check_beam_on_column(dg24(slope=1e-4, **kw), from_vertical(f, 1e-4), LRFD))
    assert flat.keys() == tiny.keys()
    for key, r in flat.items():
        assert tiny[key].ratio == pytest.approx(r.ratio, rel=1e-3, abs=1e-4), key


def test_mirrored_slope_gives_the_same_joint():
    f = SupportForces(V_left=60e3, V_right=90e3, M_left=-50e6, M_right=-30e6, Hx=4e3)
    g = SupportForces(V_left=90e3, V_right=60e3, M_left=-30e6, M_right=-50e6, Hx=-4e3)
    a = by_id(check_beam_on_column(dg24(slope=8), from_vertical(f, 8), LRFD))
    b = by_id(check_beam_on_column(dg24(slope=-8), from_vertical(g, -8), LRFD))
    for key, r in a.items():
        assert b[key].ratio == pytest.approx(r.ratio), key


def test_invalid_geometry():
    with pytest.raises(ValueError, match="need a cap plate"):
        dg24(plate=None)
    with pytest.raises(ValueError, match="bolts or a weld"):
        dg24(bolts=None)
    with pytest.raises(ValueError, match="does not fit"):
        dg24(plate=replace(PLATE, width=7 * IN))
    with pytest.raises(ValueError, match="outside the column"):
        dg24(bolts=replace(BOLTS, spacing=7 * IN))
    with pytest.raises(ValueError, match="limited to 15"):
        dg24(slope=16)
    with pytest.raises(ValueError, match="must be positive"):
        dg24(beam=replace(BEAM, flange_brace_spacing=0.0))


def test_detailing_and_envelope():
    d = by_id(detailing_checks(dg24(stiffeners=STIFF)))
    assert d["plate_min_edge"].capacity == pytest.approx(1.5 * IN)
    assert d["flange_min_edge"].capacity == pytest.approx(1.26 * IN)
    assert d["stiffener_fit"].ratio < 1 and "plate_max_spacing" not in d
    close = by_id(detailing_checks(dg24(bolts=replace(BOLTS, gage=1.2 * IN))))
    assert close["beam_flange_gage"].ratio > 1
    env = by_id(check_beam_on_column_envelope(
        dg24(), [("1", loads(45, 0)), ("2", loads(45, 324)), ("3", loads(-20, 0))], LRFD))
    assert env["web_yielding"].combo == "2" and env["bolt_tension"].combo == "2"
    assert "plate_min_edge" in env
