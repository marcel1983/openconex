# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""AISC 341-22 for braces at a beam-column joint: hand calculations in kips and inches."""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    Brace,
    BraceBolts,
    BraceKind,
    Gusset,
    Reinforcement,
    frame_of,
    gusset_polygon,
    section_of,
    welded_edges,
)
from openconex.connections.bracing.corner import (
    BeamColumnBrace,
    BracingForces,
    GussetShear,
    GussetSide,
    GussetWeld,
    check_bracing,
    joint_forces,
    placed_brace,
)
from openconex.connections.bracing.seismic import (
    BracedFrame,
    Clearance,
    SeismicFrame,
    beam_moment,
    capacity,
    capacity_forces,
    check_seismic_bracing,
    elliptical_clearance,
    linear_clearance,
    restraint,
    seismic_detailing,
)
from openconex.connections.moment.fr_moment import ColumnFace
from openconex.core.loads import Method
from openconex.i18n import catalog

from .test_corner import BOLT, IN, KIP, KSI, angles, by_id, moment_connection, plate, shape

SCBF, OCBF = SeismicFrame(), SeismicFrame(BracedFrame.OCBF)
A, T, RADIUS = 6.18, 0.349, 1.87
"""HSS5X5X3/8 of the catalog: area, design wall and radius of gyration."""


def hss(tip=30.0, t=0.625, a=20.0, b=17.0, L=180.0, **kwargs):
    return Brace("", 45.0, section_of("HSS5X5X3/8", BraceKind.HSS),
                 Gusset(t * IN, a * IN, b * IN), tip * IN, weld=0.3125 * IN,
                 weld_length=12 * IN, length=L * IN, **kwargs)


def welded(**kwargs):
    beam, column = shape("W18X50"), shape("W12X96")
    side = GussetSide(hss(**kwargs), 0.3125 * IN, GussetWeld(0.3125 * IN))
    return BeamColumnBrace(beam, column, moment_connection(beam, column), side)


def bolted(setback=0.5, both=False, link=plate, **kwargs):
    side = GussetSide(hss(**kwargs), 0.3125 * IN, GussetShear(link(3), 3 * IN), setback * IN)
    return BeamColumnBrace(shape("W18X50"), shape("W12X96"), link(4), side,
                           side if both else None, beam_setback=0.5 * IN)


# ---------------------------------------------------------------------------- forces
def test_expected_strengths_by_hand():
    s = section_of("HSS5X5X3/8", BraceKind.HSS)
    assert (s.area / IN**2, s.t / IN, s.r / IN) == pytest.approx((A, T, RADIUS), rel=0.003)
    c = capacity(hss(), BracedFrame.SCBF)
    fy = 1.3 * 50.0
    assert c.tension / KIP == pytest.approx(fy * A, rel=0.002)
    fe = math.pi**2 * 29000 / (180 / RADIUS) ** 2
    fne = 0.658 ** (fy / fe) * fy
    assert c.compression / KIP == pytest.approx(fne * A / 0.877, rel=0.005)
    assert c.post_buckling == pytest.approx(0.3 * c.compression)
    assert capacity(hss(), BracedFrame.OCBF).compression / KIP == pytest.approx(
        fne * A, rel=0.005)
    # without a length, yielding
    short = capacity(hss(L=0.0), BracedFrame.SCBF)
    assert short.compression == pytest.approx(short.tension)


@pytest.mark.parametrize(("method", "a"), [(Method.LRFD, 1.0), (Method.ASD, 1.5)])
def test_scbf_forces_and_transfer(method, a):
    joint = bolted(both=True)
    cap = capacity(joint.upper.brace, BracedFrame.SCBF)
    f = BracingForces(upper=100 * KIP, lower=-80 * KIP, N_beam=-30 * KIP, R_beam=20 * KIP)
    for post in (False, True):
        q = capacity_forces(joint, SCBF, f, None, post, method)
        assert q.upper == pytest.approx(cap.tension / a)
        assert q.lower == pytest.approx(-(cap.post_buckling if post else cap.compression) / a)
        # the column receives the same horizontal force
        s = math.sin(math.radians(45))
        assert q.N_beam + s * (q.upper + q.lower) == pytest.approx(
            f.N_beam + s * (f.upper + f.lower))
        assert q.R_beam == f.R_beam
    q = capacity_forces(joint, SCBF, f, {"upper": -1.0, "lower": 1.0}, False, method)
    assert q.upper < 0 < q.lower


def test_ocbf_forces_are_capped():
    joint = bolted()
    cap = capacity(joint.upper.brace, BracedFrame.OCBF)
    assert capacity_forces(joint, OCBF, BracingForces(upper=100 * KIP)).upper == 100 * KIP
    assert capacity_forces(joint, OCBF, BracingForces(upper=9e3 * KIP)).upper == cap.tension
    assert capacity_forces(joint, OCBF, BracingForces(upper=-9e3 * KIP)).upper == \
        -cap.compression


def test_checks_use_expected_brace_strength():
    joint = bolted()
    f = capacity_forces(joint, SCBF, BracingForces(upper=100 * KIP))
    usual, seismic = by_id(check_bracing(joint, f)), by_id(check_seismic_bracing(joint, SCBF, f))
    assert set(usual) - set(seismic) == {"bracing.upper.member_yield",
                                         "bracing.upper.member_rupture"}
    assert set(seismic) - set(usual) == {"bracing.upper.seismic_force"}
    assert not seismic["bracing.upper.seismic_force"].applicable
    ordinary = by_id(check_seismic_bracing(joint, OCBF, f))  # the net section may govern
    key = "bracing.upper.member_rupture"
    assert ordinary[key].capacity == pytest.approx(1.2 * usual[key].capacity)
    assert "bracing.upper.member_yield" not in ordinary
    key = "bracing.upper.hss_wall_shear"  # R_t = 1.2
    assert seismic[key].capacity == pytest.approx(1.2 * usual[key].capacity)
    key = "bracing.upper.whitmore_yield"  # the gusset keeps its specified strength
    assert seismic[key].capacity == pytest.approx(usual[key].capacity)


# ------------------------------------------------------------------------- brace end
def test_linear_clearance_by_hand():
    joint = welded()
    gap, line = linear_clearance(joint, "upper")
    brace, ec, a, x0, b, _ = restraint(joint, "upper")
    s = math.sin(math.radians(45))
    assert x0 == 0
    assert line == pytest.approx(max((a + ec + brace.eb) * s, (b + ec + brace.eb) * s))
    assert gap == pytest.approx(brace.tip - line)


def test_elliptical_clearance_of_a_thin_brace():
    """With the axis through the free corner of the gusset, the end of a brace without
    depth lies on the ellipse of semi-axes a − 8t, b − 8t of Lehman et al. (2008)."""
    joint = welded(a=30.0, b=26.0)
    _, ec, a, _, b, _ = restraint(joint, "upper")
    base = joint.upper.brace
    brace = replace(base, section=replace(base.section, height=1e-6))
    # work point so that the axis passes through (a, b)
    d = 8 * brace.gusset.thickness
    p, q = a - d, b - d
    s = math.sin(math.radians(45))
    r = p * q / math.hypot(q * s, p * s)  # polar radius of the ellipse from its centre
    x, y = joint.ec, joint.eb
    shift = (a + x) - (b + y)
    x -= shift
    tip = math.hypot(a + x, b + y) - r
    side = replace(joint.upper, brace=replace(brace, tip=tip), work_point=(x, y))
    moved = replace(joint, upper=side)
    placed, ec = placed_brace(moved, "upper")
    end = frame_of(placed, ec).at(tip)
    assert ((a - end[0]) / p) ** 2 + ((b - end[1]) / q) ** 2 == pytest.approx(1.0)
    assert restraint(moved, "upper")[2::2] == pytest.approx((a, b))
    assert elliptical_clearance(moved, "upper") == pytest.approx(d, rel=1e-4)


def test_elliptical_clearance_grows_with_the_tip_and_with_a_shallow_brace():
    values = [elliptical_clearance(welded(tip=t, a=30.0, b=26.0), "upper")
              for t in (26, 30, 34, 38)]
    assert values == sorted(values)
    assert values[0] < values[-1]
    # nearer to the joint than the straight line: more compact gussets
    joint = welded(tip=34.0, a=30.0, b=26.0)
    t = joint.upper.brace.gusset.thickness
    linear = linear_clearance(joint, "upper")[0] / (2 * t)
    assert elliptical_clearance(joint, "upper") / (8 * t) > linear


def test_restraint_with_plates_and_angles():
    _, _, _, x0, b, _ = restraint(bolted(), "upper")
    assert (x0 / IN, b / IN) == pytest.approx((3 - 0.5 + 1.75, 3 + 9))
    _, _, _, x0, b, _ = restraint(bolted(link=angles), "upper")
    assert (x0 / IN, b / IN) == pytest.approx((2.5 - 0.5 + 1.5, 3 + 9))
    joint = replace(welded(), upper=replace(welded().upper, column=None))
    assert restraint(joint, "upper")[4] == 0.0
    assert elliptical_clearance(joint, "upper") == 0.0


@pytest.mark.parametrize(("clearance", "n"), [(Clearance.LINEAR, 2), (Clearance.ELLIPTICAL, 8)])
def test_clearance_check(clearance, n):
    r = by_id(seismic_detailing(welded(), SeismicFrame(clearance=clearance)))
    assert r["bracing.upper.hinge_clearance"].demand == pytest.approx(n * 0.625 * IN)


# ------------------------------------------------------------------------- detailing
def test_width_to_thickness_by_hand():
    r = by_id(seismic_detailing(bolted(), SCBF))["bracing.upper.ductility"]
    assert r.demand == pytest.approx((5 - 3 * T) / T, rel=0.01)
    assert r.capacity == pytest.approx(0.65 * math.sqrt(29000 / (1.3 * 50)), rel=0.001)
    r = by_id(seismic_detailing(bolted(), OCBF))
    assert set(r) == {"bracing.upper.ductility"}
    assert r["bracing.upper.ductility"].capacity == pytest.approx(
        0.76 * math.sqrt(29000 / (1.3 * 50)), rel=0.001)


def test_width_to_thickness_of_round_and_angle_braces():
    base = bolted()

    def ratio(brace):
        joint = replace(base, upper=replace(base.upper, brace=brace))
        return by_id(seismic_detailing(joint, SCBF))["bracing.upper.ductility"]

    pipe = replace(hss(), section=section_of("HSS5.000X0.500", BraceKind.HSS),
                   grade="ASTM A500 Gr. C (round)")
    r = ratio(pipe)
    assert r.demand == pytest.approx(5 / 0.465, rel=0.001)
    # R_y F_y with the yield stress of the grade
    assert r.capacity == pytest.approx(0.053 * 29000 / (1.3 * 50), rel=0.001)
    legs = Brace("", 45.0, section_of("L4X4X1/2", BraceKind.DOUBLE_ANGLE),
                 Gusset(0.625 * IN, 20 * IN, 17 * IN), 30 * IN, grade="ASTM A572 Gr. 50",
                 bolts=BraceBolts(BOLT, 4, pitch=3 * IN))
    r = ratio(legs)
    assert (r.demand, r.capacity) == pytest.approx(
        (8.0, 0.30 * math.sqrt(29000 / (1.1 * 50))), rel=0.001)


def test_net_section_needs_plates():
    r = by_id(seismic_detailing(bolted(), SCBF))
    assert r["bracing.upper.net_area"].ratio > 1
    assert r["bracing.upper.net_area"].demand == pytest.approx(A * IN**2, rel=0.002)
    plates = Reinforcement(0.5 * IN, 3 * IN, 6 * IN, 7 * IN, weld=0.25 * IN)
    r = by_id(seismic_detailing(bolted(reinforcement=plates), SCBF))
    assert r["bracing.upper.net_area"].ratio <= 1
    assert r["bracing.upper.reinforcement_grade"].ratio <= 1
    force = 1.1 * 50 * 0.5 * 3
    assert r["bracing.upper.reinforcement_weld_near"].demand / KIP == pytest.approx(force)
    ids = by_id(check_seismic_bracing(
        bolted(reinforcement=plates), SCBF, BracingForces(upper=100 * KIP)))
    assert "bracing.upper.reinforcement_weld_near" not in ids


def test_slenderness_limit():
    r = by_id(seismic_detailing(bolted(L=400.0), SCBF))["bracing.upper.slenderness"]
    assert r.demand == pytest.approx(400 / RADIUS, rel=0.003)
    assert r.ratio > 1


@pytest.mark.parametrize("method", list(Method))
def test_gusset_welds_develop_the_plate(method):
    r = by_id(seismic_detailing(welded(), SCBF, method))
    assert "bracing.upper.column_weld_ductility" in r
    x = r["bracing.upper.beam_weld_ductility"]
    # 0.6 (1.1) 50 t against 2 (0.75) 0.6 (70) 0.7071 w: w/t = 0.74 (User Note of F2.6c.4)
    assert x.ratio * 0.3125 / 0.625 == pytest.approx(0.74, abs=0.005)
    assert "bracing.upper.column_weld_ductility" not in by_id(
        seismic_detailing(bolted(), SCBF, method))


# ----------------------------------------------------------------- beam to column
def test_rotation_gap_by_hand():
    joint = bolted()
    _, _, _, _, top, _ = restraint(joint, "upper")
    r = by_id(seismic_detailing(joint, SCBF))["bracing.beam_column.rotation_gap"]
    height = welded_edges(gusset_polygon(*placed_brace(joint, "upper")))[1]
    assert height >= top
    assert r.demand == pytest.approx(0.025 * (joint.beam.d + height) / 2)
    assert r.capacity == pytest.approx(0.5 * IN)
    assert by_id(seismic_detailing(bolted(setback=0.1), SCBF))[
        "bracing.beam_column.rotation_gap"].ratio > 1
    assert "bracing.beam_column.rotation_gap" not in by_id(seismic_detailing(welded(), SCBF))


def test_moment_connection_on_the_flange_takes_the_hinge_shear():
    joint = welded()
    f = BracingForces(upper=50 * KIP, R_beam=20 * KIP)
    with pytest.raises(ValueError, match="clear length"):
        check_seismic_bracing(joint, SCBF, f)
    r = by_id(check_seismic_bracing(joint, SeismicFrame(clear_length=240 * IN), f))
    b = joint.beam
    z = (b.bf * b.tf * (b.d - b.tf) + b.tw * (b.d - 2 * b.tf) ** 2 / 4) / IN**3
    V = abs(joint_forces(joint, f).V) / KIP + 2 * 1.1 * 1.1 * 50 * z / 240
    x = r["bracing.beam_column.seismic_web_bolts"]
    assert x.demand / KIP == pytest.approx(V, rel=0.001)
    assert len([k for k in r if ".seismic_web" in k]) == 6


def test_moment_connection_on_the_web_takes_the_beam_strength():
    beam, column = shape("W18X50"), shape("W12X96")
    side = GussetSide(hss(tip=20.0), 0.3125 * IN, GussetWeld(0.3125 * IN))
    joint = BeamColumnBrace(beam, column, replace(
        moment_connection(beam, column), support=ColumnFace.WEB), side, support="web")
    zy = (2 * column.tf * column.bf**2 + (column.d - 2 * column.tf) * column.tw**2) / 4
    zx = beam.bf * beam.tf * (beam.d - beam.tf) + beam.tw * (beam.d - 2 * beam.tf) ** 2 / 4
    expected = 1.1 * 1.1 * 50 * KSI * min(zx, 2 * zy)
    assert beam_moment(joint) == pytest.approx(expected, rel=0.001)
    assert beam_moment(joint, Method.ASD) == pytest.approx(expected / 1.5, rel=0.001)


def test_every_result_has_a_title():
    results = seismic_detailing(welded(), SCBF) + seismic_detailing(bolted(), SCBF) \
        + check_seismic_bracing(welded(), SeismicFrame(clear_length=240 * IN),
                                BracingForces(upper=-90 * KIP))
    for language in ("es", "en"):
        titles = catalog(language)
        for r in results:
            assert r.text_id in titles, r.text_id
