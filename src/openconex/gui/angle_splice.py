# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Editor window for angle splice projects (single angle L or double angle 2L).

Quantities are typed as in the project file, text with its unit (``3/4 in``,
``40 kip``); a bare number uses the unit system of the project.
"""

from __future__ import annotations

import copy

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openconex.connections.splice.angle import AngleSpliceKind
from openconex.core.loads import LoadType
from openconex.core.shapes import ShapeDatabaseError, aisc_shapes
from openconex.gui.connection_window import ConnectionWindow
from openconex.gui.start_data import ANGLE_SPLICE_2L, ANGLE_SPLICE_L
from openconex.i18n import tr
from openconex.io.project import Project
from openconex.kernel.bolts import SlipClass
from openconex.units import Kind

__all__ = ["AngleSpliceWindow"]

K = AngleSpliceKind
LEG_FIELDS = (("spacing", "Separación s entre pernos"),
              ("gage", "Gramil g desde el talón a la 1.ª línea"),
              ("gage2", "Gramil entre líneas (dos o más líneas)"),
              ("lev_member", "Extremo del angular al primer perno"),
              ("lev_plate", "Último perno al extremo de la placa"),
              ("width", "Ancho de la cubreplaca"),
              ("thickness", "Espesor de la cubreplaca"),
              ("edge", "Borde de la placa a la 1.ª línea (vacío: centrada)"))
PLATE_FIELDS = ("width", "thickness", "edge")
"""Rows that the nested configurations (splice angle) do not use."""
CASE_COLUMNS = (("P", "P"), ("V", "V"), ("M", "M"), ("V_weak", "V débil"),
                ("M_weak", "M débil"))
BOTH = (K.BOTH_LEGS, K.NESTED, K.DOUBLE_PLATES, K.DOUBLE_NESTED)
"""Configurations that bolt both legs."""


def _text(value) -> str:
    return "" if value is None else str(value)


def _angle_combo() -> QComboBox:
    combo = QComboBox()
    combo.setEditable(True)
    try:
        combo.addItems(aisc_shapes().labels("L"))
    except ShapeDatabaseError:
        pass
    return combo


class AngleSpliceWindow(ConnectionWindow):
    """Editor, calculation and outputs of one angle splice project."""

    family_key = "angle_splice"
    template = ANGLE_SPLICE_L
    noun = "empalme de angulares"
    start_message = "Edite el empalme de angulares y pulse Calcular (F5)."
    _session_key = "angle_splice"

    # -- construction ------------------------------------------------------------------
    def _new_actions(self):
        return [("Nuevo empalme de angular", self.new_project, "Ctrl+N", "menu.file.new"),
                ("Nuevo empalme de doble angular",
                 lambda: self.new_project(ANGLE_SPLICE_2L), "", "menu.file.new")]

    def _spin(self, form: QFormLayout, label: str, low: int, top: int) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(low, top)
        form.addRow(label, spin)
        return spin

    def _leg_group(self, title: str) -> tuple[QGroupBox, dict]:
        group = QGroupBox(title)
        group.setCheckable(True)
        form = QFormLayout(group)
        fields: dict = {"form": form,
                        "diameter": self._line(form, "Diámetro de perno"),
                        "grade": self._line(form, "Material de los pernos"),
                        "rows": self._spin(form, "Pernos por línea a cada lado", 1, 20),
                        "lines": self._spin(form, "Líneas de gramil", 1, 3)}
        fields.update({key: self._line(form, label) for key, label in LEG_FIELDS})
        return group, fields

    def _build_body(self) -> None:
        form_widget = QWidget()
        self._form = form_widget
        layout = QVBoxLayout(form_widget)

        info, _ = self._build_info_group()
        layout.addWidget(info)

        members = QGroupBox("Empalme")
        form = QFormLayout(members)
        self.kind = QComboBox()
        for kind in K:
            self.kind.addItem(tr(f"angle_splice.kind.{kind.value}", "es"), kind.value)
        self.kind.currentIndexChanged.connect(self._update_visible)
        form.addRow("Configuración", self.kind)
        self.member_a = _angle_combo()
        form.addRow("Tramo A (un angular)", self.member_a)
        self.member_b = _angle_combo()
        self.member_b.insertItem(0, "")
        form.addRow("Tramo B (vacío: igual que A)", self.member_b)
        self.member_grade = self._line(form, "Material de los angulares")
        self.grade = self._line(form, "Material de las cubreplacas y ángulos de empalme")
        self.splice_angle = _angle_combo()
        form.addRow("Ángulo de empalme", self.splice_angle)
        self.back_gap = self._line(form, "Separación entre dorsos de los angulares (2L)")
        self.joint_gap = self._line(form, "Separación entre extremos")
        self.developed = QCheckBox("Rellenos extendidos y desarrollados (§J5.2)")
        form.addRow(self.developed)
        self.deformation = QCheckBox("Deformación del agujero considerada (§J3.10)")
        form.addRow(self.deformation)
        self.slip = QCheckBox("Unión de deslizamiento crítico (§J3.9)")
        form.addRow(self.slip)
        self.slip.toggled.connect(self._update_visible)
        self.slip_class = QComboBox()
        for item in SlipClass:
            self.slip_class.addItem(f"Clase {item.value} (μ = {item.mu:.2f})", item.value)
        form.addRow("Superficie", self.slip_class)
        layout.addWidget(members)

        self.v_group, self._v = self._leg_group("Ala vertical (ala de los dorsos en 2L)")
        layout.addWidget(self.v_group)
        self.h_group, self._h = self._leg_group("Ala horizontal")
        layout.addWidget(self.h_group)
        self.v_group.toggled.connect(self._update_visible)
        self.h_group.toggled.connect(self._update_visible)

        layout.addWidget(self._build_cases_group(
            "Casos de carga en el empalme (P de compresión positiva; tracción negativa)",
            ["Nombre", "Tipo", *(label for _, label in CASE_COLUMNS)],
            lambda: self._add_case("", "D", {})))
        self._end_form(layout)
        self._build_results(form_widget)

    def _unit_fields(self):
        """Every quantity field of the form with its magnitude."""
        for fields in (self._v, self._h):
            yield fields["diameter"], Kind.LENGTH
            for key, _ in LEG_FIELDS:
                yield fields[key], Kind.THICKNESS if key == "thickness" else Kind.LENGTH
        for edit in (self.back_gap, self.joint_gap):
            yield edit, Kind.LENGTH
        kinds = {"P": Kind.FORCE, "V": Kind.FORCE, "M": Kind.MOMENT, "V_weak": Kind.FORCE,
                 "M_weak": Kind.MOMENT}
        for row in range(self.cases.rowCount()):
            for col, (key, _) in enumerate(CASE_COLUMNS, start=2):
                yield self.cases.item(row, col), kinds[key]

    def _add_case(self, name: str, kind: str, values: dict[str, str]) -> None:
        row = self.cases.rowCount()
        self.cases.insertRow(row)
        self.cases.setItem(row, 0, QTableWidgetItem(name))
        combo = QComboBox()
        combo.addItems([t.value for t in LoadType])
        combo.setCurrentText(kind)
        combo.currentIndexChanged.connect(self._mark_modified)
        self.cases.setCellWidget(row, 1, combo)
        for col, (key, _) in enumerate(CASE_COLUMNS, start=2):
            self.cases.setItem(row, col, QTableWidgetItem(values.get(key, "")))

    # -- form <-> project ----------------------------------------------------------------
    def _kind(self) -> AngleSpliceKind:
        return K(self.kind.currentData() or K.BOTH_LEGS.value)

    def _update_visible(self) -> None:
        k = self._kind()
        self.splice_angle.setVisible(k.nested)
        form = self.splice_angle.parentWidget().layout()
        if isinstance(form, QFormLayout):
            form.setRowVisible(self.splice_angle, k.nested)
            form.setRowVisible(self.back_gap, k.double)
            form.setRowVisible(self.slip_class, self.slip.isChecked())
        for group in (self.v_group, self.h_group):
            group.blockSignals(True)
        # a group that becomes checkable comes back checked: set the states afterwards
        v_on = self.v_group.isChecked() or not self.v_group.isCheckable()
        h_on = self.h_group.isChecked() or not self.h_group.isCheckable()
        self.v_group.setCheckable(k is K.ONE_LEG)
        self.h_group.setCheckable(k in (K.ONE_LEG, K.DOUBLE_CENTRAL))
        if k is K.ONE_LEG:
            self.v_group.setChecked(v_on and not h_on)
            self.h_group.setChecked(h_on or not v_on)
        elif k is K.DOUBLE_CENTRAL:
            self.h_group.setChecked(h_on)
        for group in (self.v_group, self.h_group):
            group.blockSignals(False)
        for fields in (self._v, self._h):
            for key in PLATE_FIELDS:
                fields["form"].setRowVisible(fields[key], not k.nested)
        self.developed.setVisible(k.nested or k is K.DOUBLE_CENTRAL)

    def _fill_leg(self, fields: dict, leg, default: dict) -> None:
        data = leg.model_dump() if leg is not None else copy.deepcopy(default)
        bolt = data.get("bolt", {})
        fields["diameter"].setText(_text(bolt.get("diameter", "3/4 in")))
        fields["grade"].setText(bolt.get("grade", "ASTM F3125 Gr. A325"))
        fields["rows"].setValue(int(data.get("rows", 3)))
        fields["lines"].setValue(int(data.get("lines", 1)))
        for key, _ in LEG_FIELDS:
            fields[key].setText(_text(data.get(key)))

    def _fill(self, project: Project) -> None:
        self._fill_info(project)
        sp = project.angle_splice
        self.kind.blockSignals(True)
        self.kind.setCurrentIndex(max(self.kind.findData(sp.kind.value), 0))
        self.kind.blockSignals(False)
        self.member_a.setCurrentText(sp.member_a)
        self.member_b.setCurrentText(sp.member_b or "")
        self.member_grade.setText(sp.member_grade)
        self.grade.setText(sp.grade)
        self.splice_angle.setCurrentText(sp.splice_angle or "L4X4X3/8")
        self.back_gap.setText(_text(sp.back_gap))
        self.joint_gap.setText(_text(sp.joint_gap))
        self.developed.setChecked(sp.filler_developed)
        self.deformation.setChecked(sp.deformation_considered)
        self.slip.setChecked(sp.slip_critical)
        self.slip_class.setCurrentIndex(max(self.slip_class.findData(sp.slip_class.value), 0))
        default = ANGLE_SPLICE_L["angle_splice"]["v"]
        for group, fields, leg in ((self.v_group, self._v, sp.v), (self.h_group, self._h,
                                                                    sp.h)):
            group.blockSignals(True)
            group.setCheckable(True)
            group.setChecked(leg is not None)
            group.blockSignals(False)
            self._fill_leg(fields, leg, default)
        self.cases.setRowCount(0)
        for case in project.cases:
            values = {key: _text(getattr(case, key)) for key, _ in CASE_COLUMNS
                      if getattr(case, key) not in (0, 0.0)}
            self._add_case(case.name, case.type.value, values)
        self._update_visible()
        self._update_title()

    @staticmethod
    def _leg_data(fields: dict) -> dict:
        leg: dict = {"bolt": {"diameter": fields["diameter"].text().strip(),
                              "grade": fields["grade"].text().strip()
                              or "ASTM F3125 Gr. A325"},
                     "rows": fields["rows"].value(), "lines": fields["lines"].value()}
        leg.update({key: fields[key].text().strip() for key, _ in LEG_FIELDS
                    if fields[key].text().strip()})
        return leg

    def project_from_form(self) -> Project:
        k = self._kind()
        splice: dict = {"kind": k.value,
                        "member_a": self.member_a.currentText().strip().upper(),
                        "member_grade": self.member_grade.text().strip() or "ASTM A36",
                        "grade": self.grade.text().strip() or "ASTM A572 Gr. 50",
                        "filler_developed": self.developed.isChecked(),
                        "deformation_considered": self.deformation.isChecked(),
                        "slip_critical": self.slip.isChecked(),
                        "slip_class": self.slip_class.currentData()}
        member_b = self.member_b.currentText().strip().upper()
        if member_b:
            splice["member_b"] = member_b
        if k.nested:
            splice["splice_angle"] = self.splice_angle.currentText().strip().upper()
        if k.double and self.back_gap.text().strip():
            splice["back_gap"] = self.back_gap.text().strip()
        if self.joint_gap.text().strip():
            splice["joint_gap"] = self.joint_gap.text().strip()
        for name, group, fields in (("v", self.v_group, self._v), ("h", self.h_group,
                                                                    self._h)):
            if not group.isCheckable() or group.isChecked():
                leg = self._leg_data(fields)
                if k.nested:
                    for key in PLATE_FIELDS:
                        leg.pop(key, None)
                splice[name] = leg
        cases = []
        for row in range(self.cases.rowCount()):
            name = (self.cases.item(row, 0) or QTableWidgetItem("")).text().strip()
            if not name:
                continue
            case = {"name": name, "type": self.cases.cellWidget(row, 1).currentText()}
            for col, (key, _) in enumerate(CASE_COLUMNS, start=2):
                text = (self.cases.item(row, col) or QTableWidgetItem("")).text().strip()
                if text:
                    case[key] = text
            cases.append(case)
        return self._validated(self._project_data(angle_splice=splice, cases=cases))
