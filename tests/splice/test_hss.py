# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Splices of round and rectangular HSS (F7d).

Against AISC Design Guide 24, 2nd ed. (numerical data only):

* Example 7.3: round end plate, HSS6.625x0.375, six 7/8 in. Group 120 bolts,
  b = 1-1/2 in., P_u = 150 kips: t_p ≥ 0.610 in., n ≥ 5.58 (5.57 ASD), weld to
  develop the wall ≥ 0.446 in.
* Example 7.4: square end plate with bolts on four sides, HSS6x6x3/8, eight 3/4 in.
  Group 120 bolts, a = b = 1-1/2 in., P_u = 164 kips: p = 4.18 in., p_max = 7.36 in.,
  t_c = 0.742 in., t ≥ 0.458 in., α' = 0.932 with t = 1/2 in., weld ≥ 0.307 in.
* Example 7.2: slotted round HSS6.000x0.250 with a 3/8 x 7 in. gusset: tube yielding
  190 kips, rupture 152 kips (U = 0.811), plate yielding 119 kips, four 3/16 in. x 6 in.
  fillet welds 101 kips.

Behaviour: bolt tensions in equilibrium under N, M_y and M_z, compression and
moment, torsion, two-sided plates, groove, butt plate and cross-shaped through
plates, ASD and the envelope.
"""

import pytest

from openconex.connections.splice.hss import (
    ButtPlateJoint,
    FlangeJoint,
    GrooveJoint,
    HSSForces,
    HSSSplice,
    HSSSpliceKind,
    SplicePlate,
    ThroughPlateJoint,
    TubeWeld,
    bolt_positions,
    check_hss_splice,
    check_hss_splice_envelope,
    detailing_checks,
)
from openconex.core.loads import Method
from openconex.core.materials import SteelGrade
from openconex.core.model import BoltSpec, HSSKind, HSSShape
from openconex.kernel.hss_flange import bolt_tensions
from openconex.units import Kind, to_internal

K = HSSSpliceKind
IN = to_internal(1.0, "in", Kind.LENGTH)
KIP = to_internal(1.0, "kip", Kind.FORCE)
KSI = to_internal(1.0, "ksi", Kind.STRESS)
A500C = SteelGrade(name="A500 Gr. C (DG24)", Fy=50 * KSI, Fu=62 * KSI)
MATS = {A500C.name: A500C}
A572 = (50 * KSI, 65 * KSI)
A325 = "ASTM F3125 Gr. A325"


def tube(name, kind, d, t, width=None):
    return HSSShape(name=name, kind=kind, d=d * IN, width=None if width is None else width * IN,
                    t=t * IN, grade=A500C.name, materials=MATS)


def by_id(results):
    return {r.id.removeprefix("hss_splice."): r for r in results}


def ex73(tp=0.75):
    t = tube("HSS6.625x0.375", HSSKind.ROUND, 6.625, 0.349)
    plate = SplicePlate(tp * IN, *A572)
    weld = TubeWeld(0.5 * IN, 70 * KSI)
    fl = FlangeJoint(bolt=BoltSpec(diameter=0.875 * IN, grade=A325), b=1.5 * IN,
                     width=(6.625 + 6) * IN, plate_a=plate, plate_b=plate, weld_a=weld,
                     weld_b=weld, count=6)
    return HSSSplice(K.ROUND_FLANGE, t, t, flange=fl)


def ex74(tp=0.5):
    t = tube("HSS6x6x3/8", HSSKind.SQUARE, 6, 0.349)
    plate = SplicePlate(tp * IN, *A572)
    weld = TubeWeld(5 / 16 * IN, 70 * KSI)
    fl = FlangeJoint(bolt=BoltSpec(diameter=0.75 * IN, grade=A325), b=1.5 * IN,
                     width=12 * IN, depth=12 * IN, plate_a=plate, plate_b=plate, weld_a=weld,
                     weld_b=weld, rows_y=2, rows_z=2, pitch_y=3 * IN, pitch_z=3 * IN)
    return HSSSplice(K.FLANGE_FOUR_SIDES, t, t, flange=fl)


def ex72():
    t = tube("HSS6.000x0.250", HSSKind.ROUND, 6.0, 0.233)
    tp = ThroughPlateJoint(plate=SplicePlate(0.375 * IN, *A572), width=7 * IN,
                           weld_size=3 / 16 * IN, FEXX=70 * KSI, weld_length=6 * IN, gap=IN)
    return HSSSplice(K.THROUGH_PLATE, t, t, through=tp)


# -- DG24 Example 7.3 ---------------------------------------------------------------------
@pytest.mark.parametrize("method,P", [(Method.LRFD, 150), (Method.ASD, 100)])
def test_dg24_ex73_round_end_plate(method, P):
    r = by_id(check_hss_splice(ex73(), HSSForces(N=P * KIP), method))
    # required t_p = 0.610 in. against 3/4 in.: utilization (0.610/0.75)^2
    assert r["round_plate_a"].ratio == pytest.approx((0.610 / 0.75) ** 2, rel=0.01)
    # n ≥ 5.58 (LRFD) or 5.57 (ASD) with six bolts
    n_req = 5.58 if method is Method.LRFD else 5.57
    assert r["bolts_tension"].ratio == pytest.approx(n_req / 6, rel=0.01)


def test_dg24_ex73_weld_develops_wall():
    r = by_id(check_hss_splice(ex73(), HSSForces(N=150 * KIP), Method.LRFD))
    # w ≥ 0.446 in. against 1/2 in.
    assert r["weld_a_develops_wall"].ratio == pytest.approx(0.446 / 0.5, rel=0.01)


# -- DG24 Example 7.4 ---------------------------------------------------------------------
def test_dg24_ex74_four_sided_end_plate():
    r = by_id(check_hss_splice_envelope(ex74(), [("LRFD", HSSForces(N=164 * KIP))],
                                        Method.LRFD))
    pry = r["prying_a"]
    steps = {s.symbol: s.value for s in pry.steps}
    assert pry.demand == pytest.approx(20.5 * KIP, rel=0.01)
    assert steps["t_c"] == pytest.approx(0.742 * IN, rel=0.01)
    assert steps[r"\delta"] == pytest.approx(0.806, abs=0.002)
    assert steps[r"\rho"] == pytest.approx(0.601, abs=0.002)
    assert r["prying_limit_a"].demand == pytest.approx(0.932, abs=0.01)
    assert r["tributary_a"].demand == pytest.approx(4.18 * IN, rel=0.01)
    assert r["tributary_a"].capacity == pytest.approx(7.36 * IN, rel=0.01)
    # minimum thickness 0.458 in. (Eq. 7-19) is equivalent to T_r = Q T_c at t = 0.458
    thin = by_id(check_hss_splice(ex74(0.458), HSSForces(N=164 * KIP), Method.LRFD))
    assert thin["prying_a"].ratio == pytest.approx(1.0, abs=0.01)
    # weld: w ≥ 0.307 in. with l_w = 2(B + H)
    assert r["weld_a"].ratio == pytest.approx(0.307 / (5 / 16), rel=0.01)
    assert r["tube_a_section"].ratio == pytest.approx(164 / (0.9 * 50 * 7.58), rel=0.01)


# -- DG24 Example 7.2 ---------------------------------------------------------------------
def test_dg24_ex72_slotted_round_hss():
    r = by_id(check_hss_splice(ex72(), HSSForces(N=100 * KIP), Method.LRFD))
    assert 100 / r["tube_a_section"].ratio == pytest.approx(190, rel=0.01)
    assert r["tube_a_net_rupture"].capacity == pytest.approx(152 * KIP, rel=0.01)
    U = next(s.value for s in r["tube_a_net_rupture"].steps if s.symbol == "U")
    assert U == pytest.approx(0.811, abs=0.003)
    assert 100 / r["through_plate_interaction"].ratio == pytest.approx(119, rel=0.01)
    weld = r["through_plate_weld_a"]
    assert weld.capacity * 24 * IN == pytest.approx(101 * KIP, rel=0.01)


# -- bolt tensions ------------------------------------------------------------------------
def _cells(W, H, n=40):
    return [(-W / 2 + (i + 0.5) * W / n, -H / 2 + (j + 0.5) * H / n, W * H / n / n)
            for i in range(n) for j in range(n)]


@pytest.mark.parametrize("N,My,Mz", [(100e3, 50e6, 20e6), (-300e3, 60e6, -40e6),
                                     (0.0, 0.0, 80e6)])
def test_bolt_tensions_equilibrium(N, My, Mz):
    bolts = [(-120, 160), (120, 160), (-120, -160), (120, -160), (0, 160), (0, -160)]
    cells = _cells(320, 420)
    sol = bolt_tensions(bolts, 387.0, cells, N, My, Mz)
    e0, ky, kz = sol.plane
    comp = [(y, z, -a * min(0.0, e0 + ky * z + kz * y)) for y, z, a in cells]
    Fx = sum(sol.tensions) - sum(c for *_, c in comp)
    assert Fx == pytest.approx(N, abs=1e-6 * max(abs(N), 1e3) + 1.0)
    assert sum(T * z for T, (_, z) in zip(sol.tensions, bolts, strict=True)) - sum(
        c * z for _, z, c in comp) == pytest.approx(My, rel=1e-6, abs=1.0)
    assert sum(T * y for T, (y, _) in zip(sol.tensions, bolts, strict=True)) - sum(
        c * y for y, _, c in comp) == pytest.approx(Mz, rel=1e-6, abs=1.0)
    assert min(sol.tensions) >= 0


def test_compression_without_moment_leaves_bolts_unloaded():
    r = by_id(check_hss_splice(ex74(), HSSForces(N=-300 * KIP), Method.LRFD))
    assert r["prying_a"].demand == 0
    # the tube bears on the plate: the weld takes no compression
    assert r["weld_a"].demand == 0
    assert r["tube_a_section"].ratio > 0


def test_moment_loads_one_side_of_a_round_flange():
    s = ex73()
    pts = bolt_positions(s)
    r = by_id(check_hss_splice(s, HSSForces(N=-50 * KIP, My=40 * KIP * 12 * IN),
                               Method.LRFD))
    assert r["bolts_tension"].demand > 0
    assert len(pts) == 6
    # an equivalent axial force n T_max larger than the compression
    assert r["round_plate_a"].demand > 0


def test_torsion_and_shear_go_to_the_bolts():
    s = ex73()
    n = 6
    r = by_id(check_hss_splice(s, HSSForces(Vy=60 * KIP), Method.LRFD))
    assert r["bolts_shear"].demand == pytest.approx(60 * KIP / n, rel=1e-6)
    r2 = by_id(check_hss_splice(s, HSSForces(T=10 * KIP * 12 * IN), Method.LRFD))
    radius = (6.625 / 2 + 1.5) * IN
    assert r2["bolts_shear"].demand == pytest.approx(10 * KIP * 12 * IN / (n * radius),
                                                     rel=1e-6)


def test_two_sided_flange_uses_fy_and_b_plus_t():
    t = tube("HSS8x4x3/8", HSSKind.RECTANGULAR, 8, 0.349, width=4)
    plate = SplicePlate(0.75 * IN, *A572)
    weld = TubeWeld(5 / 16 * IN, 70 * KSI)
    fl = FlangeJoint(bolt=BoltSpec(diameter=0.75 * IN, grade=A325), b=1.5 * IN,
                     width=8 * IN, depth=13 * IN, plate_a=plate, plate_b=plate, weld_a=weld,
                     weld_b=weld, rows_y=2, pitch_y=2.5 * IN)
    s = HSSSplice(K.FLANGE_TWO_SIDES, t, t, flange=fl)
    r = by_id(check_hss_splice(s, HSSForces(N=60 * KIP, My=10 * KIP * 12 * IN),
                               Method.LRFD))
    steps = {x.symbol: x.value for x in r["prying_a"].steps}
    assert steps["b'"] == pytest.approx((1.5 - 0.375 + 0.349) * IN)
    # p = plate width along the bolt line / bolts on that line
    assert steps[r"\delta"] == pytest.approx(1 - (13 / 16) / 4, abs=1e-6)
    assert "tributary_a" not in r
    # bolts on the tension side carry N/4 + M/(2 d) with the contact below
    assert r["prying_a"].demand > 60 * KIP / 4


def test_groove_pjp_and_cjp():
    a = tube("HSS8x8x1/2", HSSKind.SQUARE, 8, 0.465)
    b = tube("HSS8x8x3/8", HSSKind.SQUARE, 8, 0.349)
    f = HSSForces(N=100 * KIP, My=30 * KIP * 12 * IN)
    pjp = HSSSplice(K.GROOVE, a, b, groove=GrooveJoint("pjp", throat=0.25 * IN,
                                                         FEXX=70 * KSI))
    r = by_id(check_hss_splice(pjp, f, Method.LRFD) + detailing_checks(pjp))
    q = r["pjp_weld"]
    assert q.capacity == pytest.approx(0.80 * 0.6 * 70 * KSI * 0.25 * IN)
    assert r["pjp_min_throat"].capacity == 0.25 * IN
    cjp = HSSSplice(K.GROOVE, a, a, groove=GrooveJoint())
    rc = by_id(check_hss_splice(cjp, f, Method.LRFD))
    assert "pjp_weld" not in rc
    off = HSSSplice(K.GROOVE, a, tube("HSS7x7x1/2", HSSKind.SQUARE, 7, 0.465),
                    groove=GrooveJoint())
    assert by_id(detailing_checks(off))["groove_alignment"].ratio > 1


def test_butt_plate_offset_and_alignment():
    big = tube("HSS10x10x1/2", HSSKind.SQUARE, 10, 0.465)
    small = tube("HSS6x6x3/8", HSSKind.SQUARE, 6, 0.349)
    w = TubeWeld(5 / 16 * IN, 70 * KSI)
    bp = ButtPlateJoint(SplicePlate(1.5 * IN, *A572), 11 * IN, w, w, depth=11 * IN)
    s = HSSSplice(K.BUTT_PLATE, big, small, butt=bp)
    f = HSSForces(N=-150 * KIP)
    r = by_id(check_hss_splice(s, f, Method.LRFD))
    q = 150 * KIP / (7.575 * IN * IN) * 0.349 * IN
    e = ((10 - 0.465) - (6 - 0.349)) / 2 * IN
    assert r["butt_plate_flexure"].demand == pytest.approx(q * e, rel=0.01)
    assert r["butt_plate_flexure"].capacity == pytest.approx(0.9 * 50 * KSI * (1.5 * IN) ** 2 / 4)
    same = HSSSplice(K.BUTT_PLATE, big, big, butt=bp)
    assert not by_id(check_hss_splice(same, f, Method.LRFD))["butt_plate_flexure"].applicable
    assert by_id(detailing_checks(s))["butt_plate_size"].ratio == pytest.approx(
        (10 + 2 * 5 / 16) / 11)


def test_cross_through_plate_takes_both_moments():
    t = tube("HSS10x6x1/2", HSSKind.RECTANGULAR, 10, 0.465, width=6)
    one = ThroughPlateJoint(SplicePlate(0.75 * IN, *A572), 8 * IN, 5 / 16 * IN, 70 * KSI,
                            12 * IN, IN)
    cross = ThroughPlateJoint(SplicePlate(0.75 * IN, *A572), 8 * IN, 5 / 16 * IN, 70 * KSI,
                              12 * IN, IN, cross_width=11 * IN)
    f = HSSForces(N=50 * KIP, My=20 * KIP * 12 * IN)
    r1 = by_id(check_hss_splice(HSSSplice(K.THROUGH_PLATE, t, t, through=one), f,
                                Method.LRFD))
    r2 = by_id(check_hss_splice(HSSSplice(K.THROUGH_PLATE, t, t, through=cross), f,
                                Method.LRFD))
    # M_y is out of plane for the single plate: the cross plate carries it far better
    assert r1["through_plate_interaction"].ratio > 3 * r2["through_plate_interaction"].ratio
    U = next(s.value for s in r2["tube_a_net_rupture"].steps if s.symbol == "U")
    assert U == 1.0
    det = by_id(detailing_checks(HSSSplice(K.THROUGH_PLATE, t, t, through=one)))
    assert "through_plate_weld_length_a" in det


def test_compression_buckling_of_the_through_plate():
    s = ex72()
    long = HSSSplice(K.THROUGH_PLATE, s.tube_a, s.tube_b, through=ThroughPlateJoint(
        plate=s.through.plate, width=7 * IN, weld_size=3 / 16 * IN, FEXX=70 * KSI,
        weld_length=6 * IN, gap=12 * IN))
    short = by_id(check_hss_splice(s, HSSForces(N=-60 * KIP), Method.LRFD))
    longr = by_id(check_hss_splice(long, HSSForces(N=-60 * KIP), Method.LRFD))
    assert longr["through_plate_interaction"].ratio > short["through_plate_interaction"].ratio


def test_detailing_flags_bolts_too_close():
    s = ex73()
    tight = HSSSplice(K.ROUND_FLANGE, s.tube_a, s.tube_b, flange=FlangeJoint(
        bolt=s.flange.bolt, b=0.9 * IN, width=(6.625 + 2.4) * IN, plate_a=s.flange.plate_a,
        plate_b=s.flange.plate_b, weld_a=s.flange.weld_a, weld_b=s.flange.weld_b, count=12))
    r = by_id(detailing_checks(tight))
    assert r["bolts_min_spacing"].ratio > 1
    assert r["bolts_min_edge"].ratio > 1
    assert r["nut_clearance_a"].ratio > 1


def test_envelope_keeps_the_governing_combination():
    s = ex74()
    cases = [("A", HSSForces(N=100 * KIP)), ("B", HSSForces(N=164 * KIP)),
             ("C", HSSForces(N=-200 * KIP))]
    r = by_id(check_hss_splice_envelope(s, cases, Method.LRFD))
    assert r["prying_a"].combo == "B"
    assert r["tube_a_section"].combo == "C"
    assert "bolts_min_spacing" in r


def test_validation_errors():
    a = tube("HSS6x6x3/8", HSSKind.SQUARE, 6, 0.349)
    r = tube("HSS6.625x0.375", HSSKind.ROUND, 6.625, 0.349)
    with pytest.raises(ValueError):
        HSSSplice(K.GROOVE, a, r, groove=GrooveJoint())
    with pytest.raises(ValueError):
        HSSSplice(K.ROUND_FLANGE, a, a, flange=ex73().flange)
    with pytest.raises(ValueError):
        HSSSplice(K.GROOVE, a, a, groove=GrooveJoint("pjp"))
    with pytest.raises(ValueError):
        HSSSplice(K.THROUGH_PLATE, a, a)


def test_every_check_has_a_title():
    from openconex.i18n import catalog

    titles = catalog("es")
    ids = set()
    for s, f in ((ex73(), HSSForces(N=10 * KIP, T=1e6)), (ex74(), HSSForces(N=10 * KIP)),
                 (ex72(), HSSForces(N=10 * KIP))):
        ids |= {x.text_id for x in check_hss_splice(s, f, Method.LRFD) + detailing_checks(s)}
    a = tube("HSS8x8x1/2", HSSKind.SQUARE, 8, 0.465)
    w = TubeWeld(5 / 16 * IN, 70 * KSI)
    for s in (HSSSplice(K.GROOVE, a, a, groove=GrooveJoint("pjp", 0.25 * IN, 70 * KSI)),
              HSSSplice(K.BUTT_PLATE, a, a, butt=ButtPlateJoint(
                  SplicePlate(IN, *A572), 9 * IN, w, w, depth=9 * IN))):
        ids |= {x.text_id for x in check_hss_splice(s, HSSForces(N=1e3), Method.LRFD)
                + detailing_checks(s)}
    fl = ex74().flange
    slip = HSSSplice(K.FLANGE_FOUR_SIDES, ex74().tube_a, ex74().tube_a, flange=FlangeJoint(
        bolt=fl.bolt, b=fl.b, width=fl.width, depth=fl.depth, plate_a=fl.plate_a,
        plate_b=fl.plate_b, weld_a=fl.weld_a, weld_b=fl.weld_b, rows_y=2, rows_z=2,
        pitch_y=fl.pitch_y, pitch_z=fl.pitch_z, slip_critical=True))
    ids |= {x.text_id for x in check_hss_splice(slip, HSSForces(Vy=1e3), Method.LRFD)}
    missing = sorted(i for i in ids if i not in titles)
    assert not missing, missing
