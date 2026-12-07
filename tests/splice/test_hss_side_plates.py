# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""HSS splice with side plates (S-1): hand calculation and behaviour.

No published example of a complete HSS splice with bolted side plates exists in the
AISC Manual or Design Guide 24, so the bolt, plate and tube limit states are
checked against a hand calculation of their equations (AISC 360-22 §J3.7, §J3.11,
§J4, §J5.2, §D3) and against AISC Manual 16th ed. Table 7-1 (3/4 in. Group 120 N
bolt, single shear: φr_n = 17.9 kips) and Table 7-4 style bearing values. Force
distribution is checked by equilibrium (N, M_y, M_z, V and T).
"""

import math

import pytest

from openconex.connections.splice.hss import (
    BlindBolt,
    HSSForces,
    HSSSplice,
    HSSSpliceKind,
    SidePlateJoint,
    SidePlates,
    SplicePlate,
    check_hss_splice,
    check_hss_splice_envelope,
    detailing_checks,
    side_filler,
    side_plate_forces,
)
from openconex.core.loads import Method
from openconex.core.materials import SteelGrade
from openconex.core.model import BoltSpec, HSSKind, HSSShape
from openconex.units import Kind, to_internal

K = HSSSpliceKind
IN = to_internal(1.0, "in", Kind.LENGTH)
KIP = to_internal(1.0, "kip", Kind.FORCE)
KIPIN = to_internal(1.0, "kip*in", Kind.MOMENT)
KSI = to_internal(1.0, "ksi", Kind.STRESS)
A500C = SteelGrade(name="A500 Gr. C (test)", Fy=50 * KSI, Fu=62 * KSI)
MATS = {A500C.name: A500C}
PLATE = SplicePlate(0.375 * IN, 50 * KSI, 65 * KSI)
BOLT = BoltSpec(diameter=0.75 * IN, grade="ASTM F3125 Gr. A325")


def tube(d, t, width=None):
    return HSSShape(name=f"HSS{d}", kind=HSSKind.SQUARE if width is None else
                    HSSKind.RECTANGULAR, d=d * IN, width=None if width is None else width * IN,
                    t=t * IN, grade=A500C.name, materials=MATS)


def plates(width=7.0, rows=3, lines=2, gage=4.0, lev_member=1.5):
    return SidePlates(PLATE, width * IN, rows, 3 * IN, lev_member * IN, 1.5 * IN, lines,
                      gage * IN)


def splice(z=True, y=True, a=None, b=None, gap=0.5, blind=None, finished=False,
           y_lev=3.0):
    return HSSSplice(K.SIDE_PLATES, a or tube(8, 0.465), b or tube(8, 0.465),
                     side=SidePlateJoint(BOLT, gap * IN, plates() if z else None,
                                         plates(lev_member=y_lev) if y else None, blind),
                     finished_ends=finished)


def by_id(results):
    return {r.id.removeprefix("hss_splice."): r for r in results}


def test_axial_tension_hand_calc():
    r = by_id(check_hss_splice(splice(), HSSForces(N=100 * KIP), Method.LRFD))
    # four 3/8 x 7 in. plates share 100 kips: 25 kips each, 6 bolts per plate and tube
    assert r["side_bolts_z_a"].demand == pytest.approx(25 / 6 * KIP, rel=1e-6)
    # Manual Table 7-1: 3/4 in. Group 120-N, single shear, φr_n = 17.9 kips
    assert r["side_bolts_z_a"].capacity == pytest.approx(17.9 * KIP, rel=0.002)
    # plate: Ag = 2.625 in.², φFyAg = 118 kips; An = (7 - 2(13/16 + 1/16)) 3/8 = 1.969 in.²
    assert r["side_plate_z_tension_yielding"].capacity == pytest.approx(118.1 * KIP, rel=0.002)
    assert r["side_plate_z_tension_rupture"].capacity == pytest.approx(
        0.75 * 65 * 1.96875 * KIP, rel=0.002)
    # tube net section: 4 holes of the z plates (y bolts staggered 1.5 in.), U = 1
    A = None
    for s in r["side_tube_a_net_rupture"].steps:
        if s.symbol == "A_n":
            A = s.value
    Ag = 4 * (8 - 0.465) * 0.465 - (4 - math.pi) * (1.5 * 0.465) ** 2  # centerline approx
    assert A / IN**2 == pytest.approx(Ag - 4 * 0.875 * 0.465, rel=0.02)
    assert not r["side_shear_path"].applicable
    assert all(x.status.value != "ng" for x in r.values() if x.applicable)


def test_bolt_capacity_bearing_and_tearout():
    thin = splice(a=tube(8, 0.174), b=tube(8, 0.174))
    r = by_id(check_hss_splice(thin, HSSForces(N=40 * KIP), Method.LRFD))
    # tube wall t = 0.174 in.: tearout to the tube end, lc = 1.5 - 13/32 = 1.094 in.
    # φ 1.2 lc t Fu = 0.75 (1.2)(1.094)(0.174)(62) = 10.6 kips < bearing 14.6 kips
    assert r["side_bolts_z_a"].capacity == pytest.approx(
        0.75 * 1.2 * (1.5 - 13 / 32) * 0.174 * 62 * KIP, rel=0.002)
    # in compression the wall bears away from its end: bearing or spacing tearout
    rc = by_id(check_hss_splice(thin, HSSForces(N=-40 * KIP), Method.LRFD))
    assert rc["side_bolts_z_a"].capacity == pytest.approx(
        0.75 * 2.4 * 0.75 * 0.174 * 62 * KIP, rel=0.002)


def test_moment_couple_and_torsion_equilibrium():
    s = splice()
    f = HSSForces(My=600 * KIPIN, Mz=-300 * KIPIN, T=200 * KIPIN, Vy=10 * KIP, Vz=-20 * KIP,
                  N=30 * KIP)
    pf = side_plate_forces(s, f)
    zc = (8 + 0.375) / 2 * IN
    own = 0.375 * 7**3 / 12 * IN**4
    # moments: plate forces about each axis plus the in-plane moments of the other pair
    My = sum(p.P * p.sign * zc for p in pf if p.pair == "z") + sum(
        p.M for p in pf if p.pair == "y")
    Mz = sum(p.P * p.sign * zc for p in pf if p.pair == "y") + sum(
        p.M for p in pf if p.pair == "z")
    # the weak-axis bending of the plates (w t³/12) is the only part left out
    assert My == pytest.approx(f.My, rel=1e-3)
    assert Mz == pytest.approx(f.Mz, rel=1e-3)
    assert sum(p.P for p in pf) == pytest.approx(f.N, rel=1e-9)
    assert sum(p.V for p in pf if p.pair == "z") == pytest.approx(f.Vy, rel=1e-9)
    assert sum(p.V for p in pf if p.pair == "y") == pytest.approx(f.Vz, rel=1e-9)
    # M_x = y F_z - z F_y
    T = sum(-p.sign * zc * p.V for p in pf if p.pair == "z") + sum(
        p.sign * zc * p.V for p in pf if p.pair == "y")
    assert T == pytest.approx(f.T, rel=1e-9)
    assert own > 0


def test_one_pair_and_shear_path():
    s = splice(y=False)
    r = by_id(check_hss_splice(s, HSSForces(Vz=5 * KIP), Method.LRFD))
    assert r["side_shear_path"].status.value == "ng"
    r = by_id(check_hss_splice(s, HSSForces(Vy=5 * KIP, My=100 * KIPIN), Method.LRFD))
    assert not r["side_shear_path"].applicable
    # one pair connected: U = 1 - x̄/l with x̄ = H²/(4(B + H)) on the centerline-ish
    U = next(x.value for x in r["side_tube_a_net_rupture"].steps if x.symbol == "U")
    assert 0.0 < U < 1.0


def test_blind_bolts_use_manufacturer_data():
    bb = BlindBolt(shear=30 * KIP, hole=1.0 * IN, name="test", phi=0.75, omega=2.0,
                   min_spacing=2.5 * IN, min_edge=1.25 * IN)
    s = splice(blind=bb, y_lev=1.5)
    r = by_id(check_hss_splice(s, HSSForces(N=60 * KIP), Method.LRFD))
    shear = next(x.value for x in r["side_bolts_z_a"].steps if x.symbol == r"\phi r_{n,v}")
    assert shear == pytest.approx(22.5 * KIP, rel=1e-6)
    # the 1 in. hole governs: plate tearout 0.75 (1.2)(1.5 - 0.5)(0.375)(65) = 21.9 kips
    assert r["side_bolts_z_a"].capacity == pytest.approx(21.94 * KIP, rel=0.002)
    d = by_id(detailing_checks(s))
    assert d["side_bolts_z_min_edge"].capacity == pytest.approx(1.5 * IN)
    assert "side_bolts_crossing" not in d  # blind bolts do not cross the tube
    ra = by_id(check_hss_splice(s, HSSForces(N=60 * KIP), Method.ASD))
    shear = next(x.value for x in ra["side_bolts_z_a"].steps if x.symbol == r"r_{n,v}/\Omega")
    assert shear == pytest.approx(15 * KIP, rel=1e-6)


def test_through_bolts_must_not_cross():
    d = by_id(detailing_checks(splice(y_lev=1.5)))
    assert d["side_bolts_crossing"].status.value == "ng"
    d = by_id(detailing_checks(splice(y_lev=3.0)))
    assert d["side_bolts_crossing"].status.value == "ok"
    assert d["side_bolts_z_on_flat"].status.value == "ok"


def test_fillers_reduce_bolt_shear():
    s = splice(a=tube(8, 0.465), b=tube(7, 0.465))
    assert side_filler(s, "z", "b") == pytest.approx(0.5 * IN)
    r = by_id(check_hss_splice(s, HSSForces(N=100 * KIP), Method.LRFD))
    # §J5.2: 1 - 0.4(0.5 - 0.25) = 0.90
    assert r["side_bolts_z_b"].capacity == pytest.approx(0.9 * 17.9 * KIP, rel=0.003)
    assert r["side_bolts_z_a"].capacity == pytest.approx(17.9 * KIP, rel=0.003)
    d = by_id(detailing_checks(s))
    assert d["side_filler_z_b"].applicable and not d["side_filler_z_a"].applicable


def test_bearing_ends_and_envelope():
    s = splice(gap=0.0, finished=True)
    pf = side_plate_forces(s, HSSForces(N=-200 * KIP, My=300 * KIPIN))
    assert all(p.P >= 0 for p in pf)
    r = by_id(check_hss_splice(s, HSSForces(N=-200 * KIP), Method.LRFD))
    assert not r["side_plate_z_compression"].applicable
    r = by_id(check_hss_splice(splice(), HSSForces(N=-100 * KIP), Method.LRFD))
    assert r["side_plate_z_compression"].applicable
    env = by_id(check_hss_splice_envelope(splice(), [("1", HSSForces(N=50 * KIP)),
                                                     ("2", HSSForces(N=-80 * KIP))],
                                          Method.LRFD))
    assert env["side_plate_z_compression"].combo == "2"


def test_validation_errors():
    with pytest.raises(ValueError):
        HSSSplice(K.SIDE_PLATES, tube(8, 0.465), tube(8, 0.465))
    with pytest.raises(ValueError):
        HSSSplice(K.SIDE_PLATES, tube(8, 0.465), tube(8, 0.465),
                  side=SidePlateJoint(BOLT, 0.0))
    with pytest.raises(ValueError):
        HSSSplice(K.SIDE_PLATES, tube(8, 0.465), tube(8, 0.465),
                  side=SidePlateJoint(BOLT, 0.0, plates(rows=1)))
