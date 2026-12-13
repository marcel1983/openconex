# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded splices in the splice window: every joint survives the form and calculates."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from openconex.gui.splice import SpliceWindow
from openconex.io.project import load_project

EXAMPLES = Path(__file__).parents[2] / "examples"
WELDED = ["splice_beam_welded_cjp", "splice_beam_welded_plates", "splice_column_pjp",
          "splice_column_shop_welded", "splice_column_butt_plate"]


@pytest.mark.parametrize("name", [*WELDED, "splice_beam_bolted", "splice_column_fillers"])
def test_examples_survive_the_form(qtbot, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = SpliceWindow(load_project(path), path)
    qtbot.addWidget(window)
    saved, original = window.project_from_form().splice, load_project(path).splice
    for field in type(original).model_fields:
        a, b = getattr(saved, field), getattr(original, field)
        assert a == b or str(a) == str(b), (field, a, b)


@pytest.mark.parametrize("name", WELDED)
def test_welded_examples_calculate(qtbot, tmp_path, name):
    path = EXAMPLES / f"{name}.ocnx"
    window = SpliceWindow(load_project(path), path)
    qtbot.addWidget(window)
    assert window.calculate() and window.report.ok
    assert window.export("dxf", ".dxf", tmp_path / name).exists()


def test_groups_follow_the_joint(qtbot):
    window = SpliceWindow()
    qtbot.addWidget(window)
    assert [window.joint.itemData(i) for i in range(window.joint.count())] == \
        ["bolted", "cjp", "plates"]
    window.joint.setCurrentIndex(window.joint.findData("cjp"))
    assert window.hole_group.isVisibleTo(window) and not window.flange_group.isVisibleTo(window)
    assert not window.web_group.isVisibleTo(window)
    window.type.setCurrentIndex(window.type.findData("column"))
    assert [window.joint.itemData(i) for i in range(window.joint.count())] == \
        ["bolted", "pjp", "cjp", "shop_welded", "butt_plate"]
    assert window.joint.currentData() == "cjp"
    window.joint.setCurrentIndex(window.joint.findData("butt_plate"))
    assert window.butt_group.isVisibleTo(window) and not window.hole_group.isVisibleTo(window)


def test_switch_bolted_beam_to_cjp(qtbot):
    window = SpliceWindow()
    qtbot.addWidget(window)
    window.joint.setCurrentIndex(window.joint.findData("cjp"))
    window._hole["length"].setText("1.5 in")
    window._hole["height"].setText("3/4 in")
    sp = window.project_from_form().splice
    assert sp.joint.value == "cjp" and sp.flange is None and sp.web is None
    assert window.calculate()
