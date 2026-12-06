# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Bolted splices of single and double angles (F7c).

* A real truss chord splice (generic data): 2L6x6x3/8 A36, 3 in. between the
  backs, plates 5/8 in. on each leg of each angle (2L-1), 5/8 in. A325-N bolts,
  N = 421 kN LRFD, against a hand calculation and the bolt forces of a commercial
  finite element model of the same detail (34.8 kN on the vertical-leg bolts,
  63.1 % of the bolt shear strength).
* AISC Design Examples v16.0, Example D.2 (single angle in tension): U, yielding
  and rupture of an L4x4x1/2 connected by one leg.
* Behaviour: force distribution, compression, double shear, fillers, the
  eccentric single-leg plate, detailing and the envelope.
"""

import math

import pytest

from openconex.connections.splice.angle import (
    Angle,
    AngleForces,
    AngleSplice,
    AngleSpliceKind,
    LegSplice,
    SpliceAngle,
    check_angle_splice,
    check_angle_splice_envelope,
    detailing_checks,
    leg_forces,
)
from openconex.core.loads import Method
from openconex.core.model import BoltSpec
from openconex.units import Kind, from_internal, to_internal

K = AngleSpliceKind


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


def kip(value):
    return from_internal(value, Kind.FORCE, "kip")


def by_id(results):
    return {r.id.removeprefix("angle_splice."): r for r in results}


BOLT = BoltSpec(diameter=inch(5 / 8))
L6 = Angle(inch(6), inch(6), inch(3 / 8), ksi(36), ksi(58), kdes=inch(7 / 8),
           name="L6X6X3/8", A=to_internal(4.38, "in^2", Kind.AREA))
L6_516 = Angle(inch(6), inch(6), inch(5 / 16), ksi(36), ksi(58), kdes=inch(13 / 16))
FY, FU = ksi(50), ksi(65)                     # plates A572 Gr. 50
V_LEG = LegSplice(BOLT, rows=3, spacing=50, gage=76.2, lev_member=28.75, lev_plate=30,
                  width=inch(5.5), thickness=inch(5 / 8), Fy=FY, Fu=FU)
H_LEG = LegSplice(BOLT, rows=2, spacing=50, gage=50, lines=2, gage2=65, lev_member=23.4,
                  lev_plate=34.5, width=inch(5.5), thickness=inch(5 / 8), Fy=FY, Fu=FU)
CHORD = AngleSplice(K.DOUBLE_PLATES, L6, L6, v=V_LEG, h=H_LEG, back_gap=inch(3),
                    joint_gap=inch(1 / 8))
N = 421e3


# -- hand calculation of the chord splice --------------------------------------------------
T = inch(3 / 8)
HOLE = inch(11 / 16)                          # standard hole, 5/8 in. bolt
HOLE_NET = HOLE + inch(1 / 16)
AB = math.pi / 4 * inch(5 / 8) ** 2
RNV = 0.75 * ksi(54) * AB                     # A325-N, single shear
LEG_AREA = (inch(6) - T / 2) * T              # centerline area of one leg
SHARE = LEG_AREA / (2 * LEG_AREA)             # equal legs: one half each
F_LEG = N / 2 * SHARE                         # one leg of one angle


def test_chord_leg_forces_follow_the_leg_areas():
    lf = leg_forces(CHORD, L6, AngleForces(N=N))
    assert lf["v"].F == pytest.approx(F_LEG, rel=1e-9)
    assert lf["h"].F == pytest.approx(F_LEG, rel=1e-9)
    assert 2 * (lf["v"].F + lf["h"].F) == pytest.approx(N)


def test_chord_bolts_match_hand_calculation_and_finite_elements():
    r = by_id(check_angle_splice(CHORD, AngleForces(N=N), Method.LRFD))
    # vertical leg: 3 bolts per side, shear governs over bearing and tearout
    assert r["v_bolts_a"].demand == pytest.approx(F_LEG)
    assert r["v_bolts_a"].capacity == pytest.approx(3 * RNV, rel=1e-6)
    per_bolt = F_LEG / 3
    assert per_bolt / 1e3 == pytest.approx(34.8, rel=0.01)      # finite element model
    assert r["v_bolts_a"].ratio == pytest.approx(0.631, rel=0.01)
    # horizontal leg: 4 bolts per side
    # the end bolts tear out toward the member end (l_e = 23.4 mm)
    from openconex.kernel import bolts
    end = bolts.bolt_tearout(BOLT, T, ksi(58), 23.4 - HOLE / 2, 0.0, Method.LRFD).capacity
    assert end < RNV
    assert r["h_bolts_a"].capacity == pytest.approx(2 * (end + RNV), rel=1e-6)
    assert F_LEG / 4 / 1e3 == pytest.approx(26.3, rel=0.01)
    assert r["v_bolts_b"].ratio == pytest.approx(r["v_bolts_a"].ratio)


def test_chord_bearing_and_tearout_per_bolt():
    """The finite element model reports 108.9 kN bearing and 73.0 kN tearout on the
    3/8 in. leg with the 30 mm edge."""
    from openconex.kernel import bolts
    bearing = bolts.bolt_bearing(BOLT, T, ksi(58), 0.0, Method.LRFD).capacity
    tearout = bolts.bolt_tearout(BOLT, T, ksi(58), 30 - HOLE / 2, 0.0, Method.LRFD).capacity
    assert bearing / 1e3 == pytest.approx(108.9, rel=0.005)
    assert tearout / 1e3 == pytest.approx(73.0, rel=0.005)


def test_chord_member_and_plates_hand_calculation():
    r = by_id(check_angle_splice(CHORD, AngleForces(N=N), Method.LRFD))
    Ag = 2 * L6.A
    assert r["member_a_tension_yielding"].capacity == pytest.approx(0.9 * ksi(36) * Ag)
    An = Ag - 2 * 3 * HOLE_NET * T                # one hole per line, three lines per angle
    assert r["member_a_tension_rupture"].capacity == pytest.approx(0.75 * ksi(58) * An)
    # horizontal leg block shear: shear plane along the inner line and tension to the toe
    # (both lines), or along the outer line alone (half the bolts, half the force)
    L = 23.4 + 50
    agv, anv = L * T, (L - 1.5 * HOLE_NET) * T
    toe = inch(6) - 50 - 65

    def rn(ant):
        return min(0.6 * ksi(58) * anv, 0.6 * ksi(36) * agv) + ksi(58) * ant
    both = rn((toe + 65 - 1.5 * HOLE_NET) * T)
    outer = 2 * rn((toe - 0.5 * HOLE_NET) * T)
    assert r["h_block_shear_a"].capacity == pytest.approx(0.75 * min(both, outer))
    assert r["h_block_shear_a"].demand == pytest.approx(F_LEG)
    tp, w = inch(5 / 8), inch(5.5)
    assert r["h_element_tension_rupture"].capacity == pytest.approx(
        0.75 * FU * min((w - 2 * HOLE_NET) * tp, 0.85 * w * tp))
    assert r["v_element_tension_rupture"].capacity == pytest.approx(
        0.75 * FU * min((w - HOLE_NET) * tp, 0.85 * w * tp))
    assert all(x.status.value != "ng" for x in r.values())


def test_chord_with_a36_plates_as_in_the_finite_element_model():
    a36 = AngleSplice(K.DOUBLE_PLATES, L6, L6,
                      v=V_LEG.__class__(**{**V_LEG.__dict__, "Fy": ksi(36), "Fu": ksi(58)}),
                      h=H_LEG.__class__(**{**H_LEG.__dict__, "Fy": ksi(36), "Fu": ksi(58)}),
                      back_gap=inch(3), joint_gap=inch(1 / 8))
    r = by_id(check_angle_splice(a36, AngleForces(N=N), Method.LRFD))
    r50 = by_id(check_angle_splice(CHORD, AngleForces(N=N), Method.LRFD))
    assert r["v_bolts_a"].ratio == pytest.approx(r50["v_bolts_a"].ratio)   # shear governs
    assert r["h_element_tension_yielding"].capacity < r50["h_element_tension_yielding"].capacity


def test_chord_detailing():
    d = by_id(detailing_checks(CHORD))
    assert d["gap_fit"].demand == pytest.approx(2 * inch(5 / 8))
    assert d["gap_fit"].status.value == "ok"
    assert d["h_min_edge"].capacity == pytest.approx(23.4)
    assert d["v_gage_fillet"].demand == pytest.approx(inch(7 / 8) + HOLE / 2)
    assert all(x.status.value == "ok" for x in d.values())


# -- AISC Design Examples v16.0, Example D.2 -----------------------------------------------
def test_design_example_d2_single_angle_one_leg():
    """L4x4x1/2 A36, one line of four 3/4 in. bolts at 3 in.: U = 0.869,
    φPn = 122 kip (yielding) and 125 kip (rupture)."""
    angle = Angle(inch(4), inch(4), inch(1 / 2), ksi(36), ksi(58),
                  A=to_internal(3.75, "in^2", Kind.AREA))
    bolt = BoltSpec(diameter=inch(3 / 4))
    leg = LegSplice(bolt, rows=4, spacing=inch(3), gage=inch(2.5), lev_member=inch(1.5),
                    lev_plate=inch(1.5), width=inch(4), thickness=inch(1 / 2), Fy=ksi(36),
                    Fu=ksi(58))
    s = AngleSplice(K.ONE_LEG, angle, angle, h=leg)
    r = by_id(check_angle_splice(s, AngleForces(N=to_internal(100, "kip", Kind.FORCE)),
                                 Method.LRFD))
    rupture = r["member_a_tension_rupture"]
    U = next(st.value for st in rupture.steps if st.symbol == "U")
    assert U == pytest.approx(0.869, abs=0.001)
    assert kip(r["member_a_tension_yielding"].capacity) == pytest.approx(122, rel=0.005)
    assert kip(rupture.capacity) == pytest.approx(125, rel=0.005)


# -- behaviour ------------------------------------------------------------------------------
def test_moments_keep_the_axial_equilibrium():
    f = AngleForces(N=200e3, My=8e6, Mz=3e6)
    s = AngleSplice(K.BOTH_LEGS, L6, L6, v=V_LEG, h=H_LEG)
    lf = leg_forces(s, L6, f)
    assert lf["v"].F + lf["h"].F == pytest.approx(f.N, rel=1e-9)
    assert lf["v"].M > 0 and lf["h"].M > 0
    # M_y (in the plane of the vertical legs) loads the vertical leg
    up = leg_forces(s, L6, AngleForces(N=0, My=8e6))
    assert up["v"].F == pytest.approx(-up["h"].F)
    assert up["v"].F > 0


def test_compression_bears_toward_the_joint_and_checks_the_plates():
    r = by_id(check_angle_splice(CHORD, AngleForces(N=-N), Method.LRFD))
    assert r["v_element_compression"].applicable
    assert not r["member_a_tension_rupture"].applicable
    t = by_id(check_angle_splice(CHORD, AngleForces(N=N), Method.LRFD))
    assert r["v_bolts_a"].demand == pytest.approx(t["v_bolts_a"].demand)
    # L = gap + 2 l_e,m, K = 0.65, short: P_n = F_y A_g
    assert r["v_element_compression"].capacity == pytest.approx(
        0.9 * FY * inch(5.5) * inch(5 / 8))


def test_asd_is_below_lrfd():
    lr = by_id(check_angle_splice(CHORD, AngleForces(N=N), Method.LRFD))
    asd = by_id(check_angle_splice(CHORD, AngleForces(N=N), Method.ASD))
    assert asd["v_bolts_a"].capacity == pytest.approx(lr["v_bolts_a"].capacity / 0.75 / 2.0)


def test_central_plate_double_shear_and_fillers():
    v = LegSplice(BOLT, rows=3, spacing=50, gage=76.2, lev_member=28.75, lev_plate=30,
                  width=inch(5.5), thickness=inch(1 / 2), Fy=FY, Fu=FU)
    s = AngleSplice(K.DOUBLE_CENTRAL, L6, L6, v=v, h=H_LEG, back_gap=inch(1.5))
    r = by_id(check_angle_splice(s, AngleForces(N=N), Method.LRFD))
    factor = 1 - 0.4 * (0.5 - 0.25)                # 1/2 in. fillers each side
    assert r["v_bolts_a"].capacity == pytest.approx(3 * 2 * RNV * factor, rel=1e-6)
    assert r["v_bolts_a"].demand == pytest.approx(2 * F_LEG)
    assert r["v_element_tension_yielding"].demand == pytest.approx(2 * F_LEG)
    d = by_id(detailing_checks(s))
    assert d["filler_thickness"].demand == pytest.approx(inch(0.5))
    assert d["gap_fit"].status.value == "ok"


def test_plates_that_do_not_fit_in_the_gap():
    s = AngleSplice(K.DOUBLE_PLATES, L6, L6, v=V_LEG, h=H_LEG, back_gap=inch(1))
    assert by_id(detailing_checks(s))["gap_fit"].status.value == "ng"


def test_nested_angles_with_different_members():
    sa = SpliceAngle(inch(5), inch(5), inch(3 / 8), ksi(36), ksi(58))
    v = LegSplice(BOLT, rows=3, spacing=50, gage=60, lev_member=24, lev_plate=30)
    h = LegSplice(BOLT, rows=3, spacing=50, gage=60, lev_member=28.75, lev_plate=30)
    s = AngleSplice(K.DOUBLE_NESTED, L6, L6_516, v=v, h=h, splice_angle=sa,
                    back_gap=inch(3 / 8))
    assert s.nested_filler == pytest.approx(inch(1 / 16))
    r = by_id(check_angle_splice_envelope(s, [("T", AngleForces(N=300e3)),
                                              ("C", AngleForces(N=-300e3))], Method.LRFD))
    assert r["nested_tension_yielding"].combo == "T"
    assert r["nested_compression"].combo == "C"
    assert r["nested_tension_yielding"].demand == pytest.approx(300e3 / 2)
    assert r["v_bolts_b"].capacity < r["v_bolts_a"].capacity   # thinner leg bears less
    assert "v_element_tension_yielding" not in r


def test_one_leg_plate_takes_the_eccentric_moment():
    s = AngleSplice(K.ONE_LEG, L6, L6, h=H_LEG)
    f = AngleForces(N=150e3)
    r = by_id(check_angle_splice(s, f, Method.LRFD))
    _, zc = L6.centroid
    tp, w = inch(5 / 8), inch(5.5)
    M = f.N * (zc + tp / 2)
    p = f.N / (0.9 * FY * w * tp)
    m = M / (0.9 * FY * w * tp**2 / 4)
    assert r["h_element_interaction"].demand == pytest.approx(p + 8 / 9 * m)
    assert r["h_element_interaction"].status.value == "ng"
    assert "v_bolts_a" not in r


def test_tight_edge_distance_is_an_error():
    h = LegSplice(BOLT, rows=2, spacing=50, gage=50, lines=2, gage2=65, lev_member=18,
                  lev_plate=34.5, width=inch(5.5), thickness=inch(5 / 8), Fy=FY, Fu=FU)
    s = AngleSplice(K.DOUBLE_PLATES, L6, L6, v=V_LEG, h=h, back_gap=inch(3))
    assert by_id(detailing_checks(s))["h_min_edge"].status.value == "ng"


def test_envelope_keeps_the_worst_combination_and_adds_detailing():
    out = check_angle_splice_envelope(CHORD, [("1", AngleForces(N=100e3)),
                                              ("2", AngleForces(N=N))], Method.LRFD)
    r = by_id(out)
    assert r["v_bolts_a"].combo == "2"
    assert "gap_fit" in r and "v_min_spacing" in r


@pytest.mark.parametrize("kwargs", [
    {"kind": K.ONE_LEG, "v": V_LEG, "h": H_LEG},
    {"kind": K.BOTH_LEGS, "v": V_LEG},
    {"kind": K.NESTED, "v": V_LEG, "h": H_LEG},
    {"kind": K.DOUBLE_PLATES, "v": V_LEG, "h": H_LEG},
])
def test_invalid_configurations(kwargs):
    with pytest.raises(ValueError):
        AngleSplice(member_a=L6, member_b=L6, **kwargs)


def test_angle_geometry():
    a = Angle(inch(4), inch(4), inch(1 / 2), ksi(36), ksi(58))
    yc, zc = a.centroid
    assert from_internal(yc, Kind.LENGTH, "in") == pytest.approx(1.18, abs=0.005)
    assert yc == pytest.approx(zc)
    assert from_internal(a.r_min, Kind.LENGTH, "in") == pytest.approx(0.776, rel=0.02)


def test_slip_critical_adds_the_slip_checks():
    import dataclasses

    from openconex.kernel import bolts
    from openconex.kernel.bolts import SlipClass

    s = dataclasses.replace(CHORD, slip_critical=True, slip_class=SlipClass.B)
    r = by_id(check_angle_splice(s, AngleForces(N=N), Method.LRFD))
    Tb = to_internal(19, "kip", Kind.FORCE)        # 5/8 in. A325, Table J3.1
    one = bolts.bolt_slip(BOLT, 0.0, Method.LRFD, Tb, SlipClass.B).capacity
    assert r["v_slip_a"].capacity == pytest.approx(3 * one)
    assert r["v_slip_a"].demand == pytest.approx(F_LEG)
    assert "v_slip_a" not in by_id(check_angle_splice(CHORD, AngleForces(N=N), Method.LRFD))
