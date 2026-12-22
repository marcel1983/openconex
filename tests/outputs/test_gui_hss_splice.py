# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""HSS splice window: the examples survive the form, calculate and export."""

import os
from pathlib import Path

import pytest
from pydantic import BaseModel

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from openconex.connections.splice.hss import HSSSpliceKind
from openconex.gui.hss_splice import HSSSpliceWindow
from openconex.io.hss_splice_project import KIND_BLOCK
from openconex.io.project import load_project

EXAMPLES = Path(__file__).parents[2] / "examples"
NAMES = ["hss_splice_round_flange", "hss_splice_four_sides", "hss_splice_through_plate",
         "hss_splice_side_plates"]


def _same(a, b):
    if isinstance(a, BaseModel) and isinstance(b, BaseModel):
        return all(_same(getattr(a, f), getattr(b, f)) for f in type(a).model_fields)
    return a == b or str(a) == str(b)


@pytest.mark.parametrize("name", NAMES)
def test_examples_survive_the_form(qtbot, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = HSSSpliceWindow(load_project(path), path)
    qtbot.addWidget(window)
    saved = window.project_from_form()
    original = load_project(path)
    for field in type(original.hss_splice).model_fields:
        assert _same(getattr(saved.hss_splice, field),
                     getattr(original.hss_splice, field)), field
    assert [c.T for c in saved.cases] == [c.T for c in original.cases]


@pytest.mark.parametrize("name", NAMES)
def test_examples_calculate_and_export(qtbot, tmp_path, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = HSSSpliceWindow(load_project(path), path)
    qtbot.addWidget(window)
    assert window.calculate() and window.report.ok
    assert window.export("dxf", ".dxf", tmp_path / name).exists()


def test_only_the_group_of_the_configuration_is_shown(qtbot):
    window = HSSSpliceWindow()
    qtbot.addWidget(window)
    window.show()
    for kind in HSSSpliceKind:
        window.kind.setCurrentIndex(window.kind.findData(kind.value))
        shown = {name for name, group in (("flange", window.flange_group),
                                          ("groove", window.groove_group),
                                          ("butt", window.butt_group),
                                          ("through", window.through_group),
                                          ("side", window.side_group))
                 if group.isVisible()}
        assert shown == {KIND_BLOCK[kind]}


def test_groove_from_the_form(qtbot):
    window = HSSSpliceWindow()
    qtbot.addWidget(window)
    window.kind.setCurrentIndex(window.kind.findData("groove"))
    project = window.project_from_form()
    assert project.hss_splice.groove.weld == "cjp"
    assert project.hss_splice.flange is None
