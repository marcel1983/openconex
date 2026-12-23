# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""W-shape braces in a chevron joint, in kips and inches: the end of AISC Design Guide 29,
Example 5.5, carried to the middle of a beam, and AISC 341-22 with hand calculations."""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import check_brace_end
from openconex.connections.bracing.chevron import (
    ChevronForces,
    ChevronGusset,
    ChevronJoint,
    check_chevron,
    chevron_detailing,
    edge_forces,
)
from openconex.connections.bracing.chevron_seismic import (
    ChevronClearance,
    ChevronFrame,
    check_seismic_chevron,
    chevron_clearance,
    nominal_compression,
    seismic_chevron_detailing,
    seismic_forces,
)
from openconex.connections.bracing.seismic import BracedFrame
from openconex.connections.bracing.wbrace import PartWeld
from openconex.i18n import catalog

from .test_corner import IN, KIP, by_id, shape
from .test_seismic_wbrace import PLATE, ROOT, W12, bolted, welded
from .test_wbrace import PLATES, by_flanges, example, holes_of_2010, keyed

__all__ = ["holes_of_2010"]
SCBF, OCBF = ChevronFrame(), ChevronFrame(BracedFrame.OCBF)
PUSH = ChevronForces(lower_right=300 * KIP, lower_left=-300 * KIP)


def inverted(brace, half=48.0, left=None, **kwargs):
    """W24X131 of 25 ft with the two braces below."""
    g = ChevronGusset(brace, left or brace, half * IN, half * IN, weld=0.5 * IN)
    return ChevronJoint(shape("W24X131"), lower=g, span=300 * IN, Lb=150 * IN, **kwargs)


def long(make, tip=44.0, **kwargs):
    return make(tip=tip * IN, length=150 * IN, **kwargs)


def test_design_guide_29_example_5_5_at_the_middle_of_a_beam(holes_of_2010):
    joint = inverted(example(tip=48 * IN, eb=0.0))
    r = by_id(check_chevron(joint, ChevronForces(lower_right=270 * KIP, lower_left=-270 * KIP)))
    for key, value in {"member_yield": 765, "member_rupture": 707, "web_block_shear": 373,
                       "bolts_brace_web": 378, "gusset_block_shear": 304, "bolts_gusset": 455,
                       "web_part_yield": 437, "web_part_rupture": 350,
                       "whitmore_yield": 306}.items():
        assert r[f"bracing.lower.right.{key}"].capacity / KIP == pytest.approx(
            value, rel=0.007), key
    # the bolts of the brace in compression do not tear out to the edges
    assert r["bracing.lower.left.bolts_gusset"].capacity / KIP > 455
    assert "bracing.lower.left.whitmore_buckling" in r


@pytest.mark.parametrize("make", [lambda **k: by_flanges(web=PLATES, **k), welded, example])
def test_the_end_is_the_one_of_the_brace_and_the_edge_that_of_the_forces(make):
    b = make(tip=48 * IN, eb=0.0)
    joint = inverted(b)
    r = by_id(check_chevron(joint, PUSH))
    alone = keyed(check_brace_end(b, 300 * KIP, 0.0))
    for key in ("member_yield", "member_rupture", "bolts_gusset", "gusset_block_shear"):
        if key in alone:
            assert r[f"bracing.lower.right.{key}"].capacity == pytest.approx(
                alone[key].capacity), key
    e = edge_forces(joint, PUSH)["lower"]
    assert e.V == pytest.approx(2 * 300 * KIP * math.cos(math.radians(b.angle)))
    assert e.N == pytest.approx(0, abs=1)


def test_the_parts_of_both_braces_must_clear_each_other():
    key = "bracing.lower.clearance_braces"
    near, far = (by_id(chevron_detailing(inverted(by_flanges(web=PLATES, tip=t * IN, eb=0.0))))
                 for t in (10, 48))
    assert near[key].ratio > 1 >= far[key].ratio


def test_ductility_of_the_web_and_of_the_flanges():
    r = by_id(seismic_chevron_detailing(inverted(long(welded)), SCBF))
    for side in ("right", "left"):
        web = r[f"bracing.lower.{side}.web_ductility"]
        assert web.capacity == pytest.approx(1.49 * ROOT, rel=0.001)
        assert web.demand == pytest.approx((W12.height - 2 * W12.kdes) / W12.tw)
        flange = r[f"bracing.lower.{side}.ductility"]
        assert flange.capacity == pytest.approx(0.30 * ROOT, rel=0.001)
        assert r[f"bracing.lower.{side}.net_area"].ratio <= 1
    r = by_id(seismic_chevron_detailing(inverted(long(example)), OCBF))
    assert r["bracing.lower.right.ductility"].capacity == pytest.approx(0.38 * ROOT, rel=0.001)
    # weak axis of a W12X58, r_y = 2.51 in.
    slender = r["bracing.lower.right.slenderness"]
    assert slender.demand == pytest.approx(150 / 2.51, rel=0.003)
    assert slender.capacity == pytest.approx(4 * math.sqrt(29000 / 50), rel=0.001)


def test_forces_of_capacity_design():
    joint = inverted(long(welded))
    fe = math.pi**2 * 29000 / (150 / 3.09) ** 2
    fne = 0.658 ** (55 / fe) * 55
    C = min(fne / 0.877, 55) * 28.2
    for post, push in ((False, C), (True, 0.3 * C)):
        f = seismic_forces(joint, SCBF, PUSH, post)
        assert f.lower_right / KIP == pytest.approx(55 * 28.2, rel=0.002)
        assert -f.lower_left / KIP == pytest.approx(push, rel=0.003)
    assert nominal_compression(joint.lower.right) / KIP == pytest.approx(
        0.658 ** (50 / fe) * 50 * 28.2, rel=0.003)


@pytest.mark.parametrize("clearance", list(ChevronClearance))
def test_the_brace_ends_where_its_parts_end(clearance):
    (near, line), (far, same) = (chevron_clearance(inverted(long(welded, t)), "lower", "right",
                                                   clearance) for t in (44, 50))
    assert line == pytest.approx(same)
    along = 1.0 if clearance is ChevronClearance.LINEAR else math.sin(math.radians(45))
    assert far - near == pytest.approx(6 * IN * along)


def test_bolts_and_welds_do_not_share_the_force():
    mixed = long(lambda **k: by_flanges(
        web=replace(PLATES, brace=PartWeld(0.3125 * IN, 10 * IN)), section=W12, **k))
    joint = inverted(long(welded), left=mixed)
    for call in (lambda: seismic_chevron_detailing(joint, OCBF),
                 lambda: seismic_forces(joint, OCBF, PUSH)):
        with pytest.raises(ValueError, match=r"D2\.2"):
            call()


def test_every_result_has_a_title():
    results = []
    for b in (long(welded), long(bolted, reinforcement=PLATE), long(example)):
        joint = inverted(b)
        results += check_chevron(joint, PUSH) + chevron_detailing(joint)
        for frame in (OCBF, SCBF):
            results += seismic_chevron_detailing(joint, frame)
            for post in (False, True):
                results += check_seismic_chevron(joint, frame, PUSH, post=post)
    assert all(math.isfinite(r.capacity) for r in results)
    for language in ("es", "en"):
        titles = catalog(language)
        assert not [r.text_id for r in results if r.text_id not in titles]
