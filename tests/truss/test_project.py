# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss support project block: same results as the engine model of the tests."""

import json
from pathlib import Path

import pytest

from openconex.connections.truss.support import check_truss_support
from openconex.core.loads import Method
from openconex.io.project import Project, load_project
from openconex.io.truss_project import combined_member_forces
from openconex.report.truss_support import check_truss_support_project

from .test_support import GRAVITY, UPLIFT, support, w_support

EXAMPLES = Path(__file__).parents[2] / "examples"


def _results(project):
    return {(r.id, r.combo): r for r in check_truss_support_project(project)}


def test_hss_example_matches_the_engine_model():
    project = load_project(EXAMPLES / "truss_support_hss.ocnx")
    conn = project.truss_model()
    ref = support(wall_leg=250.0, t=conn.column.t)
    assert conn.bolts.rows == ref.bolts.rows and conn.column_panel.c == pytest.approx(147.6)
    assert conn.column_panel.stiffener_spacing == pytest.approx(ref.column_panel.stiffener_spacing)
    got = _results(project)
    for combo, (forces, column) in (("Gravedad", GRAVITY), ("Succión", UPLIFT)):
        members, col = combined_member_forces(
            project, next(c for c in project.load_combinations() if c.name == combo))
        assert col.P == pytest.approx(column.P)
        for name, f in forces.items():
            assert members[name].N == pytest.approx(f.N)
        for r in check_truss_support(conn, forces, column, Method.LRFD, combo):
            # the tests round the materials (Fy 345 for 50 ksi) and the sizes (7.94 mm)
            assert got[(r.id, combo)].ratio == pytest.approx(r.ratio, rel=5e-3)


def test_w_example_matches_the_engine_model():
    project = load_project(EXAMPLES / "truss_support_w.ocnx")
    conn = project.truss_model()
    ref = w_support()
    assert conn.column_panel.c == pytest.approx(ref.column_panel.c, rel=1e-3)
    got = _results(project)
    for r in check_truss_support(ref, *GRAVITY, Method.LRFD, "Gravedad"):
        assert got[(r.id, "Gravedad")].ratio == pytest.approx(r.ratio, rel=5e-3)


def _data(**change):
    data = json.loads((EXAMPLES / "truss_support_hss.ocnx").read_text(encoding="utf-8"))
    data["truss_support"].update(change)
    return data


@pytest.mark.parametrize("change, message", [
    ({"column_plate": None}, "column_plate"),
    ({"column": "W14X132"}, "column_plate"),
    ({"column": "HSS6.625X0.375"}, "rectangular"),
    ({"member_forces": [{"case": "X", "member": "top", "N": "1 kN"}]}, "X"),
    ({"member_forces": [{"case": "G", "member": "nope", "N": "1 kN"}]}, "nope"),
])
def test_invalid_blocks_are_rejected(change, message):
    with pytest.raises(ValueError, match=message):
        Project.model_validate(_data(**change))


def test_shear_in_the_cases_is_rejected():
    data = _data()
    data["cases"][0]["V"] = "10 kN"
    with pytest.raises(ValueError, match="V"):
        Project.model_validate(data)
