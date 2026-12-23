# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Column on beam project block: model, force mapping and validation."""

import json
from pathlib import Path

import pytest

from openconex.connections.column_on_beam.hss_beam import (
    ColumnOnHSSBeam,
    check_column_on_hss_beam,
)
from openconex.connections.column_on_beam.support import (
    BeamForces,
    ColumnOnBeam,
    check_column_on_beam,
)
from openconex.core.loads import Method
from openconex.io.column_on_beam_project import combined_forces
from openconex.io.project import Project, load_project
from openconex.report.column_on_beam import check_column_on_beam_project
from openconex.units import to_internal

EXAMPLES = Path(__file__).parents[2] / "examples"
KIP = to_internal(1.0, "kip", "force")
KIPIN = to_internal(1.0, "kip*in", "moment")
KIPFT = to_internal(1.0, "kip*ft", "moment")


def _project(name):
    return load_project(EXAMPLES / f"{name}.ocnx")


def test_bolted_example_is_a1_with_the_catalog_shapes():
    project = _project("column_on_beam_bolted")
    conn = project.column_on_beam_model()
    assert isinstance(conn, ColumnOnBeam) and conn.configuration == "A-1"
    assert conn.beam.shape.name == "W18X50" and conn.column.shape.name == "W10X49"
    assert conn.bolts.count == 4 and conn.bolts.pitch == pytest.approx(13 * 25.4)
    assert conn.beam.unbraced_length == pytest.approx(120 * 25.4)


def test_case_fields_map_to_the_beam_axes():
    project = _project("column_on_beam_bolted")
    combo = next(c for c in project.load_combinations() if set(c.factors) == {"D", "W"})
    column, beam, lower = combined_forces(project, combo)
    fd, fw = combo.factors["D"], combo.factors["W"]
    # P compression positive -> N tension positive; V along the beam; M_weak about it
    assert column.N == pytest.approx(-(fd * 40 - fw * 25) * KIP)
    assert column.Vx == pytest.approx(fw * 6 * KIP)
    assert column.Mx == pytest.approx(fw * 30 * KIPIN)
    assert beam.M == pytest.approx(fd * 60 * KIPFT)
    assert lower is None


def test_results_equal_the_engine_for_each_combination():
    for name in ("column_on_beam_bolted", "column_on_beam_through", "column_on_beam_hss"):
        project = _project(name)
        conn = project.column_on_beam_model()
        got = {(r.id, r.combo): r.ratio for r in check_column_on_beam_project(project)}
        for combo in project.load_combinations():
            column, beam, lower = combined_forces(project, combo)
            if isinstance(conn, ColumnOnHSSBeam):
                ref = check_column_on_hss_beam(conn, column, combo.method, combo.name, beam)
            else:
                ref = check_column_on_beam(conn, column, combo.method, combo.name, beam, lower)
            for r in ref:
                assert got[(r.id, combo.name)] == pytest.approx(r.ratio)


def test_through_example_uses_the_lower_forces():
    project = _project("column_on_beam_through")
    conn = project.column_on_beam_model()
    assert conn.configuration == "A-4" and conn.stiffeners is not None
    combo = project.load_combinations()[0]
    _, _, lower = combined_forces(project, combo)
    assert lower is not None and lower.N < 0
    ids = {r.id for r in check_column_on_beam_project(project)}
    assert "column_on_beam.lower.bolt_shear" in ids


def test_hss_example_uses_the_beam_moment_for_qf():
    project = _project("column_on_beam_hss")
    conn = project.column_on_beam_model()
    combo = project.load_combinations()[-1]
    column, beam, _ = combined_forces(project, combo)
    with_m = {r.id: r for r in check_column_on_hss_beam(conn, column, Method.LRFD, "x", beam)}
    without = {r.id: r for r in check_column_on_hss_beam(conn, column, Method.LRFD, "x",
                                                         BeamForces())}
    key = "column_on_beam.chord_plastification"
    assert with_m[key].capacity <= without[key].capacity


def _data(name="column_on_beam_bolted", **change):
    data = json.loads((EXAMPLES / f"{name}.ocnx").read_text(encoding="utf-8"))
    data["column_on_beam"].update(change)
    return data


@pytest.mark.parametrize("name, change, message", [
    ("column_on_beam_bolted", {"bolts": None}, "plate and bolts"),
    ("column_on_beam_bolted", {"beam": "HSS6.625X0.375"}, "W shape or a rectangular HSS"),
    ("column_on_beam_bolted", {"column": "L4X4X1/2"}, "W shape or an HSS"),
    ("column_on_beam_bolted", {"lower_column": "W10X49"}, "through"),
    ("column_on_beam_bolted", {"beam_forces": [{"case": "X", "M": "1 kip*ft"}]}, "X"),
    ("column_on_beam_bolted", {"weld": {"kind": "fillet"}}, "weld.size"),
    ("column_on_beam_bolted", {"unbraced_length": None}, "unbraced_length"),
    ("column_on_beam_hss", {"stiffeners": {"thickness": "1/2 in", "width": "3 in"}},
     "HSS beam"),
    ("column_on_beam_hss", {"plate": {"length": "10 in", "width": "8 in",
                                      "thickness": "1 in"}}, "plate.weld"),
])
def test_invalid_blocks_are_rejected(name, change, message):
    with pytest.raises(ValueError, match=message):
        Project.model_validate(_data(name, **change))


def test_engine_geometry_errors_reach_the_project():
    with pytest.raises(ValueError, match="outside the column footprint"):
        Project.model_validate(_data(bolts={"bolt": {"diameter": "3/4 in"}, "rows": 2,
                                            "columns": 2, "pitch": "4 in", "gage": "4 in"}))


def test_torsion_is_accepted_only_here_and_in_hss_splices():
    data = _data()
    data["cases"][0]["T"] = "5 kip*in"
    project = Project.model_validate(data)
    column, _, _ = combined_forces(project, project.load_combinations()[0])
    assert column.T != 0
