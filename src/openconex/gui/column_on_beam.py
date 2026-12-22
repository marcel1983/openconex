# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Editor window for column on beam projects (W beam A-1 to A-4, HSS beam B-1).

Quantities are typed as in the project file, text with its unit (``3/4 in``,
``40 kip``); a bare number uses the unit system of the project. The groups of the
bolts, the stiffeners and the column below are shown only on a W beam.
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
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openconex.core.loads import LoadType
from openconex.core.shapes import ShapeDatabaseError, aisc_shapes
from openconex.gui.connection_window import ConnectionWindow
from openconex.gui.hss_splice import fields_for
from openconex.gui.start_data import COLUMN_ON_BEAM_BOLTED, COLUMN_ON_BEAM_HSS
from openconex.io.column_on_beam_project import beam_kind
from openconex.io.project import Project
from openconex.units import Kind

__all__ = ["ColumnOnBeamWindow"]

L, F, M = Kind.LENGTH, Kind.FORCE, Kind.MOMENT
PLATE_FIELDS = (
    ("length", "Largo (a lo largo de la viga)", "L"),
    ("width", "Ancho (a través de la viga)", "L"),
    ("thickness", "Espesor", "T"),
    ("weld", "Filete de la placa al tubo (viga HSS)", "T"))
BOLT_FIELDS = (
    ("rows", "Filas de pernos (a lo largo de la viga)", "int:1:10"),
    ("columns", "Columnas de pernos (a través de la viga)", "int:2:6"),
    ("pitch", "Separación entre filas", "L"),
    ("gage", "Gramil entre columnas", "L"),
    ("slip_critical", "Unión de deslizamiento crítico (§J3.9)", "bool"))
STIFFENER_FIELDS = (
    ("thickness", "Espesor", "T"),
    ("width", "Ancho de cada atiezador desde el alma", "L"),
    ("pairs", "Pares (2: bajo cada cara de la columna; 1: bajo su eje)", "choice:2|1"),
    ("clip", "Recorte de la esquina", "L"),
    ("weld", "Filete al alma (vacío: no se verifica)", "T"),
    ("full_depth", "De altura completa", "bool"))
BEAM_FIELDS = (
    ("end_distance", "Eje de la columna al extremo de la viga (vacío: en el tramo)", "L"),
    ("flanges_braced_at_load", "Alas arriostradas lateralmente en la columna (§J10.4)",
     "bool"),
    ("unbraced_length", "Largo no arriostrado l de las alas (§J10.4)", "L"),
    ("loaded_flange_restrained", "Ala cargada restringida al giro (Ec. J10-6)", "bool"),
    ("torsion_span", "Distancia entre restricciones torsionales de la viga", "L"),
    ("torsion_position", "De una restricción torsional a la columna (vacío: al centro)",
     "L"))
BEAM_FORCE_COLUMNS: tuple[tuple[str, str, Kind | None], ...] = (
    ("case", "Caso", None), ("M", "M de la viga", M), ("N", "N de la viga (HSS)", F))
LOWER_COLUMNS: tuple[tuple[str, str, Kind | None], ...] = (
    ("case", "Caso", None), ("P", "P", F), ("V", "V", F), ("V_weak", "V débil", F),
    ("M", "M", M), ("M_weak", "M débil", M), ("T", "T", M))
CASE_COLUMNS = (("P", "P", F), ("V", "V", F), ("V_weak", "V débil", F), ("M", "M", M),
                ("M_weak", "M débil", M), ("T", "T", M))


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _combo(kinds: tuple[str, ...], rectangular_only: bool) -> QComboBox:
    combo = QComboBox()
    combo.setEditable(True)
    try:
        shapes = aisc_shapes()
        for kind in kinds:
            labels = shapes.labels(kind)
            if kind == "HSS" and rectangular_only:
                labels = [x for x in labels if not shapes.get(x).properties.get("OD")]
            combo.addItems(labels)
    except ShapeDatabaseError:
        pass
    return combo


class ColumnOnBeamWindow(ConnectionWindow):
    """Editor, calculation and outputs of one column on beam project."""

    family_key = "column_on_beam"
    template = COLUMN_ON_BEAM_BOLTED
    noun = "columna sobre viga"
    start_message = "Edite la columna sobre viga y pulse Calcular (F5)."
    _session_key = "column_on_beam"

    # -- construction ------------------------------------------------------------------
    def _new_actions(self):
        return [("Nueva columna sobre viga W", self.new_project, "Ctrl+N", "menu.file.new"),
                ("Nueva columna sobre viga HSS",
                 lambda: self.new_project(COLUMN_ON_BEAM_HSS), "", "menu.file.new")]

    def _table(self, layout: QVBoxLayout, title: str, columns, blank) -> tuple[QGroupBox,
                                                                              QTableWidget]:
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
        return group, table

    def _build_body(self) -> None:
        form_widget = QWidget()
        self._form = form_widget
        layout = QVBoxLayout(form_widget)

        info, _ = self._build_info_group()
        layout.addWidget(info)

        general = QGroupBox("Columna y viga")
        form = QFormLayout(general)
        self.beam = _combo(("W", "HSS"), rectangular_only=True)
        self.beam.currentTextChanged.connect(self._update_visible)
        form.addRow("Viga (W o HSS rectangular)", self.beam)
        self.beam_grade = self._line(form, "Material de la viga (vacío: A992 o A500 Gr. C)")
        self.column = _combo(("W", "HSS"), rectangular_only=False)
        form.addRow("Columna (W o HSS)", self.column)
        self.column_grade = self._line(form, "Material de la columna (vacío: A992 o A500 Gr. C)")
        self.turned = QCheckBox("Columna girada 90° (d a través de la viga)")
        form.addRow(self.turned)
        self.eccentricity = self._line(form, "Excentricidad del eje de la columna (viga W)")
        self.milled = QCheckBox("Extremo de la columna fresado (§J1.4)")
        form.addRow(self.milled)
        self.grade = self._line(form, "Material de las placas y atiezadores")
        self.electrode = self._line(form, "Electrodo")
        self.weld_kind = QComboBox()
        self.weld_kind.addItem("Filete", "fillet")
        self.weld_kind.addItem("Penetración completa (CJP)", "cjp")
        form.addRow("Soldadura de la columna", self.weld_kind)
        self.weld_size = self._line(form, "Filete de la columna")
        self.deformation = QCheckBox("Deformación del agujero considerada (§J3.10)")
        form.addRow(self.deformation)
        self._general = form
        layout.addWidget(general)

        self.plate_group = QGroupBox("Placa (base apernada en viga W; de apoyo en viga HSS)")
        self.plate_group.setCheckable(True)
        self.plate_group.toggled.connect(self._update_visible)
        self._plate = fields_for(self.plate_group, PLATE_FIELDS)
        layout.addWidget(self.plate_group)
        self.bolt_group = QGroupBox("Pernos a través de la placa y el ala")
        self._bolts = fields_for(self.bolt_group, BOLT_FIELDS)
        self.bolt_diameter, self.bolt_grade = self._line_pair(self._bolts.form)
        layout.addWidget(self.bolt_group)
        self.stiffener_group = QGroupBox("Atiezadores de apoyo en el alma (viga W)")
        self.stiffener_group.setCheckable(True)
        self._stiffeners = fields_for(self.stiffener_group, STIFFENER_FIELDS)
        layout.addWidget(self.stiffener_group)
        self.through_group = QGroupBox("Columna inferior (A-4, misma placa y pernos)")
        self.through_group.setCheckable(True)
        self.through_group.toggled.connect(self._update_visible)
        through_form = QFormLayout(self.through_group)
        self.lower_column = _combo(("W", "HSS"), rectangular_only=False)
        self.lower_column.insertItem(0, "")
        through_form.addRow("Columna inferior (vacío: igual que la superior)",
                            self.lower_column)
        layout.addWidget(self.through_group)
        self.beam_group = QGroupBox("Viga en la columna")
        self._beam = fields_for(self.beam_group, BEAM_FIELDS)
        layout.addWidget(self.beam_group)

        _, self.beam_forces = self._table(
            layout, "Fuerzas de la viga en la columna por caso", BEAM_FORCE_COLUMNS,
            lambda: self._add_row(self.beam_forces, BEAM_FORCE_COLUMNS, {}))
        self.lower_group, self.lower_forces = self._table(
            layout, "Fuerzas de la columna inferior por caso (P de compresión positiva)",
            LOWER_COLUMNS, lambda: self._add_row(self.lower_forces, LOWER_COLUMNS, {}))
        layout.addWidget(self._build_cases_group(
            "Casos de carga: extremo de la columna en ejes de la viga (P de compresión "
            "positiva; V a lo largo de la viga, V débil a través)",
            ["Nombre", "Tipo", *(label for _, label, _ in CASE_COLUMNS)],
            lambda: self._add_case("", "D", {})))
        self._end_form(layout)
        self._build_results(form_widget)

    @staticmethod
    def _line_pair(form: QFormLayout):
        from PySide6.QtWidgets import QLineEdit
        diameter, grade = QLineEdit(), QLineEdit()
        form.insertRow(0, "Diámetro de perno", diameter)
        form.insertRow(1, "Material de los pernos", grade)
        return diameter, grade

    def _unit_fields(self):
        """Every quantity field of the form with its magnitude."""
        for edit in (self.eccentricity, self.bolt_diameter):
            yield edit, L
        yield self.weld_size, Kind.THICKNESS
        for block in (self._plate, self._bolts, self._stiffeners, self._beam):
            yield from block.quantities()
        for table, columns in ((self.beam_forces, BEAM_FORCE_COLUMNS),
                               (self.lower_forces, LOWER_COLUMNS)):
            for row in range(table.rowCount()):
                for col, (_, _, kind) in enumerate(columns):
                    if kind is not None:
                        yield table.item(row, col), kind
        for row in range(self.cases.rowCount()):
            for col, (_, _, kind) in enumerate(CASE_COLUMNS, start=2):
                yield self.cases.item(row, col), kind

    def _add_row(self, table: QTableWidget, columns, values: dict[str, Any]) -> None:
        row = table.rowCount()
        table.insertRow(row)
        for col, (key, _, _) in enumerate(columns):
            value = values.get(key)
            table.setItem(row, col, QTableWidgetItem(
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
    def _hss_beam(self) -> bool:
        try:
            return beam_kind(self.beam.currentText().strip().upper()) == "hss"
        except (LookupError, ValueError):
            return False

    def _update_visible(self) -> None:
        hss = self._hss_beam()
        w = not hss
        self.bolt_group.setVisible(w and self.plate_group.isChecked())
        self.stiffener_group.setVisible(w)
        self.through_group.setVisible(w)
        self.lower_group.setVisible(w and self.through_group.isChecked())
        self._general.setRowVisible(self.eccentricity, w)
        self._general.setRowVisible(self.deformation, w)
        self._plate.form.setRowVisible(self._plate.widgets["weld"][0], hss)
        for key, (widget, _) in self._beam.widgets.items():
            self._beam.form.setRowVisible(widget, w or key == "end_distance")

    def _fill(self, project: Project) -> None:
        self._fill_info(project)
        sp = project.column_on_beam
        assert sp is not None
        self.beam.blockSignals(True)
        self.beam.setCurrentText(sp.beam)
        self.beam.blockSignals(False)
        self.beam_grade.setText(sp.beam_grade or "")
        self.column.setCurrentText(sp.column)
        self.column_grade.setText(sp.column_grade or "")
        self.turned.setChecked(not sp.web_along_beam)
        self.eccentricity.setText("" if sp.eccentricity in (0, 0.0) else str(sp.eccentricity))
        self.milled.setChecked(sp.milled)
        self.grade.setText(sp.grade)
        self.electrode.setText(sp.electrode)
        self.weld_kind.setCurrentIndex(max(self.weld_kind.findData(sp.weld.kind), 0))
        self.weld_size.setText(_text(sp.weld.size))
        self.deformation.setChecked(sp.deformation_considered)
        template = COLUMN_ON_BEAM_BOLTED["column_on_beam"]
        self.plate_group.blockSignals(True)
        self.plate_group.setChecked(sp.plate is not None)
        self.plate_group.blockSignals(False)
        self._plate.fill(sp.plate.model_dump(mode="json") if sp.plate else
                         dict(template["plate"]))
        bolts = sp.bolts.model_dump(mode="json") if sp.bolts else dict(template["bolts"])
        self._bolts.fill(bolts)
        bolt = bolts.get("bolt") or {}
        self.bolt_diameter.setText(_text(bolt.get("diameter", "3/4 in")))
        self.bolt_grade.setText(bolt.get("grade", "ASTM F3125 Gr. A325"))
        self.stiffener_group.setChecked(sp.stiffeners is not None)
        self._stiffeners.fill(sp.stiffeners.model_dump(mode="json") if sp.stiffeners else
                              {"pairs": "2", "full_depth": True})
        self.through_group.blockSignals(True)
        self.through_group.setChecked(sp.through)
        self.through_group.blockSignals(False)
        self.lower_column.setCurrentText(sp.lower_column or "")
        self._beam.fill(sp.model_dump(mode="json", include={k for k, _, _ in BEAM_FIELDS}))
        for table, columns, rows in ((self.beam_forces, BEAM_FORCE_COLUMNS, sp.beam_forces),
                                     (self.lower_forces, LOWER_COLUMNS, sp.lower_forces)):
            table.setRowCount(0)
            for r in rows:
                self._add_row(table, columns, r.model_dump(mode="json"))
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

    def _rows(self, table: QTableWidget, columns) -> list[dict[str, str]]:
        out = []
        for row in range(table.rowCount()):
            data = {key: text for col, (key, _, _) in enumerate(columns)
                    if (text := self._cell(table, row, col))}
            if data.get("case"):
                out.append(data)
        return out

    def project_from_form(self) -> Project:
        hss = self._hss_beam()
        weld: dict[str, Any] = {"kind": self.weld_kind.currentData()}
        if self.weld_size.text().strip():
            weld["size"] = self.weld_size.text().strip()
        sp: dict[str, Any] = {
            "beam": self.beam.currentText().strip().upper(),
            "column": self.column.currentText().strip().upper(),
            "web_along_beam": not self.turned.isChecked(),
            "milled": self.milled.isChecked(),
            "grade": self.grade.text().strip() or "ASTM A572 Gr. 50",
            "electrode": self.electrode.text().strip() or "E70XX",
            "weld": weld}
        for key, edit in (("beam_grade", self.beam_grade),
                          ("column_grade", self.column_grade)):
            if edit.text().strip():
                sp[key] = edit.text().strip()
        beam = self._beam.read()
        sp["beam_forces"] = self._rows(self.beam_forces, BEAM_FORCE_COLUMNS)
        if self.plate_group.isChecked():
            plate = self._plate.read()
            if not hss:
                plate.pop("weld", None)
            sp["plate"] = plate
        if hss:
            if "end_distance" in beam:
                sp["end_distance"] = beam["end_distance"]
        else:
            sp.update(beam)
            sp["deformation_considered"] = self.deformation.isChecked()
            if self.eccentricity.text().strip():
                sp["eccentricity"] = self.eccentricity.text().strip()
            if self.plate_group.isChecked():
                current = self.project.column_on_beam
                bolt = (current.bolts.bolt.model_dump(mode="json")
                        if current is not None and current.bolts is not None else {})
                bolt["diameter"] = self.bolt_diameter.text().strip()
                bolt["grade"] = self.bolt_grade.text().strip() or "ASTM F3125 Gr. A325"
                sp["bolts"] = self._bolts.read() | {"bolt": bolt}
            if self.stiffener_group.isChecked():
                st = self._stiffeners.read()
                st["pairs"] = int(st["pairs"])
                sp["stiffeners"] = st
            if self.through_group.isChecked():
                sp["through"] = True
                if self.lower_column.currentText().strip():
                    sp["lower_column"] = self.lower_column.currentText().strip().upper()
                sp["lower_forces"] = self._rows(self.lower_forces, LOWER_COLUMNS)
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
        return self._validated(self._project_data(column_on_beam=sp, cases=cases))
