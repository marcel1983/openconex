# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Braces at a rectangular HSS column (kips and inches).

The wall is compared with AISC Design Guide 24, 2nd ed., Example 8.1 (numeric values only);
the interface forces, the shared force of a gusset through the tube and the common yield
lines, with hand calculations.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import Brace, BraceKind, Gusset, section_of
from openconex.connections.bracing.corner import (
    BeamColumnBrace,
    BracingForces,
    GussetSide,
    GussetWeld,
    check_bracing,
    detailing_checks,
    interface_forces,
    joint_forces,
)
from openconex.connections.bracing.hss_corner import axial_group_check, hss_wall
from openconex.connections.bracing.hss_wall import gusset_on_wall
from openconex.connections.bracing.seismic import (
    BracedFrame,
    SeismicFrame,
    check_seismic_bracing,
)
from openconex.connections.shear.check import ShearConnection, ShearType
from openconex.connections.shear.single_plate import SinglePlate
from openconex.core.loads import Method
from openconex.core.materials import STEELS
from openconex.core.model import BoltSpec, HSSKind, HSSShape, IShape
from openconex.core.shapes import aisc_shapes

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
METHODS = [(Method.LRFD, 0), (Method.ASD, 1)]
COLUMN = HSSShape(name="HSS10X10X1/2", d=10 * IN, width=10 * IN, t=0.465 * IN)
A1085 = STEELS["ASTM A1085"]


def wide(label):
    p = aisc_shapes().get(label).properties
    return IShape(name=label, d=p["d"], bf=p["bf"], tf=p["tf"], tw=p["tw"], k_des=p["kdes"])


def tab(rows=4, through=False):
    return ShearConnection(ShearType.SINGLE_PLATE, SinglePlate(
        BoltSpec(diameter=0.875 * IN), rows, 3 * IN, 3 * rows * IN, 0.375 * IN, 1.5 * IN,
        1.75 * IN, 3 * IN, 50 * KSI, 65 * KSI, 1.0, 1.0, 0.25 * IN, 1.0, 1.0,
        through=through, hss=hss_wall(COLUMN, 0.0, 0.0) if through else None))


def side(through=False, angle=45.0):
    b = Brace("", angle, section_of("HSS4X4X1/4", BraceKind.HSS),
              Gusset(0.5 * IN, 16 * IN, 14 * IN, clip=0.75 * IN), 16 * IN, weld=0.1875 * IN,
              weld_length=6 * IN)
    return GussetSide(b, 0.25 * IN, GussetWeld(0.25 * IN, through))


def joint(through=False, **change):
    args = dict(beam=wide("W18X50"), column=COLUMN, beam_column=tab(through=through),
                upper=side(through), support="hss", beam_setback=0.5 * IN)
    return BeamColumnBrace(**{**args, **change})


def by_id(results):
    return {r.id: r for r in results}


# ------------------------------------------------------------------ Design Guide 24
@pytest.mark.parametrize(("method", "k"), METHODS)
@pytest.mark.parametrize("through", [False, True])
def test_example_8_1_the_wall(method, k, through):
    """HSS8X8X1/4 A1085 and a plate at 45°: 25.8/16.8 kip on the face, twice through it. The
    strength of the guide is along the brace: its normal component is the one checked."""
    U = (0.390, 0.429)[k]
    P = (40, 25)[k] * KIP
    n = P * math.sin(math.radians(45))
    r = gusset_on_wall(8 * IN, 0.25 * IN, A1085, 0.25 * IN, 11.3 * IN, n, n, 0.0, U, through,
                       method)
    guide = ((51.6, 33.6) if through else (25.8, 16.8))[k]
    assert r["plastification"].capacity / KIP == pytest.approx(
        guide * math.sin(math.radians(45)), rel=0.01)
    assert r["plastification"].status.value == ("ok" if through else "ng")


def test_example_8_1_utilization():
    col = HSSShape(name="HSS8X8X1/4", d=8 * IN, width=8 * IN, t=0.25 * IN,
                   grade="ASTM A1085")
    r = by_id(check_bracing(joint(column=col), BracingForces(upper=40 * KIP,
                                                           column_axial=148 * KIP)))
    qf = {s.symbol: s.value for s in r["bracing.upper.column_wall_plastification"].steps}["Q_f"]
    assert qf == pytest.approx(0.837, rel=0.01)  # the area here has square corners


# ------------------------------------------------------------------ forces
def test_the_uniform_forces_start_at_the_face_of_the_tube():
    j = joint()
    assert j.ec == 5 * IN
    P, th = 60 * KIP, math.radians(45)
    f = BracingForces(upper=P, R_beam=20 * KIP, N_beam=-10 * KIP)
    jf = joint_forces(j, f)
    u = jf.interfaces["upper"]
    assert u["Hb"] + u["Hc"] == pytest.approx(P * math.sin(th))
    assert u["Vb"] + u["Vc"] == pytest.approx(P * math.cos(th))
    assert jf.V == pytest.approx(20 * KIP - u["Vb"])
    assert jf.T == pytest.approx(-10 * KIP + u["Hb"])


def test_a_gusset_through_the_tube_shares_the_normal_force():
    f = BracingForces(upper=60 * KIP)
    face, through = (by_id(check_bracing(joint(t), f)) for t in (False, True))
    key = "bracing.upper.column_wall_{}".format
    assert through[key("plastification")].ratio == pytest.approx(
        face[key("plastification")].ratio / 2)
    assert through[key("plastification_ip")].ratio == pytest.approx(
        face[key("plastification_ip")].ratio)
    assert through[key("shear")].ratio < face[key("shear")].ratio
    assert through["bracing.upper.column_weld"].ratio < face["bracing.upper.column_weld"].ratio
    assert face[key("face")].ratio == pytest.approx(
        face[key("plastification")].ratio + face[key("plastification_ip")].ratio)
    assert "bracing.beam_column.single_plate.through_weld" in through
    assert "bracing.beam_column.single_plate.hss_wall_punching" in face


def test_the_wall_shear_by_hand():
    j = joint()
    f = BracingForces(upper=60 * KIP)
    u = interface_forces(j, "upper").scaled(f.upper)
    L = (14 - 0.75) * IN
    peak = math.hypot(abs(u["Hc"]) / L + 4 * abs(u["Mc"]) / L**2, u["Vc"] / L)
    m = COLUMN.material
    strength = 1.2 * COLUMN.t * min(m.Fy, 0.75 * m.Fu)
    r = by_id(check_bracing(j, f))["bracing.upper.column_wall_shear"]
    assert r.demand == pytest.approx(peak, rel=1e-6)
    assert r.capacity == pytest.approx(strength, rel=1e-6)


@pytest.mark.parametrize(("method", "omega"), [(Method.LRFD, 0.9), (Method.ASD, 1 / 1.67)])
def test_side_walls_in_shear(method, omega):
    f = BracingForces(upper=60 * KIP, column_shear=15 * KIP, column_axial=100 * KIP)
    r = by_id(check_bracing(joint(), f, method))["bracing.column_web_shear"]
    hc = abs(interface_forces(joint(), "upper").Hc) * f.upper
    t = COLUMN.t
    assert r.demand == pytest.approx(hc + f.column_shear)
    assert r.capacity == pytest.approx(
        omega * 0.6 * COLUMN.material.Fy * 2 * t * (COLUMN.d - 3 * t))


# ------------------------------------------------------------------ plates that act together
def test_common_yield_lines():
    wall = hss_wall(COLUMN, 0.0, 0.0)
    a, b = (0.0, 200.0, 10.0, 50e3), (250.0, 500.0, 12.0, 30e3)
    r = axial_group_check(wall, [a, b], Method.LRFD)
    beta, eta = 10 / wall.B, 500 / wall.B
    assert r.demand == pytest.approx(80e3)
    assert r.capacity == pytest.approx(
        wall.Fy * wall.t**2 * (2 * eta / (1 - beta) + 4 / math.sqrt(1 - beta)))
    # plates that push and pull do not share a mechanism
    assert axial_group_check(wall, [a, (*b[:3], -30e3)], Method.LRFD) is None


def test_the_group_includes_the_plate_of_the_beam():
    # the beam and the gusset push the tube together
    r = by_id(check_bracing(joint(), BracingForces(upper=-60 * KIP, N_beam=-20 * KIP)))
    jf = joint_forces(joint(), BracingForces(upper=-60 * KIP, N_beam=-20 * KIP))
    assert jf.T < 0 and jf.interfaces["upper"]["Hc"] < 0
    assert r["bracing.column_wall_group"].demand == pytest.approx(
        -jf.T - jf.interfaces["upper"]["Hc"])
    pull = by_id(check_bracing(joint(), BracingForces(upper=60 * KIP, N_beam=-90 * KIP)))
    assert "bracing.column_wall_group" not in pull


# ------------------------------------------------------------------ detailing and limits
def test_limits_of_the_wall():
    r = by_id(detailing_checks(joint(column_end=20 * IN)))
    pre = "bracing.upper.column_"
    assert r[pre + "flat_width"].capacity == pytest.approx(10 * IN - 3 * COLUMN.t)
    assert r[pre + "end_distance"].capacity == pytest.approx(6 * IN)
    assert r[pre + "end_distance"].demand == pytest.approx(10 * IN * math.sqrt(0.95))
    assert r[pre + "end_distance"].status.value == "ng"
    assert r[pre + "material"].status.value == "ok"
    assert r[pre + "material"].ratio == 0.0  # a condition: it must not govern the joint
    thin = replace(joint(), column=COLUMN.model_copy(update={"t": 0.174 * IN}))
    assert by_id(detailing_checks(thin))[pre + "wall_slenderness"].status.value == "ng"
    assert pre + "end_distance" not in by_id(detailing_checks(joint()))


def test_impossible_joints_are_rejected():
    j = joint()
    round_column = HSSShape(name="r", kind=HSSKind.ROUND, d=250.0, t=10.0,
                            grade="ASTM A500 Gr. C (round)")
    for change, message in [
        ({"support": "flange"}, "support='hss'"),
        ({"column": wide("W14X90")}, "support='hss'"),
        ({"column": round_column}, "square or rectangular"),
        ({"column_near_end": True}, "column_end"),
        ({"beam_column": ShearConnection(ShearType.EXTENDED_SINGLE_PLATE,
                                         _extended())}, "single plate"),
        ({"upper": replace(side(), column=None)}, "welded to the column"),
    ]:
        with pytest.raises(ValueError, match=message):
            replace(j, **change)
    with pytest.raises(ValueError, match="only a gusset at an HSS"):
        BeamColumnBrace(wide("W18X50"), wide("W14X90"), tab(), side(True))


def _extended():
    from openconex.connections.shear.extended_single_plate import ExtendedSinglePlate

    return ExtendedSinglePlate(BoltSpec(diameter=0.875 * IN), 4, 3 * IN, 12 * IN, 0.5 * IN,
                               1.5 * IN, 1.75 * IN, 9 * IN, 50 * KSI, 65 * KSI, 1.0, 1.0,
                               0.3125 * IN, 1.0, 1.0)


def test_only_ordinary_frames():
    f = BracingForces(upper=60 * KIP)
    frame = SeismicFrame(BracedFrame.OCBF)
    assert "bracing.upper.column_wall_face" in by_id(check_seismic_bracing(joint(), frame, f))
    with pytest.raises(ValueError, match="SCBF"):
        check_seismic_bracing(joint(), SeismicFrame(BracedFrame.SCBF), f)
