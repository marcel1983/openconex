# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss support on an HSS column through two bolted plates."""

import math

import pytest

from openconex.connections.truss.support import (
    BoltLayout,
    ColumnForces,
    ColumnSide,
    EndForces,
    MemberEnd,
    Panel,
    Plate,
    Stiffener,
    TrussSupport,
    check_truss_support,
    check_truss_support_envelope,
    detailing_checks,
    resultant,
)
from openconex.core.loads import Method
from openconex.core.model import BoltSpec

IN = 25.4


def support(wall_leg=150.0, t=0.233 * IN, stiffener=True):
    """A 69 m roof truss on an HSS12×12×1/4 column: two 3/4 in. plates, 18 bolts 1-1/4 in."""
    bolt = BoltSpec(diameter=1.25 * IN, grade="ASTM F3125 Gr. A325")
    lay = BoltLayout(bolt, rows=9, columns=2, pitch=270.0, gage=600.0)
    cp = Plate(800.0, 0.75 * IN, 345.0, 450.0, top=1138.0, bottom=1138.0)
    tp = Plate(800.0, 0.75 * IN, 345.0, 450.0, top=1197.0, bottom=1267.0)
    st = Stiffener(thickness=0.375 * IN, plate_leg=247.6, wall_leg=wall_leg, weld_size=7.94,
                   Fy=345.0) if stiffener else None
    col = ColumnSide(B=12 * IN, H=12 * IN, t=t, Fy=317.0, stiffener=st, corner_weld_length=2276.0)
    members = (
        MemberEnd("top", "top_chord", 0.0, 1050.0, 4735.0, 248.0, 400.0, 7.94, 1200.0, 6.0e4),
        MemberEnd("bottom", "bottom_chord", 0.0, -1150.0, 5652.0, 248.0, 400.0, 7.94, 1200.0,
                  6.0e4),
        MemberEnd("diagonal", "diagonal", 53.9, -1150.0, 1219.0, 317.0, 400.0, 6.35, 600.0,
                  1.5e4),
    )
    return TrussSupport(members, lay, cp, tp, Panel(147.6, 270.0 - 0.375 * IN), Panel(110.0),
                        col)


# Simultaneous member forces at the support of the frame model (kN): top chord in
# tension, bottom chord and diagonal in compression; and the uplift case.
GRAVITY = ({"top": EndForces(N=252.4e3, Vz=42.7e3), "bottom": EndForces(N=-406.3e3, Vz=-93.4e3),
            "diagonal": EndForces(N=-136.5e3)}, ColumnForces(P=-378.7e3))
UPLIFT = ({"top": EndForces(N=-58.5e3, Vz=10.6e3), "bottom": EndForces(N=116.2e3, Vz=-25.2e3),
           "diagonal": EndForces(N=27.5e3)}, ColumnForces())


def test_resultant_by_hand():
    conn = support()
    R = resultant(conn, GRAVITY[0])
    d = math.radians(53.9)
    N = 252.4e3 - 406.3e3 - 136.5e3 * math.cos(d)
    V = 42.7e3 - 93.4e3 - 136.5e3 * math.sin(d)
    M = 1050.0 * 252.4e3 + (-1150.0) * (-406.3e3) + (-1150.0) * (-136.5e3 * math.cos(d))
    assert R.N == pytest.approx(N)
    assert R.V == pytest.approx(V)
    assert R.M == pytest.approx(M)
    assert R.H == R.T == R.M_out == 0.0


def test_bolt_tension_follows_the_moment():
    conn = support()
    res = {r.id: r for r in check_truss_support(conn, *GRAVITY, Method.LRFD, "g")}
    T = res["truss.bolt_tension"].demand
    # resultant of the bolt tensions times its lever cannot exceed the moment
    assert 0 < T < resultant(conn, GRAVITY[0]).M / 1000.0
    # reversed moment (uplift): bolts still in tension, now at the bottom
    up = {r.id: r for r in check_truss_support(conn, *UPLIFT, Method.LRFD, "u")}
    assert up["truss.bolt_tension"].demand > 0
    assert all(r.capacity > 0 for r in up.values())


def test_hss_wall_under_the_stiffeners_governs_the_drawn_detail():
    """The 1/4 in. wall is the weak point: plastification under the stiffener welds."""
    res = check_truss_support(support(), *GRAVITY, Method.LRFD, "g")
    worst = max(res, key=lambda r: r.ratio)
    assert worst.id == "truss.column_wall_plastification"
    assert worst.ratio > 1.0
    # a longer weld on the wall (or a thicker wall) relieves it
    longer = {r.id: r for r in check_truss_support(support(wall_leg=250.0), *GRAVITY,
                                                   Method.LRFD, "g")}
    assert longer["truss.column_wall_plastification"].ratio < worst.ratio
    thicker = {r.id: r for r in check_truss_support(support(t=0.465 * IN), *GRAVITY,
                                                    Method.LRFD, "g")}
    assert thicker["truss.column_wall_plastification"].ratio < 0.5 * worst.ratio


def test_asd_is_more_conservative_for_the_same_forces():
    lrfd = {r.id: r for r in check_truss_support(support(), *GRAVITY, Method.LRFD, "g")}
    asd = {r.id: r for r in check_truss_support(support(), *GRAVITY, Method.ASD, "g")}
    assert asd["truss.bolt_tension"].capacity < lrfd["truss.bolt_tension"].capacity


def test_envelope_and_detailing():
    conn = support()
    env = check_truss_support_envelope(conn, [("g", *GRAVITY), ("u", *UPLIFT)], Method.LRFD)
    ids = {r.id for r in env}
    assert "truss.column_plate_min_edge" in ids
    assert "truss.member_yielding.bottom" in ids  # only in tension under uplift
    assert all(r.applicable for r in detailing_checks(conn))
    assert all(r.ratio <= 1.0 for r in detailing_checks(conn))


def test_without_stiffeners_the_panel_is_a_tstub():
    res = {r.id for r in check_truss_support(support(stiffener=False), *GRAVITY, Method.LRFD,
                                             "g")}
    assert "truss.column_wall_plastification" not in res
    assert "truss.truss_plate_panel" not in res
    assert "truss.truss_plate_prying" in res
