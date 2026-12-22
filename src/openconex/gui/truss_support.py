# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Editor window for truss support projects (truss bolted to an HSS or W column).

Quantities are typed as in the project file, text with its unit (``3/4 in``,
``40 kN``); a bare number uses the unit system of the project. The members of the
truss and the forces of their ends (by load case) are edited in two tables; the
load cases give the column force at the joint.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openconex.core.loads import LoadType
from openconex.core.shapes import ShapeDatabaseError, aisc_shapes
from openconex.gui.connection_window import ConnectionWindow
from openconex.gui.hss_splice import fields_for
from openconex.gui.start_data import TRUSS_SUPPORT_HSS, TRUSS_SUPPORT_W
from openconex.i18n import tr
from openconex.io.project import Project
from openconex.io.truss_project import column_kind
from openconex.units import Kind

__all__ = ["TrussSupportWindow"]

L, T, F, A, M = Kind.LENGTH, Kind.THICKNESS, Kind.FORCE, Kind.AREA, Kind.MOMENT
PLATE_FIELDS = (
    ("width", "Ancho (a través de las placas)", "L"),
    ("thickness", "Espesor", "T"),
    ("top", "Centroide de los pernos al borde superior", "L"),
    ("bottom", "Centroide de los pernos al borde inferior", "L"))
STIFFENER_FIELDS = (
    ("thickness", "Espesor", "T"),
    ("plate_leg", "Largo de soldadura en la placa de columna", "L"),
    ("wall_leg", "Largo de soldadura en la pared de la HSS", "L"),
    ("weld", "Filete", "T"))
ROLES = ("top_chord", "bottom_chord", "diagonal", "vertical")
# (key, header, kind or None for text)
MEMBER_COLUMNS: tuple[tuple[str, str, Kind | None], ...] = (
    ("name", "Nombre", None), ("role", "Función", None), ("angle", "θ (°)", None),
    ("z", "z", L), ("x", "x", L), ("section", "Sección", None), ("area", "Área", A),
    ("grade", "Material", None), ("weld", "Filete", T), ("weld_length", "Largo de soldadura", L),
    ("weld_modulus", "Módulo de la soldadura", A), ("U", "U", None))
FORCE_COLUMNS: tuple[tuple[str, str, Kind | None], ...] = (
    ("case", "Caso", None), ("member", "Barra", None), ("N", "N", F), ("V", "V", F),
    ("V_out", "V fuera del plano", F), ("T", "T", M), ("M", "M", M),
    ("M_out", "M fuera del plano", M))
CASE_COLUMNS = (("P", "P", F), ("M", "M", M))


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _column_combo() -> QComboBox:
    combo = QComboBox()
    combo.setEditable(True)
    try:
        shapes = aisc_shapes()
        combo.addItems([label for label in shapes.labels("HSS")
                        if not shapes.get(label).properties.get("OD")])
        combo.addItems(shapes.labels("W"))
    except ShapeDatabaseError:
        pass
    return combo


class TrussSupportWindow(ConnectionWindow):
    """Editor, calculation and outputs of one truss support project."""

    family_key = "truss_support"
    template = TRUSS_SUPPORT_HSS
    noun = "apoyo de armadura"
    start_message = "Edite el apoyo de armadura y pulse Calcular (F5)."
    _session_key = "truss_support"

    # -- construction ------------------------------------------------------------------
    def _new_actions(self):
        return [("Nuevo apoyo en columna HSS", self.new_project, "Ctrl+N", "menu.file.new"),
                ("Nuevo apoyo en columna W", lambda: self.new_project(TRUSS_SUPPORT_W), "",
                 "menu.file.new")]

    def _table(self, layout: QVBoxLayout, title: str, columns, blank) -> QTableWidget:
        group = QGroupBox(title)
        box = QVBoxLayout(group)
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels([header for _, header, _ in columns])
        box.addWidget(table)
        buttons = QHBoxLayout()
        for label, slot in (("Agregar", blank),
                            ("Quitar", lambda: table.removeRow(table.currentRow()))):
            button = QPushButton(label)
            button.clicked.connect(lambda _checked=False, s=slot: s())
            buttons.addWidget(button)
        box.addLayout(buttons)
        layout.addWidget(group)
        return table

    def _build_body(self) -> None:
        form_widget = QWidget()
        self._form = form_widget
        layout = QVBoxLayout(form_widget)

        info, _ = self._build_info_group()
        layout.addWidget(info)

        general = QGroupBox("Apoyo")
        form = QFormLayout(general)
        self.column = _column_combo()
        self.column.currentTextChanged.connect(self._update_visible)
        form.addRow("Columna (HSS rectangular o W)", self.column)
        self.column_grade = self._line(form, "Material de la columna (vacío: A500 Gr. C o A992)")
        self.near_end = QCheckBox("La columna W termina en la junta (§J10)")
        form.addRow(self.near_end)
        self.grade = self._line(form, "Material de las placas y atiezadores")
        self.electrode = self._line(form, "Electrodo")
        self.process = QComboBox()
        self.process.addItems(["SMAW", "FCAW", "GMAW", "SAW"])
        form.addRow("Proceso de las soldaduras acampanadas", self.process)
        self.bolt = self._line(form, "Diámetro de perno")
        self.bolt_grade = self._line(form, "Material de los pernos")
        self.rows = QSpinBox()
        self.rows.setRange(2, 30)
        form.addRow("Filas de pernos", self.rows)
        self.columns = QSpinBox()
        self.columns.setRange(1, 6)
        form.addRow("Columnas de pernos", self.columns)
        self.pitch = self._line(form, "Separación entre filas")
        self.gage = self._line(form, "Gramil entre columnas")
        self.truss_c = self._line(form, "Pernos a la línea de apoyo en la placa de armadura")
        self.column_c = self._line(
            form, "Pernos a la pared de la HSS (W: a la cara del alma; vacío: g/2 − tw/2)")
        self.corner_weld = self._line(form, "Largo de cada soldadura de esquina (HSS)")
        self.slip = QCheckBox("Unión de deslizamiento crítico (§J3.9)")
        form.addRow(self.slip)
        self.deformation = QCheckBox("Deformación del agujero considerada (§J3.10)")
        form.addRow(self.deformation)
        self._general = form
        layout.addWidget(general)

        self.column_plate_group = QGroupBox("Placa de columna (soldada a la HSS)")
        self._column_plate = fields_for(self.column_plate_group, PLATE_FIELDS)
        layout.addWidget(self.column_plate_group)
        truss_plate = QGroupBox("Placa de armadura")
        self._truss_plate = fields_for(truss_plate, PLATE_FIELDS)
        layout.addWidget(truss_plate)
        self.stiffener_group = QGroupBox("Atiezadores entre las filas de pernos (HSS)")
        self.stiffener_group.setCheckable(True)
        self._stiffener = fields_for(self.stiffener_group, STIFFENER_FIELDS)
        layout.addWidget(self.stiffener_group)

        self.members = self._table(
            layout, "Barras (θ desde la horizontal hacia la armadura; z del punto de trabajo)",
            MEMBER_COLUMNS, lambda: self._add_member({}))
        self.forces = self._table(
            layout, "Fuerzas de los extremos de las barras por caso (N de tracción positiva)",
            FORCE_COLUMNS, lambda: self._add_force({}))
        layout.addWidget(self._build_cases_group(
            "Casos de carga: fuerzas de la columna en la junta (P de compresión positiva)",
            ["Nombre", "Tipo", *(label for _, label, _ in CASE_COLUMNS)],
            lambda: self._add_case("", "D", {})))
        self._end_form(layout)
        self._build_results(form_widget)

    def _unit_fields(self):
        """Every quantity field of the form with its magnitude."""
        for edit in (self.bolt, self.pitch, self.gage, self.truss_c, self.column_c,
                     self.corner_weld):
            yield edit, L
        for block in (self._column_plate, self._truss_plate, self._stiffener):
            yield from block.quantities()
        for table, columns in ((self.members, MEMBER_COLUMNS), (self.forces, FORCE_COLUMNS)):
            for row in range(table.rowCount()):
                for col, (_, _, kind) in enumerate(columns):
                    if kind is not None:
                        yield table.item(row, col), kind
        for row in range(self.cases.rowCount()):
            for col, (_, _, kind) in enumerate(CASE_COLUMNS, start=2):
                yield self.cases.item(row, col), kind

    def _add_member(self, values: dict[str, Any]) -> None:
        row = self.members.rowCount()
        self.members.insertRow(row)
        for col, (key, _, _) in enumerate(MEMBER_COLUMNS):
            if key == "role":
                combo = QComboBox()
                for role in ROLES:
                    combo.addItem(tr(f"truss.role.{role}", "es"), role)
                combo.setCurrentIndex(max(combo.findData(values.get("role", "diagonal")), 0))
                combo.currentIndexChanged.connect(self._mark_modified)
                self.members.setCellWidget(row, col, combo)
            else:
                self.members.setItem(row, col, QTableWidgetItem(_text(values.get(key))))

    def _add_force(self, values: dict[str, Any]) -> None:
        row = self.forces.rowCount()
        self.forces.insertRow(row)
        for col, (key, _, _) in enumerate(FORCE_COLUMNS):
            value = values.get(key)
            self.forces.setItem(row, col, QTableWidgetItem(
                "" if value in (None, 0, 0.0) else str(value)))

    def _add_case(self, name: str, kind: str, values: dict[str, str]) -> None:
        row = self.cases.rowCount()
        self.cases.insertRow(row)
        self.cases.setItem(row, 0, QTableWidgetItem(name))
        combo = QComboBox()
        combo.addItems([t.value for t in LoadType])
        combo.setCurrentText(kind)
        combo.currentIndexChanged.connect(self._mark_modified)
        self.cases.setCellWidget(row, 1, combo)
        for col, (key, _, _) in enumerate(CASE_COLUMNS, start=2):
            self.cases.setItem(row, col, QTableWidgetItem(values.get(key, "")))

    # -- form <-> project ----------------------------------------------------------------
    def _is_hss(self) -> bool:
        try:
            return column_kind(self.column.currentText().strip().upper()) == "hss"
        except (LookupError, ValueError):
            return True

    def _update_visible(self) -> None:
        hss = self._is_hss()
        self.column_plate_group.setVisible(hss)
        self.stiffener_group.setVisible(hss)
        self._general.setRowVisible(self.near_end, not hss)
        self._general.setRowVisible(self.corner_weld, hss)
        self._general.setRowVisible(self.process, hss)

    def _fill(self, project: Project) -> None:
        self._fill_info(project)
        sp = project.truss_support
        self.column.blockSignals(True)
        self.column.setCurrentText(sp.column)
        self.column.blockSignals(False)
        self.column_grade.setText(sp.column_grade or "")
        self.near_end.setChecked(sp.near_end)
        self.grade.setText(sp.grade)
        self.electrode.setText(sp.electrode)
        self.process.setCurrentText(sp.process)
        self.bolt.setText(_text(sp.bolt.diameter))
        self.bolt_grade.setText(sp.bolt.grade)
        self.rows.setValue(sp.rows)
        self.columns.setValue(sp.columns)
        self.pitch.setText(_text(sp.pitch))
        self.gage.setText(_text(sp.gage))
        self.truss_c.setText(_text(sp.truss_c))
        self.column_c.setText(_text(sp.column_c))
        self.corner_weld.setText(_text(sp.corner_weld_length))
        self.slip.setChecked(sp.slip_critical)
        self.deformation.setChecked(sp.deformation_considered)
        default_plate = TRUSS_SUPPORT_HSS["truss_support"]["column_plate"]
        self._column_plate.fill(sp.column_plate.model_dump(mode="json") if sp.column_plate
                                else dict(default_plate))
        self._truss_plate.fill(sp.truss_plate.model_dump(mode="json"))
        self.stiffener_group.setChecked(sp.stiffener is not None)
        self._stiffener.fill(sp.stiffener.model_dump(mode="json") if sp.stiffener else
                             dict(TRUSS_SUPPORT_HSS["truss_support"]["stiffener"]))
        self.members.setRowCount(0)
        for m in sp.members:
            self._add_member(m.model_dump(mode="json", exclude_defaults=True) |
                             {"role": m.role, "angle": m.angle})
        self.forces.setRowCount(0)
        for f in sp.member_forces:
            self._add_force(f.model_dump(mode="json"))
        self.cases.setRowCount(0)
        for case in project.cases:
            values = {key: _text(getattr(case, key)) for key, _, _ in CASE_COLUMNS
                      if getattr(case, key) not in (0, 0.0)}
            self._add_case(case.name, case.type.value, values)
        self._update_visible()
        self._update_title()

    @staticmethod
    def _cell(table: QTableWidget, row: int, col: int) -> str:
        return (table.item(row, col) or QTableWidgetItem("")).text().strip()

    def project_from_form(self) -> Project:
        hss = self._is_hss()
        current = self.project.truss_support
        bolt = current.bolt.model_dump(mode="json") if current is not None else {}
        bolt["diameter"] = self.bolt.text().strip()
        bolt["grade"] = self.bolt_grade.text().strip() or "ASTM F3125 Gr. A325"
        sp: dict[str, Any] = {
            "column": self.column.currentText().strip().upper(),
            "grade": self.grade.text().strip() or "ASTM A572 Gr. 50",
            "electrode": self.electrode.text().strip() or "E70XX",
            "bolt": bolt, "rows": self.rows.value(), "columns": self.columns.value(),
            "pitch": self.pitch.text().strip(), "gage": self.gage.text().strip(),
            "truss_c": self.truss_c.text().strip(),
            "truss_plate": self._truss_plate.read(),
            "slip_critical": self.slip.isChecked(),
            "deformation_considered": self.deformation.isChecked()}
        if self.column_grade.text().strip():
            sp["column_grade"] = self.column_grade.text().strip()
        if self.column_c.text().strip():
            sp["column_c"] = self.column_c.text().strip()
        if hss:
            sp["process"] = self.process.currentText()
            sp["column_plate"] = self._column_plate.read()
            if self.corner_weld.text().strip():
                sp["corner_weld_length"] = self.corner_weld.text().strip()
            if self.stiffener_group.isChecked():
                sp["stiffener"] = self._stiffener.read()
        else:
            sp["near_end"] = self.near_end.isChecked()
        members = []
        for row in range(self.members.rowCount()):
            member: dict[str, Any] = {}
            for col, (key, _, _) in enumerate(MEMBER_COLUMNS):
                if key == "role":
                    member[key] = self.members.cellWidget(row, col).currentData()
                elif text := self._cell(self.members, row, col):
                    member[key] = float(text) if key in ("angle", "U") else text
            if member.get("name"):
                members.append(member)
        sp["members"] = members
        forces = []
        for row in range(self.forces.rowCount()):
            force = {key: text for col, (key, _, _) in enumerate(FORCE_COLUMNS)
                     if (text := self._cell(self.forces, row, col))}
            if force.get("case") and force.get("member"):
                forces.append(force)
        sp["member_forces"] = forces
        cases = []
        for row in range(self.cases.rowCount()):
            name = self._cell(self.cases, row, 0)
            if not name:
                continue
            case = {"name": name, "type": self.cases.cellWidget(row, 1).currentText()}
            for col, (key, _, _) in enumerate(CASE_COLUMNS, start=2):
                if text := self._cell(self.cases, row, col):
                    case[key] = text
            cases.append(case)
        return self._validated(self._project_data(truss_support=sp, cases=cases))
