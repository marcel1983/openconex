# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""HSS splices with stiffeners (ribs) on the flanges and on the butt plate.

No published example covers a stiffened HSS flange (DG24 2nd ed. §7.3 and CIDECT DG1
§8.1 are for unstiffened plates). The tests check that the stiffened method is used
only with stiffeners (the DG24 examples are unchanged, see ``test_hss.py``), that the
panel of each bolt follows the layout, that the stiffener rules are the Design Guide 39
ones validated in ``tests/kernel/test_stiffener_dg39.py``, and that stiffeners never
make a plate weaker. CalculiX confirms the panel strength in OpenFEMConex.
"""

import dataclasses
import math

import pytest

from openconex.connections.splice.hss import (
    ButtPlateJoint,
    HSSForces,
    HSSSplice,
    HSSSpliceKind,
    SplicePlate,
    SpliceStiffeners,
    TubeWeld,
    check_hss_splice,
    detailing_checks,
    stiffener_layout,
)
from openconex.core.loads import Method
from openconex.core.model import HSSKind

from .test_hss import A572, IN, KIP, KSI, by_id, ex73, ex74, tube

RIBS = SpliceStiffeners(thickness=0.375 * IN, Fy=50 * KSI, FEXX=70 * KSI,
                        plate_weld=0.3125 * IN, member_weld=0.25 * IN)


def stiffened(s, **kw):
    fl = dataclasses.replace(s.flange, stiffeners=dataclasses.replace(RIBS, **kw))
    return dataclasses.replace(s, flange=fl)


def test_round_flange_one_stiffener_between_each_pair_of_bolts():
    s = stiffened(ex73())
    ribs = stiffener_layout(s)
    assert len(ribs) == 12  # six per tube
    a = [r for r in ribs if r.side == "a"]
    # midway between bolts (the bolts are at 30°, 90°, ...)
    assert sorted(round(math.degrees(math.atan2(r.z, r.y))) % 360 for r in a) == \
        [0, 60, 120, 180, 240, 300]
    assert a[0].height == pytest.approx(3 * IN)  # up to the plate edge
    assert a[0].length == pytest.approx(3 * IN / math.tan(math.radians(30)))
    assert len([r for r in stiffener_layout(stiffened(ex73(), every=2)) if r.side == "a"]) == 3


def test_round_flange_stiffened_replaces_the_dg24_plate_checks():
    plain = by_id(check_hss_splice(ex73(0.5), HSSForces(N=150 * KIP), Method.LRFD))
    ribs = by_id(check_hss_splice(stiffened(ex73(0.5)), HSSForces(N=150 * KIP), Method.LRFD))
    assert "round_plate_a" in plain and "round_plate_a" not in ribs
    assert "stiffened_panel_a" in ribs and "stiffened_panel_b" in ribs
    # the 1/2 in. plate fails DG24 (t_p ≥ 0.610 in.) and passes with the stiffeners
    assert plain["round_plate_a"].ratio > 1
    assert ribs["stiffened_panel_a"].ratio < 1
    # the bolt cannot take more than its available tension without prying
    for side in ("a", "b"):
        steps = {s.symbol: s.value for s in ribs[f"stiffened_panel_{side}"].steps}
        assert ribs[f"stiffened_panel_{side}"].capacity <= steps["T_c"] + 1e-6
    for key in ("thickness", "slenderness", "length", "wall_shear", "weld_plate",
                "weld_member"):
        assert f"stiffener_{key}_a" in ribs and f"stiffener_{key}_b" in ribs


def test_panel_capacity_never_below_the_tee_stub_of_the_same_plate():
    """Stiffeners only add yield lines: the available bolt tension of a stiffened
    four-sided flange is at least the Q T_c of DG24 without them."""
    f = HSSForces(N=164 * KIP)
    plain = by_id(check_hss_splice(ex74(), f, Method.LRFD))
    ribs = by_id(check_hss_splice(stiffened(ex74(), walls=True), f, Method.LRFD))
    assert ribs["stiffened_panel_a"].capacity >= plain["prying_a"].capacity
    assert "prying_a" not in ribs and "tributary_a" not in ribs


def test_rectangular_layouts():
    s = ex74()
    between = [r for r in stiffener_layout(stiffened(s)) if r.side == "a"]
    walls = [r for r in stiffener_layout(stiffened(s, between=False, walls=True))
             if r.side == "a"]
    both = [r for r in stiffener_layout(stiffened(s, walls=True)) if r.side == "a"]
    assert len(between) == 4  # one between the two bolts of each face
    assert len(walls) == 8  # in line with the walls, two per face
    assert len(both) == 12
    # in line with the side walls: at the wall centre line, pointing out of the face
    r = next(r for r in walls if r.uz == 1)
    assert abs(r.y) == pytest.approx((6 - 0.349) / 2 * IN)
    assert r.z == pytest.approx(3 * IN)


def test_two_sided_flange_with_wall_stiffeners():
    t = tube("HSS8x4x1/2", HSSKind.RECTANGULAR, 8, 0.465, width=4)
    plate = SplicePlate(0.75 * IN, *A572)
    weld = TubeWeld(5 / 16 * IN, 70 * KSI)
    from openconex.connections.splice.hss import FlangeJoint
    from openconex.core.model import BoltSpec
    fl = FlangeJoint(bolt=BoltSpec(diameter=0.75 * IN, grade="ASTM F3125 Gr. A325"),
                     b=1.5 * IN, width=6 * IN, depth=14 * IN, plate_a=plate, plate_b=plate,
                     weld_a=weld, weld_b=weld, rows_y=2, pitch_y=3 * IN,
                     stiffeners=dataclasses.replace(RIBS, between=False, walls=True))
    s = HSSSplice(HSSSpliceKind.FLANGE_TWO_SIDES, t, t, flange=fl)
    r = by_id(check_hss_splice(s, HSSForces(N=100 * KIP, My=200 * KIP * IN), Method.LRFD))
    steps = {st.symbol: st.expression for st in r["stiffened_panel_a"].steps}
    assert steps["c_1"] == "rib" or steps["c_2"] == "rib"
    assert r["stiffened_panel_a"].ratio > 0


def test_nut_clearance_to_the_stiffener():
    tight = stiffened(ex74(), walls=True, thickness=1.5 * IN)
    d = by_id(detailing_checks(tight))
    assert d["stiffener_nut_clearance_a"].ratio > 1
    assert by_id(detailing_checks(stiffened(ex74())))["stiffener_nut_clearance_a"].ratio < 1


def test_asd_is_consistent():
    s = stiffened(ex73(0.5))
    lr = by_id(check_hss_splice(s, HSSForces(N=150 * KIP), Method.LRFD))
    asd = by_id(check_hss_splice(s, HSSForces(N=100 * KIP), Method.ASD))
    assert asd["stiffened_panel_a"].ratio == pytest.approx(lr["stiffened_panel_a"].ratio,
                                                           rel=0.1)


# -- butt plate ----------------------------------------------------------------------------
def butt(stiffeners=None):
    small = tube("HSS6x6x3/8", HSSKind.SQUARE, 6, 0.349)
    large = tube("HSS10x10x1/2", HSSKind.SQUARE, 10, 0.465)
    w = TubeWeld(5 / 16 * IN, 70 * KSI)
    bp = ButtPlateJoint(plate=SplicePlate(0.75 * IN, *A572), width=11 * IN, depth=11 * IN,
                        weld_a=w, weld_b=w, stiffeners=stiffeners)
    return HSSSplice(HSSSpliceKind.BUTT_PLATE, large, small, butt=bp)


def test_butt_plate_stiffeners_raise_the_plate_strength():
    f = HSSForces(N=-200 * KIP)
    plain = by_id(check_hss_splice(butt(), f, Method.LRFD))
    ribs = by_id(check_hss_splice(butt(dataclasses.replace(RIBS, count=2)), f, Method.LRFD))
    assert ribs["butt_plate_flexure"].capacity > plain["butt_plate_flexure"].capacity
    assert ribs["butt_plate_flexure"].demand == pytest.approx(
        plain["butt_plate_flexure"].demand)
    # the stiffeners stand on the smaller tube (tube B here) and reach the larger wall
    layout = stiffener_layout(butt(dataclasses.replace(RIBS, count=2)))
    assert {r.side for r in layout} == {"b"} and len(layout) == 8
    assert layout[0].height == pytest.approx(2 * IN)
    assert "stiffener_thickness_b" in ribs and "stiffener_thickness_a" not in ribs


def test_no_stiffeners_no_change():
    f = HSSForces(N=150 * KIP)
    assert [r.id for r in check_hss_splice(ex73(), f, Method.LRFD)] == \
        [r.id for r in check_hss_splice(dataclasses.replace(ex73()), f, Method.LRFD)]
    assert stiffener_layout(ex73()) == []
