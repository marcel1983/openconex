# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Extension stiffener of a 4ES end plate, AISC Design Guide 39 Example 5.3-2.

W24×84 beam (A992) to W14×99 column, 9 × 1 in. A572 Gr. 50 end plate, 1 1/8 in. A490
bolts, p_ext = 4 1/2 in., stiffener 1/2 in. A572 Gr. 50, L_st = 8 in., double 3/8 in.
E70 fillets to the beam flange and to the end plate. The Guide finds L_st ≥ 7.79 in.,
t_s ≥ 0.470 in. and the welds sufficient: 15.0 ≤ 16.7 and 25.0 ≤ 25.1 kips/in. (LRFD).
"""

import dataclasses

import pytest

from openconex.connections.moment.end_plate import EndPlate, EndPlateLayout, end_plate_checks
from openconex.connections.moment.fr_moment import FlangeDetail, MomentConnection
from openconex.core.loads import Method
from openconex.core.model import BoltSpec
from openconex.core.shapes import aisc_shapes
from openconex.units import Kind, from_internal, to_internal


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


KSI = to_internal(1.0, "ksi", Kind.STRESS)


def connection(**stiffener):
    shapes = aisc_shapes()
    beam = shapes.get("W24X84").to_ishape("ASTM A992")
    column = shapes.get("W14X99").to_ishape("ASTM A992")
    ep = EndPlate(layout=EndPlateLayout.EXTENDED_4_STIFFENED,
                  bolt=BoltSpec(diameter=inch(1.125), grade="ASTM F3125 Gr. A490"),
                  width=inch(9), thickness=inch(1), gage=inch(5.75), pf=inch(2),
                  pf_o=inch(2.75), pext=inch(4.5), Fy=50 * KSI, Fu=65 * KSI, **stiffener)
    return MomentConnection(detail=FlangeDetail.END_PLATE, beam=beam, beam_Sx=1.0,
                            column=column, end_plate=ep, FEXX=70 * KSI)


def checks(mc, method=Method.LRFD):
    out, _, _ = end_plate_checks(mc, 0.0, to_internal(7620, "kip*in", Kind.MOMENT), 0.0,
                                 method)
    return {r.id.removeprefix("moment.end_plate_"): r for r in out}


FULL = {"stiffener_thickness": inch(0.5), "stiffener_length": inch(8),
        "stiffener_plate_weld": inch(0.375), "stiffener_flange_weld": inch(0.375)}


def test_example_5_3_2_stiffener():
    r = checks(connection(**FULL))
    assert from_internal(r["stiffener_thickness"].demand, Kind.THICKNESS, "in") == \
        pytest.approx(0.470, abs=1e-3)
    assert from_internal(r["stiffener_length"].demand, Kind.LENGTH, "in") == \
        pytest.approx(7.79, abs=0.005)
    kin = "kip/in"
    flange, plate = r["stiffener_weld_flange"], r["stiffener_weld_plate"]
    assert from_internal(flange.demand, Kind.FORCE_PER_LENGTH, kin) == pytest.approx(15.0)
    assert from_internal(flange.capacity, Kind.FORCE_PER_LENGTH, kin) == \
        pytest.approx(16.7, abs=0.05)
    assert from_internal(plate.demand, Kind.FORCE_PER_LENGTH, kin) == pytest.approx(25.0)
    assert from_internal(plate.capacity, Kind.FORCE_PER_LENGTH, kin) == \
        pytest.approx(25.1, abs=0.05)
    assert all(c.ratio <= 1 for k, c in r.items() if k.startswith("stiffener"))
    # slenderness only on request (DG39 asks it for high-seismic design; splices ask it)
    assert "stiffener_slenderness" not in r
    r = checks(connection(**FULL, stiffener_slenderness=True))
    assert r["stiffener_slenderness"].demand == pytest.approx(9.0)


def test_defaults_without_stiffener_data():
    """No thickness given: t_s = t_bw; no length: L_st = h_st/tan 30°; no fillets: CJP."""
    r = checks(connection())
    assert r["stiffener_thickness"].ratio == pytest.approx(1.0)
    assert r["stiffener_length"].ratio == pytest.approx(1.0)
    assert "stiffener_weld_plate" not in r and "stiffener_weld_flange" not in r


def test_short_or_thin_stiffener_fails():
    r = checks(connection(stiffener_thickness=inch(0.375), stiffener_length=inch(6)))
    assert r["stiffener_thickness"].ratio > 1
    assert r["stiffener_length"].ratio > 1


def test_unstiffened_layouts_have_no_stiffener_checks():
    mc = connection()
    mc = dataclasses.replace(mc, end_plate=dataclasses.replace(
        mc.end_plate, layout=EndPlateLayout.EXTENDED_4))
    assert not any(k.startswith("stiffener") for k in checks(mc))
