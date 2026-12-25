# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Editor window for HSS splice projects (round, rectangular and square tubes).

Quantities are typed as in the project file, text with its unit (``3/4 in``,
``40 kip``); a bare number uses the unit system of the project. Each block of the
project (``flange``, ``groove``, ``butt``, ``through``, ``side``) has its group, shown
for the configurations that take it.
"""

from __future__ import annotations

import copy
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLineEdit,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openconex.connections.splice.hss import HSSSpliceKind
from openconex.core.loads import LoadType
from openconex.core.shapes import ShapeDatabaseError, aisc_shapes
from openconex.gui.connection_window import ConnectionWindow
from openconex.gui.start_data import HSS_SPLICE_RECT, HSS_SPLICE_ROUND
from openconex.i18n import tr
from openconex.io.hss_splice_project import KIND_BLOCK
from openconex.io.project import Project
from openconex.kernel.bolts import SlipClass
from openconex.units import Kind

__all__ = ["HSSSpliceWindow", "fields_for"]

K = HSSSpliceKind
L, T, F = Kind.LENGTH, Kind.THICKNESS, Kind.FORCE

# (key, label, type): "L"/"T"/"F"/"A"/"M" quantity of that kind, "int:a:b" spin box, "bool"
# check box, "text" free text, "float:a:b" decimal, "choice:a|b" combo box.
STIFFENER_FIELDS = (
    ("thickness", "Espesor", "T"),
    ("plate_weld", "Filete a la placa (vacío: CJP)", "T"),
    ("member_weld", "Filete al tubo (vacío: CJP)", "T"),
    ("height", "Alto desde la cara del tubo (vacío: hasta el borde de la placa)", "L"),
    ("length", "Largo a lo largo del tubo (vacío: alto/tan 30°)", "L"),
    ("between", "Entre pernos consecutivos", "bool"),
    ("walls", "En línea con las paredes (rectangular)", "bool"),
    ("every", "Uno cada (separaciones entre pernos, brida circular)", "int:1:12"),
    ("count", "Cantidad por cara o total (placa intermedia)", "int:0:16"))
FLANGE_FIELDS = (
    ("count", "Pernos en el círculo (brida circular)", "int:0:32"),
    ("rows_y", "Pernos en cada línea z = ±(H/2 + b)", "int:0:12"),
    ("rows_z", "Pernos en cada línea y = ±(B/2 + b)", "int:0:12"),
    ("pitch_y", "Separación de los pernos a lo largo de y", "L"),
    ("pitch_z", "Separación de los pernos a lo largo de z", "L"),
    ("b", "Cara del tubo A a la línea de pernos b", "L"),
    ("width", "Ancho de la placa (diámetro si es circular)", "L"),
    ("depth", "Alto de la placa (rectangular)", "L"),
    ("thickness", "Espesor de la placa A", "T"),
    ("thickness_b", "Espesor de la placa B (vacío: igual que A)", "T"),
    ("weld", "Filete del tubo A", "T"),
    ("weld_b", "Filete del tubo B (vacío: igual que A)", "T"),
    ("slip_critical", "Unión de deslizamiento crítico (§J3.9)", "bool"),
    ("slip_class", "Superficie", "choice:" + "|".join(c.value for c in SlipClass)))
GROOVE_FIELDS = (
    ("weld", "Soldadura", "choice:cjp|pjp"),
    ("throat", "Garganta efectiva (PJP)", "T"),
    ("transition", "Transición de espesor achaflanada (AWS D1.1)", "bool"))
BUTT_FIELDS = (
    ("thickness", "Espesor", "T"),
    ("width", "Ancho (diámetro si es circular)", "L"),
    ("depth", "Alto (rectangular)", "L"),
    ("weld", "Filete del tubo A", "T"),
    ("weld_b", "Filete del tubo B (vacío: igual que A)", "T"))
THROUGH_FIELDS = (
    ("thickness", "Espesor de la placa", "T"),
    ("width", "Ancho de la placa", "L"),
    ("cross_width", "Ancho de la segunda placa en cruz (vacío: sin cruz)", "L"),
    ("weld", "Filete de las cuatro líneas en cada tubo", "T"),
    ("weld_length", "Largo de cada línea", "L"),
    ("gap", "Separación entre los extremos de los tubos", "L"),
    ("slot_clearance", "Holgura de la ranura", "L"))
SIDE_FIELDS = (
    ("gap", "Separación entre los extremos de los tubos", "L"),)
SIDE_PLATE_FIELDS = (
    ("thickness", "Espesor", "T"),
    ("width", "Ancho", "L"),
    ("rows", "Filas de pernos en cada tubo", "int:2:20"),
    ("spacing", "Separación entre filas", "L"),
    ("lev_member", "Extremo del tubo a la primera fila", "L"),
    ("lev_plate", "Última fila al extremo de la placa", "L"),
    ("lines", "Líneas de pernos a través de la cara", "int:1:6"),
    ("gage", "Gramil entre líneas", "L"))
BLIND_FIELDS = (
    ("name", "Nombre", "text"),
    ("shear", "Resistencia nominal a corte por plano (fabricante)", "F"),
    ("hole", "Diámetro del agujero", "L"),
    ("phi", "φ", "float:0.1:1"),
    ("omega", "Ω", "float:1:5"),
    ("min_spacing", "Separación mínima (vacío: §J3.4)", "L"),
    ("min_edge", "Distancia mínima al borde (vacío: §J3.5)", "L"))
QUANTITY_KINDS = {"L": L, "T": T, "F": F, "A": Kind.AREA, "M": Kind.MOMENT}
CASE_COLUMNS = (("P", "P", F), ("V", "V", F), ("M", "M", Kind.MOMENT),
                ("V_weak", "V débil", F), ("M_weak", "M débil", Kind.MOMENT),
                ("T", "T", Kind.MOMENT))


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _tube_combo() -> QComboBox:
    combo = QComboBox()
    combo.setEditable(True)
    try:
        combo.addItems(aisc_shapes().labels("HSS"))
    except ShapeDatabaseError:
        pass
    return combo


@dataclass
class _Fields:
    """Widgets of one block of the project, filled from and read into a dict."""

    form: QFormLayout
    widgets: dict[str, tuple[QWidget, str]]

    def fill(self, data: dict[str, Any]) -> None:
        for key, (widget, _) in self.widgets.items():
            value = data.get(key)
            if isinstance(widget, QCheckBox):
                widget.setChecked(bool(value))
            elif isinstance(widget, QSpinBox):
                widget.setValue(int(value or widget.minimum()))
            elif isinstance(widget, QDoubleSpinBox):
                widget.setValue(float(value) if value is not None else widget.value())
            elif isinstance(widget, QComboBox):
                widget.setCurrentText(_text(getattr(value, "value", value)) or
                                      widget.itemText(0))
            else:
                assert isinstance(widget, QLineEdit)
                widget.setText(_text(value))

    def read(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, (widget, _) in self.widgets.items():
            if isinstance(widget, QCheckBox):
                out[key] = widget.isChecked()
            elif isinstance(widget, QSpinBox):
                out[key] = widget.value()
            elif isinstance(widget, QDoubleSpinBox):
                out[key] = widget.value()
            elif isinstance(widget, QComboBox):
                out[key] = widget.currentText()
            elif widget.text().strip():
                out[key] = widget.text().strip()
        return out

    def quantities(self) -> Iterator[tuple[QLineEdit, Kind]]:
        for widget, kind in self.widgets.values():
            if isinstance(widget, QLineEdit) and kind in QUANTITY_KINDS:
                yield widget, QUANTITY_KINDS[kind]


def fields_for(group: QGroupBox, spec) -> _Fields:
    """Widgets of ``spec`` (key, label, type) in a form layout on ``group``."""
    form = QFormLayout(group)
    widgets: dict[str, tuple[QWidget, str]] = {}
    for key, label, kind in spec:
        widget: QWidget
        if kind == "bool":
            widget = QCheckBox(label)
            form.addRow(widget)
        else:
            if kind.startswith("int:"):
                _, low, top = kind.split(":")
                widget = QSpinBox()
                widget.setRange(int(low), int(top))
            elif kind.startswith("float:"):
                _, low, top = kind.split(":")
                widget = QDoubleSpinBox()
                widget.setDecimals(2)
                widget.setSingleStep(0.05)
                widget.setRange(float(low), float(top))
            elif kind.startswith("choice:"):
                widget = QComboBox()
                widget.addItems(kind.split(":", 1)[1].split("|"))
            else:
                widget = QLineEdit()
            form.addRow(label, widget)
        widgets[key] = (widget, kind)
    return _Fields(form, widgets)


class HSSSpliceWindow(ConnectionWindow):
    """Editor, calculation and outputs of one HSS splice project."""

    family_key = "hss_splice"
    template = HSS_SPLICE_ROUND
    noun = "empalme de HSS"
    start_message = "Edite el empalme de HSS y pulse Calcular (F5)."
    _session_key = "hss_splice"

    # -- construction ------------------------------------------------------------------
    def _new_actions(self):
        return [("Nuevo empalme de HSS redondo", self.new_project, "Ctrl+N", "menu.file.new"),
                ("Nuevo empalme de HSS rectangular",
                 lambda: self.new_project(HSS_SPLICE_RECT), "", "menu.file.new")]

    def _fields(self, group: QGroupBox, spec) -> _Fields:
        return fields_for(group, spec)

    def _group(self, layout, title: str, spec, checkable: bool = False
               ) -> tuple[QGroupBox, _Fields]:
        group = QGroupBox(title)
        group.setCheckable(checkable)
        fields = self._fields(group, spec)
        if isinstance(layout, QVBoxLayout):
            layout.addWidget(group)
        else:
            layout.addRow(group)
        return group, fields

    def _bolt_rows(self, fields: _Fields) -> tuple[QLineEdit, QLineEdit]:
        diameter, grade = QLineEdit(), QLineEdit()
        fields.form.insertRow(0, "Diámetro de perno", diameter)
        fields.form.insertRow(1, "Material de los pernos", grade)
        return diameter, grade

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
            self.kind.addItem(tr(f"hss_splice.kind.{kind.value}", "es"), kind.value)
        self.kind.currentIndexChanged.connect(self._update_visible)
        form.addRow("Configuración", self.kind)
        self.tube_a = _tube_combo()
        form.addRow("Tubo A (inferior o izquierdo)", self.tube_a)
        self.tube_b = _tube_combo()
        self.tube_b.insertItem(0, "")
        form.addRow("Tubo B (vacío: igual que A)", self.tube_b)
        self.tube_grade = self._line(form, "Material de los tubos (vacío: A500 Gr. C)")
        self.grade = self._line(form, "Material de las placas y atiezadores")
        self.electrode = self._line(form, "Electrodo")
        self.finished = QCheckBox("Extremos fresados (compresión por contacto)")
        form.addRow(self.finished)
        self.deformation = QCheckBox("Deformación del agujero considerada (§J3.10)")
        form.addRow(self.deformation)
        layout.addWidget(members)

        self.flange_group, self._flange = self._group(layout, "Bridas apernadas",
                                                      FLANGE_FIELDS)
        self.flange_bolt, self.flange_bolt_grade = self._bolt_rows(self._flange)
        self.flange_rib_group, self._flange_rib = self._group(
            self._flange.form, "Atiezadores de las bridas (DG39)", STIFFENER_FIELDS, True)
        self.groove_group, self._groove = self._group(layout, "Soldadura directa",
                                                      GROOVE_FIELDS)
        self.butt_group, self._butt = self._group(layout, "Placa intermedia", BUTT_FIELDS)
        self.butt_rib_group, self._butt_rib = self._group(
            self._butt.form, "Atiezadores en el tubo menor (DG39)", STIFFENER_FIELDS, True)
        self.through_group, self._through = self._group(layout, "Placa pasante ranurada",
                                                        THROUGH_FIELDS)
        self.side_group, self._side = self._group(layout, "Cubreplacas laterales",
                                                  SIDE_FIELDS)
        self.side_bolt, self.side_bolt_grade = self._bolt_rows(self._side)
        self.plates_z_group, self._plates_z = self._group(
            self._side.form, "Cubreplacas en las caras ±z (a través del ancho B)",
            SIDE_PLATE_FIELDS, True)
        self.plates_y_group, self._plates_y = self._group(
            self._side.form, "Cubreplacas en las caras ±y (a través del alto H)",
            SIDE_PLATE_FIELDS, True)
        self.blind_group, self._blind = self._group(
            self._side.form, "Pernos ciegos (datos del fabricante)", BLIND_FIELDS, True)

        layout.addWidget(self._build_cases_group(
            "Casos de carga en el empalme (P de compresión positiva; tracción negativa)",
            ["Nombre", "Tipo", *(label for _, label, _ in CASE_COLUMNS)],
            lambda: self._add_case("", "D", {})))
        self._end_form(layout)
        self._build_results(form_widget)

    def _blocks(self) -> list[_Fields]:
        return [self._flange, self._flange_rib, self._groove, self._butt, self._butt_rib,
                self._through, self._side, self._plates_z, self._plates_y, self._blind]

    def _unit_fields(self):
        """Every quantity field of the form with its magnitude."""
        for block in self._blocks():
            yield from block.quantities()
        for edit in (self.flange_bolt, self.side_bolt):
            yield edit, L
        for row in range(self.cases.rowCount()):
            for col, (_, _, kind) in enumerate(CASE_COLUMNS, start=2):
                yield self.cases.item(row, col), kind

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
    def _kind(self) -> HSSSpliceKind:
        return K(self.kind.currentData() or K.ROUND_FLANGE.value)

    def _update_visible(self) -> None:
        block = KIND_BLOCK[self._kind()]
        for name, group in (("flange", self.flange_group), ("groove", self.groove_group),
                            ("butt", self.butt_group), ("through", self.through_group),
                            ("side", self.side_group)):
            group.setVisible(name == block)

    def _fill(self, project: Project) -> None:
        self._fill_info(project)
        sp = project.hss_splice
        self.kind.setCurrentIndex(max(self.kind.findData(sp.kind.value), 0))
        self.tube_a.setCurrentText(sp.tube_a)
        self.tube_b.setCurrentText(sp.tube_b or "")
        self.tube_grade.setText(sp.tube_grade or "")
        self.grade.setText(sp.grade)
        self.electrode.setText(sp.electrode)
        self.finished.setChecked(sp.finished_ends)
        self.deformation.setChecked(sp.deformation_considered)
        defaults = {"flange": HSS_SPLICE_ROUND["hss_splice"]["flange"],
                    "groove": {"weld": "cjp", "transition": True},
                    "butt": {}, "through": {"slot_clearance": "1/16 in"},
                    "side": {"gap": 0}}
        rib_default = {"between": True, "every": 1}
        for name, fields in (("flange", self._flange), ("groove", self._groove),
                             ("butt", self._butt), ("through", self._through),
                             ("side", self._side)):
            block = getattr(sp, name)
            data = block.model_dump(mode="json") if block is not None else \
                copy.deepcopy(defaults[name])
            fields.fill(data)
            if name in ("flange", "side"):
                bolt = data.get("bolt") or {}
                edits = (self.flange_bolt, self.flange_bolt_grade) if name == "flange" else \
                    (self.side_bolt, self.side_bolt_grade)
                edits[0].setText(_text(bolt.get("diameter", "3/4 in")))
                edits[1].setText(bolt.get("grade", "ASTM F3125 Gr. A325"))
            if name in ("flange", "butt"):
                group, rib = ((self.flange_rib_group, self._flange_rib) if name == "flange"
                              else (self.butt_rib_group, self._butt_rib))
                st = data.get("stiffeners")
                group.setChecked(st is not None)
                rib.fill(st or rib_default)
            if name == "side":
                for key, group, sub in (("plates_z", self.plates_z_group, self._plates_z),
                                        ("plates_y", self.plates_y_group, self._plates_y),
                                        ("blind", self.blind_group, self._blind)):
                    value = data.get(key)
                    group.setChecked(value is not None)
                    sub.fill(value or ({"phi": 0.75, "omega": 2.0} if key == "blind"
                                       else {"rows": 2, "lines": 2}))
        self.cases.setRowCount(0)
        for case in project.cases:
            values = {key: _text(getattr(case, key)) for key, _, _ in CASE_COLUMNS
                      if getattr(case, key) not in (0, 0.0)}
            self._add_case(case.name, case.type.value, values)
        self._update_visible()
        self._update_title()

    @staticmethod
    def _bolt(diameter: QLineEdit, grade: QLineEdit, current: dict | None) -> dict:
        bolt = dict(current or {})
        bolt["diameter"] = diameter.text().strip()
        bolt["grade"] = grade.text().strip() or "ASTM F3125 Gr. A325"
        return bolt

    def project_from_form(self) -> Project:
        k = self._kind()
        sp: dict = {"kind": k.value, "tube_a": self.tube_a.currentText().strip().upper(),
                    "grade": self.grade.text().strip() or "ASTM A572 Gr. 50",
                    "electrode": self.electrode.text().strip() or "E70XX",
                    "finished_ends": self.finished.isChecked(),
                    "deformation_considered": self.deformation.isChecked()}
        if self.tube_b.currentText().strip():
            sp["tube_b"] = self.tube_b.currentText().strip().upper()
        if self.tube_grade.text().strip():
            sp["tube_grade"] = self.tube_grade.text().strip()
        current = self.project.hss_splice
        block = KIND_BLOCK[k]
        if block == "flange":
            data = self._flange.read()
            old = current.flange.bolt.model_dump(mode="json") if current and current.flange \
                else None
            data["bolt"] = self._bolt(self.flange_bolt, self.flange_bolt_grade, old)
            if self.flange_rib_group.isChecked():
                data["stiffeners"] = self._flange_rib.read()
            sp["flange"] = data
        elif block == "groove":
            sp["groove"] = self._groove.read()
        elif block == "butt":
            data = self._butt.read()
            if self.butt_rib_group.isChecked():
                data["stiffeners"] = self._butt_rib.read()
            sp["butt"] = data
        elif block == "through":
            sp["through"] = self._through.read()
        else:
            data = self._side.read()
            old = current.side.bolt.model_dump(mode="json") if current and current.side \
                else None
            data["bolt"] = self._bolt(self.side_bolt, self.side_bolt_grade, old)
            for key, group, sub in (("plates_z", self.plates_z_group, self._plates_z),
                                    ("plates_y", self.plates_y_group, self._plates_y),
                                    ("blind", self.blind_group, self._blind)):
                if group.isChecked():
                    data[key] = sub.read()
            sp["side"] = data
        cases = []
        for row in range(self.cases.rowCount()):
            name = (self.cases.item(row, 0) or QTableWidgetItem("")).text().strip()
            if not name:
                continue
            case = {"name": name, "type": self.cases.cellWidget(row, 1).currentText()}
            for col, (key, _, _) in enumerate(CASE_COLUMNS, start=2):
                text = (self.cases.item(row, col) or QTableWidgetItem("")).text().strip()
                if text:
                    case[key] = text
            cases.append(case)
        return self._validated(self._project_data(hss_splice=sp, cases=cases))
