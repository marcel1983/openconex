# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``angle_splice`` project block: model, load axes and validation."""

import copy
import json
from pathlib import Path

import pytest

from openconex.core.loads import Forces
from openconex.io.angle_splice_project import angle_forces, catalog_angle
from openconex.io.project import Project, load_project
from openconex.report.angle_splice import check_angle_splice_project
from openconex.units import Kind, to_internal

EXAMPLES = Path(__file__).parents[2] / "examples"
CHORD = EXAMPLES / "angle_splice_2l_chord.ocnx"


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def test_catalog_angle_puts_the_first_leg_vertical():
    v, h, t, kdes, area = catalog_angle("L6X4X1/2")
    assert (v, h, t) == pytest.approx((inch(6), inch(4), inch(1 / 2)))
    assert kdes > t and area > 0
    with pytest.raises(ValueError):
        catalog_angle("W12X26")


def test_load_case_axes():
    f = angle_forces(Forces(P=10.0, V2=2.0, V3=3.0, M3=4.0, M2=5.0))
    assert (f.N, f.Vz, f.Vy, f.My, f.Mz) == (-10.0, 2.0, 3.0, 4.0, 5.0)


def test_chord_example_is_the_validated_splice():
    project = load_project(CHORD)
    s = project.angle_splice_model()
    assert s.member_a.name == "L6X6X3/8" and s.member_b is not s.member_a
    assert s.back_gap == pytest.approx(inch(3))
    assert s.h.lines == 2 and s.h.gage2 == pytest.approx(65)
    results = check_angle_splice_project(project)
    assert all(r.status.value != "NG" for r in results if r.applicable)
    assert any(r.id.endswith("gap_fit") for r in results)


def _data():
    return json.loads(CHORD.read_text(encoding="utf-8"))


@pytest.mark.parametrize("change, message", [
    (lambda a: a.pop("back_gap"), "back_gap"),
    (lambda a: a.pop("h"), "h"),
    (lambda a: a.update(kind="nested"), "splice_angle"),
    (lambda a: a.update(member_a="W12X26"), "not an AISC single angle"),
    (lambda a: a.update(grade="NOPE"), "unknown material"),
    (lambda a: a["v"].update(spacing="0 mm"), "must be positive"),
    (lambda a: a["h"].pop("gage2"), "gage2"),
])
def test_invalid_blocks(change, message):
    data = _data()
    change(data["angle_splice"])
    with pytest.raises(ValueError, match=message):
        Project.model_validate(data)


def test_one_leg_takes_exactly_one_leg():
    data = _data()
    data["angle_splice"]["kind"] = "one_leg"
    with pytest.raises(ValueError, match="one of them"):
        Project.model_validate(copy.deepcopy(data))
    data["angle_splice"].pop("v")
    assert Project.model_validate(data).angle_splice_model().v is None
