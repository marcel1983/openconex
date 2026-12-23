# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Chevron braces against published examples (kips and inches).

* AISC Design Guide 29 (2014), Example 5.9: W27x114, two HSS8x8x1/2 at 45°.
* AISC Seismic Design Manual 3rd ed., Examples 5.3.2 to 5.3.7: two-storey X at W21x147.
* Sabelli and Saxey (2021), Engineering Journal 58(1): W24x94, concentrated stresses.
* McManus and Puckett (2025), Engineering Journal 62(4), Example 1: W18x40.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    Brace,
    BraceBolts,
    BraceKind,
    Gusset,
    LapPlate,
    section_of,
)
from openconex.connections.bracing.chevron import (
    ChevronForces,
    ChevronGusset,
    ChevronJoint,
    EndStiffeners,
    beam_forces,
    check_chevron,
    check_chevron_envelope,
    chevron_detailing,
    edge_forces,
    middle_forces,
    placed_braces,
    plate_outline,
)
from openconex.connections.bracing.corner import GussetAngles
from openconex.core.loads import Method
from openconex.i18n import catalog
from tests.bracing.test_corner import BOLT, IN, KIP, KSI, angles, plate, shape
from tests.bracing.test_seismic_examples import HSS_6875

HSS8 = section_of("HSS8X8X1/2", BraceKind.HSS)


def brace(section, angle, t, tip, weld_length, weld=0.3125, **kwargs):
    return Brace("", angle, section, Gusset(t * IN, 0, 0, edge=IN, side=IN, **kwargs), tip * IN,
                 weld=weld * IN, weld_length=weld_length * IN)


def gusset(b, half, weld=0.25, **kwargs):
    return ChevronGusset(b, b, half * IN, half * IN, weld=weld * IN, **kwargs)


def by_id(results):
    return {r.id: r for r in results}


def value(result, symbol):
    return next(s.value for s in result.steps if s.symbol == symbol)


# --------------------------------------------------------------------------- DG29 5.9
def dg29(t=0.75, **kwargs):
    """The gusset is 18 in. deep between the braces, with a free edge of 52 in."""
    poly = tuple((u * IN, w * IN) for u, w in
                 ((-32, 0), (32, 0), (32, 10), (26, 18), (-26, 18), (-32, 10)))
    g = gusset(brace(HSS8, 45, t, 24, 12), 32, outline=poly)
    return ChevronJoint(shape("W27X114"), lower=g, **kwargs)


def test_dg29_tension_and_compression():
    joint = dg29()
    f = ChevronForces(lower_right=289 * KIP, lower_left=-289 * KIP)
    e = edge_forces(joint, f)["lower"]
    assert e.V / KIP == pytest.approx(408, rel=0.005)
    assert e.N == pytest.approx(0, abs=1)
    assert e.M / KIP / IN == pytest.approx(5560, rel=0.005)
    m = middle_forces(joint, "lower", f.of("lower"), e)
    assert abs(m.V) / KIP == pytest.approx(30.3, rel=0.015)
    assert m.N == pytest.approx(0, abs=1)
    r = by_id(check_chevron(joint, f))
    weld = r["bracing.lower.beam_weld"]
    assert 4 * weld.ratio == pytest.approx(2.98, rel=0.01)  # sixteenths
    assert r["bracing.lower.right.gusset_block_shear"].capacity / KIP == \
        pytest.approx(698, rel=0.005)
    assert value(r["bracing.lower.right.whitmore_yield"], "l_w") / IN == \
        pytest.approx(21.9, rel=0.005)


@pytest.mark.parametrize("t, stress, strength", [(0.75, 37.3, 30.2), (0.875, 32.0, 34.5)])
def test_dg29_both_in_compression(t, stress, strength):
    joint = dg29(t)
    f = ChevronForces(lower_right=-289 * KIP, lower_left=-289 * KIP)
    e = edge_forces(joint, f)["lower"]
    m = middle_forces(joint, "lower", f.of("lower"), e)
    assert -e.N / KIP == pytest.approx(408, rel=0.005)
    assert -m.N / KIP == pytest.approx(204, rel=0.005)
    assert abs(m.M) / KIP / IN == pytest.approx(1350, rel=0.02)
    edge = by_id(check_chevron(joint, f))["bracing.lower.gusset_free_edge"]
    assert edge.demand / KSI == pytest.approx(stress, rel=0.02)
    assert edge.capacity / KSI == pytest.approx(strength, rel=0.01)


# --------------------------------------------------------------------------- SDM 5.3
def sdm(**kwargs):
    upper = brace(section_of("HSS6.000X0.312", BraceKind.HSS), 45, 0.5, 28.875, 15, 0.25)
    lower = brace(HSS_6875, 45, 0.75, 29.8125, 26, 0.25)

    def box(h):
        return tuple((u * IN, w * IN) for u, w in ((-27, 0), (27, 0), (27, h), (-27, h)))

    return ChevronJoint(
        shape("W21X147"), gusset(upper, 27, 0.25, outline=box(23), work_point=11.1 * IN),
        gusset(lower, 27, 0.4375, outline=box(32), work_point=11.1 * IN), span=300 * IN,
        Lb=120 * IN, **kwargs)


CASE_A = ChevronForces(560 * KIP, -449 * KIP, -228 * KIP, 312 * KIP)
CASE_B = ChevronForces(560 * KIP, -135 * KIP, -68.4 * KIP, 312 * KIP)


@pytest.mark.parametrize("f, edges, shear, moment", [
    (CASE_A, {"upper": (60.0, 382, 4240), "lower": (79.0, 713, 7910)}, 452, 2780),
    (CASE_B, {"upper": (173, 269, 2990), "lower": (301, 492, 5460)}, 314, 9600)])
def test_sdm_edges_and_beam(f, edges, shear, moment):
    joint = sdm()
    e = edge_forces(joint, f)
    for role, (n, v, m) in edges.items():
        assert e[role].N / KIP == pytest.approx(n, rel=0.015)
        assert abs(e[role].V) / KIP == pytest.approx(v, rel=0.005)
        assert abs(e[role].M) / KIP / IN == pytest.approx(m, rel=0.005)
    bf = beam_forces(joint, f, e)
    assert bf.V / KIP == pytest.approx(shear, rel=0.01)
    assert max(bf.M_max, -bf.M_min) / KIP / IN == pytest.approx(moment, rel=0.01)


@pytest.mark.parametrize("f, sections", [
    (CASE_A, {"upper": (30.0, 34.0, 273), "lower": (39.5, 63.5, 539)}),
    (CASE_B, {"upper": (86.3, 24.0, 785), "lower": (150, 43.5, 2040)})])
def test_sdm_section_between_the_braces(f, sections):
    joint = sdm()
    e = edge_forces(joint, f)
    for role, (n, v, m) in sections.items():
        r = middle_forces(joint, role, f.of(role), e[role])
        assert r.N / KIP == pytest.approx(n, rel=0.015)
        # differences of large numbers: within the rounding of the example
        assert abs(r.V) / KIP == pytest.approx(v, abs=1.0)
        assert abs(r.M) / KIP / IN == pytest.approx(m, abs=20)


def test_sdm_strengths():
    r = by_id(check_chevron(sdm(), CASE_A))
    assert r["bracing.beam_shear"].capacity / KIP == pytest.approx(477, rel=0.005)
    assert r["bracing.beam_flexure"].capacity / KIP / IN / 12 == pytest.approx(1400, rel=0.005)
    assert r["bracing.upper.gusset_beam_edge"].ratio == pytest.approx(0.310, abs=0.003)
    assert 4 * r["bracing.upper.beam_weld"].ratio == pytest.approx(3.45, rel=0.08)
    assert 7 * r["bracing.lower.beam_weld"].ratio == pytest.approx(6.33, rel=0.08)
    # axial force in the beam: half of the horizontal force of the braces to each side
    bf = beam_forces(sdm(), CASE_A, edge_forces(sdm(), CASE_A))
    assert bf.N_left == pytest.approx(-bf.N_right)


# --------------------------------------------------------------------------- concentrated
CSM_FORCES = ChevronForces(511 * KIP, -588 * KIP, -653 * KIP, 568 * KIP)


def csm(half=28, **kwargs):
    g = gusset(brace(HSS8, 50.2, 0.75, 26, 16, 0.375), half, 0.5, work_point=12.15 * IN,
               **kwargs)
    return ChevronJoint(shape("W24X94"), g, g, method="concentrated")


def test_sabelli_saxey():
    joint = csm(zone=7.51 * IN)
    e = edge_forces(joint, CSM_FORCES)
    up, low = e["upper"], e["lower"]
    assert abs(up.V) / KIP == pytest.approx(782, rel=0.002)
    assert abs(low.V) / KIP == pytest.approx(703, rel=0.002)
    assert abs(up.N) / KIP == pytest.approx(65.5, rel=0.005)
    assert abs(low.N) / KIP == pytest.approx(58.9, rel=0.006)
    assert abs(up.M) / KIP / IN == pytest.approx(9500, rel=0.002)
    assert abs(low.M) / KIP / IN == pytest.approx(8550, rel=0.002)
    assert abs(up.pull) / KIP == pytest.approx(195, rel=0.005)
    r = by_id(check_chevron(joint, CSM_FORCES))
    # z required by the gusset: 7.38 of 7.51 in.; the two are proportional in the normal stress
    edge = r["bracing.upper.gusset_beam_edge"]
    shear = value(edge, "f_v") / (30 * KSI)
    normal = value(edge, "f_z") / (45 * KSI)
    assert shear == pytest.approx(0.62, abs=0.005)
    assert 7.51 * normal / math.sqrt(1 - shear**2) == pytest.approx(7.38, rel=0.01)
    assert 0.5 * r["bracing.upper.beam_weld"].ratio == pytest.approx(0.474, rel=0.015)
    assert r["bracing.beam_shear"].ratio == pytest.approx(1.0, abs=0.01)
    assert r["bracing.beam_shear"].capacity / KIP == pytest.approx(375, rel=0.005)


def test_program_chooses_the_zone():
    joint = csm()
    r = by_id(check_chevron(joint, CSM_FORCES))
    assert r["bracing.beam_shear"].ratio < 1
    assert r["bracing.upper.gusset_beam_edge"].ratio < 1
    # the uniform stress would need a beam with a thicker web
    uniform = by_id(check_chevron(replace(joint, method="uniform"), CSM_FORCES))
    assert uniform["bracing.beam_shear"].ratio > 1.5


def test_uniform_kept_when_no_zone_is_better():
    f = ChevronForces(lower_right=-600 * KIP, lower_left=-590 * KIP)
    joint = csm()
    assert edge_forces(joint, f)["lower"].z is None


def test_stiffeners_take_the_end_forces():
    st = EndStiffeners(0.625 * IN, 4 * IN, 3.7 * IN, 0.3125 * IN)
    joint = csm(stiffeners=st)
    e = edge_forces(joint, CSM_FORCES)["upper"]
    assert e.z == pytest.approx(7.4 * IN)
    r = by_id(check_chevron(joint, CSM_FORCES))
    F = abs(e.M) / (56 - 7.4) / IN
    for key in ("compression", "bearing", "web_shear"):
        assert r[f"bracing.upper.stiffener_{key}"].demand == pytest.approx(F)
    clip = 20 / IN
    assert r["bracing.upper.stiffener_bearing"].capacity / KIP == \
        pytest.approx(0.75 * 1.8 * 50 * 2 * (4 - clip) * 0.625, rel=1e-3)
    assert r["bracing.upper.stiffener_tension"].capacity / KIP == \
        pytest.approx(0.9 * 50 * 2 * (4 - clip) * 0.625, rel=1e-3)
    assert r["bracing.upper.stiffener_flange_weld"].ratio == \
        pytest.approx(F / KIP / (4 * (4 - clip) * 1.5 * 1.392 * 5), rel=2e-3)
    clear = shape("W24X94").d / IN - 2 * 0.875 - 2 * clip
    assert r["bracing.upper.stiffener_weld"].ratio == \
        pytest.approx(F / KIP / (4 * clear * 1.392 * 5), rel=2e-3)
    assert r["bracing.upper.stiffener_web_shear"].capacity / KIP == \
        pytest.approx(30 * 2 * clear * 0.515, rel=2e-3)
    ag, inertia = 2 * 4 * 0.625 + 25 * 0.515**2, 0.625 * 8.515**3 / 12
    h = (shape("W24X94").d - 2 * shape("W24X94").k_des) / IN
    assert 0.75 * h / math.sqrt(inertia / ag) < 25
    assert r["bracing.upper.stiffener_compression"].capacity / KIP == \
        pytest.approx(0.9 * 50 * ag, rel=2e-3)
    # the web keeps only the normal force in the middle, and does not buckle
    assert r["bracing.upper.beam_web_yielding"].demand == pytest.approx(abs(e.N))
    assert "bracing.beam_web_buckling" not in r
    ids = by_id(chevron_detailing(joint))
    assert ids["bracing.upper.stiffener_width"].ratio < 1
    assert ids["bracing.upper.stiffener_thickness"].demand / IN == \
        pytest.approx(4 / (0.56 * math.sqrt(29000 / 50)), rel=1e-6)


# --------------------------------------------------------------------------- McManus
def test_mcmanus_puckett_beam_web():
    joint = ChevronJoint(shape("W18X40"),
                         lower=gusset(brace(HSS8, 45, 0.5, 22, 12), 25))
    f = ChevronForces(lower_right=283 * KIP, lower_left=-283 * KIP)
    e = edge_forces(joint, f)["lower"]
    assert e.V / KIP == pytest.approx(400, rel=0.005)
    assert e.M / KIP / IN == pytest.approx(3580, rel=0.005)
    r = by_id(check_chevron(joint, f))
    crippling = r["bracing.lower.beam_web_crippling"]
    assert crippling.demand / KIP == pytest.approx(143, rel=0.005)
    assert crippling.capacity / KIP == pytest.approx(264, rel=0.04)
    assert r["bracing.beam_shear"].capacity / KIP == pytest.approx(169, rel=0.005)


# --------------------------------------------------------------------------- statics
def skewed():
    """Different angles and edges, a work point off the axis and an off-centre joint."""
    up = ChevronGusset(brace(HSS8, 40, 0.75, 30, 14), brace(HSS8, 55, 0.75, 27, 14), 34 * IN,
                       26 * IN, weld=0.375 * IN, work_point=9 * IN)
    low = ChevronGusset(brace(HSS8, 50, 0.75, 27, 14), brace(HSS8, 35, 0.75, 32, 14), 29 * IN,
                        36 * IN, weld=0.375 * IN)
    return ChevronJoint(shape("W27X114"), up, low, span=360 * IN, position=140 * IN,
                        Lb=120 * IN)


SKEWED = ChevronForces(300 * KIP, -180 * KIP, -120 * KIP, 250 * KIP)


@pytest.mark.parametrize("method", ["uniform", "concentrated"])
def test_middle_section_from_the_other_side(method):
    """The part on the left of the section leaves the same forces as the right one."""
    joint = replace(skewed(), method=method)
    edges = edge_forces(joint, SKEWED)
    for role, g in joint.gussets():
        e = edges[role]
        m = middle_forces(joint, role, SKEWED.of(role), e)
        a, P = math.radians(g.left.angle), SKEWED.of(role)[1]
        eb = joint.e(g)
        fu, fw = -P * math.cos(a), P * math.sin(a)
        assert -(fu - e.V / 2) == pytest.approx(m.N)
        assert -(fw - e.halves()[1]) == pytest.approx(m.V)
        normal = sum(-n * (b - s) * ((b + s) / 2 - e.xc) for s, b, n in
                     [(s, min(b, e.xc), n) for s, b, n in e.segments() if s < e.xc - 1e-6])
        # counterclockwise moment about the middle of the section
        ccw = -e.xc * fw + (eb + m.h / 2) * fu + normal - m.h / 2 * e.V / 2
        assert -ccw == pytest.approx(m.M)


@pytest.mark.parametrize("method", ["uniform", "concentrated"])
def test_beam_diagrams_by_numerical_integration(method):
    joint = replace(skewed(), method=method)
    edges = edge_forces(joint, SKEWED)
    bf = beam_forces(joint, SKEWED, edges)
    n, S, a, half = 40000, joint.span, joint.position, joint.beam.d / 2
    dx = S / n
    points = []
    for role, e in edges.items():
        sign = 1 if role == "upper" else -1
        for s, b, q in e.segments():
            k = 2000
            points += [(a + s + (b - s) * (i + 0.5) / k, sign * q * (b - s) / k,
                        sign * e.V * half * (b - s) / k / e.L) for i in range(k)]
    r1 = -sum(p * (S - x) + c for x, p, c in points) / S
    load, couple = [0.0] * (n + 1), [0.0] * (n + 1)
    for x, p, c in points:
        load[int(x / dx)] += p
        couple[int(x / dx)] += c
    V, M, vmax, mmax, mmin = r1, 0.0, 0.0, 0.0, 0.0
    for p, c in zip(load, couple, strict=True):
        M += V * dx + c
        V += p
        vmax, mmax, mmin = max(vmax, abs(V)), max(mmax, M), min(mmin, M)
    assert bf.V == pytest.approx(vmax, rel=0.005)
    assert bf.M_max == pytest.approx(mmax, rel=0.005)
    assert bf.M_min == pytest.approx(mmin, rel=0.005)
    assert bf.N_right == pytest.approx(bf.N_left - sum(e.V for e in edges.values()))


def test_mirrored_joint_gives_the_same():
    j = skewed()

    def mirror(g):
        return replace(g, right=g.left, left=g.right, right_edge=g.left_edge,
                       left_edge=g.right_edge)

    other = replace(j, upper=mirror(j.upper), lower=mirror(j.lower), position=220 * IN)
    f = ChevronForces(SKEWED.lower_left, SKEWED.lower_right, SKEWED.upper_left,
                      SKEWED.upper_right)
    swap = {"right": "left", "left": "right"}
    a, b = by_id(check_chevron(j, SKEWED)), by_id(check_chevron(other, f))
    assert len(a) == len(b)
    for key, r in a.items():
        parts = [swap.get(p, p) for p in key.split(".")]
        assert b[".".join(parts)].ratio == pytest.approx(r.ratio, abs=1e-9)


# --------------------------------------------------------------------------- angles
def bolted(rows=16, t=0.75, tip=31, start=8.0, span=None):
    g = ChevronGusset(brace(HSS8, 45, t, tip, 12), brace(HSS8, 45, t, tip, 12), 32 * IN,
                      32 * IN, angles=GussetAngles(angles(rows, 1.0), start * IN, 0.5 * IN))
    return ChevronJoint(shape("W27X114"), lower=g, span=span)


def test_double_angles():
    joint = bolted()
    f = ChevronForces(lower_right=100 * KIP, lower_left=-100 * KIP)
    e = edge_forces(joint, f)["lower"]
    assert e.L == pytest.approx(48 * IN)
    assert e.xc == pytest.approx(0)
    r = by_id(check_chevron(joint, f))
    # the bolts on the gusset are 2.5 in. farther from the work point than the flange
    V = 2 * 100 / math.sqrt(2)
    M = V * (27.3 / 2 + 2.5)
    y = [3 * (i - 7.5) for i in range(16)]
    ne = 16 * M * 22.5 / sum(v * v for v in y)
    bolts = r["bracing.lower.beam.double_angle.bolts_tension"]
    assert value(bolts, "N_e") / KIP == pytest.approx(ne, rel=1e-3)
    assert r["bracing.lower.beam_web_yielding"].demand / KIP == \
        pytest.approx(2 * V * 27.3 / 2 / 48, rel=1e-3)
    assert "bracing.lower.beam_weld" not in r
    ids = by_id(chevron_detailing(joint))
    assert ids["bracing.lower.beam_bolts_inside"].ratio == 0
    assert ids["bracing.lower.angles_on_gusset"].ratio == pytest.approx(1)
    assert by_id(chevron_detailing(bolted(start=20)))["bracing.lower.angles_on_gusset"].ratio > 1


# --------------------------------------------------------------------------- geometry
def test_outline_and_placed_braces():
    joint = skewed()
    for role, g in joint.gussets():
        poly = plate_outline(joint, role)
        base = [u for u, w in poly if w == 0]
        assert (min(base), max(base)) == pytest.approx((-g.left_edge, g.right_edge))
        braces = placed_braces(joint, role)
        assert braces["left"].prefix == f"bracing.{role}.left"
        assert sorted((-u, w) for u, w in braces["left"].gusset.outline) == sorted(poly)
    r = by_id(check_chevron(joint, SKEWED))
    for side in ("upper.right", "upper.left", "lower.right", "lower.left"):
        assert r[f"bracing.{side}.joint_inside"].ratio == 0
        assert r[f"bracing.{side}.clearance"].ratio < 1


def test_braces_too_close_together():
    near = replace(skewed().upper, right=brace(HSS8, 80, 0.75, 14, 14),
                   left=brace(HSS8, 80, 0.75, 14, 14))
    r = by_id(chevron_detailing(replace(skewed(), upper=near)))
    assert r["bracing.upper.clearance_braces"].ratio > 1
    assert r["bracing.lower.clearance_braces"].ratio < 1


def test_web_buckling_between_two_gussets():
    joint = skewed()
    f = ChevronForces(-200 * KIP, -200 * KIP, -150 * KIP, -150 * KIP)
    r = by_id(check_chevron(joint, f))["bracing.beam_web_buckling"]
    pairs = zip(*(e.halves() for e in edge_forces(joint, f).values()), strict=True)
    assert r.demand == pytest.approx(max(min(-a, -b) for a, b in pairs))
    # one gusset pulls: nothing presses the web from both sides
    pull = replace(f, upper_right=150 * KIP, upper_left=150 * KIP)
    assert "bracing.beam_web_buckling" not in by_id(check_chevron(joint, pull))


def test_beam_with_its_own_loads():
    joint = skewed()
    f = replace(SKEWED, beam_shear=20 * KIP, beam_moment=2000 * KIP * IN)
    a, b = by_id(check_chevron(joint, SKEWED)), by_id(check_chevron(joint, f))
    assert (b["bracing.beam_shear"].demand - a["bracing.beam_shear"].demand) / KIP == \
        pytest.approx(20)
    bf = beam_forces(joint, SKEWED, edge_forces(joint, SKEWED))
    M = 2000 * KIP * IN
    assert b["bracing.beam_flexure"].demand == pytest.approx(
        max(abs(M + bf.M_max), abs(M + bf.M_min)))
    alone = by_id(check_chevron(replace(joint, span=None), SKEWED))
    assert "bracing.beam_shear" in alone and "bracing.beam_flexure" not in alone


def test_asd_envelope_and_titles():
    cases = [("1", SKEWED), ("2", ChevronForces(-300 * KIP, 180 * KIP, 120 * KIP, -250 * KIP))]
    joints = [skewed(), csm(stiffeners=EndStiffeners(16, 100, 90, 8)), bolted(span=360 * IN)]
    titles = [catalog(language) for language in ("es", "en")]
    for joint in joints:
        results = check_chevron_envelope(joint, cases, Method.ASD)
        assert len(results) == len(by_id(results))
        for r in results:
            assert all(r.text_id in t for t in titles), r.text_id


def test_bolted_braces():
    """Double angles on one side and an HSS with a bolted plate on the other."""
    bolts = BraceBolts(BOLT, 4, 1, 3 * IN, end=1.5 * IN)
    plate_ = Gusset(0.75 * IN, 0, 0, edge=1.5 * IN, side=1.5 * IN)
    right = Brace("", 45, section_of("L6X4X1/2", BraceKind.DOUBLE_ANGLE), plate_, 26 * IN,
                  grade="ASTM A572 Gr. 50", bolts=bolts)
    left = Brace("", 45, section_of("HSS5X5X3/8", BraceKind.HSS), plate_, 26 * IN,
                 weld_length=10 * IN, bolts=replace(bolts, lines=2, gage=3 * IN),
                 lap=LapPlate(0.75 * IN, 8 * IN, 3 * IN))
    joint = ChevronJoint(shape("W21X83"), ChevronGusset(right, left, 24 * IN, 24 * IN,
                                                        weld=0.3125 * IN))
    f = ChevronForces(upper_right=80 * KIP, upper_left=-30 * KIP)
    r = by_id(check_chevron_envelope(joint, [("1", f)]))
    assert r["bracing.upper.right.bolts_angle"].demand == pytest.approx(80 * KIP)
    assert r["bracing.upper.left.bolts_lap"].demand == pytest.approx(30 * KIP)
    assert "bracing.upper.left.gusset_eccentric" in r
    failed = [k for k, x in r.items() if x.ratio > 1]
    assert failed == []


@pytest.mark.parametrize("change, message", [
    (dict(lower=None), "at least one gusset"),
    (dict(span=100.0, position=200.0), "outside its span"),
])
def test_invalid_joints(change, message):
    with pytest.raises(ValueError, match=message):
        replace(dg29(), **change)


@pytest.mark.parametrize("change, method, message", [
    (dict(left=brace(HSS8, 45, 0.5, 24, 12)), "uniform", "same gusset plate"),
    (dict(right_edge=0.0), "uniform", "both sides"),
    (dict(weld=0.0), "uniform", "a weld or angles"),
    (dict(zone=40 * IN), "concentrated", "less than half"),
    (dict(stiffeners=EndStiffeners(16, 100, 90, 8)), "uniform", "concentrated stress"),
    (dict(stiffeners=EndStiffeners(16, 100, 900, 8)), "concentrated", "end quarters"),
    (dict(stiffeners=EndStiffeners(16, 100, 90, 0)), "concentrated", "weld to the web"),
    (dict(angles=GussetAngles(angles(6), 0, 12)), "concentrated", "welded to the beam"),
    (dict(angles=GussetAngles(angles(6), 0, 0)), "uniform", "needs a gap"),
    (dict(angles=GussetAngles(angles(1), 0, 12)), "uniform", "at least two bolts"),
    (dict(angles=GussetAngles(plate(6), 0, 12)), "uniform", "double angles"),
])
def test_invalid_gussets(change, method, message):
    joint = dg29()
    with pytest.raises(ValueError, match=message):
        replace(joint, lower=replace(joint.lower, **change), method=method)
