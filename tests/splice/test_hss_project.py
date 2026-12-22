# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``hss_splice`` project block: model, load axes, torsion and validation."""

import json
from pathlib import Path

import pytest

from openconex.core.loads import Forces
from openconex.core.model import HSSKind
from openconex.io.hss_splice_project import catalog_tube, hss_forces
from openconex.io.project import Project, load_project
from openconex.report.hss_splice import check_hss_splice_project
from openconex.units import Kind, to_internal

EXAMPLES = Path(__file__).parents[2] / "examples"
ROUND = EXAMPLES / "hss_splice_round_flange.ocnx"
KIP = to_internal(1.0, "kip", Kind.FORCE)


def test_catalog_tube_kind():
    assert catalog_tube("HSS6.625X0.375") is HSSKind.ROUND
    assert catalog_tube("HSS8X4X1/4") is HSSKind.RECTANGULAR
    with pytest.raises(ValueError):
        catalog_tube("W12X26")


def test_load_case_axes():
    f = hss_forces(Forces(P=10.0, V2=2.0, V3=3.0, M3=4.0, M2=5.0, T=6.0))
    assert (f.N, f.Vz, f.Vy, f.My, f.Mz, f.T) == (-10.0, 2.0, 3.0, 4.0, 5.0, 6.0)


def test_round_flange_example_follows_dg24_ex73():
    """150 kip LRFD on six 7/8 in. bolts: n ≥ 5.58 (DG24 Example 7.3)."""
    project = load_project(ROUND)
    model = project.hss_splice_model()
    assert model.tube_a.kind is HSSKind.ROUND and model.flange.count == 6
    results = {r.id.removeprefix("hss_splice."): r
               for r in check_hss_splice_project(project) if r.applicable}
    bolts = results["bolts_tension"]
    assert bolts.ratio == pytest.approx(5.58 / 6, rel=0.01)
    assert all(r.status.value != "NG" for r in results.values())


def _data():
    return json.loads(ROUND.read_text(encoding="utf-8"))


@pytest.mark.parametrize("change, message", [
    (lambda s: s.pop("flange"), "flange"),
    (lambda s: s.update(groove={"weld": "cjp"}), "no groove"),
    (lambda s: s.update(tube_a="W12X26"), "not an AISC HSS"),
    (lambda s: s.update(tube_a="HSS99X99"), "not an AISC HSS"),
    (lambda s: s.update(kind="flange_two_sides"), "rectangular"),
    (lambda s: s.update(grade="NOPE"), "unknown material"),
    (lambda s: s["flange"].update(thickness="0 in"), "must be positive"),
])
def test_invalid_blocks(change, message):
    data = _data()
    change(data["hss_splice"])
    with pytest.raises(ValueError, match=message):
        Project.model_validate(data)


def test_torsion_only_in_hss_splices():
    data = json.loads((EXAMPLES / "angle_splice_2l_chord.ocnx").read_text(encoding="utf-8"))
    data["cases"][0]["T"] = "1 kN*m"
    with pytest.raises(ValueError, match="torsion"):
        Project.model_validate(data)
    data = _data()
    data["cases"][0]["T"] = "2 kip*ft"
    project = Project.model_validate(data)
    assert project.case_forces()["D"].T == pytest.approx(to_internal(2, "kip*ft",
                                                                     Kind.MOMENT))
