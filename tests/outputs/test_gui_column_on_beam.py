# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Column on beam window: the examples survive the form, calculate and export."""

import os
from pathlib import Path

import pytest
from pydantic import BaseModel

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from openconex.gui.column_on_beam import ColumnOnBeamWindow
from openconex.gui.start_data import COLUMN_ON_BEAM_HSS, COLUMN_ON_BEAM_WELDED
from openconex.io.project import Project, load_project

EXAMPLES = Path(__file__).parents[2] / "examples"
NAMES = ["column_on_beam_bolted", "column_on_beam_through", "column_on_beam_hss"]


def _same(a, b):
    if isinstance(a, BaseModel) and isinstance(b, BaseModel):
        return all(_same(getattr(a, f), getattr(b, f)) for f in type(a).model_fields)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b, strict=True))
    return a == b or str(a) == str(b)


@pytest.mark.parametrize("name", NAMES)
def test_examples_survive_the_form(qtbot, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = ColumnOnBeamWindow(load_project(path), path)
    qtbot.addWidget(window)
    saved = window.project_from_form()
    original = load_project(path)
    for field in type(original.column_on_beam).model_fields:
        assert _same(getattr(saved.column_on_beam, field),
                     getattr(original.column_on_beam, field)), field
    keys = ("name", "P", "V", "V_weak", "M", "M_weak", "T")
    assert [[str(getattr(c, k)) for k in keys] for c in saved.cases] == \
        [[str(getattr(c, k)) for k in keys] for c in original.cases]


@pytest.mark.parametrize("name", NAMES)
def test_examples_calculate_and_export(qtbot, tmp_path, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = ColumnOnBeamWindow(load_project(path), path)
    qtbot.addWidget(window)
    assert window.calculate() and window.report.ok
    assert window.export("dxf", ".dxf", tmp_path / name).exists()


def test_hss_beam_hides_the_w_groups(qtbot):
    window = ColumnOnBeamWindow(Project.model_validate(COLUMN_ON_BEAM_HSS))
    qtbot.addWidget(window)
    window.show()
    assert not window.bolt_group.isVisible()
    assert not window.stiffener_group.isVisible()
    assert not window.through_group.isVisible()
    window.beam.setCurrentText("W18X50")
    assert window.stiffener_group.isVisible()


def test_welded_column_without_plate(qtbot):
    window = ColumnOnBeamWindow(Project.model_validate(COLUMN_ON_BEAM_WELDED))
    qtbot.addWidget(window)
    project = window.project_from_form()
    assert project.column_on_beam.plate is None and project.column_on_beam.bolts is None
    assert project.column_on_beam_model().configuration == "A-3"
