# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""The whole connection: published examples and the behaviour of each check."""

import dataclasses
import math
from dataclasses import replace

import pytest

from openconex.connections.embedded_plate.check import (
    ConcreteMember,
    EmbeddedConnection,
    MemberBars,
    MemberKind,
    SeismicDemand,
    ShearHairpins,
    TensionBars,
    _breakout_area,
    _plate_width,
    check_anchorage,
    check_embedded_envelope,
    check_embedded_plate,
    check_stud_forces,
    embedded_detailing,
    seismic_scope,
    tab_mechanism,
)
from openconex.connections.embedded_plate.plate import (
    Attachment,
    EmbeddedPlate,
    headed_stud,
    stud_grid,
    stud_shear,
    stud_tension,
)
from openconex.connections.shear.check import ShearConnection, ShearType
from openconex.connections.shear.double_angle import DoubleAngle
from openconex.connections.shear.extended_single_plate import ExtendedSinglePlate
from openconex.connections.shear.single_plate import SinglePlate
from openconex.core.loads import Forces, LoadCombination, Method
from openconex.core.model import BoltSpec
from openconex.i18n import catalog
from openconex.kernel.anchors import NO_EDGES, Edges, projected_area_tension
from openconex.units import Kind, from_internal

from .test_plate import b2a, ex10, inch, kip, kip_in, kips, ksi

LRFD = Method.LRFD


def by_id(results):
    out = {}
    for r in results:
        if r.id not in out or r.ratio > out[r.id].ratio:
            out[r.id] = r
    return out


def step(result, symbol):
    return [s.value for s in result.steps if s.symbol == symbol][-1]


def _clause(result):
    return next(s.clause for s in result.steps if s.symbol == "V_b")


TAB = SinglePlate(bolt=BoltSpec(diameter=inch(0.75)), rows=3, spacing=inch(3),
                  length=inch(9), thickness=inch(0.375), lev=inch(1.5), leh=inch(1.5),
                  a=inch(3), plate_Fy=ksi(50), plate_Fu=ksi(65), beam_tw=inch(0.355),
                  beam_Fu=ksi(65), weld=inch(0.25), support_t=inch(0.625), support_Fu=ksi(65))
PLATE = EmbeddedPlate(inch(10), inch(14), inch(0.75), ksi(50), ksi(65),
                      headed_stud(inch(0.75), inch(6.1875)),
                      stud_grid(2, 3, inch(6), inch(4.5)))
WALL = ConcreteMember(MemberKind.WALL, ksi(4), inch(10), cover=inch(0.75))
COLUMN = ConcreteMember(MemberKind.COLUMN, ksi(5), inch(20),
                        Edges(left=inch(10), right=inch(10)))


def conn(member=WALL, **kw):
    kw.setdefault("tolerance_x", 0.0)
    kw.setdefault("tolerance_y", 0.0)
    return EmbeddedConnection(kw.pop("plate", PLATE), member,
                              ShearConnection(ShearType.SINGLE_PLATE, kw.pop("tab", TAB)), **kw)


def run(c, V=25.0, N=0.0, method=LRFD):
    return by_id(check_embedded_plate(c, Forces(V2=kip(V), P=-kip(N)), method))


def test_355_example_10():
    """Ratios of ACI 355.3R-11 Example 10: 0.51 tension, 0.60 shear, interaction 1.12."""
    member = ConcreteMember(MemberKind.WALL, ksi(4.5), inch(18),
                            Edges(right=inch(16.5), bottom=inch(16.5)), edge_factor=1.4,
                            corner_reinforcement=True)
    r = by_id(check_anchorage(ex10(), member, Attachment(inch(6.75), inch(14)), kip(20), 0.0,
                              kip_in(360)))
    assert r["anchor.concrete_breakout_tension"].ratio == pytest.approx(0.51, abs=0.05)
    assert r["embedded_plate.breakout_shear_edge"].ratio == pytest.approx(0.60, abs=0.05)
    assert r["anchor.interaction"].demand == pytest.approx(1.12, abs=0.08)
    assert not r["anchor.side_face_blowout"].applicable
    assert step(r["embedded_plate.breakout_shear_edge"], "V_b") > 0


def test_349_example_b2a():
    """V = 12.4 kips, M = 70 kip-in, c_a1 = 18 in. to the front row: the back row governs."""
    member = ConcreteMember(MemberKind.WALL, ksi(4), inch(18), Edges(bottom=inch(20.5)))
    r = by_id(check_anchorage(b2a(), member, Attachment(inch(3), inch(3)), kip(12.4), 0.0,
                              kip_in(70)))
    edge = r["embedded_plate.breakout_shear_edge"]
    assert kips(step(edge, "V_b")) == pytest.approx(59.8, rel=0.005)
    group = r["anchor.concrete_breakout_tension"]
    # The example does not take the head (0.312 in.) off h_ef = 6.125 in., and rounds
    # A_Nc/A_Nco = 429.5/337.6 up to 1.3.
    n, book = ((3 * h + 5) * math.sqrt(h) for h in (6.125 - 0.312, 6.125))
    assert kips(step(group, "N_{cbg}")) == pytest.approx(429.5 / 337.6 * 23.0 * n / book, rel=0.005)
    assert kips(r["anchor.pullout"].capacity) == pytest.approx(0.7 * 18.9, rel=0.005)


def test_plate_bending_width():
    """ACI 349.2R-07 Ex. B1(b), section b-b: w = 2.12 in. (2.22 to the middle of the tube
    wall) and an effective width of 4t = 3 in."""
    p = EmbeddedPlate(inch(8), inch(8), inch(0.75), ksi(36), ksi(58),
                      headed_stud(inch(0.5), inch(9.5)), stud_grid(2, 2, inch(6), inch(6)))
    w, b = _plate_width(p, Attachment(inch(3), inch(3)), p.studs[3])
    assert w == pytest.approx(inch(1.5 * math.sqrt(2)))
    assert b == pytest.approx(inch(3))
    # Beside a tall tab: 45° each way, up to half the pitch or the edge of the plate.
    w, b = _plate_width(PLATE, Attachment(inch(0.375), inch(12)), PLATE.studs[5])
    assert w == pytest.approx(inch(3 - 0.1875))
    assert b == pytest.approx(inch(2.25 + 2.5))


def test_breakout_area_of_any_group():
    full = stud_grid(2, 3, inch(6), inch(4.5))
    e = Edges(left=inch(8), right=inch(20), bottom=inch(9), top=None)
    near = Edges(left=inch(5), right=inch(17), bottom=inch(4.5), top=None)
    assert _breakout_area(full, inch(6), e) == pytest.approx(
        projected_area_tension(inch(6), inch(6), inch(9), near))
    # Without one corner stud the rectangle would count concrete that no stud pulls.
    corner = [s for s in full if s != full[0]]
    lost = inch(6) * inch(4.5)
    assert _breakout_area(corner, inch(6), NO_EDGES) == pytest.approx(
        projected_area_tension(inch(6), inch(6), inch(9)) - lost)


def test_wall_passes_and_moment_matters():
    ok = run(conn())
    assert ok["anchor.interaction"].status.value == "ok"
    assert "embedded_plate.breakout_shear_edge" not in ok  # no edges
    assert "embedded_plate.breakout_shear_side" not in ok
    far = run(conn(tab=replace(TAB, a=inch(3.5))))
    assert far["anchor.concrete_breakout_tension"].ratio > ok[
        "anchor.concrete_breakout_tension"].ratio


def test_column_sides_and_torsion():
    r = run(conn(COLUMN))
    side = r["embedded_plate.breakout_shear_side"]
    assert step(side, r"\psi_{ed,V}") == 1.0
    assert "embedded_plate.breakout_shear_couple" not in r  # tab in the centre
    off = run(conn(COLUMN, tab_x=inch(1)))
    couple = off["embedded_plate.breakout_shear_couple"]
    # T = V (1 in.); rows at ±4.5 in.: Σ T y/J over the two top studs, J = 216 in².
    J = 6 * 3**2 + 4 * 4.5**2
    assert couple.demand == pytest.approx(kip(25) * 2 * 4.5 / J)
    assert off["anchor.steel_shear"].demand > r["anchor.steel_shear"].demand


def test_tolerance_keeps_the_worst_corner():
    exact, moved = run(conn(COLUMN)), run(conn(COLUMN, tolerance_x=inch(1), tolerance_y=inch(1)))
    for key, r in exact.items():
        if r.applicable:
            assert moved[key].ratio >= r.ratio - 1e-9, key
    assert moved["anchor.interaction"].ratio > exact["anchor.interaction"].ratio


def test_shear_direction_picks_the_edge():
    top = replace(WALL, edges=Edges(top=inch(12)))
    assert "embedded_plate.breakout_shear_edge" not in run(conn(top))
    assert "embedded_plate.breakout_shear_edge" in run(conn(top), V=-10)


def test_front_rows_that_break_leave_the_steel_to_the_back_row():
    near = replace(WALL, edges=Edges(bottom=inch(8)))
    r, far = run(conn(near)), run(conn())
    assert far["anchor.steel_shear"].demand == pytest.approx(kip(25) / 6)
    assert r["anchor.steel_shear"].demand == pytest.approx(kip(25) / 2)


def test_coefficient_8_conditions():
    """§17.7.2.2.2: without reinforced corners within 1.5 h_ef, the coefficient is 7."""
    plain = run(conn(COLUMN))["embedded_plate.breakout_shear_side"]
    assert "17.7.2.2.2" in _clause(plain)
    corner = replace(COLUMN, edges=replace(COLUMN.edges, bottom=inch(12)))
    side = run(conn(corner))["embedded_plate.breakout_shear_side"]
    assert "17.7.2.2.1" in _clause(side)
    tied = run(conn(replace(corner, corner_reinforcement=True)))
    assert tied["embedded_plate.breakout_shear_side"].capacity >= side.capacity


def test_axial_force():
    pull, push = run(conn(), N=10), run(conn(), N=-10)
    base = run(conn())
    key = "anchor.concrete_breakout_tension"
    assert pull[key].demand > base[key].demand > push[key].demand
    only = run(conn(), V=0, N=20)
    assert only[key].demand == pytest.approx(kip(20))
    assert "anchor.interaction" not in only
    squeezed = run(conn(), V=0, N=-20)
    assert key not in squeezed
    assert squeezed["embedded_plate.bearing"].demand == pytest.approx(kip(20))


def test_blowout_near_an_edge():
    """h_ef > 2.5 c_a1: the three studs at the edge, with s < 6 c_a1, work as a group."""
    column = ConcreteMember(MemberKind.COLUMN, ksi(5), inch(20), Edges(inch(5), inch(5)))
    p = replace(PLATE, stud=headed_stud(inch(0.75), inch(8.1875)))
    r = run(conn(column, plate=p), V=0, N=40)["anchor.side_face_blowout"]
    assert r.applicable
    assert r.demand == pytest.approx(kip(20))
    assert [s for s in r.steps if s.symbol == "N_{sbg}"]


def test_anchor_reinforcement():
    bars = TensionBars(inch(0.5), 2, inch(2), inch(1.5), inch(15), ksi(60), spacing=inch(4))
    r = run(conn(tension_bars=bars))
    assert "anchor.concrete_breakout_tension" not in r
    assert r["anchor.reinforcement"].demand == r["anchor.steel_tension"].demand
    assert r["embedded_plate.reinforcement_distance"].status.value == "ok"
    pins = ShearHairpins(inch(0.5), 4, inch(20), inch(2), ksi(60))
    low = replace(WALL, edges=Edges(bottom=inch(10)))
    s = run(conn(low, hairpins=pins))
    assert "embedded_plate.breakout_shear_edge" not in s
    assert kips(s["anchor.shear_reinforcement"].capacity) == pytest.approx(
        0.75 * 4 * math.pi / 16 * 60)
    assert "anchor.shear_reinforcement_development" in s


def test_member_flexure():
    """φM_n of a 12 in. strip against φ A_s f_y (d - a/2)."""
    bars = MemberBars(inch(0.625), inch(6), inch(1.5), ksi(60), share=0.5)
    r = run(conn(replace(WALL, bars=bars)))["embedded_plate.member_flexure"]
    assert r.demand == pytest.approx(0.5 * kip(25) * inch(3 + 5))
    assert step(r, "b") == pytest.approx(inch(30))
    As = 5 * 0.3068
    a = As * 60 / (0.85 * 4 * 30)
    simple = 0.9 * As * 60 * (8.5 - a / 2)
    assert from_internal(r.capacity, Kind.MOMENT, "kip*in") == pytest.approx(simple, rel=0.05)


def test_detailing():
    r = by_id(embedded_detailing(conn(COLUMN)))
    assert all(v.status.value == "ok" for v in r.values()), r
    tight = EmbeddedPlate(inch(6), inch(6), inch(0.25), ksi(50), ksi(65), PLATE.stud,
                          stud_grid(2, 2, inch(2.5), inch(2.5)))
    thin = replace(COLUMN, thickness=inch(7), edges=Edges(inch(2.5), inch(2.5)))
    bad = by_id(embedded_detailing(conn(thin, plate=tight)))
    for key in ("stud_spacing", "stud_diameter", "stud_back_cover", "stud_side_cover",
                "tab_on_plate"):
        assert bad[f"embedded_plate.{key}"].status.value == "ng", key


def test_extended_tab_lever():
    tab = ExtendedSinglePlate(BoltSpec(diameter=inch(0.75)), 3, inch(3), inch(9), inch(0.375),
                              inch(1.5), inch(1.5), inch(8), ksi(50), ksi(65), inch(0.355),
                              ksi(65), inch(0.25), 0.0, 0.0, lines=2, gage=inch(3))
    c = EmbeddedConnection(PLATE, WALL, ShearConnection(ShearType.EXTENDED_SINGLE_PLATE, tab))
    assert c.lever == pytest.approx(inch(9.5))
    r = by_id(check_embedded_plate(c, Forces(V2=kip(20))))
    assert "extended_plate.support_thickness" in r
    assert r["anchor.interaction"].status.value == "ng"


def test_support_is_the_embedded_plate():
    r = run(conn(tab=replace(TAB, support_t=0.0)))["single_plate.support_thickness"]
    assert r.capacity == pytest.approx(PLATE.thickness)


def test_asd_only_checks_the_steel():
    r = run(conn(), method=Method.ASD)
    assert "single_plate.bolts" in r
    assert not r["anchor.concrete_asd"].applicable
    assert "anchor.pryout" not in r


def test_envelope_and_titles():
    combos = [LoadCombination(name="1.4D", factors={"D": 1.4}, method=LRFD),
              LoadCombination(name="1.2D+1.6L", factors={"D": 1.2, "L": 1.6}, method=LRFD)]
    cases = {"D": Forces(V2=kip(8)), "L": Forces(V2=kip(9), P=-kip(2))}
    low = replace(COLUMN, edges=replace(COLUMN.edges, bottom=inch(20)),
                  bars=MemberBars(inch(1), inch(6), inch(2.5), ksi(60), axial=kip(200)))
    results = check_embedded_envelope(conn(low, tolerance_x=inch(1), tolerance_y=inch(1)),
                                      combos, cases)
    assert {r.combo for r in results} == {"1.4D", "1.2D+1.6L"}
    titles = catalog("es"), catalog("en")
    for r in results:
        assert all(r.text_id in t for t in titles), r.text_id


def test_bad_input():
    with pytest.raises(ValueError, match="left and right edges"):
        ConcreteMember(MemberKind.COLUMN, ksi(4), inch(16))
    da = ShearConnection(ShearType.SINGLE_PLATE, TAB)
    with pytest.raises(ValueError, match="tolerance"):
        EmbeddedConnection(PLATE, WALL, da, tolerance_x=-1)
    with pytest.raises(ValueError, match="outside the concrete"):
        run(conn(replace(COLUMN, edges=Edges(inch(2), inch(2)))))
    fields = {f.name: 1.0 for f in dataclasses.fields(DoubleAngle)
              if f.default is dataclasses.MISSING}
    with pytest.raises(ValueError, match="single plate"):
        EmbeddedConnection(PLATE, WALL,
                           ShearConnection(ShearType.DOUBLE_ANGLE, DoubleAngle(**fields)))


def test_stud_forces_of_another_analysis():
    """The forces of the elastic analysis given back stud by stud lead to the same checks."""
    plate = EmbeddedPlate(inch(10), inch(14), inch(0.75), ksi(50), ksi(65),
                          headed_stud(inch(0.75), inch(6.1875)),
                          stud_grid(2, 3, inch(6), inch(4.5)))
    member = ConcreteMember(MemberKind.COLUMN, ksi(5), inch(20),
                            Edges(inch(10), inch(10), inch(14), None))
    tab = Attachment(inch(0.375), inch(9), inch(1), inch(0.5))
    V, M = kip(20), kip_in(60)
    known = {r.id: r for r in check_anchorage(plate, member, tab, V, 0.0, M, 0.0)}
    d = stud_tension(plate, tab, member.fc, 0.0, M)
    found = check_stud_forces(plate, member, d.tension, stud_shear(plate.studs, V, tab.x))
    assert "anchor.interaction" in {r.id for r in found}
    for r in found:
        assert r.ratio == pytest.approx(known[r.id].ratio, rel=1e-6), r.id
    pressed = [-t for t in d.tension]
    assert not any("tension" in r.id for r in check_stud_forces(
        plate, member, pressed, stud_shear(plate.studs, V, tab.x)))
    with pytest.raises(ValueError, match="each stud"):
        check_stud_forces(plate, member, d.tension[:2], stud_shear(plate.studs, V))


# -- earthquake, ACI 318-19 §17.10 --------------------------------------------------------
def test_355_example_12():
    """Six 3/4 in. studs at 8 in. under a reversible seismic moment (ACI 355.3R-11, Ex. 12,
    ACI 318-08): plastic tension of 8.18 kips in four of them, and steel that governs. Here
    the steel is taken as 1.2 N_sa, as in §17.10.5.3(a) of ACI 318-19."""
    plate = EmbeddedPlate(inch(12), inch(20), inch(2), ksi(36), ksi(58),
                          headed_stud(inch(0.75), inch(12.5625)),
                          stud_grid(2, 3, inch(8), inch(8)))
    assert plate.hef == pytest.approx(inch(14), rel=0.002)
    member = ConcreteMember(MemberKind.WALL, ksi(6), inch(24))
    tension = [kip(8.18) if y > -1 else 0.0 for _, y in plate.studs]
    shear = [(0.0, -kip(10))] * 6
    r = by_id(check_stud_forces(plate, member, tension, shear, seismic=True, ductile=True))
    steel, cone, pull = (r[f"anchor.{k}"] for k in (
        "steel_tension", "concrete_breakout_tension", "pullout"))
    assert kips(steel.capacity) == pytest.approx(86.2 / 4, rel=0.005)
    assert kips(cone.capacity) == pytest.approx(0.75 * 100.03, rel=0.005)
    assert kips(pull.capacity) == pytest.approx(0.75 * 105.3 / 4, rel=0.005)
    # The pryout keeps the whole breakout strength (§17.10.6.2 sends to §17.7).
    still = by_id(check_stud_forces(plate, member, tension, shear))
    assert r["anchor.pryout"].capacity == still["anchor.pryout"].capacity
    assert r["anchor.steel_shear"].capacity == still["anchor.steel_shear"].capacity
    ductile = r["anchor.ductile_steel"]
    assert ductile.demand == pytest.approx(32.72 / 142.9, rel=0.005)
    assert ductile.capacity == pytest.approx(8.18 / (1.2 * 28.73), rel=0.005)
    assert ductile.status.value == "ok"
    stretch = r["embedded_plate.stretch_length"]
    assert stretch.demand == pytest.approx(inch(6))
    assert stretch.capacity == pytest.approx(inch(12), rel=1e-3)


def test_earthquake_threshold_of_20_percent():
    c = conn()
    for part, asked in ((0.15, False), (0.25, True)):
        s = SeismicDemand(Forces(V2=kip(20)), Forces(V2=kip(20 * part)))
        scope = seismic_scope(c, s)
        assert (scope.tension, scope.shear) == (asked, asked)
        assert scope.shear_share == pytest.approx(part)
        assert scope.tension_share == pytest.approx(part, abs=0.02)
    # An axial pull from the earthquake asks only for the tension.
    s = SeismicDemand(Forces(V2=kip(20), P=-kip(10)), Forces(P=-kip(10)))
    scope = seismic_scope(c, s)
    assert scope.tension and not scope.shear


def test_seismic_forces_of_each_part():
    """Amplified forces only where the earthquake counts, and 0.75 only in the tension of the
    concrete."""
    c = conn()
    strength, quake, strong = Forces(V2=kip(16)), Forces(V2=kip(8)), Forces(V2=kip(28))
    plain, amplified = (by_id(check_embedded_plate(c, f)) for f in (strength, strong))
    r = by_id(check_embedded_plate(c, strong, seismic=SeismicDemand(strength, quake)))
    cone = "anchor.concrete_breakout_tension"
    assert r[cone].demand == pytest.approx(amplified[cone].demand)
    assert r[cone].capacity == pytest.approx(0.75 * amplified[cone].capacity)
    assert r["anchor.steel_tension"].ratio == pytest.approx(
        amplified["anchor.steel_tension"].ratio)
    assert r["anchor.steel_shear"].ratio == pytest.approx(amplified["anchor.steel_shear"].ratio)
    assert "anchor.ductile_steel" not in r
    # Ductile studs: tension at strength level, shear with the amplified earthquake.
    r = by_id(check_embedded_plate(c, strong, seismic=SeismicDemand(strength, quake, True)))
    assert r[cone].demand == pytest.approx(plain[cone].demand)
    assert r[cone].capacity == pytest.approx(0.75 * plain[cone].capacity)
    assert r["anchor.steel_shear"].ratio == pytest.approx(amplified["anchor.steel_shear"].ratio)
    assert "anchor.ductile_steel" in r and "embedded_plate.stretch_length" in r
    # A small earthquake changes nothing.
    small = SeismicDemand(strength, Forces(V2=kip(2)), True)
    r = by_id(check_embedded_plate(c, strong, seismic=small))
    for key in (cone, "anchor.steel_shear", "anchor.interaction"):
        assert r[key].ratio == pytest.approx(plain[key].ratio)
    assert "anchor.ductile_steel" not in r


def test_ductile_steel_with_anchor_reinforcement():
    """The bars replace the breakout also when the steel must yield first."""
    bars = TensionBars(inch(0.5), 2, inch(2), inch(1.5), inch(8), ksi(60))
    s = SeismicDemand(Forces(V2=kip(16)), Forces(V2=kip(8)), True)
    r = by_id(check_embedded_plate(conn(tension_bars=bars), Forces(V2=kip(28)), seismic=s))
    symbols = [x.symbol for x in r["anchor.ductile_steel"].steps]
    assert not any("N_{cbg}" in x for x in symbols) and any("A_s f_y" in x for x in symbols)


def test_tab_mechanism():
    """3/8 x 9 in. tab, Fy = 50 ksi, R_y = 1.1: bending at a = 3 in. against shear."""
    c, fy = conn(), 1.1 * 1.1 * 50
    bending, shear = fy * 0.375 * 81 / 4 / 3, 0.6 * fy * 0.375 * 9
    assert tab_mechanism(c, Forces(V2=kip(20)), 1.1) == pytest.approx(min(bending, shear) / 20)
    axial = fy * 0.375 * 9
    assert tab_mechanism(c, Forces(P=-kip(20)), 1.1) == pytest.approx(axial / 20)
    assert tab_mechanism(c, Forces(V2=kip(500)), 1.1) == 1.0
    strength, quake = Forces(V2=kip(16)), Forces(V2=kip(8))
    f = Forces(V2=kip(60))
    r = by_id(check_embedded_plate(c, f, seismic=SeismicDemand(strength, quake,
                                                               yielding_tab=True)))
    still = by_id(check_embedded_plate(c, strength))
    assert r["single_plate.shear_yielding"].ratio == still["single_plate.shear_yielding"].ratio
    assert r["anchor.steel_shear"].ratio > still["anchor.steel_shear"].ratio
