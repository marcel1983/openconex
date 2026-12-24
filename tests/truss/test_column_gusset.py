# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Support joint of a truss against a column with a gusset (kips and inches).

The connection to the column is compared with that of the bracing connections, validated
with AISC Design Guide 29; the forces, with statics; the end plate, by hand.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing import corner
from openconex.connections.bracing.brace import (
    AngleWelds,
    BraceKind,
    Gusset,
    section_of,
    steel_grade,
)
from openconex.connections.bracing.corner import GussetShear, GussetWeld
from openconex.connections.shear.check import ShearConnection, ShearType
from openconex.connections.shear.double_angle import DoubleAngle
from openconex.connections.shear.single_plate import SinglePlate
from openconex.connections.truss.column_gusset import (
    GussetEndPlate,
    TrussColumnGusset,
    check_truss_column_gusset,
    check_truss_column_gusset_envelope,
    column_moment,
    truss_column_detailing,
)
from openconex.connections.truss.gusset_joint import (
    GussetJointForces,
    JointMember,
    edge_forces,
)
from openconex.core.checks import Status
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, IShape
from openconex.core.shapes import aisc_shapes
from openconex.i18n import catalog

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
BOLT = BoltSpec(diameter=0.75 * IN)
L4 = section_of("L4X3X3/8", BraceKind.DOUBLE_ANGLE)


def w(label):
    p = aisc_shapes().get(label).properties
    return IShape(name=label, d=p["d"], bf=p["bf"], tf=p["tf"], tw=p["tw"], k_des=p["kdes"])


def member(angle, tip):
    return JointMember("", angle, L4, Gusset(0.5 * IN, 0, 0, edge=1.5 * IN, side=1.0 * IN),
                       tip * IN, grade="ASTM A36", weld=0.25 * IN,
                       fillets=AngleWelds(6 * IN, 6 * IN))


def plate(rows=4):
    return GussetShear(ShearConnection(ShearType.SINGLE_PLATE, SinglePlate(
        BOLT, rows, 3 * IN, 3 * rows * IN, 0.5 * IN, 1.5 * IN, 1.75 * IN, 3 * IN,
        50 * KSI, 65 * KSI, 1.0, 1.0, 0.3125 * IN, 1.0, 1.0)), 2 * IN)


def angles(rows=4):
    return GussetShear(ShearConnection(ShearType.DOUBLE_ANGLE, DoubleAngle(
        BOLT, rows, 3 * IN, 3 * rows * IN, 0.5 * IN, 1.5 * IN, 1.5 * IN, 1.5 * IN, 50 * KSI,
        65 * KSI, 1.0, 1.0, 1.0, 1.0), gage=5.5 * IN, outstanding_leg=4 * IN,
        beam_bolt_line=2.5 * IN), 2 * IN)


END = GussetEndPlate(BOLT, 5, 3 * IN, 5.5 * IN, 0.625 * IN, 8 * IN, 17 * IN, 0.25 * IN)


def joint(connection=None, **kw):
    connection = connection or GussetWeld(0.25 * IN)
    setback = {GussetShear: 0.5 * IN, GussetEndPlate: 0.625 * IN}.get(type(connection), 0.0)
    kw = {"lower": member(50, 14 + setback / IN), "setback": setback, "work_point": 0.0,
          "top_edge": 4 * IN, "bottom_edge": 12 * IN} | kw
    return TrussColumnGusset(w("W12X65"), member(90, 5 + setback / IN), connection, **kw)


def forces(R=45.0, H=0.0):
    """The diagonal goes down from the column: in tension it pulls the column down with R."""
    P = R / math.cos(math.radians(50))
    return GussetJointForces(left=P * KIP, middle=(H - P * math.sin(math.radians(50))) * KIP)


def run(j, f, method=Method.LRFD):
    return {r.id.split(".", 1)[1]: r for r in check_truss_column_gusset(j, f, method)}


# ----------------------------------------------------------------------------------- statics
def test_forces_of_the_edge():
    j = joint()
    e = edge_forces(j.joint, forces(45, 10))
    assert e.V / KIP == pytest.approx(-45)
    assert e.N / KIP == pytest.approx(10)
    # H on the line of the node, 4 in above the middle of the edge
    assert e.M / KIP / IN == pytest.approx(10 * 4)


def test_node_on_the_axis_brings_the_moment_to_the_connection():
    face, axis = joint(), joint(work_point=None)
    d = w("W12X65").d
    assert abs(column_moment(face, forces(45))) == pytest.approx(45 * KIP * d / 2)
    assert column_moment(axis, forces(45)) == pytest.approx(0, abs=1)
    assert abs(edge_forces(axis.joint, forces(45)).M) == pytest.approx(45 * KIP * d / 2)
    a, b = run(face, forces(45)), run(axis, forces(45))
    assert b["column_weld"].ratio > a["column_weld"].ratio
    assert b["column_web_yielding"].ratio > a["column_web_yielding"].ratio


# --------------------------------------------------------------------------------- connection
@pytest.mark.parametrize("side", [plate(), angles()])
@pytest.mark.parametrize("support", ["flange", "web"])
@pytest.mark.parametrize("H", [0.0, 15.0, -15.0])
def test_shear_connection_as_in_the_bracing_connections(side, support, H):
    """With H on the middle of the connection there is no moment: the results are those of
    the edge of a bracing gusset at the column."""
    j = joint(side, support=support, top_edge=8 * IN, bottom_edge=8 * IN)
    mine = run(j, forces(45, H))
    brace = replace(j.joint.members["left"], face="upper")
    same = corner._gusset_column_checks(
        j.side, corner.GussetSide(brace, 0.0, side, 0.5 * IN), brace, 16 * IN,
        {"Vc": 45 * KIP, "Hc": H * KIP, "Mc": 0.0}, steel_grade(j.joint.grade, None),
        Method.LRFD, "")
    assert same
    for r in same:
        key = r.id.split(".")[-1]
        found = [x for k, x in mine.items() if k.split(".")[-1] == key]
        assert any(x.ratio == pytest.approx(r.ratio, rel=1e-6, abs=1e-9) for x in found), r.id


def test_moment_on_a_line_of_bolts():
    """H away from the middle of the connection: N_e = N ± n M y/Σy²."""
    j = joint(plate(), top_edge=4 * IN, bottom_edge=12 * IN)
    r = run(j, forces(0, 10))
    # plate from −10 to 2 in, middle at −4: M = 10·4; n y/Σy² = 4·4.5/45 = 0.4
    edge = r["gusset_column_block_shear_axial"]
    assert edge.demand / KIP == pytest.approx(10 + 0.4 * 40)


def test_welded_edge_by_hand():
    r = run(joint(), forces(45, 10))["column_weld"]
    fa, fb, fv = 10 / 16, 4 * 40 / 16**2, 45 / 16
    peak = math.hypot(fa + fb, fv)
    avg = (math.hypot(fa - fb, fv) + peak) / 2
    assert r.demand / KIP * IN == pytest.approx(max(peak, 1.25 * avg), rel=1e-4)


def test_end_plate_by_hand():
    j = joint(END)
    r = run(j, forces(45, 40))
    # without moment on the bolts when H is on the middle of the edge
    mid = joint(END, top_edge=8 * IN, bottom_edge=8 * IN)
    t = run(mid, forces(45, 40))
    assert t["plate_bolt_shear"].demand / KIP == pytest.approx(4.5)
    assert t["plate_bolt_tension"].demand / KIP == pytest.approx(4, rel=0.02)
    assert r["plate_bolt_tension"].demand > t["plate_bolt_tension"].demand
    assert {"plate_prying", "column_flange_prying", "plate_block_shear",
            "column_web_yielding"} <= set(r)
    web = run(joint(END, support="web"), forces(45, 40))
    assert "column_web_yield_line" in web
    assert "column_flange_prying" not in web
    backed = run(joint(END, support="web", web_backed=True), forces(45, 40))
    assert "column_web_yield_line" not in backed


def test_members_and_gusset_are_checked():
    r = run(joint(), forces(45))
    assert {"left.whitmore_yield", "middle.member_yield", "left_middle.gusset_middle"} <= set(r)
    assert not any(k.startswith("chord") for k in r)


# --------------------------------------------------------------------------------- the rest
def test_detailing():
    good = {x.id: x for x in truss_column_detailing(joint(plate()))}
    assert good["truss_column.connection_on_edge"].status is Status.OK
    short = {x.id: x for x in truss_column_detailing(joint(plate(6)))}
    assert short["truss_column.connection_on_edge"].status is Status.NG
    wide = replace(END, gage=10 * IN, width=13 * IN)
    r = {x.id: x for x in truss_column_detailing(joint(wide, support="web"))}
    assert r["truss_column.connection_width"].status is Status.NG


@pytest.mark.parametrize("side", [GussetWeld(0.25 * IN), plate(), angles(), END])
@pytest.mark.parametrize("support", ["flange", "web"])
def test_envelope_and_titles(side, support):
    j = joint(side, support=support, work_point=None)
    for method in Method:
        for r in check_truss_column_gusset_envelope(j, [
                ("A", forces(45, 10)), ("B", forces(-10, -5))], method):
            assert not math.isnan(r.ratio), r.id
            for lang in ("es", "en"):
                assert r.text_id in catalog(lang), r.text_id


@pytest.mark.parametrize("change", [
    {"connection": plate(), "setback": 0.0},
    {"connection": GussetWeld(6.0), "setback": 10.0},
    {"connection": END, "setback": 0.0},
    {"support": "side"},
])
def test_wrong_data(change):
    with pytest.raises(ValueError):
        joint(**change)


def test_end_plate_needs_two_rows():
    with pytest.raises(ValueError):
        replace(END, rows=1)
