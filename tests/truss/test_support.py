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
    WColumnSide,
    check_truss_support,
    check_truss_support_envelope,
    detailing_checks,
    resultant,
)
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import BoltSpec, IShape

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


# -- W column: the truss plate bolted to the flange -------------------------------------
W14X132 = IShape(name="W14X132", d=14.7 * IN, bf=14.7 * IN, tf=1.03 * IN, tw=0.645 * IN,
                 k_des=1.63 * IN, grade="ASTM A992")


def w_support(near_end=False):
    """The same truss on a W14X132: 18 bolts of 1-1/4 in. at a 5-1/2 in. gage on the
    flange, the truss plate as before."""
    base = support()
    lay = BoltLayout(base.bolts.bolt, rows=9, columns=2, pitch=270.0, gage=5.5 * IN)
    c = lay.gage / 2 - W14X132.tw / 2  # bolt to the face of the web
    return TrussSupport(base.members, lay, base.column_plate, base.truss_plate,
                        Panel(c), Panel(110.0), WColumnSide(W14X132, near_end))


def test_w_column_checks_the_flange_and_the_web():
    from openconex.connections.truss.support import _bolt_forces

    conn = w_support()
    forces, column = GRAVITY
    res = {r.id: r for r in check_truss_support(conn, forces, column, Method.LRFD, "G")}
    # the flange takes the place of the column plate; no HSS, plate weld or stiffeners
    assert {"truss.column_flange_prying", "truss.column_flange_bearing",
            "truss.column_flange_tearout", "truss.column_web_compression",
            "truss.column_web_crippling", "truss.column_web_tension"} <= set(res)
    assert not any(k.startswith(("truss.column_plate", "truss.column_sidewall",
                                 "truss.stiffener", "truss.column_wall")) for k in res)
    # web local yielding by hand, Eq. J10-2: φ Fy tw (5k + l_b), l_b = contact length
    sol = _bolt_forces(conn, resultant(conn, forces)).solution
    lb = sol.contact[1] - sol.contact[0]
    fy, tw, k = W14X132.material.Fy, W14X132.tw, W14X132.k_des  # 50 ksi
    assert res["truss.column_web_compression"].capacity == pytest.approx(
        1.0 * fy * tw * (5 * k + lb), rel=1e-6)
    assert res["truss.column_web_compression"].demand == pytest.approx(sol.compression)
    # web crippling by hand, Eq. J10-4 (interior)
    tf, d = W14X132.tf, W14X132.d
    rn = 0.80 * tw ** 2 * (1 + 3 * lb / d * (tw / tf) ** 1.5) * math.sqrt(E_STEEL * fy * tf / tw)
    assert res["truss.column_web_crippling"].capacity == pytest.approx(0.75 * rn, rel=1e-3)
    # the tension of the bolts spreads over the rows in tension (Eq. J10-2)
    rows = [z for z, t in zip(conn.bolts.row_z(), sol.tensions, strict=True) if t > 0]
    assert res["truss.column_web_tension"].capacity == pytest.approx(
        fy * tw * (5 * k + max(rows) - min(rows)), rel=1e-6)
    # a column that ends at the joint: Eq. J10-3 (2.5 k)
    end = {r.id: r for r in check_truss_support(w_support(True), forces, column, Method.LRFD)}
    assert end["truss.column_web_compression"].capacity < \
        res["truss.column_web_compression"].capacity


def test_w_column_detailing_on_the_flange():
    ids = {c.id for c in detailing_checks(w_support())}
    assert "truss.column_flange_min_edge" in ids and "truss.truss_plate_min_edge" in ids
    assert not any(i.startswith("truss.column_plate") for i in ids)
