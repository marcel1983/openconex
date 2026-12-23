# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss joints with a gusset plate (kips and inches).

No complete published example of an intermediate joint with AISC 360-22 was found, so each
part is checked on its own:

* AISC Design Guide 29 (2014), Example 5.9: gusset with two HSS8x8x1/2 at 45°, its edge, the
  section between the braces and its free edge;
* AISC Design Guide 24, 2nd ed., Example 8.1: longitudinal plate on the face of an
  HSS8x8x1/4, on the face and through the tube;
* AISC Design Guide 24, 2nd ed., Example 7.2: slotted round HSS end;
* statics, and calculations by hand for the rest.
"""

import math
from dataclasses import replace
from pathlib import Path

import pytest

from openconex.connections.bracing.brace import (
    AngleWelds,
    Brace,
    BraceBolts,
    BraceKind,
    Gusset,
    joint_of,
    net_area,
    section_of,
    whitmore,
)
from openconex.connections.truss.gusset_joint import (
    AngleChord,
    ChordForces,
    GussetJoint,
    GussetJointForces,
    HSSChord,
    JointMember,
    TeeChord,
    check_gusset_joint,
    check_gusset_joint_envelope,
    chord_right,
    edge_forces,
    gusset_joint_detailing,
    node_moment,
    placed_members,
    section_forces,
)
from openconex.core.checks import Status
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSKind, HSSShape, Threads
from openconex.i18n import catalog

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
LRFD, ASD = Method.LRFD, Method.ASD
BOLT = BoltSpec(diameter=0.75 * IN, threads=Threads.INCLUDED)
A36 = "ASTM A36"
HSS4 = section_of("HSS4X4X1/4", BraceKind.HSS)
L4 = section_of("L4X3X3/8", BraceKind.DOUBLE_ANGLE)


def plate(t, side=1.0, **kw):
    return Gusset(t * IN, 0, 0, edge=1.5 * IN, side=side * IN, **kw)


def tube(angle, t=0.375, tip=10, length=5, section=HSS4, **kw):
    return JointMember("", angle, section, plate(t), tip * IN, weld=0.1875 * IN,
                       weld_length=length * IN, **kw)


def welded(angle, t=0.375, tip=9, heel=4, toe=6, end=False, section=L4, **kw):
    return JointMember("", angle, section, plate(t), tip * IN, grade=A36, weld=0.25 * IN,
                       fillets=AngleWelds(heel * IN, toe * IN, end), **kw)


def bolted(angle, t=0.375, tip=8, gage=2.5, section=L4, **kw):
    return JointMember("", angle, section, plate(t), tip * IN, grade=A36,
                       bolts=BraceBolts(BOLT, 3, 1, 3 * IN, 0, gage * IN, 1.5 * IN), **kw)


def box(t=0.233, grade=None, H=8, B=8):
    return HSSShape(name="", d=H * IN, width=B * IN, t=t * IN,
                    **({"grade": grade} if grade else {}))


def joint(chord=None, half=8.0, **members):
    chord = chord or HSSChord(box(), 0.1875 * IN)
    return GussetJoint(chord, half * IN, half * IN, **members)


def forces(left=0.0, middle=0.0, right=0.0, chord=0.0, **kw):
    return GussetJointForces(left * KIP, middle * KIP, right * KIP, ChordForces(chord * KIP), **kw)


def run(j, f, method=LRFD):
    return {r.id.removeprefix("gusset_joint."): r for r in check_gusset_joint(j, f, method, "U")}


def value(result, symbol):
    return next(s.value for s in result.steps if s.symbol == symbol)


# --------------------------------------------------------------------------- DG29 5.9
def dg29(t=0.75):
    """The gusset of the chevron example on a chord with the node 13.65 in. away."""
    section = section_of("HSS8X8X1/2", BraceKind.HSS)
    poly = tuple((u * IN, w * IN) for u, w in
                 ((-32, 0), (32, 0), (32, 10), (26, 18), (-26, 18), (-32, 10)))
    m = tube(45, t, 24, 12, section)
    return GussetJoint(HSSChord(box(0.5), 0.25 * IN), 32 * IN, 32 * IN, left=m, right=m,
                       work_point=13.65 * IN, outline=poly)


def test_dg29_edge_and_section_between_members():
    j, f = dg29(), forces(left=-289, right=289)
    e = edge_forces(j, f)
    assert e.V / KIP == pytest.approx(408, rel=0.005)
    assert e.N == pytest.approx(0, abs=1)
    assert e.M / KIP / IN == pytest.approx(5560, rel=0.005)
    m = section_forces(j, f, ["right"], 0.0)
    assert abs(m.V) / KIP == pytest.approx(30.3, rel=0.015)
    assert m.N == pytest.approx(0, abs=1)


@pytest.mark.parametrize(("t", "stress", "strength", "status"), [
    (0.75, 37.3, 30.2, Status.NG), (0.875, 32.0, 34.5, Status.OK)])
def test_dg29_both_members_in_compression(t, stress, strength, status):
    j, f = dg29(t), forces(left=-289, right=-289)
    e = edge_forces(j, f)
    assert -e.N / KIP == pytest.approx(408, rel=0.005)
    m = section_forces(j, f, ["right"], 0.0)
    assert abs(m.N) / KIP == pytest.approx(204, rel=0.005)
    assert abs(m.M) / KIP / IN == pytest.approx(1350, rel=0.01)
    edge = run(j, f)["left_right.gusset_free_edge"]
    assert edge.demand / KSI == pytest.approx(stress, rel=0.01)
    assert edge.capacity / KSI == pytest.approx(strength, rel=0.01)
    assert edge.status is status


# --------------------------------------------------------------------------- DG24 8.1
@pytest.mark.parametrize(("method", "chord", "through", "strength"), [
    (LRFD, 148, False, 25.8), (ASD, 97.7, False, 16.8),
    (LRFD, 148, True, 51.6), (ASD, 97.7, True, 33.6)])
def test_dg24_longitudinal_plate_on_the_face(method, chord, through, strength):
    """A 1/4 x 8 in. plate at 45° is 11.3 in. long on the tube; the Guide gives the strength
    along the plate."""
    c = HSSChord(box(0.25, "ASTM A1085"), 0.1875 * IN, through)
    j = joint(c, 4 / math.sin(math.pi / 4), middle=tube(90, 0.25))
    r = run(j, forces(middle=10, chord=-chord), method)["chord_plastification"]
    assert r.capacity / KIP / math.sin(math.pi / 4) == pytest.approx(strength, rel=0.01)


def test_dg24_end_distance():
    c = HSSChord(box(0.25, "ASTM A1085"), 0.1875 * IN, end=7.9 * IN)
    r = {x.id: x for x in gusset_joint_detailing(joint(c, middle=tube(90, 0.25)))}
    end = r["gusset_joint.chord_end_distance"]
    assert end.demand / IN == pytest.approx(7.87, abs=0.01)
    assert end.status is Status.OK


def test_dg24_slotted_round_member():
    """Example 7.2: yielding 190 kips, rupture 152 kips."""
    m = JointMember("", 90, section_of("HSS6.000X0.250", BraceKind.HSS), plate(0.375), 8 * IN,
                    grade="ASTM A500 Gr. C (round)", weld=0.1875 * IN, weld_length=6 * IN,
                    slot_gap=IN / 8)
    r = run(joint(middle=m), forces(middle=50))
    assert r["middle.member_yield"].capacity / KIP == pytest.approx(190, rel=0.01)
    assert r["middle.member_rupture"].capacity / KIP == pytest.approx(152, rel=0.01)


# --------------------------------------------------------------------------- face with M
@pytest.mark.parametrize(("t", "half", "strength"), [
    (0.233, 8, 191), (0.233, 12, 349), (0.349, 8, 428)])
def test_moment_on_the_face_by_hand(t, half, strength):
    """Diagonals of ±60 kips at 45°, chord from 100 to 185 kips: the gusset hands over 84.9
    kips and 339 kip-in. to an HSS8x8 of 50 ksi in tension (Q_f = 1)."""
    j = joint(HSSChord(box(t), 0.1875 * IN), half, left=tube(45), right=tube(45))
    f = forces(left=60, right=-60, chord=100)
    assert chord_right(j, f).N / KIP == pytest.approx(184.85, abs=0.01)
    r = run(j, f)
    m = r["chord_plastification_ip"]
    assert m.demand / KIP / IN == pytest.approx(339.4, rel=0.001)
    assert m.capacity / KIP / IN == pytest.approx(strength, rel=0.005)
    assert r["chord_face"].ratio == pytest.approx(m.ratio)
    # 2 M/L on the walls of the tube, with no other shear
    assert r["chord_shear"].id == "gusset_joint.chord_shear"
    assert value(r["chord_shear"], "V_r") / KIP == pytest.approx(339.4 / half, rel=0.001)


def test_through_gusset_does_not_help_the_moment():
    f = forces(left=60, right=-40, chord=-50)
    a, b = (run(joint(HSSChord(box(), 0.1875 * IN, x), left=tube(45), right=tube(45)), f)
            for x in (False, True))
    assert b["chord_plastification"].capacity == \
        pytest.approx(2 * a["chord_plastification"].capacity)
    assert b["chord_plastification_ip"].capacity == \
        pytest.approx(a["chord_plastification_ip"].capacity)


# --------------------------------------------------------------------------- statics
def kt(**kw):
    return joint(half=10, left=tube(50, tip=11), middle=tube(90, tip=7), right=tube(40, tip=13),
                 **kw)


def test_equilibrium_of_the_joint():
    j = kt()
    f = forces(left=40, middle=-25, right=-30, chord=80, load_normal=-5 * KIP, load_axial=3 * KIP)
    e, right = edge_forces(j, f), chord_right(j, f)
    a, b = math.radians(50), math.radians(40)
    assert e.N / KIP == pytest.approx(40 * math.sin(a) - 25 - 30 * math.sin(b))
    assert e.V / KIP == pytest.approx(-30 * math.cos(b) - 40 * math.cos(a))
    assert right.N / KIP == pytest.approx(80 - e.V / KIP - 3)
    assert right.V / KIP == pytest.approx(e.N / KIP - 5)
    # the axes meet on the chord: only V e reaches the edge as a moment
    assert e.M == pytest.approx(j.chord.e * e.V)
    assert node_moment(j, f) == pytest.approx(0, abs=1)


def test_sections_are_the_same_from_both_sides():
    """The mirrored joint gives the same N and M in each section and the opposite V."""
    j = kt()
    f = forces(left=40, middle=-25, right=-30)
    k = replace(j, left=j.right, right=j.left)
    g = forces(left=-30, middle=-25, right=40)
    for x, sides, mirrored in ((-60.0, ["middle", "right"], ["right"]),
                               (75.0, ["right"], ["middle", "right"])):
        m, n = section_forces(j, f, sides, x), section_forces(k, g, mirrored, -x)
        assert (m.h, m.free) == pytest.approx((n.h, n.free))
        assert m.N == pytest.approx(n.N)
        assert m.V == pytest.approx(-n.V)
        assert m.M == pytest.approx(n.M)


def test_mirrored_joint_has_the_same_ratios():
    j = joint(AngleChord("L5X3X3/8", weld=0.25 * IN, heel_length=8 * IN), left=welded(45),
              right=bolted(60, tip=9))
    f = GussetJointForces(40 * KIP, 0, -45 * KIP, ChordForces(20 * KIP))
    mirrored = replace(j, left=j.right, right=j.left)
    far = chord_right(j, f)
    g = GussetJointForces(-45 * KIP, 0, 40 * KIP, replace(far, V=-far.V))
    a, b = run(j, f), run(mirrored, g)
    swap = {"left": "right", "right": "left"}
    for key, r in a.items():
        part, _, rest = key.partition(".")
        other = f"{swap[part]}.{rest}" if part in swap else \
            key.replace("chord_left", "#").replace("chord_right", "chord_left").replace(
                "#", "chord_right")
        assert r.ratio == pytest.approx(b[other].ratio, abs=1e-9), key


def test_axes_that_do_not_meet_add_a_moment():
    """Diagonals crossing the axis of the chord 2 in. off the node, and bolts 1.23 in. away
    from the centroid of the angles."""
    j = joint(left=tube(45, offset=2 * IN), right=tube(45, offset=2 * IN))
    f = forces(left=60, right=-60)
    assert node_moment(j, f) / KIP / IN == pytest.approx(-2 * 2 * 60 * math.sin(math.pi / 4))
    chord = AngleChord("L5X3X3/8", weld=0.25 * IN)
    g = joint(chord, left=bolted(45), right=bolted(45))
    d = 2.5 - L4.ybar / IN
    assert abs(node_moment(g, f)) / KIP / IN == pytest.approx(2 * 60 * d)
    assert abs(node_moment(joint(chord, left=bolted(45, gage=L4.ybar / IN),
                                 right=bolted(45, gage=L4.ybar / IN)), f)) < 1
    # half of the moment goes to each side of the chord
    section = run(g, f)["chord_right.chord_section"]
    assert value(section, "M_r") / KIP / IN == pytest.approx(60 * d)


def test_node_off_the_axis_of_the_chord():
    j = replace(joint(left=tube(45), right=tube(45)), work_point=2.5 * IN)
    f = forces(left=60, right=-60)
    assert j.eccentricity == pytest.approx(1.5 * IN)
    assert abs(node_moment(j, f)) / KIP / IN == pytest.approx(1.5 * 84.85, rel=1e-3)


# --------------------------------------------------------------------------- partial plane
def test_partial_shear_plane_along_the_chord():
    """45° and 90° beside it: the chord, 8 in. of it: 0.9 x 0.6 x 50 x 8 x 0.375 / cos 45°."""
    r = run(joint(left=tube(45), right=tube(45)), forces(left=60, right=-60))
    assert "left.partial_shear" not in r
    p = r["right.partial_shear"]
    assert value(p, r"\theta") == 45
    assert p.capacity / KIP == pytest.approx(0.9 * 30 * 8 * 0.375 / math.cos(math.pi / 4))


def test_partial_shear_plane_beside_a_steep_member():
    """A 60° diagonal is 30° from the vertical: the plane is the section between them."""
    j = joint(middle=tube(90, tip=8), right=tube(60, tip=14))
    r = run(j, forces(middle=50, right=-60))
    p = r["right.partial_shear"]
    assert value(p, r"\theta") == 30
    h = value(r["middle_right.gusset_middle"], "P_n") / (50 * KSI * 0.375 * IN)
    assert value(p, "L") == pytest.approx(h)
    assert "middle.partial_shear" not in run(j, forces(middle=-50, right=60))


# --------------------------------------------------------------------------- welded angles
def test_welded_angles_by_hand():
    """2L4x3x3/8 A36 (A 4.98 in², x̄ 0.775 in.), 1/4 in. fillets of 4 and 6 in.: l = 5 in.,
    U = 75/(75 + 16) (1 − 0.775/5) = 0.696."""
    r = run(joint(left=welded(45)), forces(left=60))
    rupture = r["left.member_rupture"]
    assert "Case 4" in rupture.clause
    assert value(rupture, "U") == pytest.approx(0.6964, abs=1e-3)
    assert rupture.capacity / KIP == pytest.approx(0.75 * 58 * 0.6964 * 4.98, rel=0.002)
    weld = r["left.brace_weld"]
    assert weld.capacity / KIP == \
        pytest.approx(0.75 * 0.6 * 70 * 0.25 / math.sqrt(2) * 20, rel=1e-3)
    assert r["left.angle_base_metal"].capacity / KIP == \
        pytest.approx(0.75 * 0.6 * 58 * 0.375 * 20, rel=1e-3)
    assert r["left.gusset_shear_yield"].capacity / KIP == \
        pytest.approx(0.6 * 50 * 0.375 * 10, rel=1e-3)
    assert r["left.gusset_block_shear"].capacity / KIP == \
        pytest.approx(0.75 * (0.6 * 50 * 10 + 65 * 4) * 0.375, rel=1e-3)
    # one spread of 30° from the start of each fillet
    assert value(r["left.whitmore_yield"], "l_w") / IN == \
        pytest.approx(4 + 10 * math.tan(math.pi / 6), rel=1e-4)


def test_transverse_fillet():
    """§J2.4(b): 0.85 R_l + 1.5 R_t; and Case 2 for the shear lag."""
    r = run(joint(left=welded(45, end=True)), forces(left=60))
    assert value(r["left.member_rupture"], "U") == pytest.approx(1 - 0.775 / 5, abs=1e-3)
    unit = 0.75 * 0.6 * 70 * 0.25 / math.sqrt(2)
    assert r["left.brace_weld"].capacity / KIP == \
        pytest.approx(unit * (0.85 * 20 + 1.5 * 8), rel=1e-3)
    assert r["left.angle_base_metal"].demand / KIP == pytest.approx(60 * 10 / 14, rel=1e-6)


def test_welded_angle_geometry():
    m = placed_members(joint(left=welded(45)))["left"]
    assert m.axis_heel == L4.ybar
    assert m.across == 0
    assert joint_of(m).s_start == pytest.approx(15 * IN)
    assert net_area(m)[0] == L4.area
    assert whitmore(m, 0.0)[1] <= whitmore(m, 0.0)[0]
    one = welded(45, section=section_of("L4X3X3/8", BraceKind.ANGLE))
    r = run(joint(left=one), forces(left=10))
    assert r["left.brace_weld"].capacity == \
        pytest.approx(run(joint(left=welded(45)), forces(left=10))["left.brace_weld"].capacity / 2)


# --------------------------------------------------------------------------- 2L chord
def test_welded_angle_chord_by_hand():
    """Fillets along the toes only, 16 in.: V/32, and M about the line, M/(L²/6) per angle."""
    chord = AngleChord("L5X3X3/8", weld=0.25 * IN)
    j = joint(chord, left=tube(45), right=tube(45))
    e = 5 - 1.69
    r = run(j, forces(left=60, right=-60, chord=100))
    V = 120 * math.cos(math.pi / 4)
    want = math.hypot(V / 32, V * e * 6 / 16**2 / 2)
    assert r["chord_weld"].demand / (KIP / IN) == pytest.approx(want, rel=0.003)
    assert r["chord_weld"].capacity / (KIP / IN) == \
        pytest.approx(0.75 * 0.6 * 70 * 0.25 / math.sqrt(2), rel=1e-3)
    # base metal: the angle, 0.6 x 58 x 0.375 = 13.05, or half of the gusset, 0.6 x 65 x 0.1875
    assert r["chord_base_metal"].capacity / (KIP / IN) == pytest.approx(0.75 * 7.3125, rel=1e-3)


def test_heel_fillets_bring_the_welds_to_the_axis():
    """With equal fillets along toe and heel, the centroid of the welds is half a leg into the
    chord and the moment about it is V (e − 2.5)."""
    chord = AngleChord("L5X3X3/8", weld=0.25 * IN, heel_length=16 * IN)
    r = run(joint(chord, left=tube(45), right=tube(45)), forces(left=60, right=-60))
    V, e = 120 * math.cos(math.pi / 4), 5 - 1.69
    M = V * (e - 2.5)
    assert abs(value(r["chord_weld"], "M_g")) / KIP / IN == pytest.approx(M, rel=0.01)
    ip = 4 * (16**3 / 12 + 16 * 2.5**2)
    want = math.hypot(V / 64 + M * 2.5 / ip, M * 8 / ip)
    assert r["chord_weld"].demand / (KIP / IN) == pytest.approx(want, rel=0.003)


def test_bolted_angle_chord_by_hand():
    """Four 3/4 in. bolts at 3 in., 2.5 in. from the heel, double shear."""
    group = BraceBolts(BOLT, 4, 1, 3 * IN, 0, 2.5 * IN)
    chord = AngleChord("L5X3X3/8", bolts=group)
    j = joint(chord, left=tube(45), right=tube(45))
    r = run(j, forces(left=60, right=-60, chord=100))
    V, e = 120 * math.cos(math.pi / 4), 5 - 1.69
    M = V * (e - 2.5)
    assert r["chord_bolts"].demand / KIP == \
        pytest.approx(math.hypot(V / 4, M * 4.5 / 45), rel=0.002)
    # shear 2 x 54 x 0.4418 = 47.7; gusset 2.4 x 0.75 x 0.375 x 65 = 43.9 kips
    assert r["chord_bolts"].capacity / KIP == pytest.approx(0.75 * 43.875, rel=1e-3)
    net = (16 - 4 * 0.875) * 0.375
    assert r["gusset_chord_rupture"].capacity / KIP == \
        pytest.approx(0.75 * 0.6 * 65 * net, rel=1e-3)
    # the chord: 100 kips run through and 84.9 enter with U = 1 − x̄/9
    an = 2 * 2.86 - 2 * 0.875 * 0.375
    U = 1 - 0.698 / 9
    chord_net = r["chord_rupture"]
    assert chord_net.demand / KIP == pytest.approx(100 + V / U, rel=0.002)
    assert chord_net.capacity / KIP == pytest.approx(0.75 * 58 * an, rel=0.003)


def test_two_lines_of_bolts_and_detailing():
    group = BraceBolts(BOLT, 4, 2, 3 * IN, 1.5 * IN, 2 * IN)
    j = joint(AngleChord("L6X4X1/2", bolts=group), left=bolted(45), right=bolted(45))
    r = {x.id.removeprefix("gusset_joint."): x for x in gusset_joint_detailing(j)}
    assert r["chord_bolt_gage_min_spacing"].status is Status.NG
    assert r["chord_bolt_min_spacing"].status is Status.OK
    assert r["chord_bolt_min_edge"].capacity / IN == pytest.approx(2)


def test_one_bolt_cannot_take_a_moment():
    chord = AngleChord("L5X3X3/8", bolts=BraceBolts(BOLT, 1, 1, 3 * IN))
    with pytest.raises(ValueError, match="one bolt"):
        run(joint(chord, left=tube(45)), forces(left=10))


def test_short_legs_of_the_chord():
    a, b = AngleChord("L5X3X3/8", weld=6), AngleChord("L5X3X3/8", weld=6, short_leg=True)
    assert (a.leg / IN, b.leg / IN) == pytest.approx((5, 3))
    assert a.xbar == b.centroid
    assert a.inertia > b.inertia


# --------------------------------------------------------------------------- WT chord
def test_tee_chord_by_hand():
    """WT5x15 (A 4.42, I 9.28, ȳ 1.10, d 5.24, t_w 0.300), node on its axis."""
    j = joint(TeeChord("WT5X15"), left=tube(45), right=tube(45))
    f = replace(forces(left=60, right=-60, chord=100), chord=ChordForces(100 * KIP, 20 * KIP * IN))
    r = run(j, f)
    V, e = 120 * math.cos(math.pi / 4), 5.24 - 1.10
    stem = r["chord_stem_edge"]
    M, L = V * e, 16
    want = M / (0.9 * 50 * 0.3 * L**2 / 4) + (V / (30 * 0.3 * L))**4
    assert stem.ratio == pytest.approx(want, rel=0.01)
    section = r["chord_right.chord_section"]
    p = (100 + V) / (0.9 * 50 * 4.42)
    m = 20 / (0.9 * 50 * 9.28 / e)
    assert section.ratio == pytest.approx(p + 8 / 9 * m, rel=0.01)
    shear = r["chord_shear"]
    assert shear.demand / KIP == pytest.approx(2 * M / L, rel=0.01)
    assert shear.capacity / KIP == pytest.approx(0.9 * 30 * 5.24 * 0.3, rel=0.005)
    assert "chord_weld" not in r


def test_pjp_groove_on_the_stem():
    j = joint(TeeChord("WT5X15", throat=0.25 * IN), left=tube(45), right=tube(45))
    r = run(j, forces(left=60, right=-60))["chord_weld"]
    V = 120 * math.cos(math.pi / 4)
    assert r.demand / (KIP / IN) == \
        pytest.approx(math.hypot(V / 16, 6 * V * (5.24 - 1.10) / 16**2), rel=0.005)
    assert r.capacity / (KIP / IN) == pytest.approx(0.75 * 42 * 0.25, rel=1e-3)
    fit = {x.id: x for x in gusset_joint_detailing(replace(j, chord=TeeChord(
        "WT5X15", throat=0.375 * IN)))}["gusset_joint.chord_weld_fit"]
    assert fit.status is Status.NG


def test_slender_stem_reduces_the_chord():
    """d/t_w = 26.8 of a WT8x13 A992 against 0.75 √(E/F_y) = 18.1 in compression and
    0.84 √(E/F_y) = 20.2 in flexure."""
    chord = TeeChord("WT8X13")
    j = joint(chord, left=tube(45), right=tube(45))
    r = run(j, forces(left=20, right=-20, chord=-40))["chord_left.chord_section"]
    lam, root = chord.d / chord.tw, math.sqrt(29000 / 50)
    q = 1.49 * 0.75 * root / lam
    ae = chord.area - chord.d * chord.tw * (1 - q * (1 - 0.22 * q))
    # the half flange, 5.5/2/0.345 = 8.0 < 0.56 √(E/F_y), is not reduced
    assert value(r, "A_e") == pytest.approx(ae, rel=1e-4)
    fcr = (1.43 - 0.515 * lam / root) * 50 * KSI
    assert value(r, "M_n") == pytest.approx(fcr * chord.inertia / chord.e, rel=1e-3)


# --------------------------------------------------------------------------- the rest
def test_connectors_of_double_angles():
    """§E6.2: a/r_i against 3/4 of L_c/r."""
    m = bolted(45, length=100 * IN, connector_spacing=50 * IN)
    j = joint(left=m, right=bolted(45))
    out = {x.id: x for x in gusset_joint_detailing(j)}
    r = out["gusset_joint.left.connector_spacing"]
    assert r.demand == pytest.approx(50 / 0.636, rel=0.002)
    assert r.capacity == pytest.approx(0.75 * 100 * IN / L4.radius(0.375 * IN))
    assert "gusset_joint.right.connector_spacing" not in out


def test_members_that_clash():
    j = joint(left=tube(45, tip=2.1), right=tube(45, tip=2.1))
    r = {x.id: x for x in gusset_joint_detailing(j)}["gusset_joint.left_right.clearance_members"]
    assert r.status is Status.NG


@pytest.mark.parametrize("change", [
    lambda: joint(),
    lambda: joint(left=tube(45), right=tube(45, t=0.5)),
    lambda: joint(middle=tube(80)),
    lambda: tube(91),
    lambda: Brace("x", 90, HSS4, plate(0.375), 100),
    lambda: HSSChord(HSSShape(name="", kind=HSSKind.ROUND, d=200, t=6), 6),
    lambda: HSSChord(box(), 0),
    lambda: AngleChord("L5X3X3/8"),
    lambda: AngleChord("L5X3X3/8", weld=6, bolts=BraceBolts(BOLT, 3)),
    lambda: AngleChord("W18X40", weld=6).leg,
    lambda: TeeChord("W18X40").d,
    lambda: replace(bolted(45), fillets=AngleWelds(100, 100)),
    lambda: replace(tube(45), fillets=AngleWelds(100, 100)),
    lambda: welded(45, heel=0),
    lambda: GussetJoint(HSSChord(box(), 5), 100, -100, left=tube(45)),
    lambda: gusset_joint_detailing(joint(left=bolted(45, connector_spacing=500))),
])
def test_invalid_input(change):
    with pytest.raises(ValueError):
        change()


CHORDS = {
    "hss": HSSChord(box(), 0.1875 * IN, end=300),
    "welded_angles": AngleChord("L5X3X3/8", weld=0.25 * IN, heel_length=8 * IN),
    "bolted_angles": AngleChord("L6X4X3/8", bolts=BraceBolts(BOLT, 4, 2, 3 * IN, 2.25 * IN)),
    "tee": TeeChord("WT5X15", throat=0.25 * IN),
}


@pytest.mark.parametrize("name", CHORDS)
@pytest.mark.parametrize("method", [LRFD, ASD])
def test_envelope_titles_and_docs(name, method):
    members = {"left": welded(50), "middle": tube(90), "right": bolted(45, tip=12)}
    text = Path("docs/tecnico/04-verificaciones.md").read_text(encoding="utf-8")
    for kinds in (("left",), ("left", "right"), ("middle", "right"), tuple(members)):
        j = joint(CHORDS[name], 10, **{k: members[k] for k in kinds})
        cases = [("A", forces(left=30, middle=-20, right=-30, chord=-40)),
                 ("B", forces(left=-30, middle=20, right=40, chord=60))]
        out = check_gusset_joint_envelope(j, cases, method)
        ids = [r.id for r in out]
        assert len(ids) == len(set(ids))
        for r in out:
            assert math.isfinite(r.demand)
            for lang in ("es", "en"):
                assert r.text_id in catalog(lang), r.text_id
            assert f"`{r.text_id.removeprefix('check.')}`" in text, r.text_id
        # the envelope keeps the worst of each check
        each = {r.id: max(r.ratio, 0) for r in check_gusset_joint(j, cases[0][1], method, "A")}
        best = {r.id: r.ratio for r in out}
        assert all(best[k] >= v for k, v in each.items())
