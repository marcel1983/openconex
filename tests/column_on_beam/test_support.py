# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Column supported on a W beam: load path and checks against hand calculations."""

import math

import pytest

from openconex.connections.column_on_beam.support import (
    BasePlate,
    BeamForces,
    BeamSide,
    BearingStiffeners,
    BoltGrid,
    ColumnBaseForces,
    ColumnOnBeam,
    ColumnSection,
    ColumnWeld,
    _line_load,
    check_column_on_beam,
    check_column_on_beam_envelope,
    detailing_checks,
)
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSKind, HSSShape, IShape
from openconex.kernel import bolts, local, welds

IN = 25.4
LRFD = Method.LRFD
BEAM = IShape(name="W18X50", d=18.0 * IN, bf=7.50 * IN, tf=0.570 * IN, tw=0.355 * IN,
              k_des=0.972 * IN)
W10 = IShape(name="W10X49", d=9.98 * IN, bf=10.0 * IN, tf=0.560 * IN, tw=0.340 * IN,
             k_des=1.06 * IN)
HSS8 = HSSShape(name="HSS8X8X1/2", d=8 * IN, width=8 * IN, t=0.465 * IN)
PIPE = HSSShape(name="HSS6.625X0.500", kind=HSSKind.ROUND, d=6.625 * IN, t=0.465 * IN)
BOLT = BoltSpec(diameter=0.75 * IN, grade="ASTM F3125 Gr. A325")
PLATE = BasePlate(16 * IN, 12 * IN, 1.0 * IN, 345.0, 450.0)
GRID = BoltGrid(BOLT, rows=2, columns=2, pitch=13 * IN, gage=4 * IN)
STIFF = BearingStiffeners(thickness=16.0, width=85.0, Fy=345.0, clip=20.0, weld_size=6.0)


def bolted(column=W10, **kw):
    beam = kw.pop("beam", BeamSide(BEAM, unbraced_length=3000.0, torsion_span=6000.0))
    return ColumnOnBeam(ColumnSection(column), beam, kw.pop("weld", ColumnWeld(size=8.0)),
                        PLATE, GRID, **kw)


def by_id(results):
    return {r.id: r for r in results}


def test_configurations():
    assert bolted().configuration == "A-1"
    assert bolted(stiffeners=STIFF).configuration == "A-2"
    welded = ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM, flanges_braced_at_load=True),
                          ColumnWeld(size=8.0))
    assert welded.configuration == "A-3"
    assert bolted(through=True, stiffeners=STIFF).configuration == "A-4"


def test_invalid_geometry_is_rejected():
    with pytest.raises(ValueError, match="plate and the bolts"):
        ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM), ColumnWeld(size=8.0), PLATE)
    with pytest.raises(ValueError, match="outside the column footprint"):
        ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM), ColumnWeld(size=8.0), PLATE,
                     BoltGrid(BOLT, 2, 2, 8 * IN, 4 * IN))
    with pytest.raises(ValueError, match="does not fit"):
        ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM), ColumnWeld(size=8.0),
                     BasePlate(9 * IN, 12 * IN, IN, 345.0, 450.0), GRID)
    with pytest.raises(ValueError, match="two bolt columns"):
        ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM), ColumnWeld(size=8.0), PLATE,
                     BoltGrid(BOLT, 2, 1, 13 * IN, 0.0))


def test_section_footprint_turns_with_the_column():
    along, across = ColumnSection(W10), ColumnSection(W10, web_along_beam=False)
    assert (along.length, along.width) == (W10.d, W10.bf)
    assert (across.length, across.width) == (W10.bf, W10.d)
    area = sum(a for _, _, a in along.cells())
    assert area == pytest.approx(W10.area, rel=1e-9)
    assert sum(a for _, _, a in across.cells()) == pytest.approx(area, rel=1e-9)
    ring = sum(a for _, _, a in ColumnSection(PIPE).cells())
    assert ring == pytest.approx(math.pi * (PIPE.d - PIPE.t) * PIPE.t, rel=1e-9)


def test_concentric_tension_shared_equally():
    N = 150e3
    res = by_id(check_column_on_beam(bolted(), ColumnBaseForces(N=N), LRFD))
    T = res["column_on_beam.bolt_tension"]
    assert T.demand == pytest.approx(N / 4)
    assert T.capacity == pytest.approx(bolts.bolt_tension(BOLT, 0.0, LRFD).capacity)
    # flange local bending takes the total bolt tension
    assert res["column_on_beam.flange_local_bending"].demand == pytest.approx(N)
    # no compression on the flange
    assert res["column_on_beam.web_yielding"].demand == pytest.approx(0.0)


def test_moment_about_the_beam_axis_goes_to_the_bolt_columns():
    Mx = 10e6
    res = by_id(check_column_on_beam(bolted(), ColumnBaseForces(N=40e3, Mx=Mx), LRFD))
    y = 2 * IN
    expected = 40e3 / 4 + Mx * y / (2 * 2 * y * y)
    assert res["column_on_beam.bolt_tension"].demand == pytest.approx(expected)


def test_shear_and_torsion_on_the_bolts():
    Vx, Vy, T = 40e3, 30e3, 2e6
    res = by_id(check_column_on_beam(bolted(), ColumnBaseForces(Vx=Vx, Vy=Vy, T=T), LRFD))
    x, y = 6.5 * IN, 2 * IN
    J = 4 * (x * x + y * y)
    v = math.hypot(Vx / 4 + T * y / J, Vy / 4 + T * x / J)
    assert res["column_on_beam.bolt_shear"].demand == pytest.approx(v)


def test_prying_geometry_on_both_plies():
    res = by_id(check_column_on_beam(bolted(), ColumnBaseForces(N=200e3), LRFD))
    B = bolts.bolt_tension(BOLT, 0.0, LRFD).capacity
    dh = BOLT.hole_dimensions[0]
    # plate: from the column flange face (x = d/2) to the bolt row
    plate = local_prying(B, PLATE.thickness, 6.5 * IN - W10.d / 2, 1.5 * IN, 6 * IN, dh, 450.0)
    assert res["column_on_beam.plate_prying"].capacity == pytest.approx(plate)
    # beam flange: from the web face to the bolt, width = plate length per row
    flange = local_prying(B, BEAM.tf, 2 * IN - BEAM.tw / 2, BEAM.bf / 2 - 2 * IN, 8 * IN, dh,
                          BEAM.material.Fu)
    assert res["column_on_beam.flange_prying"].capacity == pytest.approx(flange)


def local_prying(B, t, b, a, p, dh, Fu):
    from openconex.kernel.prying import prying_tension
    return prying_tension(B, t, b, a, p, BOLT.diameter, dh, Fu, 1.0, LRFD).capacity


def test_line_load_resultants():
    L, M = 250.0, 30e6
    line = _line_load(L, 0.0, M)
    # q = 12 M x / L³: each half carries 1.5 M / L over L/2
    assert line.C == pytest.approx(1.5 * M / L, rel=1e-4)
    assert line.T == pytest.approx(1.5 * M / L, rel=1e-4)
    assert line.lb == pytest.approx(L / 2)
    assert line.zc == pytest.approx(L / 3, rel=1e-3)
    pure = _line_load(L, -500e3, 0.0)
    assert (pure.C, pure.lb, pure.T) == (pytest.approx(500e3), pytest.approx(L), 0.0)


def test_welded_column_web_checks_by_hand():
    conn = ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM, flanges_braced_at_load=True),
                        ColumnWeld(size=8.0))
    P = 600e3
    res = by_id(check_column_on_beam(conn, ColumnBaseForces(N=-P), LRFD))
    yielding = local.web_local_yielding(BEAM, W10.d, P, LRFD)
    crippling = local.web_local_crippling(BEAM, W10.d, P, LRFD)
    assert res["column_on_beam.web_yielding"].capacity == pytest.approx(yielding.capacity,
                                                                        rel=1e-3)
    assert res["column_on_beam.web_crippling"].capacity == pytest.approx(crippling.capacity,
                                                                         rel=1e-3)
    assert res["column_on_beam.web_yielding"].demand == pytest.approx(P)
    assert "column_on_beam.web_sidesway_buckling" not in res


def test_weld_on_the_hss_outline_by_hand():
    conn = ColumnOnBeam(ColumnSection(HSS8), BeamSide(BEAM, flanges_braced_at_load=True),
                        ColumnWeld(size=8.0))
    P = 400e3
    res = by_id(check_column_on_beam(conn, ColumnBaseForces(N=-P), LRFD))
    w = res["column_on_beam.column_weld"]
    assert w.demand == pytest.approx(P / (4 * 8 * IN))
    assert w.capacity == pytest.approx(welds.fillet_weld_per_length(8.0, 482.6, 0.0,
                                                                     LRFD).capacity)
    # milled end: the compression goes by contact, the weld carries nothing
    milled = ColumnOnBeam(ColumnSection(HSS8), BeamSide(BEAM, flanges_braced_at_load=True),
                          ColumnWeld(size=8.0), milled=True)
    res = by_id(check_column_on_beam(milled, ColumnBaseForces(N=-P), LRFD))
    assert res["column_on_beam.column_weld"].demand == pytest.approx(0.0)
    bearing = res["column_on_beam.column_bearing"]
    A = 4 * (8 * IN - 0.465 * IN) * 0.465 * IN
    assert bearing.capacity == pytest.approx(0.75 * 1.8 * min(HSS8.material.Fy, 345.0) * A,
                                             rel=1e-6)


def test_round_weld_by_hand():
    conn = ColumnOnBeam(ColumnSection(PIPE), BeamSide(BEAM, flanges_braced_at_load=True),
                        ColumnWeld(size=8.0))
    M = 20e6
    res = by_id(check_column_on_beam(conn, ColumnBaseForces(My=M), LRFD))
    w = res["column_on_beam.column_weld"]
    r = PIPE.d / 2
    assert w.demand == pytest.approx(M / (math.pi * r * r), rel=2e-3)


def test_sidesway_buckling_inputs():
    with pytest.raises(ValueError, match="unbraced length"):
        check_column_on_beam(bolted(beam=BeamSide(BEAM)), ColumnBaseForces(N=-100e3), LRFD)
    braced = by_id(check_column_on_beam(
        bolted(beam=BeamSide(BEAM, flanges_braced_at_load=True)), ColumnBaseForces(N=-1e5),
        LRFD))
    assert "column_on_beam.web_sidesway_buckling" not in braced
    res = by_id(check_column_on_beam(bolted(beam=BeamSide(BEAM, unbraced_length=4500.0)),
                                     ColumnBaseForces(N=-500e3), LRFD))
    r = res["column_on_beam.web_sidesway_buckling"]
    assert r.applicable and r.demand == pytest.approx(500e3)
    yielded = by_id(check_column_on_beam(bolted(beam=BeamSide(BEAM, unbraced_length=4500.0)),
                                         ColumnBaseForces(N=-500e3), LRFD,
                                         beam=BeamForces(M=1e9)))
    assert yielded["column_on_beam.web_sidesway_buckling"].capacity == \
        pytest.approx(r.capacity / 2)


def test_stiffeners_take_the_compression():
    P = 900e3
    res = by_id(check_column_on_beam(bolted(stiffeners=STIFF), ColumnBaseForces(N=-P), LRFD))
    assert not res["column_on_beam.web_yielding"].applicable
    assert not res["column_on_beam.web_crippling"].applicable
    assert not res["column_on_beam.web_sidesway_buckling"].applicable
    # concentric: each pair under a column flange takes half
    F = P / 2
    bearing = res["column_on_beam.stiffener_bearing"]
    assert bearing.demand == pytest.approx(F)
    Apb = 2 * (85.0 - 20.0) * 16.0
    assert bearing.capacity == pytest.approx(0.75 * 1.8 * 345.0 * Apb)
    comp = res["column_on_beam.stiffener_compression"]
    tw = BEAM.tw
    Ag = 2 * 85.0 * 16.0 + 25 * tw * tw
    r = math.sqrt(16.0 * (2 * 85.0 + tw) ** 3 / 12 / Ag)
    assert comp.demand == pytest.approx(F)
    assert 0.75 * (BEAM.d - 2 * BEAM.k_des) / r <= 25  # short: P_n = F_y A_g
    assert comp.capacity == pytest.approx(0.9 * 345.0 * Ag)
    weld = res["column_on_beam.stiffener_weld"]
    assert weld.demand == pytest.approx(F / (4 * (BEAM.d - 2 * BEAM.tf - 40.0)))


def test_through_beam_uses_both_flanges():
    conn = bolted(through=True, lower_column=ColumnSection(HSS8))
    res = by_id(check_column_on_beam(conn, ColumnBaseForces(N=-500e3), LRFD,
                                     lower=ColumnBaseForces(N=-700e3)))
    assert "column_on_beam.lower.bolt_shear" in res
    buckling = res["column_on_beam.web_compression_buckling"]
    assert buckling.applicable
    assert buckling.demand == pytest.approx(500e3, rel=1e-6)
    assert "column_on_beam.web_sidesway_buckling" not in res
    full = by_id(check_column_on_beam(bolted(through=True, stiffeners=STIFF),
                                      ColumnBaseForces(N=-500e3), LRFD))
    assert not full["column_on_beam.web_compression_buckling"].applicable
    assert "column_on_beam.lower.stiffener_bearing" in full


def test_beam_torsion_by_hand():
    e = 30.0
    conn = bolted(eccentricity=e)
    f = ColumnBaseForces(N=-400e3, Vy=10e3)
    r = by_id(check_column_on_beam(conn, f, LRFD))["column_on_beam.beam_torsion"]
    tp = PLATE.thickness
    Tb = -tp * 10e3 + e * (-400e3) - BEAM.d / 2 * 10e3
    k = 3000.0 * 3000.0 / 6000.0
    Sf = BEAM.tf * BEAM.bf**2 / 6
    sigma = abs(Tb) / (BEAM.d - BEAM.tf) * k / Sf + 10e3 * k / (2 * Sf)
    assert r.demand == pytest.approx(sigma)
    assert r.capacity == pytest.approx(0.9 * BEAM.material.Fy)
    # torque without a declared torsional restraint is an error
    loose = bolted(beam=BeamSide(BEAM, unbraced_length=3000.0), eccentricity=e)
    bad = by_id(check_column_on_beam(loose, f, LRFD))["column_on_beam.beam_torsion"]
    assert bad.status == "ng"
    ok = by_id(check_column_on_beam(loose, ColumnBaseForces(N=-400e3), LRFD))
    assert ok["column_on_beam.beam_torsion"].status == "ng"  # e N is a torque too
    centred = by_id(check_column_on_beam(bolted(beam=BeamSide(BEAM, unbraced_length=3e3)),
                                         ColumnBaseForces(N=-400e3), LRFD))
    assert centred["column_on_beam.beam_torsion"].ratio == 0.0


def test_plate_overhang_by_hand():
    # W10 flanges (10 in.) are wider than the W18x50 flange (7.5 in.)
    P = 800e3
    res = by_id(check_column_on_beam(bolted(), ColumnBaseForces(N=-P), LRFD))
    r = res["column_on_beam.plate_overhang"]
    sigma = P / W10.area
    o = (W10.bf - BEAM.bf) / 2
    Mo = sigma * 2 * W10.tf * o * o / 2
    assert r.demand == pytest.approx(Mo, rel=2e-2)
    assert r.capacity == pytest.approx(0.9 * 345.0 * W10.d * PLATE.thickness**2 / 4)


def test_detailing():
    res = by_id(detailing_checks(bolted(stiffeners=STIFF)))
    edge = res["column_on_beam.flange_min_edge"]
    assert edge.capacity == pytest.approx(BEAM.bf / 2 - 2 * IN)
    gage = res["column_on_beam.beam_flange_gage"]
    assert gage.capacity == pytest.approx(2 * IN)
    assert gage.demand == pytest.approx(BEAM.tw / 2 + BEAM.k_des - BEAM.tf
                                        + BOLT.hole_dimensions[0] / 2)
    assert "column_on_beam.stiffener_width" in res
    # a gage too tight for the web fillet is an error
    tight = ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM), ColumnWeld(size=8.0), PLATE,
                         BoltGrid(BOLT, 2, 2, 13 * IN, 1.75 * IN))
    assert by_id(detailing_checks(tight))["column_on_beam.beam_flange_gage"].status == "ng"
    welded = ColumnOnBeam(ColumnSection(W10), BeamSide(BEAM), ColumnWeld(size=8.0))
    assert by_id(detailing_checks(welded))["column_on_beam.footprint_on_flange"].status == "ng"


def test_envelope_keeps_the_governing_combination():
    cases = [("down", ColumnBaseForces(N=-800e3), None, None),
             ("up", ColumnBaseForces(N=150e3), None, None)]
    env = by_id(check_column_on_beam_envelope(bolted(), cases, LRFD))
    assert env["column_on_beam.bolt_tension"].combo == "up"
    assert env["column_on_beam.web_crippling"].combo == "down"
    assert "column_on_beam.plate_min_edge" in env


def test_slip_critical_and_asd():
    grid = BoltGrid(BOLT, 2, 2, 13 * IN, 4 * IN, slip_critical=True, pretension=125e3)
    conn = ColumnOnBeam(ColumnSection(HSS8, web_along_beam=False),
                        BeamSide(BEAM, unbraced_length=3000.0, torsion_span=6000.0),
                        ColumnWeld(size=8.0), PLATE, grid)
    cases = [("1", ColumnBaseForces(N=-300e3, Vx=60e3, My=15e6), None, None)]
    lrfd = by_id(check_column_on_beam_envelope(conn, cases, LRFD))
    asd = by_id(check_column_on_beam_envelope(conn, cases, Method.ASD))
    slip = lrfd["column_on_beam.bolt_slip"]
    assert slip.demand == pytest.approx(60e3 / 4)
    assert asd["column_on_beam.bolt_slip"].capacity < slip.capacity
    assert asd["column_on_beam.web_yielding"].capacity == pytest.approx(
        lrfd["column_on_beam.web_yielding"].capacity / 1.5)
