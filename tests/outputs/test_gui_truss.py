# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss support window: the examples survive the form, calculate and export."""

import os
from pathlib import Path

import pytest
from pydantic import BaseModel

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from openconex.gui.start_data import TRUSS_SUPPORT_W
from openconex.gui.truss_support import TrussSupportWindow
from openconex.io.project import Project, load_project

EXAMPLES = Path(__file__).parents[2] / "examples"
NAMES = ["truss_support_hss", "truss_support_w"]


def _same(a, b):
    if isinstance(a, BaseModel) and isinstance(b, BaseModel):
        return all(_same(getattr(a, f), getattr(b, f)) for f in type(a).model_fields)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return a == b or str(a) == str(b)


@pytest.mark.parametrize("name", NAMES)
def test_examples_survive_the_form(qtbot, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = TrussSupportWindow(load_project(path), path)
    qtbot.addWidget(window)
    saved = window.project_from_form()
    original = load_project(path)
    for field in type(original.truss_support).model_fields:
        assert _same(getattr(saved.truss_support, field),
                     getattr(original.truss_support, field)), field
    assert [(c.name, c.P, c.M) for c in saved.cases] == \
        [(c.name, c.P, c.M) for c in original.cases]


@pytest.mark.parametrize("name", NAMES)
def test_examples_calculate_and_export(qtbot, tmp_path, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = TrussSupportWindow(load_project(path), path)
    qtbot.addWidget(window)
    assert window.calculate() and window.report.ok
    assert window.export("dxf", ".dxf", tmp_path / name).exists()


def test_w_column_hides_the_hss_groups(qtbot):
    window = TrussSupportWindow(Project.model_validate(TRUSS_SUPPORT_W))
    qtbot.addWidget(window)
    window.show()
    assert not window.column_plate_group.isVisible()
    assert not window.stiffener_group.isVisible()
    project = window.project_from_form()
    assert project.truss_support.column_plate is None
    window.column.setCurrentText("HSS12X12X1/2")
    assert window.column_plate_group.isVisible()
