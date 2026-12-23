# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Tests of embedded plates with a shear tab or double angle near an edge.

Smithaniuk (2022), M.Sc. thesis, University of Alberta: plate 250 x 250 x 16 mm, four 16 mm
studs at 150 mm with h_ef = 150 mm, front row 150 mm from the edge, block 400 mm thick, load
toward the edge 65 mm away from the plate; uncracked concrete, f'c 40.6 MPa, studs 506 MPa.
Loads and dimensions only (Tables 5.1 to 6.1).
"""

import pytest

from openconex.connections.embedded_plate.check import (
    ConcreteMember,
    MemberKind,
    check_anchorage,
)
from openconex.connections.embedded_plate.plate import (
    Attachment,
    EmbeddedPlate,
    HeadedStud,
    stud_grid,
)
from openconex.kernel.anchors import Edges

PLATE = EmbeddedPlate(250, 250, 15.9, 300, 450,
                      HeadedStud(15.88, 142.0, 31.75, 7.9, Fu=506, Fy=419),
                      stud_grid(2, 2, 150, 150))
BLOCK = ConcreteMember(MemberKind.WALL, 40.6, 400, Edges(bottom=225), cracked=False,
                       corner_reinforcement=True)
PHI = {"anchor.steel_tension": 0.75, "anchor.pullout": 0.70,
       "anchor.concrete_breakout_tension": 0.70, "anchor.steel_shear": 0.65,
       "anchor.pryout": 0.70, "embedded_plate.breakout_shear_edge": 0.70}
TENSION = tuple(PHI)[:3]
PEAK = {"ST-250": 277.2, "ST-215": 278.0, "DA-215": 276.2, "ST-175": 286.8, "PR-20M": 276.1,
        "PR-UR": 254.1}
"""Peak loads [kN] of the six tests that ended in concrete breakout."""


def nominal_strength():
    """Shear that takes the interaction of §17.8 to its limit without φ, and the ratios."""
    lo, hi = 1e3, 1e6
    while hi - lo > 1:
        V = (lo + hi) / 2
        found = {r.id: r.ratio for r in check_anchorage(PLATE, BLOCK, Attachment(16, 250), V,
                                                        0.0, V * 65)}
        q = {k: found[k] * phi for k, phi in PHI.items()}
        t = max(q[k] for k in TENSION)
        v = max(r for k, r in q.items() if k not in TENSION)
        lo, hi = (lo, V) if (t + v) / 1.2 > 1 else (V, hi)
    return lo, q


def test_breakout_near_an_edge():
    """The nominal strengths of ACI 318 are 5 % fractiles: every test is above, by a similar
    amount, and the predicted mode is the one seen."""
    assert PLATE.hef == pytest.approx(150, abs=0.1)
    V, q = nominal_strength()
    assert max(q, key=lambda k: q[k]) == "embedded_plate.breakout_shear_edge"
    ratios = {k: p * 1e3 / V for k, p in PEAK.items()}
    assert all(1.45 < r < 1.75 for r in ratios.values()), ratios
    assert min(ratios, key=lambda k: ratios[k]) == "PR-UR"  # the one without edge bars
