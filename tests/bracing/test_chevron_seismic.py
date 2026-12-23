# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Seismic design of chevron braces (kips and inches).

AISC Seismic Design Manual 3rd ed. (AISC 341-16), Examples 5.3.2 to 5.3.7: joint JT-1 of a
two-storey X with an SCBF, W21x147 beam, HSS6.000x0.312 above and HSS6.875x0.500 below.
AISC 341-22 keeps the expected strengths and Eq. A-6-7 and A-6-8 of Specification Appendix 6.
The length of the braces, 144 in., is not quoted there with the forces: it is the one that
gives both of its compressive strengths. The rest is checked by hand against the code.
"""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import BraceKind, end_corners, section_of
from openconex.connections.bracing.chevron import (
    ChevronForces,
    ChevronJoint,
    beam_forces,
    check_chevron,
    edge_forces,
    placed_braces,
)
from openconex.connections.bracing.chevron_seismic import (
    BeamBracing,
    ChevronClearance,
    ChevronFrame,
    beam_seismic_forces,
    bracing_demand,
    check_seismic_chevron,
    chevron_clearance,
    nominal_compression,
    seismic_chevron_detailing,
    seismic_forces,
)
from openconex.connections.bracing.seismic import BracedFrame, alpha_s
from openconex.core.loads import Method
from openconex.core.materials import STEELS
from openconex.i18n import catalog
from tests.bracing.test_chevron import CASE_A, CASE_B, bolted, brace, by_id, gusset, sdm, value
from tests.bracing.test_corner import IN, KIP, KSI, shape

SCBF = ChevronFrame()
OCBF = ChevronFrame(BracedFrame.OCBF)
ROUND = sdm().lower.right.grade
OLD = STEELS[ROUND].model_copy(update={"Fy": 46 * KSI, "Fu": 62 * KSI})
PUSH = ChevronForces(100 * KIP, -100 * KIP, -60 * KIP, 60 * KIP)
"""Only its directions matter in an SCBF."""


def with_length(joint, L=144.0, **kwargs):
    def side(g):
        return None if g is None else replace(
            g, right=replace(g.right, length=L * IN), left=replace(g.left, length=L * IN))

    return replace(joint, upper=side(joint.upper), lower=side(joint.lower), **kwargs)


def jt1(**kwargs):
    """The manual takes F_y = 46 ksi for the round HSS."""
    return with_length(sdm(), **{"Lb": 150 * IN, "library": {ROUND: OLD}, **kwargs})


def inverted(**kwargs):
    """W24x131 of 25 ft with one gusset below."""
    b = brace(section_of("HSS5X5X3/8", BraceKind.HSS), 45, 0.625, 38, 14, 0.3125)
    joint = ChevronJoint(shape("W24X131"), lower=gusset(b, 24, 0.5), span=300 * IN, Lb=150 * IN)
    return with_length(joint, 150, **kwargs)


# ---------------------------------------------------------------------------- forces
@pytest.mark.parametrize(("post", "expected"), [(False, CASE_A), (True, CASE_B)])
def test_sdm_forces_of_the_two_analyses(post, expected):
    joint = jt1()
    f = seismic_forces(joint, SCBF, PUSH, post)
    for role in ("upper", "lower"):
        assert [p / KIP for p in f.of(role)] == \
            pytest.approx([p / KIP for p in expected.of(role)], rel=0.01)
    assert beam_seismic_forces(joint, SCBF, PUSH, post) == f


def test_sdm_lateral_bracing():
    P, beta = bracing_demand(jt1())
    assert P / KIP == pytest.approx(19.5, rel=0.005)
    assert beta / KIP * IN == pytest.approx(86.8, rel=0.005)
    # ASD: M_r/1.5 with 2.00 instead of 1/0.75
    P2, beta2 = bracing_demand(jt1(), Method.ASD)
    assert (P2, beta2) == (pytest.approx(P / 1.5), pytest.approx(beta))


def test_sdm_clearance():
    """The braces end about 2 in. beyond the line of restraint (1/2 in. gusset above)."""
    joint = jt1()
    gap, _ = chevron_clearance(joint, "upper", "right", ChevronClearance.LINEAR)
    assert gap / IN == pytest.approx(2.0, abs=0.07)
    r = by_id(seismic_chevron_detailing(joint, ChevronFrame(clearance="linear")))
    assert r["bracing.upper.right.hinge_clearance"].ratio <= 1
    assert r["bracing.lower.left.hinge_clearance"].ratio <= 1
    assert r["bracing.beam_flange_ductility"].demand == pytest.approx(5.44, rel=0.01)


def test_one_brace_pulls_even_when_gravity_pushes_both():
    joint = inverted()
    f = seismic_forces(joint, SCBF, ChevronForces(-10 * KIP, -90 * KIP))
    assert f.lower_right > 0 > f.lower_left
    g = seismic_forces(joint, SCBF, ChevronForces(-10 * KIP, -90 * KIP), signs={"lower": -1})
    assert (g.lower_right, g.lower_left) == pytest.approx((f.lower_left, f.lower_right))
    none = seismic_forces(joint, SCBF, ChevronForces())
    assert none.of("lower") == (0.0, 0.0)


@pytest.mark.parametrize("method", list(Method))
def test_limited_beam(method):
    """Exception (d): the tension on the beam is not more than the expected compression."""
    joint, a = inverted(), alpha_s(method)
    area, r = 6.18, 1.87
    fye = 65.0
    fe = math.pi**2 * 29000 / (150 / r) ** 2
    C = 0.658 ** (fye / fe) * fye * area / 0.877 / a
    frame = ChevronFrame(limited_beam=True)
    full = seismic_forces(joint, frame, PUSH, True, method)
    beam = beam_seismic_forces(joint, frame, PUSH, True, method)
    assert full.lower_right / KIP == pytest.approx(fye * area / a, rel=0.005)
    assert beam.lower_right / KIP == pytest.approx(C, rel=0.01)
    assert beam.lower_left / KIP == pytest.approx(-0.3 * C, rel=0.01)
    ratios = {}
    for limited in (False, True):
        res = by_id(check_seismic_chevron(joint, replace(frame, limited_beam=limited), PUSH,
                                          method, post=True))
        ratios[limited] = {k: res[f"bracing.{k}"].ratio for k in ("beam_flexure", "beam_shear")}
    assert ratios[True]["beam_flexure"] < 0.8 * ratios[False]["beam_flexure"]
    assert ratios[True]["beam_shear"] == ratios[False]["beam_shear"]


@pytest.mark.parametrize("method", list(Method))
def test_ordinary_frame(method):
    joint, a = inverted(), alpha_s(method)
    f = ChevronForces(80 * KIP, -95 * KIP)
    assert seismic_forces(joint, OCBF, f, method=method) == f  # below the expected strengths
    fe = math.pi**2 * 29000 / (150 / 1.87) ** 2
    pn = 0.658 ** (50 / fe) * 50 * 6.18
    assert nominal_compression(joint.lower.right) / KIP == pytest.approx(pn, rel=0.01)
    beam = beam_seismic_forces(joint, OCBF, f, True, method)
    assert beam.lower_right == f.lower_right
    assert beam.lower_left / KIP == pytest.approx(-0.3 * pn / a, rel=0.01)
    # a brace that does not reach 0.3 P_n keeps its force
    small = ChevronForces(20 * KIP, -5 * KIP)
    assert beam_seismic_forces(joint, OCBF, small, True, method) == small
    # huge forces are cut at the expected strengths, without the 1/0.877 of an SCBF
    big = seismic_forces(joint, OCBF, ChevronForces(9000 * KIP, -9000 * KIP), method=method)
    assert big.lower_right / KIP == pytest.approx(65 * 6.18 / a, rel=0.005)
    assert -big.lower_left / KIP == pytest.approx(0.658 ** (65 / fe) * 65 * 6.18 / a, rel=0.01)
    ids = {r.id for r in check_seismic_chevron(joint, OCBF, f, method, post=True)}
    assert ids == {"bracing.beam_unbalanced_force", "bracing.beam_shear",
                   "bracing.beam_flexure", "bracing.beam_compression",
                   "bracing.beam_interaction"}


def test_unbalanced_force_bends_the_beam():
    """P L/4 of the vertical force, less the length of the gusset."""
    joint = inverted()
    fb = beam_seismic_forces(joint, SCBF, PUSH, True)
    R = (fb.lower_right + fb.lower_left) * math.sin(math.radians(45))
    bf = beam_forces(joint, fb, edge_forces(joint, fb))
    f = replace(PUSH, beam_moment=500 * KIP * IN)
    r = by_id(check_seismic_chevron(joint, SCBF, f, post=True))["bracing.beam_flexure"]
    assert r.demand == pytest.approx(500 * KIP * IN + bf.M_max)
    assert bf.M_max == pytest.approx(R * 300 * IN / 4, rel=0.15)
    assert "F2.3" in r.clause


def test_axial_force_of_the_beam():
    joint = inverted()
    f = ChevronForces(100 * KIP, -100 * KIP, beam_axial=90 * KIP)
    H = edge_forces(joint, f)["lower"].V
    new = seismic_forces(joint, SCBF, f)
    assert new.beam_axial - f.beam_axial == \
        pytest.approx((edge_forces(joint, new)["lower"].V - H) / 2)
    bf = beam_forces(joint, new, edge_forces(joint, new))
    # each side takes half of the change
    assert bf.N_right == pytest.approx(f.beam_axial - H - (new.beam_axial - f.beam_axial))


# ---------------------------------------------------------------------------- checks
def test_joint_with_expected_steel():
    joint = inverted()
    fc = seismic_forces(joint, SCBF, PUSH)
    plain = by_id(check_chevron(joint, fc))
    r = by_id(check_seismic_chevron(joint, SCBF, PUSH))
    pre = "bracing.lower.right."
    assert pre + "member_yield" not in r and pre + "member_rupture" not in r
    assert r["bracing.beam_shear"].ratio == plain["bracing.beam_shear"].ratio
    assert r["bracing.lower.beam_weld"].ratio == plain["bracing.lower.beam_weld"].ratio
    assert not r[pre + "seismic_force"].applicable
    wall = pre + "hss_wall_shear"  # R_t F_u, with R_t = 1.2
    assert r[wall].capacity == pytest.approx(1.2 * plain[wall].capacity)


@pytest.mark.parametrize(("post", "k"), [(False, 0), (True, 1)])
def test_beam_web_ductility(post, k):
    joint = inverted()
    f = replace(PUSH, upper_right=0, upper_left=0, beam_axial=(70 - 700 * k) * KIP)
    r = by_id(check_seismic_chevron(joint, SCBF, f, post=post))["bracing.beam_web_ductility"]
    ca = value(r, "C_a")
    root = math.sqrt(29000 / 55)
    limit = 2.45 * (1 - 1.04 * ca) if ca <= 0.113 else max(1.56, 2.26 * (1 - 0.38 * ca))
    assert (ca > 0.113) == bool(k)
    assert r.capacity == pytest.approx(limit * root, rel=0.001)


def test_detailing_of_a_special_frame():
    joint = inverted()
    r = by_id(seismic_chevron_detailing(joint, SCBF))
    t = 0.625
    end = r["bracing.lower.left.hinge_clearance"]
    corner = min(w for _, w in end_corners(placed_braces(joint, "lower")["left"], 0.0))
    # by hand: tip on the axis, half of the 5 in. section across it
    low = 38 / math.sqrt(2) - 2.5 / math.sqrt(2) - shape("W24X131").d / IN / 2
    assert corner / IN == pytest.approx(low, rel=0.001)
    assert (end.demand / IN, end.capacity / IN) == pytest.approx((6 * t, low), rel=0.001)
    weld = r["bracing.lower.beam_weld_ductility"]
    # double fillets of 0.74 t develop the plate of A572 Gr. 50
    assert weld.ratio == pytest.approx(0.74 * t / 0.5, rel=0.01)
    spacing = r["bracing.beam_brace_spacing"]
    assert spacing.capacity / IN == pytest.approx(0.17 * 2.97 * 29000 / 55, rel=0.005)
    assert not r["bracing.beam_bracing_strength"].applicable
    given = replace(SCBF, bracing=BeamBracing(10 * KIP, 500 * KIP / IN))
    r = by_id(seismic_chevron_detailing(joint, given))
    assert r["bracing.beam_bracing_strength"].ratio > 1
    assert r["bracing.beam_bracing_stiffness"].ratio <= 1


def test_detailing_of_an_ordinary_frame():
    joint = inverted()
    r = by_id(seismic_chevron_detailing(joint, OCBF))
    s = r["bracing.lower.right.slenderness"]
    assert s.capacity == pytest.approx(4 * math.sqrt(29000 / 50), rel=0.001)
    assert s.demand == pytest.approx(150 / 1.87, rel=0.003)
    assert not any(k.endswith(("net_area", "hinge_clearance", "weld_ductility",
                               "beam_flange_ductility")) for k in r)
    assert "bracing.beam_bracing_strength" in r


def test_linear_clearance_uses_the_far_end_of_the_edge():
    joint = inverted()
    gap, line = chevron_clearance(joint, "lower", "right", ChevronClearance.LINEAR)
    d = shape("W24X131").d / IN
    assert line / IN == pytest.approx((24 + d / 2) / math.sqrt(2), rel=0.001)
    assert gap / IN == pytest.approx(38 - line / IN, rel=0.001)


def test_double_angles_hold_the_gusset_to_their_far_edge():
    joint = with_length(bolted(span=300 * IN), Lb=150 * IN)
    g = next(g for _, g in joint.gussets())
    role = joint.gussets()[0][0]
    conn = g.angles.connection
    held = conn.beam_bolt_line + conn.element.leh_beam
    gap, line = chevron_clearance(joint, role, "right", ChevronClearance.HORIZONTAL)
    assert line == pytest.approx(held)
    low = min(w for _, w in end_corners(placed_braces(joint, role)["right"], 0.0)) + g.gap
    assert gap == pytest.approx(low - held)
    # the angles are in the middle of the edge: the same on both sides
    a = chevron_clearance(joint, role, "right", ChevronClearance.LINEAR)
    b = chevron_clearance(joint, role, "left", ChevronClearance.LINEAR)
    la = conn.element.length
    assert a[1] - b[1] == pytest.approx(
        (2 * (g.angles.start - g.left_edge) + la) * math.cos(math.radians(g.right.angle)))
    ids = {r.id for r in seismic_chevron_detailing(joint, SCBF)}
    assert f"bracing.{role}.beam_weld_ductility" not in ids


def test_titles_and_invalid_data():
    joint = jt1()
    titles = catalog("es")
    for frame in (SCBF, OCBF):
        for r in [*check_seismic_chevron(joint, frame, PUSH), *check_seismic_chevron(
                joint, frame, PUSH, post=True), *seismic_chevron_detailing(joint, frame)]:
            assert r.text_id in titles, r.id
    with pytest.raises(ValueError, match="Exception"):
        ChevronFrame(BracedFrame.OCBF, limited_beam=True)
    with pytest.raises(ValueError, match="length"):
        seismic_forces(sdm(), SCBF, PUSH)
    with pytest.raises(ValueError, match="span"):
        bracing_demand(replace(joint, span=None))
