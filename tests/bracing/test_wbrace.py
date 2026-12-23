# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""W-shape braces against AISC Design Guide 29, Example 5.5, and hand calculations (kips and
inches)."""

import math
from dataclasses import replace

import pytest

from openconex.connections.bracing.brace import (
    Brace,
    BraceBolts,
    BraceKind,
    Gusset,
    check_brace_end,
    end_corners,
    frame_of,
    joint_of,
    section_of,
    whitmore,
)
from openconex.connections.bracing.corner import BracingForces, check_bracing
from openconex.connections.bracing.wbrace import (
    ClawAngles,
    PartWeld,
    WebParts,
    WEnd,
    angle_part,
    flange_share,
    net_section,
    plate_part,
    side_width,
    tee_part,
)
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, Threads
from openconex.i18n import catalog

from .test_corner import example_5_1

IN, KIP, KSI = 25.4, 4448.2216, 6.894757
A325N = BoltSpec(diameter=1.0 * IN, threads=Threads.INCLUDED)
A325X = BoltSpec(diameter=0.875 * IN, threads=Threads.EXCLUDED)


def keyed(results):
    return {r.id.split(".", 2)[-1]: r for r in results}


def lines(bolt, rows, pitch, count=1, gage=0.0, heel=0.0, end=1.5):
    return BraceBolts(bolt, rows, count, pitch * IN, gage * IN, heel * IN, end * IN)


def example(section=None, joint=None, **kwargs):
    """Design Guide 29, Example 5.5: W12X58, two WT5X16.5 and five rows of 1 in. bolts."""
    web = WebParts(section or tee_part("WT5X16.5"), lines(A325N, 5, 3, 2, 5),
                   joint or lines(A325N, 5, 4.5, 2, 5))
    data = {"angle": math.degrees(math.atan(9 / 12)), "section": section_of("W12X58", BraceKind.W),
            "gusset": Gusset(0.5 * IN, 31.5 * IN, 17.75 * IN, edge=1.5 * IN, side=1.5 * IN,
                             grade="ASTM A36"),
            "tip": 22.5 * IN, "grade": "ASTM A992", "eb": 9.3 * IN,
            "w_end": WEnd(2.5 * IN, web=web)}
    return Brace("upper", **{**data, **kwargs})


CLAWS = ClawAngles("L5X5X1/2", lines(A325X, 5, 3, heel=2.5), lines(A325X, 5, 3, heel=2.5, end=2))
PLATES = WebParts(plate_part(0.375 * IN, 9 * IN), lines(A325X, 3, 3, 3, 3),
                  lines(A325X, 3, 3, 3, 3), "ASTM A572 Gr. 50")


def by_flanges(claws=CLAWS, web=None, free=3.0, **kwargs):
    """W14X90 at 45° with four L5X5X1/2 and a 1 in. gusset."""
    data = {"angle": 45.0, "section": section_of("W14X90", BraceKind.W),
            "gusset": Gusset(1.0 * IN, 45 * IN, 45 * IN, edge=2 * IN, side=2 * IN),
            "tip": 30 * IN, "grade": "ASTM A992", "eb": 9 * IN,
            "w_end": WEnd(free * IN, web, claws)}
    return Brace("upper", **{**data, **kwargs})


# --------------------------------------------------------------- Design Guide 29, 5.5
@pytest.fixture
def holes_of_2010(monkeypatch):
    """The Guide uses AISC 360-10: 1 1/16 in. holes for 1 in. bolts, 1 1/8 since 360-16."""
    monkeypatch.setattr(BoltSpec, "hole_dimensions", property(lambda _: (1.0625 * IN,) * 2))


@pytest.mark.parametrize(("method", "i"), [(Method.LRFD, 0), (Method.ASD, 1)])
def test_design_guide_29_example_5_5(holes_of_2010, method, i):
    P = (270, 180)[i] * KIP
    r = keyed(check_brace_end(example(), P, 0.0, method=method))
    for key, value in {"member_yield": (765, 509), "member_rupture": (707, 471),
                       "web_block_shear": (373, 249), "bolts_brace_web": (378, 252),
                       "gusset_block_shear": (304, 203), "bolts_gusset": (455, 304),
                       "web_part_yield": (437, 290), "web_part_rupture": (350, 233)}.items():
        assert r[key].capacity / KIP == pytest.approx(value[i], rel=0.007), key


def test_design_guide_29_example_5_5_pitch_of_3_in(holes_of_2010):
    r = keyed(check_brace_end(example(joint=lines(A325N, 5, 3, 2, 5)), 270 * KIP, 0.0))
    # 246 kips in the Guide, of 0.60 Fu Anv + Fu Ant
    assert r["web_block_shear"].capacity / KIP == pytest.approx(246, rel=0.03)


def test_design_guide_29_example_5_5_tee_block_shear(holes_of_2010):
    """For each tee, 285 kips of shear and Ant = 0.435 (7.96 - 5 - 1.125) = 0.798 in². The
    Guide takes the thickness of two tees in the tension area of each one (1.60 in²)."""
    r = keyed(check_brace_end(example(), 270 * KIP, 0.0))
    assert r["web_part_block_shear"].capacity / KIP == pytest.approx(
        0.75 * 2 * (285 + 65 * 0.798), rel=0.005)


def test_design_guide_29_example_5_5_whitmore():
    lw, inside, _, length = whitmore(example(), 0.0)
    assert lw / IN == pytest.approx(18.9, abs=0.05)
    assert length / IN == pytest.approx(8.5, abs=0.05)
    assert inside < lw  # the Guide also counts the part in the beam web
    big = example(gusset=Gusset(0.5 * IN, 60 * IN, 40 * IN, edge=1.5 * IN, side=8 * IN,
                                grade="ASTM A36"), tip=40 * IN)
    r = keyed(check_brace_end(big, 270 * KIP, 0.0))
    assert r["whitmore_yield"].capacity / KIP == pytest.approx(306, rel=0.005)
    assert joint_of(example()).s_start == pytest.approx(36 * IN)  # 24 in. to the first bolts


# ------------------------------------------------------------------ joint by the web
def test_tees_in_compression_and_their_fit():
    r = keyed(check_brace_end(example(), -270 * KIP, 0.0))
    s = section_of("W12X58", BraceKind.W)
    # Lc/r = 1.2 x 4 / 1.26 < 25
    assert r["web_part_compression"].capacity / KIP == pytest.approx(0.9 * 50 * 9.7, rel=0.005)
    assert r["web_part_fit"].capacity == pytest.approx(s.height - 2 * s.kdes)
    assert r["web_part_fit"].demand / IN == pytest.approx(7.96, abs=0.01)
    assert r["bolts_brace_web"].capacity / KIP == pytest.approx(10 * 42.1, rel=0.005)
    assert r["brace_gap"].capacity / IN == pytest.approx(1.0, abs=0.01)
    far = keyed(check_brace_end(example(w_end=replace(example().w_end, free=40 * IN)),
                                -270 * KIP, 0.0))
    assert far["web_part_compression"].capacity < 0.95 * r["web_part_compression"].capacity


def test_angles_on_the_web_equal_a_tee_of_the_same_section():
    part = angle_part("L4X4X1/2")
    assert (part.area / IN**2, part.width / IN, part.t / IN) == pytest.approx((7.5, 8, 0.5))
    r = keyed(check_brace_end(example(section=part), 270 * KIP, 0.0))
    assert r["web_part_yield"].capacity / KIP == pytest.approx(0.9 * 50 * 15, rel=0.005)
    an, u = 15 - 4 * 1.1875 * 0.5, 1 - 1.18 / 12
    assert r["web_part_rupture"].capacity / KIP == pytest.approx(0.75 * 65 * an * u, rel=0.005)
    long, short = angle_part("L6X4X1/2"), angle_part("L6X4X1/2", long_leg=False)
    assert (long.width / IN, short.width / IN) == pytest.approx((12, 8))
    assert (long.xbar / IN, short.xbar / IN) == pytest.approx((0.981, 1.98), abs=0.02)


def test_fillers_reduce_the_bolts():
    """1 1/4 in. gusset: 0.445 in. fillers at each side of the web, 0.89 in in all."""
    thick = example(gusset=replace(example().gusset, thickness=1.25 * IN))
    r = keyed(check_brace_end(thick, -270 * KIP, 0.0))
    steps = [s.symbol for s in r["bolts_brace_web"].steps]
    assert steps.count("r_v") == 2
    assert [s.symbol for s in r["bolts_gusset"].steps].count("r_v") == 1
    thin = example(gusset=replace(example().gusset, thickness=0.375 * IN))
    r = keyed(check_brace_end(thin, -270 * KIP, 0.0))
    assert [s.symbol for s in r["bolts_brace_web"].steps].count("r_v") == 1


def test_tees_welded_to_the_brace():
    r = keyed(check_brace_end(example(joint=PartWeld(0.3125 * IN, 12 * IN)), 270 * KIP, 0.0))
    # 0.07 in. of filler at each side come off the size (J5.1a)
    size = 0.3125 - (0.5 - 0.36) / 2
    assert r["web_part_weld"].capacity / KIP == pytest.approx(
        0.75 * 4 * 0.6 * 70 * 0.7071 * size * 12, rel=0.005)
    assert r["web_part_base_metal"].capacity / KIP == pytest.approx(
        0.75 * 0.6 * 65 * 2 * 12 * 0.36, rel=0.005)
    assert r["web_block_shear"].capacity / KIP == pytest.approx(
        0.75 * (0.6 * 50 * 2 * 12 * 0.36 + 65 * 7.96 * 0.36), rel=0.005)
    n = net_section(example(joint=PartWeld(0.3125 * IN, 12 * IN)))
    assert n.An / IN**2 == pytest.approx(17.0)
    assert n.U == pytest.approx(3 * 144 / (3 * 144 + 7.96**2) * (1 - 1.93 / 12), rel=0.005)
    assert "bolts_brace_web" not in r
    assert r["web_part_weld_max_size"].demand / IN == pytest.approx(0.3125)


# -------------------------------------------------------------- joint by the flanges
def test_flange_angles():
    r = keyed(check_brace_end(by_flanges(), 400 * KIP, 7 * IN))
    shear = 0.75 * 68 * 0.6013
    assert r["bolts_gusset_claw"].capacity / KIP == pytest.approx(10 * 2 * shear, rel=0.005)
    assert r["bolts_brace_flange"].capacity / KIP == pytest.approx(20 * shear, rel=0.005)
    ag, an = 4 * 4.79, 4 * (4.79 - 0.5)
    assert r["claw_yield"].capacity / KIP == pytest.approx(0.9 * 50 * ag, rel=0.005)
    assert r["claw_rupture"].capacity / KIP == pytest.approx(
        0.75 * 65 * an * (1 - 1.42 / 12), rel=0.005)
    agv, holes = 4 * 13.5 * 0.5, 4 * 4.5 * 0.5
    assert r["claw_block_shear"].capacity / KIP == pytest.approx(0.75 * (
        min(0.6 * 65 * (agv - holes), 0.6 * 50 * agv) + 65 * 4 * 2 * 0.5), rel=0.005)
    # flanges: shear lines at 3 in. from the web, 14 in. long
    agv = 4 * 14 * 0.71
    ant = 4 * (14.5 / 2 - 3 - 0.5) * 0.71
    assert r["flange_block_shear"].capacity / KIP == pytest.approx(0.75 * (
        min(0.6 * 65 * (agv - 4 * 4.5 * 0.71), 0.6 * 50 * agv) + 65 * ant), rel=0.005)
    assert r["member_rupture"].capacity / KIP == pytest.approx(
        0.75 * 65 * (26.5 - 4 * 0.71) * 0.905, rel=0.005)
    # between the centroids of the groups: 6 + 3 + 2 + 6 in., gage 2.5
    assert r["claw_eccentricity"].capacity == pytest.approx(17 / 2.5)
    assert r["brace_flange_gage"].demand / IN == pytest.approx(
        0.44 + 2 * (1.31 - 0.71 + 0.875), rel=0.005)
    assert "bolts_gusset" not in r and "web_part_yield" not in r
    c = keyed(check_brace_end(by_flanges(), -400 * KIP, 7 * IN))
    assert c["claw_compression"].capacity / KIP == pytest.approx(0.9 * 50 * ag, rel=0.005)


def test_gusset_at_the_flange_angles():
    b = by_flanges()
    y = 7.0 + 2.5
    lw, inside, _, _ = whitmore(b, 7 * IN)
    assert lw / IN == pytest.approx(4 * 12 * math.tan(math.radians(30)), rel=0.002)
    assert inside == pytest.approx(lw)
    r = keyed(check_brace_end(b, 400 * KIP, 7 * IN))
    strip = 2 * 12 * math.tan(math.radians(30))
    assert r["gusset_claw_strip"].demand / KIP == pytest.approx(200)
    assert r["gusset_claw_strip"].capacity / KIP == pytest.approx(0.9 * 50 * strip, rel=0.005)
    # a gusset that ends 2 in. outside the bolts: that side tears, not the middle
    assert r["gusset_claw_block_shear"].capacity / KIP <= 0.75 * (
        0.6 * 50 * 2 * 60 + 65 * (2 * y - 1))
    long = replace(CLAWS, gusset=lines(A325X, 12, 3, heel=2.5))
    lw, _, _, _ = whitmore(by_flanges(long), 7 * IN)
    # the two strips meet at the axis and are not counted twice
    assert lw / IN == pytest.approx(2 * (y + 33 * math.tan(math.radians(30))), rel=0.002)


def test_web_plates_share_the_force_by_areas():
    b = by_flanges(web=PLATES)
    share = 2 * 14.5 * 0.71 / 26.5
    assert flange_share(b) == pytest.approx(share, rel=0.002)
    r = keyed(check_brace_end(b, 400 * KIP, 7 * IN))
    assert r["claw_yield"].demand / KIP == pytest.approx(400 * share, rel=0.002)
    assert r["web_part_yield"].demand / KIP == pytest.approx(400 * (1 - share), rel=0.005)
    assert r["bolts_gusset"].demand + r["bolts_gusset_claw"].demand == pytest.approx(400 * KIP)
    an = 2 * 0.375 * (9 - 3)
    assert r["web_part_rupture"].capacity / KIP == pytest.approx(0.75 * 65 * an, rel=0.005)
    n = net_section(b)
    assert n.U == 1.0
    assert n.An / IN**2 == pytest.approx(26.5 - 4 * 0.71 - 3 * 0.44, rel=0.002)
    c = keyed(check_brace_end(b, -400 * KIP, 7 * IN))
    lc = 1.2 * 4.5 / (0.375 / math.sqrt(12))
    fe = math.pi**2 * 29000 / lc**2
    assert c["web_part_compression"].capacity / KIP == pytest.approx(
        0.9 * 0.658 ** (50 / fe) * 50 * 6.75, rel=0.005)
    # the part of the web that tears: 3 lines at 3 in.
    assert r["web_block_shear"].capacity / KIP == pytest.approx(0.75 * (
        0.6 * 65 * 2 * (7.5 - 2.5) * 0.44 + 65 * 2 * 2 * 0.44), rel=0.03)


def test_flange_angles_welded_to_the_brace():
    claws = replace(CLAWS, brace=PartWeld(0.375 * IN, 14 * IN))
    r = keyed(check_brace_end(by_flanges(claws), 400 * KIP, 7 * IN))
    one = 0.75 * 0.6 * 70 * 0.7071 * 0.375 * 14
    assert r["claw_weld"].capacity / KIP == pytest.approx(8 * one, rel=0.005)
    assert r["claw_fit"].demand / IN == pytest.approx(1 + 2 * 5.375)
    toe = replace(claws, brace=replace(claws.brace, heel=False))
    r = keyed(check_brace_end(by_flanges(toe), 400 * KIP, 7 * IN))
    assert r["claw_weld"].capacity / KIP == pytest.approx(4 * one, rel=0.005)
    assert r["flange_block_shear"].capacity / KIP == pytest.approx(0.75 * (
        0.6 * 50 * 4 * 14 * 0.71 + 65 * 4 * (7.25 - 5.5) * 0.71), rel=0.005)


def test_a_fillet_at_its_largest_size_passes():
    """5/16 in. on a 3/8 in. plate: exactly t - 1/16 in."""
    claws = replace(CLAWS, brace=PartWeld(0.3125 * IN, 14 * IN))
    plates = replace(PLATES, brace=PartWeld(0.3125 * IN, 8 * IN))
    r = keyed(check_brace_end(by_flanges(claws, plates), 100 * KIP, 7 * IN))
    assert r["web_part_weld_max_size"].status.value == "ok"
    assert r["web_part_weld_max_size"].ratio == pytest.approx(1.0)


# ------------------------------------------------------------------ geometry and data
def test_geometry_of_the_end():
    b = by_flanges()
    f = frame_of(b, 7 * IN)
    assert b.section_end == pytest.approx((30 + 1.5 + 12 + 3) * IN)
    assert b.reduced_section == pytest.approx(b.section_end + 14 * IN)
    corners = end_corners(b, 7 * IN)
    assert any(p == pytest.approx(f.at(b.tip, 12 * IN)) for p in corners)
    assert any(p == pytest.approx(f.at(b.section_end, 7 * IN)) for p in corners)
    assert side_width(b) == pytest.approx(14.5 * IN)
    assert side_width(example()) == pytest.approx(10.24 * IN, rel=0.02)


def test_a_brace_too_near_the_gusset_or_out_of_it_fails():
    near = replace(example().w_end, free=1.0 * IN)
    r = keyed(check_brace_end(example(w_end=near), 270 * KIP, 0.0))
    assert r["brace_gap"].ratio > 1
    r = keyed(check_brace_end(example(tip=40 * IN, gusset=replace(
        example().gusset, side=-3 * IN)), 270 * KIP, 0.0))
    assert max(x.ratio for x in r.values()) > 1


def test_bad_data_is_refused():
    web = example().w_end.web
    with pytest.raises(ValueError, match="tees or angles"):
        WEnd(60.0, web=PLATES)
    with pytest.raises(ValueError, match="on its web or on its flanges"):
        WEnd(60.0)
    with pytest.raises(ValueError, match="past the bolts"):
        WEnd(0.0, web=web)
    with pytest.raises(ValueError, match="farther into the gusset"):
        WEnd(60.0, replace(PLATES, gusset=lines(A325X, 7, 3, 3, 3)), CLAWS)
    with pytest.raises(ValueError, match="two lines"):
        replace(web, gusset=lines(A325N, 5, 3, 3, 3))
    with pytest.raises(ValueError, match="gage_heel"):
        replace(CLAWS, gusset=lines(A325X, 5, 3))
    with pytest.raises(ValueError, match="needs the parts"):
        example(w_end=None)
    with pytest.raises(ValueError, match="given with its parts"):
        example(bolts=lines(A325N, 5, 3, 2, 5))
    with pytest.raises(ValueError, match="not a W shape"):
        section_of("HSS5X5X3/8", BraceKind.W)
    with pytest.raises(ValueError, match="not a tee"):
        tee_part("L4X4X1/2")


# ------------------------------------------------------------- beam-column joint
def w_joint(base, brace):
    side = base.upper
    return replace(base, upper=replace(side, brace=replace(
        brace, face=side.brace.face, eb=side.brace.eb)))


@pytest.mark.parametrize("w_end", [WEnd(3 * IN, flanges=CLAWS), WEnd(3 * IN, PLATES, CLAWS),
                                   WEnd(3 * IN, flanges=replace(
                                       CLAWS, brace=PartWeld(0.375 * IN, 14 * IN)))])
@pytest.mark.parametrize("sign", [1, -1])
def test_in_a_beam_column_joint(w_end, sign):
    joint = w_joint(example_5_1(), by_flanges(w_end=w_end))
    results = check_bracing(joint, BracingForces(upper=sign * 400 * KIP))
    ids = {r.id for r in results}
    assert {"bracing.upper.claw_yield", "bracing.upper.clearance", "bracing.upper.beam_weld",
            "bracing.upper.whitmore_yield"} <= ids
    assert len(ids) == len(results)
    assert all(math.isfinite(r.capacity) for r in results)
    for language in ("es", "en"):
        titles = catalog(language)
        for r in results:
            if len(r.id.split(".")) == 3:
                assert f"check.bracing.{r.id.split(".")[-1]}" in titles


# ----------------------------------------------------------------------- shear lag of welds
def test_longitudinal_fillets_alone_lag():
    """Table D3.1: Case 4 with fillets along the brace only, Case 1 with one across too."""
    claws = replace(CLAWS, brace=PartWeld(0.3125 * IN, 14 * IN))
    plates = replace(PLATES, brace=PartWeld(0.3125 * IN, 10 * IN))
    n = net_section(by_flanges(claws, plates))
    share = 2 * 14.5 * 0.71 / 26.5
    uf, uw = 3 * 14**2 / (3 * 14**2 + 11**2), 3 * 10**2 / (3 * 10**2 + 9**2)
    assert n.An / IN**2 == pytest.approx(26.5)
    assert n.U == pytest.approx(share * uf + (1 - share) * uw, rel=0.002)
    across = by_flanges(replace(claws, brace=replace(claws.brace, end=True)),
                        replace(plates, brace=replace(plates.brace, end=True)))
    assert net_section(across).U == 1.0
    # on the flanges alone: Case 2 with the x of half of the W
    one = net_section(by_flanges(replace(claws, brace=replace(claws.brace, end=True))))
    tee = net_section(by_flanges(claws))
    assert tee.U == pytest.approx(one.U * uf, rel=0.001)
