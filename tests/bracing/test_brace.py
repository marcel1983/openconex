# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""End of the brace and gusset edges, against AISC Design Guide 29 and hand calculations."""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    Brace,
    BraceBolts,
    BraceKind,
    Gusset,
    Reinforcement,
    check_brace_end,
    end_corners,
    fillet_line,
    frame_of,
    gusset_polygon,
    interface_yield,
    net_area,
    reinforcement_layout,
    section_of,
    welded_edges,
    whitmore,
)
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, Threads

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
BOLT = BoltSpec(diameter=0.875 * IN, threads=Threads.EXCLUDED)


def keyed(results):
    return {r.id.split(".", 2)[-1]: r for r in results}


def angle_brace(**kwargs):
    """Example 5.1: 2L8×6×1 with two lines of seven 7/8 in. A325-X bolts at 3 in."""
    data = {"angle": 42.8, "section": section_of("L8X6X1", BraceKind.DOUBLE_ANGLE),
            "gusset": Gusset(1.0 * IN, 32.3 * IN, 24.5 * IN, edge=1.5 * IN, side=3 * IN),
            "tip": 14 * IN, "grade": "ASTM A36", "eb": 10.7 * IN,
            "bolts": BraceBolts(BOLT, 7, 2, 3 * IN, 3 * IN, 3 * IN, 1.5 * IN)}
    return Brace("upper", **{**data, **kwargs})


def hss_brace(**kwargs):
    data = {"angle": 45.0, "section": section_of("HSS5X5X3/8", BraceKind.HSS),
            "gusset": Gusset(16.0, 350.0, 350.0), "tip": 550.0, "eb": 0.0,
            "weld": 8.0, "weld_length": 250.0}
    return Brace("upper", **{**data, **kwargs})


def test_design_guide_29_example_5_1_brace_end():
    r = keyed(check_brace_end(angle_brace(), 840 * KIP, 8.0 * IN))
    assert r["member_yield"].capacity / KIP == pytest.approx(849, rel=0.005)
    assert r["member_rupture"].capacity / KIP == pytest.approx(879, rel=0.005)
    assert r["bolts_gusset"].capacity / KIP == pytest.approx(856, rel=0.005)
    # a gusset just large enough to have the edge distance of the example, 1 1/2 in.
    small = angle_brace(gusset=Gusset(1.0 * IN, 20 * IN, 15 * IN, edge=1.5 * IN, side=1.5 * IN))
    r = keyed(check_brace_end(small, 840 * KIP, 8.0 * IN))
    assert r["gusset_block_shear"].capacity / KIP == pytest.approx(855, rel=0.01)
    assert r["angle_block_shear"].capacity / KIP == pytest.approx(938, rel=0.01)
    lw, inside, _, _ = whitmore(angle_brace(), 8.0 * IN)
    assert lw / IN == pytest.approx(23.8, abs=0.05)
    assert inside <= lw


def test_two_gage_lines_are_centred_on_the_axis():
    """The axis of the brace goes through the middle of the gage lines, as the gusset does."""
    b = angle_brace()
    assert (b.heel, b.axis_heel) == pytest.approx((3 * IN, 4.5 * IN))
    f = frame_of(b, 8 * IN)
    tip = end_corners(b, 8 * IN)
    assert tip[0] == pytest.approx(f.at(b.tip, 3.5 * IN))
    assert tip[1] == pytest.approx(f.at(b.tip, -4.5 * IN))
    free = replace(b, bolts=replace(b.bolts, gage_heel=0.0))
    assert (free.heel, free.axis_heel) == pytest.approx((2.5 * IN, 4 * IN))
    one = replace(b, bolts=replace(b.bolts, lines=1, gage_heel=0.0))
    assert one.heel == one.axis_heel == pytest.approx(4 * IN)


def test_design_guide_29_example_5_1_beam_edge():
    """Weld of 6.20 sixteenths and interaction 0.0829 for 440 and 269 kips over 31.5 in."""
    V, N, L = 440 * KIP, 269 * KIP, 31.5 * IN
    r = fillet_line(N, V, 0.0, L, 6.20 / 16 * IN, 70 * KSI, Method.LRFD, "", "x")
    assert r.ratio == pytest.approx(1.0, abs=0.005)
    r = fillet_line(N / 1.5, V / 1.5, 0.0, L, 6.20 / 16 * IN, 70 * KSI, Method.ASD, "", "x")
    assert r.ratio == pytest.approx(1.0, abs=0.01)
    r = interface_yield(N, V, 0.0, L, IN, 50 * KSI, Method.LRFD, "", "x")
    assert r.demand == pytest.approx(0.0829, rel=0.01)


def test_design_guide_29_example_5_7_weld_with_moment():
    """Hewitt and Thornton: 2.81 sixteenths for 215, 69 kips and 782 kip-in over 31.5 in."""
    args = (69 * KIP, 215 * KIP, 782 * KIP * IN, 31.5 * IN)
    r = fillet_line(*args, 2.81 / 16 * IN, 70 * KSI, Method.LRFD, "", "x")
    assert r.ratio == pytest.approx(1.0, abs=0.005)
    elastic = fillet_line(*args, 2.81 / 16 * IN, 70 * KSI, Method.LRFD, "", "x", elastic=True)
    peak = math.hypot(69 / 31.5 + 6 * 782 / 31.5**2, 215 / 31.5)
    assert elastic.demand == pytest.approx(peak * KIP / IN)


def test_slotted_hss_shear_lag_and_welds():
    """HSS5×5×3/8 by hand: Table D3.1 Case 5, four fillets and shear of the walls."""
    b = hss_brace()
    r = keyed(check_brace_end(b, 500e3, 0.0))
    t, h, w, lw = b.section.t, b.section.height, b.section.width / 2, 250.0
    xbar = w - (2 * w * w + t * h - 2 * t * t) / (2 * h + 4 * w - 4 * t)
    an = b.section.area - 2 * t * (16.0 + 3.0)
    assert net_area(b) == pytest.approx((an, (1 - xbar / lw) * an))
    assert r["member_rupture"].capacity == pytest.approx(
        0.75 * 62 * KSI * an * (1 - xbar / lw), rel=1e-3)
    assert r["brace_weld"].capacity == pytest.approx(
        0.75 * 4 * 0.6 * 70 * KSI * 8 / math.sqrt(2) * lw, rel=1e-3)
    assert r["hss_wall_shear"].capacity == pytest.approx(
        0.75 * 0.6 * 62 * KSI * 4 * t * lw, rel=1e-3)
    assert r["gusset_shear_rupture"].capacity == pytest.approx(
        0.75 * 0.6 * 65 * KSI * 2 * 16 * lw, rel=1e-3)


def test_compression_uses_thornton_length():
    b = hss_brace()
    r = keyed(check_brace_end(b, -500e3, 0.0))
    _, inside, _, average = whitmore(b, 0.0)
    slender = 0.65 * average * math.sqrt(12) / 16
    fe = math.pi**2 * 199948 / slender**2
    fcr = 345 * 0.658 ** (345 / fe) if slender > 25 else 345
    assert r["whitmore_buckling"].capacity == pytest.approx(0.9 * fcr * inside * 16, rel=5e-3)
    assert r["whitmore_yield"].demand == 0.0
    assert "whitmore_buckling" not in keyed(check_brace_end(b, 500e3, 0.0))


def test_round_hss_shear_lag():
    b = hss_brace(section=section_of("HSS6.625X0.375", BraceKind.HSS))
    s = b.section
    R = (s.height - s.t) / 2
    th = math.pi / 2 - 19.0 / 2 / R
    x = R * math.sin(th) / th - 8.0
    an, ae = net_area(b)
    assert ae / an == pytest.approx((1 + (x / 250) ** 3.2) ** -10)


def test_net_section_reinforcement_of_a_round_hss():
    bars = Reinforcement(thickness=25.0, width=25.0, before=150.0, beyond=180.0)
    b = hss_brace(section=section_of("HSS6.625X0.375", BraceKind.HSS), reinforcement=bars)
    R = b.section.height / 2
    lay = reinforcement_layout(b)
    assert lay.count == 2 and lay.distance == pytest.approx(R + 12.5)
    assert lay.gap == pytest.approx(R - math.sqrt(R**2 - 12.5**2))
    # the slot runs past the welds as far as the gusset
    assert lay.length == pytest.approx(150.0 + b.gusset.edge + 180.0)
    r = keyed(check_brace_end(b, 600e3, 0.0))
    # the wall leaves the edge of the bar at 90° + asin(12.5/R): a thinner throat
    throat = 8 * math.cos((math.pi / 2 + math.asin(12.5 / R)) / 2)
    assert throat < 8 / math.sqrt(2)
    assert r["reinforcement_weld_near"].capacity == pytest.approx(
        0.75 * 2 * 0.6 * 70 * KSI * throat * 150, rel=1e-3)
    assert r["reinforcement_fit"].demand == pytest.approx(lay.gap)
    assert r["reinforcement_fit"].ratio < 1
    # a wide bar: its edges are too far from the tube for a fillet, that loses the gap
    wide = replace(b, reinforcement=replace(bars, width=80.0))
    assert keyed(check_brace_end(wide, 600e3, 0.0))["reinforcement_fit"].ratio > 1
    assert reinforcement_layout(wide).throat(8.0) == pytest.approx(
        max(8 - reinforcement_layout(wide).gap, 0)
        * math.cos((math.pi / 2 + math.asin(40 / R)) / 2))
    with pytest.raises(ValueError, match="narrower"):
        reinforcement_layout(replace(b, reinforcement=replace(bars, width=2.1 * R)))


def test_net_section_reinforcement_of_an_hss():
    plates = Reinforcement(thickness=10.0, width=70.0, before=150.0, beyond=200.0)
    b = hss_brace(reinforcement=plates)
    assert net_area(b)[1] > net_area(hss_brace())[1]
    r = keyed(check_brace_end(b, 600e3, 0.0))
    lay = reinforcement_layout(b)
    assert lay.count == 2 and lay.area == pytest.approx(2 * 700)
    an = net_area(hss_brace())[0]
    share = 600e3 * 700 / (an + 1400)
    assert r["reinforcement_weld_near"].demand == pytest.approx(share)
    assert r["reinforcement_weld_near"].capacity == pytest.approx(
        0.75 * 2 * 0.6 * 70 * KSI * 8 / math.sqrt(2) * 150, rel=1e-3)
    assert r["reinforcement_fit"].demand == 86.0
    assert r["reinforcement_on_brace"].capacity == pytest.approx(250.0)


def test_single_angle_uses_the_larger_shear_lag_factor():
    b = Brace("lower", 45.0, section_of("L6X4X1/2", "angle"), Gusset(12.0, 300.0, 300.0), 350.0,
              grade="ASTM A572 Gr. 50", bolts=BraceBolts(BOLT, 4, pitch=75.0))
    an, ae = net_area(b)
    assert ae / an == pytest.approx(max(0.8, 1 - b.section.xbar / 225))
    results = check_brace_end(b, 200e3, 0.0)
    assert all(r.id.startswith("bracing.lower.") for r in results)
    assert all(r.text_id == "check.bracing." + r.id.split(".", 2)[-1] for r in results)


def test_brace_end_off_the_gusset_or_too_close_does_not_pass():
    assert keyed(check_brace_end(hss_brace(), 1e5, 0.0))["clearance"].status.value == "ok"
    close = keyed(check_brace_end(hss_brace(tip=60.0), 1e5, 0.0))
    assert close["clearance"].status.value == "ng"
    assert close["joint_inside"].status.value == "ng"


def test_gusset_outline_reaches_both_edges():
    b = hss_brace()
    poly = gusset_polygon(b, 0.0)
    lb, lc = welded_edges(poly)
    assert lb >= 350.0 and lc >= 350.0
    assert min(min(p) for p in poly) >= 0.0


@pytest.mark.parametrize(("change", "message"), [
    ({"angle": 90.0}, "between 0 and 90"),
    ({"section": section_of("L4X4X1/2", "angle")}, "needs its bolts"),
])
def test_impossible_braces_are_rejected(change, message):
    with pytest.raises(ValueError, match=message):
        hss_brace(**change)


def test_unknown_sections_and_steels():
    with pytest.raises(ValueError, match="not an HSS"):
        section_of("W12X65", "hss")
    with pytest.raises(ValueError, match="not an angle"):
        section_of("W12X65", "angle")
    with pytest.raises(ValueError, match="unknown steel"):
        check_brace_end(hss_brace(grade="?"), 1.0, 0.0)
