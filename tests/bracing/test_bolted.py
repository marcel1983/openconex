# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Gusset bolted to the beam with double angles and HSS bolted to the gusset through a
plate in its slot. Hand calculations; the double angle alone is validated against the AISC
Design Examples in ``tests/kernel``."""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    Brace,
    BraceBolts,
    BraceKind,
    Gusset,
    LapPlate,
    Reinforcement,
    check_brace_end,
    frame_of,
    gusset_polygon,
    reinforcement_layout,
    section_of,
    welded_edges,
    whitmore,
)
from openconex.connections.bracing.corner import (
    BeamColumnBrace,
    BracingForces,
    GussetAngles,
    GussetShear,
    GussetSide,
    check_bracing,
    detailing_checks,
    interface_forces,
    joint_forces,
    placed_brace,
)
from openconex.connections.bracing.seismic import (
    SeismicFrame,
    linear_clearance,
    restraint,
    seismic_detailing,
)
from openconex.connections.shear.check import check_shear_connection
from openconex.core.loads import Forces, Method
from openconex.core.model import BoltSpec, Threads
from openconex.i18n import catalog

from .test_corner import BOLT, IN, KIP, KSI, angles, by_id, plate, shape

SMALL = BoltSpec(diameter=0.75 * IN, threads=Threads.EXCLUDED)


def beam_angles(rows=5, start=6.0, gap=0.5):
    return GussetAngles(angles(rows), start * IN, gap * IN)


def slotted(**kwargs):
    return Brace("", 45.0, section_of("HSS5X5X3/8", BraceKind.HSS),
                 Gusset(0.625 * IN, 22 * IN, 17 * IN, edge=1.75 * IN), 28 * IN, weld=0.3125 * IN,
                 weld_length=12 * IN, length=180 * IN, **kwargs)


def lapped(t=0.75, rows=3, **kwargs):
    return slotted(lap=LapPlate(t * IN, 7 * IN, 2.5 * IN),
                   bolts=BraceBolts(BOLT, rows, 2, 3 * IN, 3 * IN, 0.0, 1.5 * IN), **kwargs)


def joint(brace=None, on_beam=True, bottom=5.0, **kwargs):
    side = GussetSide(brace or slotted(), 0.3125 * IN, GussetShear(plate(3), bottom * IN), 0.5 * IN,
                      beam_angles=beam_angles(**kwargs) if on_beam else None)
    return BeamColumnBrace(shape("W18X50"), shape("W12X96"), plate(4), side,
                           beam_setback=0.5 * IN)


# ------------------------------------------------------------------ gusset on the beam
def test_forces_with_the_gap_keep_equilibrium():
    j = joint()
    uf = interface_forces(j, "upper")
    angle = 5 * 3 * IN
    assert uf.alpha_bar == pytest.approx(6 * IN + angle / 2)
    u = uf.scaled(100 * KIP)
    s = math.sin(math.radians(45)) * 100 * KIP
    assert u["Hb"] + u["Hc"] == pytest.approx(s)
    assert u["Vb"] + u["Vc"] == pytest.approx(s)
    # about the work point: the interfaces and the brace, which passes through it
    beta = 5 * IN + 9 * IN / 2
    moment = u["Hb"] * j.eb + u["Hc"] * (j.eb + beta) - u["Vb"] * (j.ec + uf.alpha_bar) \
        - u["Vc"] * j.ec
    assert abs(moment) == pytest.approx(abs(u["Mb"]), rel=1e-6)
    # the brace axis stays on the work point although the gusset is above the flange
    brace, ec = placed_brace(j, "upper")
    assert frame_of(brace, ec).wp == pytest.approx((-ec, -(j.eb + 0.5 * IN)))


def test_angles_without_moment_match_the_shear_connection():
    """N and V alone: the double angle of the package with the gusset and the flange."""
    j = joint()
    r = by_id(check_bracing(j, BracingForces(upper=80 * KIP)))
    u = joint_forces(j, BracingForces(upper=80 * KIP)).interfaces["upper"]
    given = beam_angles().connection
    el = replace(given.element, beam_tw=0.625 * IN, beam_Fu=65 * KSI,
                 support_t=j.beam.tf, support_Fu=j.beam.material.Fu)
    k = 5 * 6 / (2 * (3**2 + 6**2)) / IN  # n y_max / Σ y²
    ne = u["Vb"] + k * abs(u["Mb"])
    conn = replace(given, element=el, beam_leh=2.0 * IN)
    direct = by_id(check_shear_connection(conn, Forces(P=-ne, V2=u["Hb"]), Method.LRFD))
    for key in ("bolts_beam", "bolts_tension", "block_shear_support"):
        got = r[f"bracing.upper.beam.double_angle.{key}"]
        assert got.capacity == pytest.approx(direct[f"double_angle.{key}"].capacity)
        assert got.demand == pytest.approx(direct[f"double_angle.{key}"].demand)


def test_moment_loads_the_outermost_bolt():
    """The critical bolt of the gusset takes the vector sum of V/n and N/n + M y/Σy²."""
    j = joint(start=10.0)
    f = BracingForces(upper=60 * KIP)
    u = joint_forces(j, f).interfaces["upper"]
    assert abs(u["Mb"]) > 1.0
    r = by_id(check_bracing(j, f))["bracing.upper.beam.double_angle.bolts_beam"]
    y2 = 2 * (3**2 + 6**2) * IN**2
    bolt = math.hypot(u["Hb"] / 5, abs(u["Vb"]) / 5 + abs(u["Mb"]) * 6 * IN / y2)
    assert r.demand / 5 == pytest.approx(bolt)


def test_bolted_beam_edge_checks_and_titles():
    j = joint()
    ids = by_id(check_bracing(j, BracingForces(upper=80 * KIP)) + detailing_checks(j))
    assert "bracing.upper.beam_weld" not in ids
    assert not any("beam_weld_min" in i for i in ids)
    for key in ("gusset_beam_rupture", "gusset_beam_block_shear", "beam_flange_prying",
                "gusset_beam_block_shear_axial", "beam_flange_gage", "beam_bolts_inside",
                "clearance_beam_connection", "clearance_angles", "gusset_beam_bolt_min_edge"):
        assert f"bracing.upper.{key}" in ids, key
    for language in ("es", "en"):
        assert {r.text_id for r in ids.values()} <= set(catalog(language))
    lb = welded_edges(gusset_polygon(*placed_brace(j, "upper")))[0]
    hole = (0.9375 + 0.0625) * IN
    assert ids["bracing.upper.gusset_beam_rupture"].capacity == pytest.approx(
        0.75 * 0.6 * 65 * KSI * (lb - 5 * hole) * 0.625 * IN, rel=2e-3)
    # compression pushes through the angles: no contact of the gusset is counted
    c = by_id(check_bracing(j, BracingForces(upper=-80 * KIP)))
    assert c["bracing.upper.beam.double_angle.compression"].demand > 0


def test_angles_that_run_into_the_column_plate():
    def gap(start):
        r = by_id(detailing_checks(joint(start=start, bottom=3.0)))
        return r["bracing.upper.clearance_angles"].ratio

    assert gap(1.0) > 1 >= gap(7.0)


@pytest.mark.parametrize(("change", "text"), [
    ({"gap": 0.0}, "gap"), ({"start": 0.2}, "before the end"), ({"rows": 1}, "two bolts")])
def test_beam_angles_validation(change, text):
    with pytest.raises(ValueError, match=text):
        joint(**change)


# ------------------------------------------------------------------ HSS with a plate
def keyed(results):
    return {r.id.split(".", 2)[-1]: r for r in results}


def test_lap_plate_in_tension_by_hand():
    b = replace(lapped(), face="upper")
    r = keyed(check_brace_end(b, 100 * KIP, 7 * IN))
    t, hole = 0.75 * IN, 1.0 * IN
    width = min(7.0, 3 + 2 * 6 * math.tan(math.radians(30))) * IN
    assert r["lap_yield"].capacity == pytest.approx(0.9 * 50 * KSI * width * t, rel=2e-3)
    assert r["lap_rupture"].capacity == pytest.approx(
        0.75 * 65 * KSI * min(width - 2 * hole, 0.85 * width) * t, rel=2e-3)
    # single shear of six 7/8 in. A325-X bolts, 68 ksi
    shear = 0.75 * 6 * 68 * KSI * BOLT.area
    assert r["bolts_lap"].capacity == pytest.approx(shear, rel=2e-3)
    assert r["bolts_gusset"].capacity == pytest.approx(shear, rel=2e-3)
    agv, anv = 2 * 7.5 * IN * t, 2 * (7.5 * IN - 2.5 * hole) * t
    ant = 2 * IN * t
    assert r["lap_block_shear"].capacity == pytest.approx(
        0.75 * min(0.6 * 65 * KSI * anv + 65 * KSI * ant,
                   0.6 * 50 * KSI * agv + 65 * KSI * ant), rel=2e-3)
    # the slot is that of the plate, not of the gusset
    an = b.section.area - 2 * b.section.t * (t + 3.0)
    assert next(s.value for s in r["member_rupture"].steps
                if s.symbol == "A_n") == pytest.approx(an)
    assert r["lap_shear_yield"].capacity == pytest.approx(
        0.6 * 50 * KSI * 2 * t * 12 * IN, rel=2e-3)
    assert not {"gusset_shear_yield", "lap_eccentric"} & set(r)


def test_lap_in_compression_by_hand():
    """Sway member of 1.2 L with the moment C e shared by b t³."""
    b = replace(lapped(), face="upper")
    C = 25 * KIP
    r = keyed(check_brace_end(b, -C, 7 * IN))
    lw, inside, _, average = whitmore(b, 7 * IN)
    tp, tg = 0.75 * IN, 0.625 * IN
    L = 1.2 * (average + (6 + 2.5) * IN)
    parts = {"lap": (min(7 * IN, lw), tp), "gusset": (inside, tg)}
    total = sum(w * t**3 for w, t in parts.values())
    for key, (w, t) in parts.items():
        fe = math.pi**2 * 29000 * KSI / (L * math.sqrt(12) / t) ** 2
        fy = 50 * KSI
        fcr = 0.658 ** (fy / fe) * fy if fy / fe <= 2.25 else 0.877 * fe
        pc, pe = 0.9 * fcr * w * t, fe * w * t
        m = w * t**3 / total * C * (tp + tg) / 2 / (1 - C / pe)
        mc = 0.9 * fy * w * t * t / 4
        p = C / pc
        expected = p + 8 / 9 * m / mc if p >= 0.2 else p / 2 + m / mc
        assert r[f"{key}_eccentric"].ratio == pytest.approx(expected, rel=5e-3)
    # past the elastic buckling load it fails instead of changing sign
    r = keyed(check_brace_end(b, -900 * KIP, 7 * IN))
    assert r["lap_eccentric"].ratio > 1


def test_lap_geometry_and_detailing():
    b = replace(lapped(), face="upper")
    assert b.section_end == pytest.approx((28 + 1.5 + 6 + 2.5) * IN)
    assert b.reduced_section == pytest.approx(b.section_end + 12 * IN)
    r = keyed(check_brace_end(b, 10 * KIP, 7 * IN))
    # the gusset ends 1 3/4 in. past the last bolt and the tube starts at 2 1/2 in.
    assert r["tube_clearance"].capacity == pytest.approx(0.75 * IN, abs=0.1)
    assert r["lap_width"].demand == pytest.approx((5 + 0.625) * IN)
    narrow = replace(b, lap=replace(b.lap, width=5 * IN))
    assert keyed(check_brace_end(narrow, 10 * KIP, 7 * IN))["lap_width"].ratio > 1
    plates = Reinforcement(10.0, 70.0, 150.0, 200.0)
    lay = reinforcement_layout(replace(b, reinforcement=plates))
    assert lay.room == pytest.approx(12 * IN)
    assert lay.s_reduced == pytest.approx(b.reduced_section)


def test_lap_validation():
    with pytest.raises(ValueError, match="both"):
        slotted(lap=LapPlate(20.0, 170.0, 60.0))
    with pytest.raises(ValueError, match="only an HSS"):
        Brace("", 45.0, section_of("L4X4X1/2", BraceKind.ANGLE), Gusset(12.0, 300, 300), 400.0,
              bolts=BraceBolts(SMALL, 3), lap=LapPlate(20.0, 170.0, 60.0))


def test_whole_joint_with_both_options():
    j = joint(lapped())
    for P in (60 * KIP, -40 * KIP):
        ids = by_id(check_bracing(j, BracingForces(upper=P)) + detailing_checks(j))
        assert "bracing.upper.bolts_lap" in ids
        assert "bracing.upper.beam.double_angle.bolts_beam" in ids
        assert all(math.isfinite(r.demand) for r in ids.values())
        for language in ("es", "en"):
            assert {r.text_id for r in ids.values()} <= set(catalog(language))


# ------------------------------------------------------------------ seismic
def test_restraint_and_welds_with_angles_on_the_beam():
    """The gusset turns past the toe of the legs: 2 1/2 + 1 1/2 - 1/2 in. over its edge."""
    j = joint(lapped())
    _, _, a, _, _, y0 = restraint(j, "upper")
    assert a == pytest.approx((6 - 0.5 + 15) * IN)
    assert y0 == pytest.approx(3.5 * IN)
    gap, line = linear_clearance(j, "upper")
    brace, _ = placed_brace(j, "upper")
    assert gap == pytest.approx(brace.tip - line)
    ids = by_id(seismic_detailing(j, SeismicFrame()))
    assert "bracing.upper.beam_weld_ductility" not in ids
    assert "bracing.upper.beam_weld_ductility" in by_id(
        seismic_detailing(joint(on_beam=False), SeismicFrame()))
