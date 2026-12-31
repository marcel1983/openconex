# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""The shear and moment windows keep every field of the project when they save it."""

import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from openconex.gui.moment import MomentWindow
from openconex.gui.shear import ShearWindow
from openconex.io.project import Project, load_project

EXAMPLES = Path(__file__).parents[2] / "examples"
WINDOWS = {"shear_connection": ShearWindow, "moment_connection": MomentWindow}


@pytest.fixture
def app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _examples(prefix: str) -> list[Path]:
    return sorted(EXAMPLES.glob(f"{prefix}_*.ocnx"))


@pytest.mark.parametrize("path", _examples("shear") + _examples("moment"),
                         ids=lambda p: p.stem)
def test_examples_survive_the_form(app, path):
    original = load_project(path)
    key = "shear_connection" if original.shear_connection is not None else "moment_connection"
    window = WINDOWS[key](load_project(path), path)
    _assert_same(getattr(window.project_from_form(), key), getattr(original, key))


def _assert_same(saved, original) -> None:
    """Every field equal; a number may come back as its text (``0.66`` and ``"0.66"``)."""
    for name in type(original).model_fields:
        a, b = getattr(saved, name), getattr(original, name)
        assert a == b or str(a) == str(b), (name, a, b)


def _edited(name: str, block: str, changes: dict) -> Project:
    data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    for key, value in changes.items():
        target = data[block]
        *path, last = key.split(".")
        for part in path:
            target = target[part]
        target[last] = value
    return Project.model_validate(data)


def test_shear_grades_and_offset(app):
    project = _edited("shear_double_angle_coped.ocnx", "shear_connection",
                      {"beam_grade": "ASTM A572 Gr. 50", "support_grade": "ASTM A572 Gr. 50",
                       "offset": "3 in"})
    window = ShearWindow(project)
    assert window.beam_grade.text() == "ASTM A572 Gr. 50"
    assert window._fields["offset"].isVisible() or not window.isVisible()
    assert window.project_from_form().shear_connection == project.shear_connection


def test_moment_grades_deformation_and_web_bolt(app):
    project = _edited("moment_bolted_flange_plate.ocnx", "moment_connection",
                      {"beam_grade": "ASTM A572 Gr. 50", "column_grade": "ASTM A572 Gr. 50",
                       "deformation_considered": False, "underrun": "1/8 in",
                       "web.bolt.threads": "X", "web.bolt.hole": "SSL"})
    window = MomentWindow(project)
    assert not window.deformation.isChecked()
    assert window.project_from_form().moment_connection == project.moment_connection


def test_moment_column_end_distance(app):
    project = _edited("moment_seismic_bueep.ocnx", "moment_connection",
                      {"column_end_distance": "19.5 in"})
    window = MomentWindow(project)
    assert window.end_distance.text() == "19.5 in"
    assert window.project_from_form().moment_connection == project.moment_connection


def test_moment_end_plate_stiffener_welds(app):
    project = _edited("moment_end_plate_extended.ocnx", "moment_connection",
                      {"end_plate.stiffener_length": "6 in",
                       "end_plate.stiffener_plate_weld": "1/4 in",
                       "end_plate.stiffener_flange_weld": "1/4 in"})
    window = MomentWindow(project)
    assert window._ep["stiffener_length"].text() == "6 in"
    assert window.project_from_form().moment_connection == project.moment_connection


def test_stiffened_seat_with_bolted_angles(app):
    data = json.loads((EXAMPLES / "shear_seated_ii_a_12a.ocnx").read_text(encoding="utf-8"))
    data["shear_connection"] = {
        "type": "stiffened_seat", "stiffener": "angles", "beam": "W16X50",
        "support": "W14X90", "support_element": "web", "width": "4 in", "length": "14 in",
        "thickness": "1/2 in", "rows": 4, "spacing": "3 in", "lev": "1 3/4 in",
        "vertical_leg": "3 1/2 in", "gage": "2 in", "beam_bolts": "2 1/2 in"}
    project = Project.model_validate(data)
    window = ShearWindow(project)
    assert window._angles()
    assert "weld" not in window._shown(project.shear_connection.type)
    _assert_same(window.project_from_form().shear_connection, project.shear_connection)
    window._fields["stiffener"].setCurrentIndex(window._fields["stiffener"].findData("plate"))
    window._fields["weld"].setText("5/16 in")
    sc = window.project_from_form().shear_connection
    assert sc.stiffener == "plate" and sc.weld == "5/16 in"
