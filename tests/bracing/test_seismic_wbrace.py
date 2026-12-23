# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""AISC 341-22 for W-shape braces: hand calculations in kips and inches."""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    BraceKind,
    Reinforcement,
    check_brace_end,
    end_corners,
    frame_of,
    net_area,
    reinforcement_layout,
    section_of,
)
from openconex.connections.bracing.corner import BracingForces
from openconex.connections.bracing.seismic import (
    BracedFrame,
    SeismicFrame,
    capacity,
    capacity_forces,
    check_seismic_bracing,
    linear_clearance,
    seismic_detailing,
)
from openconex.connections.bracing.wbrace import PartWeld
from openconex.core.loads import Method
from openconex.i18n import catalog

from .test_corner import IN, KIP, by_id, example_5_1, example_5_5
from .test_wbrace import CLAWS, PLATES, by_flanges, example, keyed, w_joint

SCBF, OCBF = SeismicFrame(), SeismicFrame(BracedFrame.OCBF)
W12 = section_of("W12X96", BraceKind.W)
"""A 28.2, d 12.7, b_f 12.2, t_f 0.900, t_w 0.550, r_y 3.09, k_des 1.50."""
PLATE = Reinforcement(0.75 * IN, 11 * IN, 0.0, 12 * IN, weld=0.3125 * IN)
ROOT = math.sqrt(29000 / (1.1 * 50))


def welded(end=True, **kwargs):
    """Claw angles and web plates welded to the brace: no holes in it."""
    return by_flanges(replace(CLAWS, label="L4X4X5/8",
                              brace=PartWeld(0.5 * IN, 14 * IN, end=end)),
                      replace(PLATES, brace=PartWeld(0.3125 * IN, 10 * IN, end=end)),
                      section=W12, **kwargs)


def bolted(**kwargs):
    return by_flanges(web=PLATES, section=W12, **kwargs)


def test_expected_strengths():
    b = welded(length=180 * IN)
    c = capacity(b, BracedFrame.SCBF)
    assert (c.Ry, c.Rt) == (1.1, 1.1)
    assert c.tension / KIP == pytest.approx(55 * 28.2, rel=0.002)
    # buckling about the weak axis, out of the plane of the gusset
    fe = math.pi**2 * 29000 / (180 / 3.09) ** 2
    fne = 0.658 ** (55 / fe) * 55
    assert c.compression / KIP == pytest.approx(min(fne / 0.877, 55) * 28.2, rel=0.003)
    assert capacity(b, BracedFrame.OCBF).compression / KIP == pytest.approx(fne * 28.2, rel=0.003)


@pytest.mark.parametrize(("label", "ordinary", "special"), [
    ("W12X96", True, True), ("W14X74", True, True), ("W12X58", True, False),
    ("W14X68", True, False), ("W14X90", False, False)])
def test_width_to_thickness(label, ordinary, special):
    sec = section_of(label, BraceKind.W)
    joint = w_joint(example_5_1(), by_flanges(web=PLATES, section=sec))
    for frame, k, passes in ((OCBF, 0.38, ordinary), (SCBF, 0.30, special)):
        r = by_id(seismic_detailing(joint, frame))
        flange = r["bracing.upper.ductility"]
        assert flange.demand == pytest.approx(sec.width / sec.t / 2)
        assert flange.capacity == pytest.approx(k * ROOT, rel=0.001)
        assert (flange.ratio <= 1) is passes
        web = r["bracing.upper.web_ductility"]
        assert web.capacity == pytest.approx(1.49 * ROOT, rel=0.001)
        assert web.demand == pytest.approx((sec.height - 2 * sec.kdes) / sec.tw)


def test_welded_parts_keep_the_gross_area():
    r = by_id(seismic_detailing(w_joint(example_5_1(), welded()), SCBF))
    assert r["bracing.upper.net_area"].ratio == pytest.approx(1.0)
    assert r["bracing.upper.net_area"].status.value == "ok"
    # longitudinal fillets alone, or a joint on the web alone, do not reach it
    r = by_id(seismic_detailing(w_joint(example_5_1(), welded(end=False)), SCBF))
    assert r["bracing.upper.net_area"].ratio > 1
    r = by_id(seismic_detailing(w_joint(example_5_5(), example()), SCBF))
    assert r["bracing.upper.net_area"].ratio > 1


def test_plates_under_the_claw_angles_make_up_for_the_holes():
    hole = 1.0  # 15/16 + 1/16 for 7/8 in. bolts
    an = 28.2 - 4 * hole * 0.9 - 3 * hole * 0.55
    bare, b = bolted(), bolted(reinforcement=PLATE)
    assert net_area(bare)[1] / IN**2 == pytest.approx(an, rel=0.002)
    assert net_area(b)[1] / IN**2 == pytest.approx(an + 2 * 0.75 * (11 - 2 * hole), rel=0.002)
    lay = reinforcement_layout(b)
    assert lay.before == pytest.approx(14 * IN)  # from the end of the brace to the last row
    assert lay.length == pytest.approx(26 * IN)
    r = by_id(seismic_detailing(w_joint(example_5_1(), bare), SCBF))
    assert r["bracing.upper.net_area"].ratio > 1
    r = by_id(seismic_detailing(w_joint(example_5_1(), b), SCBF))
    assert r["bracing.upper.net_area"].ratio <= 1
    far = r["bracing.upper.reinforcement_weld_far"]
    assert far.demand / KIP == pytest.approx(1.1 * 50 * 0.75 * 11)
    assert far.capacity / KIP == pytest.approx(
        0.75 * 2 * 0.6 * 70 * 0.7071 * 0.3125 * 12, rel=0.002)


def test_plates_move_the_claw_angles_out():
    f = frame_of(bolted(), 7 * IN)
    corners = end_corners(bolted(reinforcement=PLATE), 7 * IN)
    assert any(p == pytest.approx(f.at(30 * IN, (12.7 / 2 + 0.75 + 5) * IN)) for p in corners)
    r = keyed(check_brace_end(bolted(reinforcement=PLATE), 400 * KIP, 7 * IN))
    assert r["reinforcement_fit"].demand / IN == pytest.approx(11.625)
    assert r["reinforcement_fit"].capacity / IN == pytest.approx(12.2, rel=0.002)
    assert "reinforcement_on_brace" not in r
    ae = net_area(bolted(reinforcement=PLATE))[1] / IN**2
    assert r["member_rupture"].capacity / KIP == pytest.approx(0.75 * 65 * ae, rel=0.001)


@pytest.mark.parametrize("method", list(Method))
def test_capacity_combinations(method):
    joint = w_joint(example_5_1(), welded())
    a = 1.0 if method is Method.LRFD else 1.5
    f = capacity_forces(joint, SCBF, BracingForces(upper=100 * KIP), method=method)
    assert f.upper / KIP == pytest.approx(55 * 28.2 / a, rel=0.002)
    r = by_id(check_seismic_bracing(joint, SCBF, f, method))
    assert "bracing.upper.member_yield" not in r and "bracing.upper.member_rupture" not in r
    # block shear of the flanges with R_y F_y and R_t F_u
    inner = 0.5
    block = 0.6 * 55 * 4 * 14 * 0.9 + 71.5 * 4 * (6.1 - inner) * 0.9
    factor = 0.75 if method is Method.LRFD else 0.5
    assert r["bracing.upper.flange_block_shear"].capacity / KIP == pytest.approx(
        factor * block, rel=0.003)
    capped = capacity_forces(joint, OCBF, BracingForces(upper=9000 * KIP), method=method)
    assert capped.upper == pytest.approx(f.upper)
    assert "bracing.upper.member_rupture" in by_id(
        check_seismic_bracing(joint, OCBF, capped, method))


def test_the_brace_ends_where_its_parts_end():
    near, far = (w_joint(example_5_1(), welded(tip=t * IN)) for t in (30, 34))
    gap = linear_clearance(near, "upper")
    assert linear_clearance(far, "upper")[0] - gap[0] == pytest.approx(4 * IN)
    assert gap[0] + gap[1] == pytest.approx(30 * IN)


def test_bolts_and_welds_do_not_share_the_force():
    b = by_flanges(web=replace(PLATES, brace=PartWeld(0.3125 * IN, 10 * IN)), section=W12)
    joint = w_joint(example_5_1(), b)
    for call in (lambda: seismic_detailing(joint, OCBF),
                 lambda: capacity_forces(joint, OCBF, BracingForces(upper=KIP))):
        with pytest.raises(ValueError, match=r"D2\.2"):
            call()


def test_reinforcement_needs_bolted_claw_angles_and_web_parts():
    for make in (welded, lambda **k: by_flanges(section=W12, **k), example):
        with pytest.raises(ValueError, match="reinforced on its flanges"):
            make(reinforcement=PLATE)


def test_every_result_has_a_title():
    results = []
    for b in (welded(length=180 * IN), bolted(reinforcement=PLATE)):
        joint = w_joint(example_5_1(), b)
        f = capacity_forces(joint, SCBF, BracingForces(upper=-90 * KIP))
        results += seismic_detailing(joint, SCBF) + check_seismic_bracing(joint, SCBF, f)
    assert all(math.isfinite(r.capacity) for r in results)
    for language in ("es", "en"):
        titles = catalog(language)
        assert not [r.text_id for r in results if r.text_id not in titles]
