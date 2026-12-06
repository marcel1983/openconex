# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""HSS end plates and cross-section (kernel/hss_flange.py, kernel/hss_section.py).

Numerical data of AISC Design Guide 24, 2nd ed., Examples 7.3 and 7.4, and of the
AISC Manual 16th ed., Table 1-12 (HSS6x6x3/8: A = 7.58 in.², I = 39.5 in.⁴,
S = 13.2 in.³, Z = 15.8 in.³, C = 22.1 in.³).
"""

import pytest

from openconex.core.loads import Method
from openconex.core.materials import SteelGrade
from openconex.core.model import HSSKind, HSSShape
from openconex.kernel.bolt_normal import BoltRow, elastic_tensions
from openconex.kernel.design import Calc
from openconex.kernel.hss_flange import bolt_tensions, round_flange, tee_stub_prying
from openconex.kernel.hss_section import section_interaction, tube_section
from openconex.units import Kind, to_internal

IN = to_internal(1.0, "in", Kind.LENGTH)
KIP = to_internal(1.0, "kip", Kind.FORCE)
KSI = to_internal(1.0, "ksi", Kind.STRESS)
G = SteelGrade(name="A500C-50", Fy=50 * KSI, Fu=62 * KSI)


def test_round_flange_parameters_dg24_ex73():
    c = Calc(Method.LRFD)
    rf = round_flange(c, 6.625 * IN, 0.349 * IN, 1.5 * IN, 1.5 * IN)
    assert rf.r1 == pytest.approx(6.31 * IN, abs=0.01 * IN)
    assert rf.r2 == pytest.approx(4.81 * IN, abs=0.01 * IN)
    assert rf.r3 == pytest.approx(3.14 * IN, abs=0.01 * IN)
    assert rf.k1 == pytest.approx(0.426, abs=0.003)
    # DG24 rounds k1 to 0.426 and carries k3 = 2.43: f3 = 5.26 (5.23 unrounded)
    assert rf.f3 == pytest.approx(5.26, rel=0.01)
    # a larger plate edge is not counted (DG24 takes a = b)
    assert round_flange(Calc(Method.LRFD), 6.625 * IN, 0.349 * IN, 1.5 * IN,
                        3 * IN).r1 == pytest.approx(rf.r1)


def test_tee_stub_prying_dg24_ex74():
    check, alpha = tee_stub_prying(29.8 * KIP, 20.5 * KIP, 0.5 * IN, 1.125 * IN, 1.5 * IN,
                                   1.5 * IN, 0.75 * IN, 4.18 * IN, 0.8125 * IN, 65 * KSI,
                                   Method.LRFD)
    steps = {s.symbol: s.value for s in check.steps}
    assert steps["t_c"] == pytest.approx(0.742 * IN, rel=0.005)
    assert alpha == pytest.approx(0.932, abs=0.01)
    # 0.458 in. is the thickness of Eq. 7-19: Q T_c = T_r
    edge, _ = tee_stub_prying(29.8 * KIP, 20.5 * KIP, 0.458 * IN, 1.125 * IN, 1.5 * IN,
                              1.5 * IN, 0.75 * IN, 4.18 * IN, 0.8125 * IN, 65 * KSI,
                              Method.LRFD)
    assert edge.ratio == pytest.approx(1.0, abs=0.005)


def test_bolt_tensions_match_the_one_axis_solution():
    bolts = [(-100, 150), (100, 150), (-100, -150), (100, -150)]
    n = 60
    cells = [(-150 + (i + 0.5) * 300 / n, -200 + (j + 0.5) * 400 / n, 300 * 400 / n / n)
             for i in range(n) for j in range(n)]
    sol = bolt_tensions(bolts, 300.0, cells, 50e3, 60e6, 0.0)
    ref = elastic_tensions([BoltRow(150, 2, 300.0), BoltRow(-150, 2, 300.0)], -200, 200,
                           300, 50e3, 60e6)
    assert sol.tensions[0] == pytest.approx(ref.tensions[0], rel=2e-3)
    assert sol.tensions[2] == pytest.approx(ref.tensions[1], rel=2e-2)
    assert sol.compression == pytest.approx(ref.compression, rel=2e-3)


def test_pure_tension_and_pure_compression():
    bolts = [(0, 100), (0, -100)]
    cells = [(0.0, 0.0, 1e4)]
    assert bolt_tensions(bolts, 300.0, cells, 80e3, 0, 0).tensions == (40e3, 40e3)
    assert bolt_tensions(bolts, 300.0, cells, -80e3, 0, 0).tensions == (0.0, 0.0)


def test_section_properties_manual_table_1_12():
    s = tube_section(HSSShape(name="HSS6x6x3/8", kind=HSSKind.SQUARE, d=6 * IN,
                              t=0.349 * IN, grade=G.name, materials={G.name: G}))
    assert s.A == pytest.approx(7.58 * IN ** 2, rel=0.005)
    assert s.Iy == pytest.approx(39.5 * IN ** 4, rel=0.01)
    assert s.Sy == pytest.approx(13.2 * IN ** 3, rel=0.01)
    assert s.Zy == pytest.approx(15.8 * IN ** 3, rel=0.01)
    assert s.C == pytest.approx(22.1 * IN ** 3, rel=0.01)
    r = tube_section(HSSShape(name="HSS6.625x0.375", kind=HSSKind.ROUND, d=6.625 * IN,
                              t=0.349 * IN, grade=G.name, materials={G.name: G}))
    assert r.A == pytest.approx(6.88 * IN ** 2, rel=0.005)


def test_section_interaction_uses_h3_6_with_torsion():
    s = tube_section(HSSShape(name="HSS6x6x3/8", kind=HSSKind.SQUARE, d=6 * IN,
                              t=0.349 * IN, grade=G.name, materials={G.name: G}))
    plain = section_interaction(s, 100 * KIP, 0, 0, 0, 0, 0, Method.LRFD)
    assert plain.demand == pytest.approx(100 / (0.9 * 50 * 7.58), rel=0.01)
    twisted = section_interaction(s, 100 * KIP, 0, 0, 0.5 * 0.9 * 0.6 * 50 * KSI * s.C,
                                  0, 0, Method.LRFD)
    assert twisted.demand == pytest.approx(100 / (0.9 * 50 * 7.58) + 0.25, rel=0.01)
