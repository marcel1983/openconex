# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss joints with the chord spliced at the gusset (kips and inches).

No published numeric example was found. The section at the cut is compared with the closed
form of NCHRP Project 12-84, P = F S A/(S + e A), and with a calculation by hand; the rest,
with statics, symmetry and calculations by hand.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    AngleWelds,
    Brace,
    BraceBolts,
    BraceKind,
    Gusset,
    section_of,
)
from openconex.connections.truss import chord_splice as cs
from openconex.connections.truss.chord_splice import (
    ChordPiece,
    FlangePlate,
    PlateSide,
    SplicedChordJoint,
    check_spliced_chord,
    check_spliced_chord_envelope,
    chord_beyond,
    cut_forces,
    piece_actions,
    spliced_chord_detailing,
)
from openconex.connections.truss.gusset_joint import (
    AngleChord,
    ChordForces,
    GussetJointForces,
    HSSChord,
    JointMember,
    TeeChord,
)
from openconex.core.checks import Status
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSShape, Threads
from openconex.i18n import catalog

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
BOLT = BoltSpec(diameter=0.75 * IN, threads=Threads.INCLUDED)
G50 = "ASTM A572 Gr. 50"
L4 = section_of("L4X3X3/8", BraceKind.DOUBLE_ANGLE)


def member(angle=45, t=0.375, tip=11, **kw):
    return JointMember("", angle, L4, Gusset(t * IN, 0, 0, edge=1.5 * IN, side=1.0 * IN),
                       tip * IN, grade="ASTM A36", weld=0.25 * IN,
                       fillets=AngleWelds(6 * IN, 6 * IN), **kw)


def bolts(rows=4, gage=2.5, end=1.5):
    return BraceBolts(BOLT, rows, 1, 3 * IN, 0, gage * IN, end * IN)


def angles(**kw):
    return AngleChord("L4X4X3/8", G50, **({"weld": 0.25 * IN, "heel_length": 12 * IN} | kw))


def piece(chord=None, slope=0.0, reach=16.0):
    return ChordPiece(chord or angles(), reach * IN, slope, 0.25 * IN)


def under(t=0.5, b=8.5, side=None):
    side = side or PlateSide(bolts(), 1.5 * IN)
    return FlangePlate(t * IN, b * IN, side, side)


def joint(plate=None, left=None, right=None, t=0.375, members=None, **kw):
    members = members or {"left": member(t=t), "right": member(t=t)}
    return SplicedChordJoint(left or piece(), right or piece(), plate, **members, **kw)


def forces(left=-60.0, middle=0.0, right=60.0, chord=185.0, **kw):
    return GussetJointForces(left * KIP, middle * KIP, right * KIP, ChordForces(chord * KIP),
                             **kw)


def run(j, f, method=Method.LRFD):
    return {r.id.removeprefix("chord_splice."): r for r in check_spliced_chord(j, f, method)}


# ------------------------------------------------------------------------- section at the cut
def by_hand(parts, N, w_force):
    """(area, centroid, inertia, stress(w)) of rectangles (b, h, w)."""
    A = sum(b * h for b, h, _ in parts)
    wc = sum(b * h * w for b, h, w in parts) / A
    J = sum(b * h**3 / 12 + b * h * (w - wc) ** 2 for b, h, w in parts)
    return A, wc, J, lambda w: N / A - N * (wc - w_force) * (w - wc) / J


@pytest.mark.parametrize("plate", [None, 0.5])
def test_section_at_the_cut_by_hand(plate):
    j = joint(under(plate) if plate else None)
    (x,) = cut_forces(j, forces())
    N = 185 - 60 * math.cos(math.pi / 4)
    assert x.N / KIP == pytest.approx(N, rel=1e-6)
    h = (x.top - x.low) / IN
    parts = [(0.375, h, h / 2)] + ([(8.5, plate, -plate / 2)] if plate else [])
    # all the force of the section goes through the node, on the axis of the angles
    y = j.chord_left.y / IN
    A, _, J, stress = by_hand(parts, N, y)
    assert (x.A / IN**2, x.I / IN**4) == pytest.approx((A, J), rel=1e-6)
    assert x.stress(x.low) / KSI == pytest.approx(stress(0), rel=1e-6)
    r = run(j, forces())["cut_gusset"]
    assert r.demand / KSI == pytest.approx(stress(0), rel=1e-6)
    assert r.capacity / KSI == pytest.approx(45, rel=1e-4)
    assert r.status is (Status.OK if plate else Status.NG)


@pytest.mark.parametrize("plate, stress, ratio", [(None, 81.2, 1.80), (0.5, 21.4, 0.47)])
def test_worked_example_of_the_docs(plate, stress, ratio):
    """docs/tecnico/07-validacion.md: the joint without the plate and with it."""
    r = run(joint(under(plate) if plate else None), forces())
    assert r["cut_gusset"].demand / KSI == pytest.approx(stress, abs=0.05)
    assert r["cut_gusset"].ratio == pytest.approx(ratio, abs=0.01)
    assert any(x.status is Status.NG for x in r.values()) is (plate is None)
    if plate:
        assert r["chord_left.plate_bolts"].ratio == pytest.approx(0.65, abs=0.01)


def test_closed_form_of_nchrp():
    j = joint(under())
    f = forces()
    (x,) = cut_forces(j, f)
    e, S = abs(x.M / x.N), x.I / (x.w - x.low)
    P = 0.9 * 50 * KSI * S * x.A / (S + e * x.A)
    assert run(j, f)["cut_gusset"].ratio == pytest.approx(x.N / P, rel=1e-4)


def test_compression_buckles_the_gusset_and_the_plate():
    r = run(joint(under()), forces(60, 0, -60, -185))
    # K L/r = 0.65 (0.5)/(0.375/√12) < 25 for the gusset; 0.65 (3.5)/(0.5/√12) for the plate
    assert r["cut_gusset"].capacity / KSI == pytest.approx(45, rel=1e-3)
    assert r["cut_plate"].capacity / KSI == pytest.approx(45, rel=1e-3)
    assert not r["cut_plate_rupture"].applicable
    assert not r["plate_rupture"].applicable


# ----------------------------------------------------------------------------------- statics
@pytest.mark.parametrize(("slopes", "cut", "shift"), [
    ((0, 0), 0, 0), ((5, 5), 0, 0), ((-4, 8), 1.5, 0.125), ((0, 0), -2, -0.25)])
def test_equilibrium(slopes, cut, shift):
    j = joint(under(), piece(slope=slopes[0]), piece(slope=slopes[1]), cut=cut * IN,
              shift=shift * IN)
    f = GussetJointForces(-60 * KIP, 0, 45 * KIP, ChordForces(185 * KIP, 20 * KIP * IN,
                                                              3 * KIP),
                          load_normal=-7 * KIP, load_axial=2 * KIP)
    acts, _ = piece_actions(j, f)
    members = cs._member_actions(j, f)
    load = cs.Action(cs._node(j), f.load_axial, f.load_normal)
    every = [*acts.values(), *members.values(), load]
    P = 100 * KIP
    assert sum(a.H for a in every) == pytest.approx(0, abs=1e-6 * P)
    assert sum(a.W for a in every) == pytest.approx(0, abs=1e-6 * P)
    assert sum(a.moment((30.0, -70.0)) for a in every) == pytest.approx(0, abs=1e-5 * P * IN)


@pytest.mark.parametrize("side", ["left", "right"])
def test_free_body_of_each_half_of_the_gusset(side):
    """Edge of the piece + member + stresses at the cut above the edge = 0."""
    j, f = joint(under()), forces(-60, 0, 45, 185)
    k = -1 if side == "left" else 1
    members = cs._member_actions(j, f)
    # the cut is seen from the right; both members clear of it give one case only
    (x,) = cut_forces(j, f)
    (sp,) = cs._splits(j, side, f)
    t = j.base.thickness
    F, M = x.in_gusset(t, 0.0, x.top)
    above = cs.Action((0.0, x.top), -k * F, 0.0, -k * M)
    parts = [sp.edge, members[side], above]
    assert sum(a.H for a in parts) == pytest.approx(0, abs=1)
    # the moment of the thin plate about its own centroid is left out
    own = x.M * j.plate.width * j.plate.thickness**3 / 12 / x.I
    assert abs(sum(a.moment((0.0, 0.0)) for a in parts)) == pytest.approx(abs(own), rel=0.01)


@pytest.mark.parametrize(("slopes", "cut"), [((6, 6), 0), ((-4, -4), 0), ((6, -6), 1)])
def test_mirror(slopes, cut):
    """The same joint seen from behind gives the same results."""
    a, b = piece(slope=slopes[0]), piece(angles(weld=0.3125 * IN), slope=slopes[1])
    j, f = joint(under(), a, b, cut=cut * IN), forces(-60, 0, 45, 185)
    one, right = run(j, f), chord_beyond(j, f)
    two = run(joint(under(), b, a, cut=-cut * IN),
              GussetJointForces(45 * KIP, 0, -60 * KIP,
                                ChordForces(right.N, right.M, -right.V)))
    for key, r in one.items():
        other = key.replace("left", "#").replace("right", "left").replace("#", "right").replace(
            "right_left", "left_right")
        assert two[other].ratio == pytest.approx(r.ratio, rel=1e-3, abs=1e-3), key


# ------------------------------------------------------------------------------ plate, pieces
def test_plate_takes_the_force_off_the_vertical_legs():
    without, with_ = run(joint(), forces()), run(joint(under()), forces())
    assert with_["chord_left.web_weld"].ratio < 0.5 * without["chord_left.web_weld"].ratio
    assert not any("plate" in k or "flange" in k for k in without)


def test_plate_bolts_by_hand():
    j = joint(under())
    (x,) = cut_forces(j, forces())
    r = run(j, forces())["chord_left.plate_bolts"]
    F = x.stress(-0.25 * IN - 4e-9 + j.chord_left.chord.e * 0 + x.low) * 8.5 * 0.5 * IN**2
    assert r.demand == pytest.approx(F / 8, rel=1e-6)
    # A325-N 3/4 in single shear: 0.75 (54)(0.4418) = 17.9 kips
    assert r.capacity / KIP == pytest.approx(17.9, rel=0.005)


def test_filler_reduces_the_bolts():
    plain = run(joint(under()), forces())["chord_right.plate_bolts"]
    j = joint(under(), shift=0.375 * IN)
    r = run(j, forces())
    # §J5.2: 1 − 0.4 (0.375 − 0.25) = 0.95
    assert r["chord_right.plate_bolts"].capacity == pytest.approx(0.95 * plain.capacity)
    assert r["chord_left.plate_bolts"].capacity == pytest.approx(plain.capacity)
    developed = run(replace(j, filler_developed=True), forces())
    assert developed["chord_right.plate_bolts"].capacity == pytest.approx(plain.capacity)


def test_bend_of_the_plate():
    j = joint(under(), piece(slope=3), piece(slope=3))
    (x,) = cut_forces(j, forces())
    F = x.stress(x.plate) * 8.5 * 0.5 * IN**2
    r = run(j, forces())["plate_bend"]
    q = next(s.value for s in r.steps if s.symbol == "q")
    assert q == pytest.approx(2 * abs(F) * math.tan(math.radians(3)), rel=1e-6)
    # in tension the plate bears on the legs; in compression it pulls the bolts
    assert "chord_left.plate_bolts_tension" not in run(j, forces())
    assert "chord_left.plate_bolts_tension" in run(j, forces(60, 0, -60, -185))
    outward = joint(under(), piece(slope=-3), piece(slope=-3))
    assert "chord_left.plate_bolts_tension" in run(outward, forces())
    assert "plate_bend" not in run(joint(under()), forces())


def test_straight_sloping_chord_has_no_bend():
    r = run(joint(under(), piece(slope=5), piece(slope=-5)), forces())
    assert "plate_bend" not in r


def test_welded_plate():
    side = PlateSide(weld=0.25 * IN, length=12 * IN)
    r = run(joint(under(b=7.5, side=side)), forces())
    (x,) = cut_forces(joint(under(b=7.5, side=side)), forces())
    F = x.stress(x.plate) * 7.5 * 0.5 * IN**2
    # 1.392 kips/in for each 1/16 in
    assert r["chord_left.plate_weld"].ratio == pytest.approx(
        F / KIP / (2 * 12 * 4 * 1.392), rel=0.002)
    assert {"chord_left.plate_base_metal", "plate_rupture"} <= set(r)


def test_bolted_legs():
    chord = angles(weld=0, heel_length=0, bolts=bolts(5, 2.25))
    r = run(joint(under(), piece(chord), piece(chord)), forces())
    assert {"chord_left.web_bolts", "chord_left.web_block_shear",
            "chord_left.gusset_block_shear"} <= set(r)
    assert "chord_left.web_weld" not in r
    # A325-N 3/4 in double shear: 35.8 kips, over bearing of the gusset 0.75 (2.4) d t Fu
    assert r["chord_left.web_bolts"].capacity / KIP == pytest.approx(
        min(35.8, 0.75 * 2.4 * 0.75 * 0.375 * 65), rel=0.005)


def test_elastic_group_of_bolts():
    """Manual Part 7, elastic method: 4 bolts at 3 in with a moment of 40 kip-in and 20 kips
    along the line: 40·4.5/45 = 4 kips across and 5 along."""
    pts = [((3 * i, 0), (3 * i, 0)) for i in range(4)]
    peak, n, r = cs._peak(pts, cs.Action((4.5, 0), 20, 0, 40), False)
    assert (peak, n, r) == pytest.approx((math.hypot(4, 5), 4, math.sqrt(45 / 4)))


def test_elastic_group_of_welds():
    """Two lines of 10 in, 4 apart: I_p = 2 (10³/12 + 10·2²) = 246.7 in³."""
    pts = [((0, 0), (10, 0)), ((0, 4), (10, 4))]
    peak, n, _ = cs._peak(pts, cs.Action((5, 2), 0, 20, 100), True)
    ip = 2 * (1000 / 12 + 40)
    assert n == 20
    assert peak == pytest.approx(math.hypot(1 + 100 * 5 / ip, 100 * 2 / ip))


def test_tee_chord():
    chord = TeeChord("WT6X25")
    b = PlateSide(bolts(gage=2.75), 1.5 * IN)
    j = joint(under(b=8, side=b), piece(chord), piece(chord), t=0.375)
    r = run(j, forces())
    assert {"chord_left.stem_edge", "chord_left.gusset_edge", "chord_left.web_base_metal",
            "cut_plate"} <= set(r)
    assert "chord_left.web_weld" not in r
    pjp = TeeChord("WT6X25", throat=0.25 * IN)
    assert "chord_left.web_weld" in run(joint(None, piece(pjp), piece(pjp)), forces())
    # the gusset starts at the edge of the stem
    (x,) = cut_forces(j, forces())
    assert x.low == pytest.approx(0, abs=1e-6)


def test_node_load_on_the_worst_side():
    got = cut_forces(joint(), forces(load_normal=-10 * KIP))
    assert len(got) == 2
    assert abs(got[0].V - got[1].V) == pytest.approx(10 * KIP)


def test_middle_member_and_cut_off_the_node():
    members = {"left": member(40, tip=13), "middle": member(90, tip=8),
               "right": member(40, tip=13)}
    f = forces(-60, 10, 60)
    assert len(cut_forces(joint(members=members), f)) == 2
    r = run(joint(under(), members=members), f)
    assert {"left_middle.gusset_middle", "middle_right.gusset_middle"} <= set(r)


def test_section_between_members_away_from_the_cut_by_statics():
    """With the middle member unloaded and the cut at the node, the section between it and the
    right member carries what that member and the edge beyond it leave."""
    members = {"left": member(40, tip=13), "middle": member(90, tip=8),
               "right": member(40, tip=13)}
    r = run(joint(members=members), forces())
    x = r["middle_right.gusset_middle"]
    assert 0 < x.ratio < r["cut_gusset"].ratio


# --------------------------------------------------------------------------------- the rest
def test_detailing():
    good = {r.id.removeprefix("chord_splice."): r for r in spliced_chord_detailing(
        joint(under()))}
    assert all(r.status is Status.OK for r in good.values())
    assert good["left.clearance"].ratio < 1
    near = joint(under(), members={"left": member(tip=5), "right": member(tip=11)})
    bad = {r.id.removeprefix("chord_splice."): r for r in spliced_chord_detailing(near)}
    assert bad["left.clearance"].status is Status.NG
    out = piece(angles(recess=-0.25 * IN))
    r = {x.id for x in spliced_chord_detailing(joint(under(), out, out))
         if x.status is Status.NG}
    assert "chord_splice.chord_left.gusset_recess" in r


def test_envelope_and_titles():
    chord = angles(weld=0, heel_length=0, bolts=bolts(5, 2.25))
    tee = TeeChord("WT6X25", throat=0.25 * IN)
    weld = PlateSide(weld=0.25 * IN, length=12 * IN)
    joints = [joint(under(), piece(chord, 3), piece(chord, 3)),
              joint(under(b=7.5, side=weld), piece(slope=-3), piece(slope=-3)),
              joint(None, piece(tee), piece(tee)),
              joint(under(), piece(slope=-3), members={
                  "left": member(40, tip=13), "middle": member(90, tip=8),
                  "right": member(40, tip=13)})]
    cases = [("A", forces(-60, 5, 60)), ("B", forces(60, -5, -60, -185))]
    for j in joints:
        for r in check_spliced_chord_envelope(j, cases):
            for lang in ("es", "en"):
                assert r.text_id in catalog(lang), r.text_id


def test_asd():
    lrfd = run(joint(under()), forces())["cut_plate"]
    asd = run(joint(under()), forces(), Method.ASD)["cut_plate"]
    assert asd.capacity / KSI == pytest.approx(50 / 1.67, rel=1e-3)
    assert asd.demand == pytest.approx(lrfd.demand)


@pytest.mark.parametrize("build", [
    lambda: piece(slope=40),
    lambda: ChordPiece(angles(), 5.0, 0, 6.0),
    lambda: PlateSide(),
    lambda: PlateSide(weld=6.0),
    lambda: PlateSide(BraceBolts(BOLT, 3, 1, 76, 0), 38),
    lambda: joint(None, piece(), piece(TeeChord("WT6X25"))),
    lambda: joint(None, piece(HSSChord(HSSShape(name="", d=200, width=200, t=6), 5)),
                  piece(HSSChord(HSSShape(name="", d=200, width=200, t=6), 5))),
])
def test_wrong_data(build):
    with pytest.raises((ValueError, AttributeError)):
        build()


def test_brace_is_not_changed():
    assert issubclass(JointMember, Brace)
