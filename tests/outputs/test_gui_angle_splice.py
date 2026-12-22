# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Angle splice window: the examples survive the form, every configuration builds a
valid project and the examples calculate and export."""

import os
from pathlib import Path

import pytest
from pydantic import BaseModel

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from openconex.connections.splice.angle import AngleSpliceKind
from openconex.gui.angle_splice import AngleSpliceWindow
from openconex.io.project import load_project

EXAMPLES = Path(__file__).parents[2] / "examples"
NAMES = ["angle_splice_l_both_legs", "angle_splice_2l_chord"]


def _same(a, b):
    if isinstance(a, BaseModel) and isinstance(b, BaseModel):
        return all(_same(getattr(a, f), getattr(b, f)) for f in type(a).model_fields)
    return a == b or str(a) == str(b)


@pytest.mark.parametrize("name", NAMES)
def test_examples_survive_the_form(qtbot, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = AngleSpliceWindow(load_project(path), path)
    qtbot.addWidget(window)
    saved, original = window.project_from_form().angle_splice, load_project(path).angle_splice
    for field in type(original).model_fields:
        assert _same(getattr(saved, field), getattr(original, field)), field


@pytest.mark.parametrize("name", NAMES)
def test_examples_calculate_and_export(qtbot, tmp_path, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = AngleSpliceWindow(load_project(path), path)
    qtbot.addWidget(window)
    assert window.calculate() and window.report.ok
    assert window.export("dxf", ".dxf", tmp_path / name).exists()


@pytest.mark.parametrize("kind", list(AngleSpliceKind))
def test_every_configuration_builds_a_project(qtbot, kind):
    window = AngleSpliceWindow()
    qtbot.addWidget(window)
    window.back_gap.setText("1 in")
    window.kind.setCurrentIndex(window.kind.findData(kind.value))
    if kind is AngleSpliceKind.ONE_LEG:
        assert window.h_group.isChecked() != window.v_group.isChecked()
    project = window.project_from_form()
    sp = project.angle_splice
    assert sp.kind is kind
    assert (sp.splice_angle is not None) == kind.nested
    assert project.angle_splice_model().kind is kind
