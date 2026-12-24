# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Support joint of a truss on a seat (kips and inches).

No complete published example with AISC 360-22 was read: statics, comparison with the checks
of the base plates, anchors and beams over columns, and calculations by hand.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    AngleWelds,
    BraceKind,
    Gusset,
    section_of,
)
from openconex.connections.column_on_beam.support import BasePlate, ColumnSection, ColumnWeld
from openconex.connections.truss.gusset_joint import (
    AngleChord,
    GussetJoint,
    HSSChord,
    JointMember,
    TeeChord,
    chord_right,
)
from openconex.connections.truss.seat import (
    SeatBeam,
    SeatBolts,
    SeatColumn,
    SeatConcrete,
    SeatForces,
    SeatPlate,
    SeatStiffeners,
    Slide,
    TrussSeat,
    check_truss_seat,
    check_truss_seat_envelope,
    seat_joint_forces,
    seat_reaction,
    truss_seat_detailing,
)
from openconex.core.checks import Status
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSShape, IShape
from openconex.core.shapes import aisc_shapes
from openconex.i18n import catalog
from openconex.kernel import anchors, local
from openconex.kernel.anchors import Edges

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
G50 = "ASTM A572 Gr. 50"
BOLT = BoltSpec(diameter=0.75 * IN)
ROD = BoltSpec(diameter=0.75 * IN, grade="ASTM F1554 Gr. 36")
L4 = section_of("L4X3X3/8", BraceKind.DOUBLE_ANGLE)
S40, C40 = math.sin(math.radians(40)), math.cos(math.radians(40))


def w(label):
    p = aisc_shapes().get(label).properties
    return IShape(name=label, d=p["d"], bf=p["bf"], tf=p["tf"], tw=p["tw"], k_des=p["kdes"])


def diagonal(angle=40, tip=12):
    return JointMember("", angle, L4, Gusset(0.375 * IN, 0, 0, edge=1.5 * IN, side=1.0 * IN),
                       tip * IN, grade="ASTM A36", weld=0.25 * IN,
                       fillets=AngleWelds(6 * IN, 6 * IN))


ANGLES = AngleChord("L4X4X3/8", G50, weld=0.25 * IN, heel_length=10 * IN)
TUBE = HSSChord(HSSShape(name="", d=6 * IN, width=6 * IN, t=0.349 * IN), 0.25 * IN)
BEAM = SeatBeam(w("W12X40"), parallel=True)
COLUMN = SeatColumn(ColumnSection(w("W8X31")), BasePlate(10 * IN, 10 * IN, 0.5 * IN, 345, 448),
                    ColumnWeld("fillet", 0.25 * IN))
CONCRETE = SeatConcrete(4 * KSI, 2.0, 8 * IN, Edges(6 * IN, 6 * IN, 6 * IN, None), 18 * IN)
PLATE = SeatPlate(0.5 * IN, 9.5 * IN, 0.25 * IN)


def seat(support=BEAM, chord=ANGLES, plate=PLATE, bolts=None, left=6.0, **kw):
    joint = GussetJoint(chord, 16 * IN, left * IN, right=diagonal())
    bolts = bolts or SeatBolts(ROD if isinstance(support, SeatConcrete) else BOLT, 5.5 * IN)
    kw = {"end": 6 * IN, "offset": -3 * IN} | kw
    return TrussSeat(joint, 6 * IN, support, plate=plate, bolts=bolts, **kw)


def forces(R=45.0, H=0.0):
    """The diagonal that gives the reaction R, and the chord that leaves H."""
    P = R / S40
    return SeatForces(right=-P * KIP, chord=(P * C40 - H) * KIP)


def run(s, f, method=Method.LRFD):
    return {r.id.split(".", 1)[1]: r for r in check_truss_seat(s, f, method)}


# ----------------------------------------------------------------------------------- statics
def test_reaction_and_its_moment():
    r = seat_reaction(seat(), forces(45))
    assert r.R / KIP == pytest.approx(45)
    assert r.H == pytest.approx(0, abs=1e-6)
    # 45 kips at 3 in from the node, all in the chord and pressing its top
    assert r.M / KIP / IN == pytest.approx(135)
    r = seat_reaction(seat(offset=0.0, end=3 * IN), forces(45, 10))
    assert r.H / KIP == pytest.approx(10)
    # the seat is 1.13 + 0.5 in below the axis
    y = ANGLES.centroid / IN
    assert abs(r.M) / KIP / IN == pytest.approx(10 * (y + 0.5))


def test_moment_of_the_example_uses_up_the_chord():
    """0.9 F_y S = 0.9 (50) (8.64)/(4 − 1.13) = 135 kip-in without the axial force."""
    r = run(seat(), forces(45))["chord_right.chord_section"]
    assert r.status is Status.NG
    mr = next(x.value for x in r.steps if x.symbol == "M_r") / KIP / IN
    assert mr == pytest.approx(135, rel=1e-3)
    centred = run(seat(offset=0.0, end=3 * IN), forces(45))["chord_right.chord_section"]
    assert centred.status is Status.OK


def test_the_joint_is_in_equilibrium():
    s, f = seat(), forces(45, 6)
    g = seat_joint_forces(s, f)
    right = chord_right(s.joint, g)
    assert right.N == pytest.approx(f.chord)
    assert right.V == pytest.approx(0, abs=1e-6)


def test_members_can_take_a_part_of_the_moment():
    s = seat(member_shares={"right": 0.4})
    r = run(s, forces(45))
    mr = next(x.value for x in r["chord_right.chord_section"].steps if x.symbol == "M_r")
    assert mr / KIP / IN == pytest.approx(0.6 * 135, rel=1e-3)
    mr = next(x.value for x in r["right.member_bending"].steps if x.symbol == "M_r")
    assert mr / KIP / IN == pytest.approx(0.4 * 135, rel=1e-3)


# ----------------------------------------------------------------------------- over the seat
def test_vertical_legs_over_the_seat_by_hand():
    r = run(seat(), forces(45))
    k = aisc_shapes().get("L4X4X3/8").properties["kdes"]
    # the seat centre is 3 in from the end of the chord: closer than its depth
    rn = 2 * 50 * KSI * 0.375 * IN * (2.5 * k + 6 * IN)
    assert r["web_yielding"].capacity == pytest.approx(rn)
    # and farther than half of it
    rn = 2 * 0.8 * (0.375 * IN) ** 2 * (1 + 3 * 6 / 4) * math.sqrt(29000 * 50) * KSI
    assert r["web_crippling"].capacity == pytest.approx(0.75 * rn, rel=1e-3)


def test_same_webs_as_a_beam():
    """A WT chord over the seat has the strengths of a W with its web and flange."""
    p = aisc_shapes().get("WT7X34").properties
    chord = TeeChord("WT7X34")
    beam = IShape(name="", d=p["d"], bf=p["bf"], tf=p["tf"], tw=p["tw"], k_des=p["kdes"])
    r = run(seat(chord=chord, plate=None, bolts=SeatBolts(BOLT, 5.5 * IN)), forces(45))
    for key, check in (("web_yielding", local.web_local_yielding),
                       ("web_crippling", local.web_local_crippling)):
        same = check(beam, 6 * IN, 45 * KIP, Method.LRFD, True)
        assert r[key].ratio == pytest.approx(same.ratio, rel=1e-6), key


def test_strip_of_the_gusset():
    r = run(seat(), forces(45))["gusset_strip"]
    width = next(x.value for x in r.steps if x.symbol == "b_e") / IN
    # 6 + 2·4 = 14 in around the seat, of which from −6 to 4 in are in the gusset
    assert width == pytest.approx(10)
    assert r.ratio < 1
    taller = replace(seat(), k=2.0)
    assert run(taller, forces(45))["gusset_strip"].ratio > r.ratio


def test_stiffeners_take_the_reaction():
    st = SeatStiffeners(0.375 * IN, 3.5 * IN, 4 * IN, 0.25 * IN)
    r = run(seat(stiffeners=st), forces(45))
    assert not r["web_yielding"].applicable
    assert not r["gusset_strip"].applicable
    # 4 lines of 4 in
    assert r["stiffener_weld"].demand / KIP * IN == pytest.approx(45 / 16)
    # §J7: 1.8 F_y on what is left of the outstanding leg beyond the vertical one
    pb = 1.8 * 36 * 2 * (3.5 - 0.375) * 0.375
    assert r["stiffener_bearing"].capacity / KIP == pytest.approx(0.75 * pb, rel=1e-3)


def test_seat_beyond_the_gusset():
    """The gusset starts 1 in to the left of the node and the seat is 3 in from it: the
    chord carries R over the 2 in between."""
    s, f = seat(left=1.0), forces(20)
    r = run(s, f)["chord_overhang"]
    assert next(x.value for x in r.steps if x.symbol == "M_r") / KIP / IN == pytest.approx(40)
    assert "chord_overhang" not in run(seat(left=6.0), f)


def test_top_chord_bearing():
    """Seat on the side of the gusset: the truss hangs, so its members pull down (+w)."""
    joint = GussetJoint(ANGLES, 16 * IN, 1 * IN, right=diagonal())
    s = TrussSeat(joint, 4 * IN, BEAM, end=6 * IN, offset=-3.5 * IN, plate=SeatPlate(
        0.5 * IN, 7 * IN, 0.25 * IN), bolts=SeatBolts(BOLT, 4.5 * IN), gusset_side=True)
    P = 30 / S40
    f = SeatForces(right=P * KIP, chord=-P * C40 * KIP)
    r = seat_reaction(s, f)
    assert r.R / KIP == pytest.approx(30)
    # in compression on the face opposite to the gusset: it sags away from the support
    assert r.M / KIP / IN == pytest.approx(-30 * 3.5)
    checks = run(s, f)
    stub = checks["chord_overhang"]
    assert next(x.value for x in stub.steps if x.symbol == "M_r") / KIP / IN == pytest.approx(
        30 * 2.5)
    assert checks["chord_overhang_shear"].demand / KIP == pytest.approx(30)
    assert "gusset_strip" not in checks


# ------------------------------------------------------------------------- bolts and support
def test_uplift_and_shear():
    r = run(seat(), forces(-12, 8))
    assert not r["web_yielding"].applicable
    assert r["bolt_shear"].demand / KIP == pytest.approx(4)
    assert r["bolt_tension"].demand / KIP == pytest.approx(6)
    assert r["uplift_bending"].demand / KIP == pytest.approx(6)
    assert r["beam_flange_prying"].applicable
    f = math.hypot(12, 8) / 12
    assert r["plate_weld"].demand / KIP * IN == pytest.approx(f)


def test_beam_below():
    r = run(seat(), forces(45))
    same = local.web_local_yielding(w("W12X40"), 6 * IN, 45 * KIP, Method.LRFD)
    assert r["beam_web_yielding"].ratio == pytest.approx(same.ratio)
    across = run(seat(SeatBeam(w("W12X40"))), forces(45))["beam_web_yielding"]
    # 2 (3/16 + 3/8) + 5 (3/8 + 1/2) in of the beam
    lb = 2 * (0.375 / 2 + 0.375) + 5 * 0.875
    same = local.web_local_yielding(w("W12X40"), lb * IN, 45 * KIP, Method.LRFD)
    assert across.ratio == pytest.approx(same.ratio)
    backed = run(seat(SeatBeam(w("W12X40"), stiffened=True)), forces(45))
    assert not backed["beam_web_yielding"].applicable


def test_column_below():
    r = run(seat(COLUMN), forces(45))
    c = r["column_wall_yielding"]
    # the strip covers the whole column: each flange of the W8X31 takes its part of the area
    c8 = w("W8X31")
    area = 2 * c8.bf * c8.tf + (c8.d - 2 * c8.tf) * c8.tw
    assert c.demand / KIP == pytest.approx(45 * c8.bf * c8.tf / area, rel=1e-6)
    strip = next(x.value for x in c.steps if x.symbol == "w") / IN
    assert strip == pytest.approx(min(2 * (0.375 / 2 + 0.375) + 5 * 0.875 + 5 * 0.5, 8.0),
                                  rel=1e-3)
    up = run(seat(COLUMN), forces(-12))
    assert not up["column_wall_yielding"].applicable
    assert up["cap_prying"].demand / KIP == pytest.approx(6)
    tube = SeatColumn(ColumnSection(HSSShape(name="", d=8 * IN, width=8 * IN, t=0.233 * IN)),
                      COLUMN.cap, COLUMN.weld)
    assert "column_wall_crippling" in run(seat(tube), forces(45))


def test_concrete_by_hand():
    r = run(seat(CONCRETE), forces(45))
    # 0.65 (0.85) (4) √2 (6)(9.5) = 178 kips
    cap = 0.65 * 0.85 * 4 * math.sqrt(2) * 57
    assert r["concrete_bearing"].capacity / KIP == pytest.approx(cap, rel=1e-6)
    k = aisc_shapes().get("L4X4X3/8").properties["kdes"] / IN
    n = 9.5 / 2 - 0.375 / 2 - k
    m = 45 / 57 * n**2 / 2
    assert r["legs_bending"].demand / KIP == pytest.approx(m, rel=1e-6)
    mn = 0.9 * (50 * 0.375**2 + 36 * 0.5**2) / 4
    assert r["legs_bending"].capacity / KIP == pytest.approx(mn, rel=1e-3)


def test_anchors_are_those_of_the_kernel():
    r = run(seat(CONCRETE), forces(-6, 3))
    g = ROD.material
    same = anchors.breakout_tension(8 * IN, 4 * KSI, 6 * KIP, Method.LRFD, 5.5 * IN, 0.0,
                                    CONCRETE.edges, anchors=2)
    assert r["anchor_concrete_breakout_tension"].ratio == pytest.approx(same.ratio)
    same = anchors.steel_tension(0.75 * IN, g.Fu, g.Fy, 3 * KIP, Method.LRFD)
    assert r["anchor_steel_tension"].ratio == pytest.approx(same.ratio)
    assert r["anchor_interaction"].applicable
    asd = run(seat(CONCRETE), forces(-6, 3), Method.ASD)
    assert not asd["anchors_lrfd_only"].applicable


def test_loaded_anchors_do_not_pass_with_asd_alone():
    """ACI 318-19 has no ASD strength: without LRFD combinations nothing checks the anchors."""
    def note(method, *cases):
        found = check_truss_seat_envelope(seat(CONCRETE), cases, method)
        return next((c for c in found if c.id == "truss_seat.anchors_lrfd_only"), None)

    pressed, pushed, lifted = forces(45, 0), forces(45, 5), forces(-6, 3)
    for cases in ([("U", lifted)], [("U", pushed)], [("D", pressed), ("U", lifted)]):
        got = note(Method.ASD, *cases)
        assert got.status is Status.NG and got.combo == "U"
    assert note(Method.ASD, ("D", pressed)).status is Status.NOT_APPLICABLE
    assert note(Method.LRFD, ("U", lifted)) is None


def test_sliding_seat():
    free = Slide(slot=2 * IN, movement=0.5 * IN, friction=0.2)
    s = seat(slide=free)
    r = run(s, forces(45, 5))
    assert r["slide_friction"].ratio == pytest.approx(5 / 9)
    assert not r["bolt_shear"].applicable
    # the friction adds to the moment of the reaction
    y = ANGLES.centroid / IN
    assert abs(seat_reaction(s, forces(45)).M) / KIP / IN == pytest.approx(
        135 + 9 * (y + 0.5))
    assert run(s, forces(45, 12))["slide_friction"].status is Status.NG
    assert run(s, forces(-5, 2))["slide_friction"].status is Status.NG
    room = {x.id: x for x in truss_seat_detailing(s)}["truss_seat.slot_length"]
    # (2 − 3/4)/2 = 5/8 in for 1/2 in
    assert room.ratio == pytest.approx(0.8)


def test_seat_without_bolts():
    s = replace(seat(slide=Slide(50, 5)), bolts=None)
    assert run(s, forces(-5))["not_held"].status is Status.NG
    assert not run(s, forces(45))["not_held"].applicable


# --------------------------------------------------------------------------------- the rest
def test_detailing():
    good = {x.id: x for x in truss_seat_detailing(seat())}
    assert good["truss_seat.support_bolt_clearance"].status is Status.OK
    crossed = {x.id: x for x in truss_seat_detailing(seat(SeatBeam(w("W12X40"))))}
    # one row of bolts over the web of a beam across the truss
    assert crossed["truss_seat.support_bolt_clearance"].status is Status.NG
    near = seat(replace(CONCRETE, edges=Edges(bottom=3 * IN)))
    assert {x.id: x for x in truss_seat_detailing(near)}[
        "truss_seat.anchor_edge"].status is Status.NG


def test_envelope_and_titles():
    st = SeatStiffeners(0.375 * IN, 3.5 * IN, 4 * IN, 0.25 * IN)
    two = SeatBolts(BOLT, 5.5 * IN, 2, 3 * IN)
    wide = SeatPlate(0.75 * IN, 12 * IN, 0.25 * IN)
    seats = [
        seat(member_shares={"right": 0.3}), seat(stiffeners=st), seat(COLUMN), seat(CONCRETE),
        seat(chord=TUBE, plate=wide, bolts=SeatBolts(BOLT, 9 * IN)),
        seat(SeatBeam(w("W14X90")), bolts=replace(two, spacing=3.5 * IN)),
        seat(chord=TeeChord("WT7X34"), slide=Slide(50, 5)),
        replace(seat(slide=Slide(50, 5)), bolts=None),
        TrussSeat(GussetJoint(TUBE, 16 * IN, 0.0, right=diagonal()), 5 * IN, COLUMN, 6 * IN,
                  -3 * IN, wide, SeatBolts(BOLT, 9 * IN), gusset_side=True),
    ]
    cases = [("A", forces(30, 3)), ("B", forces(-8, -3))]
    for s in seats:
        for method in Method:
            for r in check_truss_seat_envelope(s, cases, method):
                assert not math.isnan(r.ratio), r.id
                for lang in ("es", "en"):
                    assert r.text_id in catalog(lang), r.text_id


@pytest.mark.parametrize("change", [
    {"plate": None, "chord": TUBE},
    {"offset": -6 * IN},
    {"gusset_side": True},
    {"member_shares": {"left": 0.5}},
    {"member_shares": {"right": 1.5}},
    {"slide": Slide(5, 1)},
    {"support": SeatConcrete(27.6)},
])
def test_wrong_data(change):
    with pytest.raises(ValueError):
        seat(**change)
