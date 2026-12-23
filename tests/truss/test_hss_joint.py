# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded HSS truss joints against AISC Design Guide 24, 2nd ed., Chapters 3, 9 and 10.

Numeric data only, in kips and inches. The strengths of the Guide are rounded to three
figures at each step, hence the 1 % tolerance.
"""

import math

import pytest

from openconex.connections.truss.hss_joint import (
    BranchForces,
    BranchWeld,
    ChordForces,
    HSSBranch,
    HSSJoint,
    JointForces,
    check_hss_joint,
    check_hss_joint_envelope,
    chord_side_forces,
    classify,
)
from openconex.core.checks import Status
from openconex.core.loads import Method
from openconex.core.model import HSSKind, HSSShape
from openconex.i18n import catalog

IN = 25.4
KIP = 4448.2216
KIPIN = KIP * IN
LRFD, ASD = Method.LRFD, Method.ASD
A1085 = "ASTM A1085"
CJP = BranchWeld(method="cjp")


def rect(H, B, t, grade=None):
    return HSSShape(name=f"HSS{H}X{B}", d=H * IN, width=B * IN, t=t * IN,
                    **({"grade": grade} if grade else {}))


def pipe(D, t):
    return HSSShape(name=f"HSS{D}", kind=HSSKind.ROUND, d=D * IN, t=t * IN)


def throat(t, **kw):
    return BranchWeld(throat=t * IN, **kw)


def run(joint, branches, left=(0, 0), right=(0, 0), method=LRFD, **kw):
    """Forces in kips and kip-in.; {id without prefix: result}."""
    f = JointForces(tuple(BranchForces(b[0] * KIP, *(m * KIPIN for m in b[1:]))
                          for b in branches),
                    *(ChordForces(s[0] * KIP, s[1] * KIPIN) for s in (left, right)),
                    **{k: v * KIP for k, v in kw.items()})
    return {r.id.removeprefix("hss_joint."): r for r in check_hss_joint(joint, f, method, "U")}


def cap(r, key):
    return r[key].capacity / KIP


def limits(r):
    return {k: v for k, v in r.items() if k.startswith("limit") or k == "end_distance"}


# ---------------------------------------------------------------- DG24 examples

@pytest.mark.parametrize("method, chord, P, punching, plastification", [
    (LRFD, -60, -90, 214, 112), (ASD, -40, -60, None, 73.7)])
def test_example_9_1_round_y(method, chord, P, punching, plastification):
    j = HSSJoint(pipe(6.0, 0.349), "TY", (HSSBranch(pipe(4.0, 0.233), 45, CJP),))
    # the side with the lower compression governs Q_f in a round chord
    r = run(j, [(P,)], left=(chord, 0), right=(2 * chord, 0), method=method)
    assert cap(r, "chord_plastification.y1") == pytest.approx(plastification, rel=0.01)
    if punching:
        assert cap(r, "chord_punching.y1") == pytest.approx(punching, rel=0.01)
    assert all(v.status is Status.OK for v in limits(r).values())


def joint_9_2():
    comp = HSSBranch(pipe(6.625, 0.349), 90, CJP)
    tens = HSSBranch(pipe(6.625, 0.233), 50, CJP)
    chord = pipe(10.0, 0.465)
    gap = HSSJoint.gap_for_eccentricity(chord, comp, tens, -2.5 * IN)
    return HSSJoint(chord, "K", (comp, tens), gap=gap, overlapping=1)


@pytest.mark.parametrize("method, comp, tens", [(LRFD, 211, 275), (ASD, 140, 183)])
def test_example_9_2_round_n_overlap(method, comp, tens):
    j = joint_9_2()
    assert -j.gap / IN == pytest.approx(5.54, abs=0.01)
    assert j.overlap == pytest.approx(64.0, abs=0.1)
    assert j.eccentricity / IN == pytest.approx(-2.5)
    r = run(j, [(-119,), (155,)], left=(50, 0), right=(10, 0), method=method)
    assert cap(r, "chord_plastification.k1") == pytest.approx(comp, rel=0.01)
    assert cap(r, "chord_plastification.k2") == pytest.approx(tens, rel=0.01)
    assert not r["chord_punching.k1"].applicable
    assert all(v.status is Status.OK for v in limits(r).values())


@pytest.mark.parametrize("method, branch, yielding, buckling", [
    (LRFD, 247, 518, 224), (ASD, 165, 345, 149)])
def test_example_9_3_cross_with_two_branches_per_side(method, branch, yielding, buckling):
    b = HSSBranch(rect(6, 8, 0.375, A1085), 35, CJP)
    j = HSSJoint(rect(8, 8, 0.250, A1085), "K", (b, b), gap=0.960 * IN)
    n = 2 * 70 * math.sin(math.radians(35))
    r = run(j, [(-70,), (-70,)], left=(50, 0), right=(50, 0), method=method, opposite=-n)
    assert cap(r, "branch_yielding.x1") == pytest.approx(branch, rel=0.01)
    per_branch = 2 * math.sin(math.radians(35))
    assert cap(r, "sidewall_yielding.x12") / per_branch == pytest.approx(yielding, rel=0.01)
    assert cap(r, "sidewall_buckling.x12") / per_branch == pytest.approx(buckling, rel=0.01)
    assert not any(".y" in k for k in r)


def joint_9_4(weld_j=CJP, weld_i=CJP, chord_t=0.465, tj=0.291, ti=0.233, grade=None):
    bj = HSSBranch(rect(6, 4, tj, grade), 60, weld_j)
    bi = HSSBranch(rect(5, 3, ti, grade), 60, weld_i)
    chord = rect(8, 8, chord_t, grade)
    gap = HSSJoint.gap_for_eccentricity(chord, bj, bi, -1.0 * IN)
    return HSSJoint(chord, "K", (bj, bi), gap=gap, overlapping=1)


@pytest.mark.parametrize("weld_args", [{}, {"chord_t": 0.5, "tj": 0.313, "ti": 0.25,
                                            "grade": A1085}])
def test_example_9_4_and_3_4_overlap(weld_args):
    """Strengths of Example 9.4 and required throats of Examples 9.4 and 3.4."""
    j = joint_9_4(throat(0.183), throat(0.164), **weld_args)
    assert j.overlap == pytest.approx(50.1, abs=0.15)
    r = run(j, [(-75,), (75,)])
    if not weld_args:
        assert cap(r, "branch_yielding.k2") == pytest.approx(163, rel=0.01)
        assert cap(r, "branch_yielding.k1") == pytest.approx(255, rel=0.01)
    assert r["weld.1"].ratio == pytest.approx(1.0, abs=0.01)
    assert r["weld.2"].ratio == pytest.approx(1.0, abs=0.015)
    assert all(v.status is Status.OK for v in limits(r).values())


@pytest.mark.parametrize("method, tj, ti", [(LRFD, 0.449, 0.357), (ASD, 0.448, 0.356)])
def test_example_3_5_weld_develops_the_wall(method, tj, ti):
    j = joint_9_4(throat(tj, method="develop"), throat(ti, method="develop"),
                  chord_t=0.5, tj=0.313, ti=0.25, grade=A1085)
    r = run(j, [(-75,), (75,)], method=method)
    assert r["weld.1"].ratio == pytest.approx(1.0, abs=0.005)
    assert r["weld.2"].ratio == pytest.approx(1.0, abs=0.005)


def joint_9_5(weld=CJP, **kw):
    b = HSSBranch(rect(8, 8, 0.375, A1085), 45, weld)
    return HSSJoint(rect(12, 12, 0.5, A1085), "K", (b, b), gap=2.5 * IN, **kw)


def test_example_9_5_unbalanced_gap():
    j = joint_9_5(throat(0.2), end_distance=6.95 * IN)
    assert j.eccentricity / IN == pytest.approx(0.907, abs=0.002)
    s = math.sin(math.radians(45))
    r = run(j, [(-240,), (127,)], left=(-430, 0), opposite=-(240 - 127) * s)
    assert cap(r, "chord_plastification.k1") == pytest.approx(360, rel=0.01)
    assert r["chord_plastification.k1"].ratio == pytest.approx(0.353, abs=0.003)
    assert r["interaction.2"].ratio == pytest.approx(0.353, abs=0.003)
    assert all(v.status is Status.OK for v in limits(r).values())
    for key in ("chord_punching.k1", "branch_yielding.k1", "chord_shear",
                "chord_punching.x1", "branch_yielding.x1", "sidewall_buckling.x1"):
        assert not r[key].applicable
    # effective weld length 31.5 in. of the branch that also works as a cross-connection
    assert r["weld.1"].demand == pytest.approx(240 * KIP / (31.5 * IN), rel=0.005)
    # end distance 6.92 in.
    assert r["end_distance"].demand / IN == pytest.approx(6.92, abs=0.01)


def test_example_9_5_cross_part():
    """The Guide takes Q_f of each part with its share of the chord force; here, with the
    whole force, so the cross part is compared with a low chord force."""
    s = math.sin(math.radians(45))
    r = run(joint_9_5(), [(-240,), (127,)], left=(-80, 0), opposite=-(240 - 127) * s)
    assert cap(r, "chord_plastification.x1") == pytest.approx(223, rel=0.01)
    assert r["interaction.1"].ratio == pytest.approx(0.860, abs=0.005)


@pytest.mark.parametrize("method, M, chord, plast, punch", [
    (LRFD, 180, -150, 257, 248), (ASD, 120, -100, 163, 165)])
def test_example_10_1_round_cross_in_plane(method, M, chord, plast, punch):
    b = HSSBranch(pipe(4.0, 0.233), 45, CJP)
    j = HSSJoint(pipe(6.0, 0.349), "X", (b, b))
    r = run(j, [(0, M, 0), (0, -M, 0)], (chord, 0), (chord, 0), method)
    for i in "12":
        assert r[f"chord_plastification_ip.{i}"].capacity / KIPIN == pytest.approx(plast, rel=0.01)
        assert r[f"chord_punching_ip.{i}"].capacity / KIPIN == pytest.approx(punch, rel=0.01)
    assert r["interaction.1"].ratio == pytest.approx((M / min(plast, punch)) ** 2, rel=0.02)


@pytest.mark.parametrize("method, P, M, axial, bending, total", [
    (LRFD, 2.67, 462, 0.00975, 0.818, 0.828), (ASD, 1.91, 330, 0.0105, 0.875, 0.886)])
def test_example_10_2_vierendeel(method, P, M, axial, bending, total):
    j = HSSJoint(rect(6, 6, 0.5, A1085), "TY", (HSSBranch(rect(6, 6, 0.25, A1085), 90, CJP),))
    f = 1.0 if method is LRFD else 5.74 / 8.04
    r = run(j, [(-P, M, 0)], left=(8.04 * f, 231 * f), right=(8.04 * f, -231 * f),
            method=method)
    assert r["branch_yielding.y1"].ratio == pytest.approx(axial, rel=0.01)
    assert r["branch_yielding_ip.1"].ratio == pytest.approx(bending, rel=0.01)
    assert r["interaction.1"].ratio == pytest.approx(total, rel=0.01)
    if method is LRFD:
        assert cap(r, "sidewall_yielding.y1") == pytest.approx(488, rel=0.01)
        assert cap(r, "sidewall_crippling.y1") == pytest.approx(1450, rel=0.01)
        assert r["sidewall_ip.1"].capacity / KIPIN == pytest.approx(903, rel=0.01)
    assert all(v.status is Status.OK for v in limits(r).values())


@pytest.mark.parametrize("method, M, chord, expected", [
    (LRFD, 210, -600, 247), (ASD, 140, -400, 153)])
def test_example_10_3_cross_out_of_plane(method, M, chord, expected):
    b = HSSBranch(rect(8, 6, 0.349), 90, CJP)
    j = HSSJoint(rect(12, 16, 0.465), "X", (b, b))
    r = run(j, [(0, 0, M), (0, 0, -M)], (chord, 0), (chord, 0), method)
    assert r["chord_plastification_op.1"].capacity / KIPIN == pytest.approx(expected, rel=0.01)
    assert not r["chord_distortion.1"].applicable
    assert all(v.status is Status.OK for v in limits(r).values())


@pytest.mark.parametrize("method, M, branch, side", [
    (LRFD, 1260, 1370, 1810), (ASD, 900, 911, 1210)])
def test_example_10_4_t_out_of_plane(method, M, branch, side):
    j = HSSJoint(rect(8, 8, 0.465), "TY", (HSSBranch(rect(8, 8, 0.349), 90, CJP),))
    r = run(j, [(0, 0, M)], method=method)
    assert r["branch_yielding_op.1"].capacity / KIPIN == pytest.approx(branch, rel=0.01)
    assert r["sidewall_op.1"].capacity / KIPIN == pytest.approx(side, rel=0.01)
    assert r["chord_distortion.1"].applicable


# ---------------------------------------------------------------- classification

def shares(j, n1, n2, opposite=0.0):
    parts = classify(j, JointForces((BranchForces(n1), BranchForces(n2)), opposite=opposite))
    return [{p.mode: round(p.share, 4) for p in x} for x in parts]


def test_balance_within_20_percent():
    j = joint_9_5()
    assert shares(j, -100, 80) == [{"k": 1}, {"k": 1}]
    assert shares(j, -80, 100) == [{"k": 1}, {"k": 1}]
    assert shares(j, -100, 60) == [{"k": 0.6, "y": 0.4}, {"k": 1}]
    assert shares(j, -100, 0) == [{"y": 1}, {"y": 1}]
    assert shares(j, 0, 0) == [{"y": 1}, {"y": 1}]
    s = math.sin(math.radians(45))
    assert shares(j, -100, 50, -20 * s) == [{"k": 0.5, "x": 0.2, "y": 0.3}, {"k": 1}]
    assert shares(j, -100, 50, 20 * s) == [{"k": 0.5, "y": 0.5}, {"k": 1}]


def test_same_sense_is_not_a_k():
    assert shares(joint_9_5(), -100, -50) == [{"y": 1}, {"y": 1}]


def test_large_gap_acts_as_two_y_and_shears_the_chord():
    b = HSSBranch(rect(4, 4, 0.25), 45, CJP)
    j = HSSJoint(rect(8, 8, 0.375), "K", (b, b), gap=8 * IN)
    assert j.acts_as_two_y
    r = run(j, [(-40,), (40,)])
    assert "chord_plastification.y1" in r and "chord_plastification.k1" not in r
    assert r["chord_shear"].applicable
    assert "limit_eccentricity" not in r


def test_cross_joint_takes_the_common_force():
    b = HSSBranch(rect(4, 4, 0.25), 90, CJP)
    j = HSSJoint(rect(8, 8, 0.375), "X", (b, b))
    assert shares(j, -100, -60) == [{"x": 0.6, "y": 0.4}, {"x": 1}]
    assert shares(j, -100, 60) == [{"y": 1}, {"y": 1}]


# ---------------------------------------------------------------- behaviour

def test_pair_on_a_face_is_weaker_than_one_branch():
    j = joint_9_5()
    one = run(j, [(-100,), (0,)])["interaction.1"].ratio
    two = run(j, [(-100,), (-100,)])["interaction.1"].ratio
    assert one < two < 2 * one


def test_round_branch_on_rectangular_chord_is_square_times_pi_over_4():
    dev = throat(0.4, method="develop")
    chord = rect(8, 8, 0.375)
    sq = run(HSSJoint(chord, "TY", (HSSBranch(rect(4, 4, 0.25), 60, dev),)), [(-50,)])
    rd = run(HSSJoint(chord, "TY", (HSSBranch(pipe(4, 0.25), 60, dev),)), [(-50,)])
    key = "chord_plastification.y1"
    assert rd[key].capacity == pytest.approx(math.pi / 4 * sq[key].capacity)


def test_outside_the_limits_the_joint_fails():
    b = HSSBranch(rect(2, 2, 0.25), 60, CJP)
    r = run(HSSJoint(rect(12, 12, 0.25), "TY", (b,)), [(-1,)])
    assert r["limit_width_ratio"].status is Status.NG  # β = 0.17
    assert r["limit_chord_slenderness"].status is Status.NG  # B/t = 48
    assert r["interaction.1"].status is Status.OK


def test_overlap_and_order_of_the_branches():
    b = HSSBranch(rect(4, 4, 0.25), 45, CJP)
    j = HSSJoint(rect(6, 6, 0.375), "K", (b, b), gap=-0.5 * IN)
    r = run(j, [(-40,), (40,)])
    assert r["limit_overlap"].status is Status.NG  # 9 %


def test_projected_gap_shears_the_chord_of_an_inclined_cross():
    b = HSSBranch(rect(3, 3, 0.25), 35, CJP)
    j = HSSJoint(rect(8, 8, 0.375), "X", (b, b))
    assert j.projected_gap > 0
    r = run(j, [(-40,), (-40,)])
    assert cap(r, "chord_shear") == pytest.approx(
        0.9 * 0.6 * 50 * 2 * 0.375 * (8 - 3 * 0.375), rel=1e-3)
    assert r["chord_shear"].demand / KIP == pytest.approx(40 * math.sin(math.radians(35)))


def test_chord_shear_in_the_gap_adds_the_shear_of_the_chord():
    b = HSSBranch(rect(4, 6, 0.25), 45, CJP)
    j = HSSJoint(rect(6, 10, 0.25), "K", (b, b), gap=2 * IN)
    f = (BranchForces(60 * KIP), BranchForces(-60 * KIP))
    left = ChordForces(V=50 * KIP)
    right = chord_side_forces(j, f, left)
    assert right.V == pytest.approx(left.V)
    r = {x.id: x for x in check_hss_joint(j, JointForces(f, left, right), LRFD)}
    n = 60 * math.sin(math.radians(45))
    assert r["hss_joint.chord_shear"].demand / KIP == pytest.approx(50 + n)
    assert r["hss_joint.chord_shear"].status is Status.NG
    # with a purlin: the shear jumps by the unbalanced force and the purlin
    assert chord_side_forces(j, (f[0], BranchForces()), left, opposite=n * KIP).V \
        == pytest.approx(left.V)


def test_overlap_with_forces_of_the_same_sense():
    j = joint_9_4(throat(0.2), throat(0.2))
    k, y = run(j, [(-75,), (75,)]), run(j, [(-75,), (-75,)])
    assert y["weld.1"].ratio >= k["weld.1"].ratio
    assert y["branch_yielding.y2"].ratio == pytest.approx(k["branch_yielding.k2"].ratio)


def test_unloaded_branch_has_no_k_limits():
    b = HSSBranch(rect(3, 3, 0.25), 60, CJP)
    j = HSSJoint(rect(8, 8, 0.375), "K", (b, b), gap=2 * IN)
    assert all(v.status is Status.OK for v in limits(run(j, [(-20,), (0,)])).values())
    assert run(j, [(-20,), (20,)])["limit_gap"].status is Status.NG


def test_eccentricity_reduces_the_strength_of_two_y():
    b = HSSBranch(rect(6, 6, 0.375), 45, CJP)
    j = HSSJoint(rect(12, 12, 0.5), "K", (b, b), gap=30 * IN)
    assert j.acts_as_two_y
    f = (BranchForces(-150 * KIP), BranchForces(150 * KIP))
    left = ChordForces(-400 * KIP)
    right = chord_side_forces(j, f, left)
    half = j.eccentricity * (right.N - left.N) / 2
    free = check_hss_joint(j, JointForces(f, left, right), LRFD)
    given = check_hss_joint(j, JointForces(
        f, ChordForces(left.N, -half), ChordForces(right.N, half),
        eccentricity_moment_included=True), LRFD)
    without = check_hss_joint(j, JointForces(f, left, right,
                                             eccentricity_moment_included=True), LRFD)
    a, b_, c = (next(r.ratio for r in x if r.id == "hss_joint.interaction.1")
                for x in (free, given, without))
    assert a == pytest.approx(b_)
    assert a > 1.05 * c


def test_inclined_branch_keeps_the_walls_in_the_plane():
    j = HSSJoint(rect(8, 8, 0.25), "TY", (HSSBranch(rect(3, 7, 0.375), 30, CJP),))
    r = run(j, [(-20, 60, 0)])["branch_yielding_ip.1"]
    assert r.capacity / KIPIN == pytest.approx(0.95 * 50 * 0.375 * 2.25 ** 2 / 2, rel=1e-3)


def test_wider_branch_cannot_overlap_a_narrower_one():
    j = HSSJoint(rect(8, 8, 0.375), "K", (HSSBranch(rect(4, 4, 0.25), 60, CJP),
                                          HSSBranch(rect(4, 7, 0.25), 60, CJP)), gap=-3 * IN)
    assert run(j, [(-40,), (40,)])["limit_branch_ratio"].status is Status.NG


def test_near_the_chord_end_the_sidewalls_lose_strength():
    b = HSSBranch(rect(4, 6, 0.25), 90, CJP)
    chord = rect(6, 6, 0.25)
    far = run(HSSJoint(chord, "TY", (b,)), [(-20,)])
    near = run(HSSJoint(chord, "TY", (b,), end_distance=2 * IN), [(-20,)])
    for key in ("sidewall_yielding.y1", "sidewall_crippling.y1"):
        assert near[key].capacity < far[key].capacity


def test_round_cross_weld_length():
    """Eq. K5-16: fully effective for βγ ≤ 4."""
    from openconex.kernel.hss_truss import weld_length_round
    lw, le = weld_length_round(4.0, 0.5, 16.0, math.pi / 2)
    assert lw == pytest.approx(4 * math.pi)
    assert le == pytest.approx(lw)
    lw, le = weld_length_round(4.0, 0.5, 36.0, math.pi / 2)
    assert le == pytest.approx(lw * 4 / 6)


def test_weld_moduli_with_full_width():
    """With B_e = B_b/2 (θ = 90°): Eqs. K5-6 and K5-7 by hand."""
    j = HSSJoint(rect(8, 8, 0.375), "TY", (HSSBranch(rect(4, 4, 0.25), 90, throat(0.25)),))
    sip = 4 ** 2 / 3 + 2 * 4
    sop = 4 * 4 + 4 ** 2 / 3 - 2 ** 3 / (3 * 4)
    r = run(j, [(-10, 20, 0)])["weld.1"]
    assert r.demand / (KIP / IN) == pytest.approx(10 / 12 + 20 / sip, rel=1e-3)
    r = run(j, [(0, 0, 20)])["weld.1"]
    assert r.demand / (KIP / IN) == pytest.approx(20 / sop, rel=1e-3)


def test_chord_equilibrium():
    j = joint_9_5()
    f = (BranchForces(-100.0), BranchForces(100.0))
    left = ChordForces(N=50.0, M=1000.0)
    right = chord_side_forces(j, f, left)
    # branch 1 pushes to the right, branch 2 pulls to the right
    assert right.N == pytest.approx(50 - 2 * 100 * math.cos(math.radians(45)))
    assert right.M == pytest.approx(1000)
    ecc = chord_side_forces(j, f, left, eccentric=True)
    assert ecc.M - left.M == pytest.approx(j.eccentricity * (right.N - left.N))


def test_chord_section_includes_the_eccentricity():
    j = joint_9_5()
    a = run(j, [(-100,), (100,)], left=(0, 0), right=(-141, 0))["chord_section.right"].demand
    b = check_hss_joint(j, JointForces((BranchForces(-100 * KIP), BranchForces(100 * KIP)),
                                       right=ChordForces(-141 * KIP),
                                       eccentricity_moment_included=True), LRFD)
    assert next(r for r in b if r.id.endswith("section.right")).demand < a


def test_invalid_joints():
    sq, rd = HSSBranch(rect(4, 4, 0.25), 45, CJP), HSSBranch(pipe(4, 0.25), 45, CJP)
    with pytest.raises(ValueError, match="only round"):
        HSSJoint(pipe(8, 0.375), "TY", (sq,))
    with pytest.raises(ValueError, match="wider"):
        HSSJoint(rect(3, 3, 0.25), "TY", (sq,))
    eff = HSSBranch(pipe(4, 0.25), 45, throat(0.25))
    with pytest.raises(ValueError, match="K5"):
        HSSJoint(pipe(8, 0.375), "K", (eff, eff), gap=IN)
    with pytest.raises(ValueError, match="K5"):
        HSSJoint(rect(8, 8, 0.375), "TY", (eff,))
    with pytest.raises(ValueError, match="moments"):
        run(HSSJoint(rect(8, 8, 0.375), "K", (sq, sq), gap=IN), [(1, 1, 0), (-1,)])
    with pytest.raises(ValueError, match="moments"):
        run(HSSJoint(rect(8, 8, 0.375), "TY", (rd,)), [(1, 1, 0)])


def test_envelope_and_titles():
    j = joint_9_5(BranchWeld(size=8.0), end_distance=500.0)
    cases = [("a", JointForces((BranchForces(-3e5), BranchForces(3e5)))),
             ("b", JointForces((BranchForces(-5e5), BranchForces(2e5)))),
             ("c", JointForces((BranchForces(2e5), BranchForces(-5e5))))]
    out = {r.id: r for r in check_hss_joint_envelope(j, cases, LRFD)}
    assert out["hss_joint.interaction.1"].combo == "b"
    assert out["hss_joint.interaction.2"].combo == "c"
    for lang in ("es", "en"):
        assert all(r.text_id in catalog(lang) for r in out.values())
