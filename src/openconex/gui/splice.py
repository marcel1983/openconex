# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Editor window for beam and column splice projects.

Quantities are typed as in the project file, text with its unit (``5/8 in``,
``300 kip*ft``); a bare number uses the unit system of the project.
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from openconex.core.loads import LoadType
from openconex.gui.connection_window import ConnectionWindow
from openconex.gui.start_data import SPLICE_BEAM as BEAM_TEMPLATE
from openconex.gui.start_data import SPLICE_COLUMN as COLUMN_TEMPLATE
from openconex.i18n import tr
from openconex.io.project import Project
from openconex.io.splice_project import BEAM_JOINTS, COLUMN_JOINTS, SpliceJoint, SpliceType
from openconex.units import Kind

__all__ = ["BEAM_TEMPLATE", "COLUMN_TEMPLATE", "SpliceWindow"]

FLANGE_FIELDS = (("spacing", "Separación s"), ("gage", "Gramil g"),
                 ("width", "Ancho de la cubreplaca exterior"),
                 ("thickness", "Espesor de la cubreplaca exterior"),
                 ("lev_member", "Extremo del perfil al primer perno"),
                 ("lev_plate", "Último perno al extremo de la placa"),
                 ("inner_width", "Cubreplacas interiores: ancho (vacío: sin placas)"),
                 ("inner_thickness", "Cubreplacas interiores: espesor"))
WEB_FIELDS = (("spacing", "Separación vertical"), ("height", "Altura de las placas"),
              ("thickness", "Espesor de cada placa"),
              ("lev_member", "Extremo del perfil a la primera línea"),
              ("leh_plate", "Última línea al extremo de la placa"),
              ("column_spacing", "Separación entre líneas"))
ACCESS_HOLE_FIELDS = (("length", "Largo desde el pie de la preparación"), ("height", "Alto"))
WELDED_PLATE_FIELDS = (("width", "Ancho de la cubreplaca"), ("thickness", "Espesor"))
PLATE_WELD_FIELDS = (("size", "Tamaño del filete"),
                     ("length", "Largo de cada soldadura longitudinal"),
                     ("setback", "Extremo del perfil al inicio de la soldadura"))
PJP_FIELDS = (("flange_throat", "Garganta efectiva E de las alas"),
              ("web_throat", "Garganta efectiva del alma (vacío: alma sin soldar)"))
BUTT_FIELDS = (("thickness", "Espesor"), ("width", "Ancho (a través de las alas)"),
               ("depth", "Alto (a lo largo del alma)"),
               ("weld_upper", "Filete de la columna superior"),
               ("weld_lower", "Filete de la columna inferior"))
STIFFENER_FIELDS = (("thickness", "Espesor"),
                    ("plate_weld", "Filete a la placa de tope (vacío: CJP)"),
                    ("member_weld", "Filete al ala (vacío: CJP)"),
                    ("height", "Alto desde el ala (vacío: hasta el ala del perfil mayor)"),
                    ("length", "Largo a lo largo de la columna (vacío: h/tan 30°)"))
THICK = {"thickness", "size", "flange_throat", "web_throat", "weld_upper", "weld_lower",
         "plate_weld", "member_weld", "inner_thickness"}
"""Fields converted as thicknesses; the rest are lengths."""
CASE_COLUMNS = (("V", "V"), ("M", "M"), ("P", "P"), ("V_weak", "V débil"))


def _text(value) -> str:
    return "" if value is None else str(value)


class SpliceWindow(ConnectionWindow):
    """Editor, calculation and outputs of one splice project."""

    family_key = "splice"
    template = BEAM_TEMPLATE
    noun = "empalme"
    start_message = "Edite el empalme y pulse Calcular (F5)."
    _session_key = "splice"

    # -- construction ------------------------------------------------------------------
    def _new_actions(self):
        return [("Nuevo empalme de viga", self.new_project, "Ctrl+N", "menu.file.new"),
                ("Nuevo empalme de columna", lambda: self.new_project(SpliceType.COLUMN), "",
                 "menu.file.new")]

    def _spin(self, form: QFormLayout, label: str, top: int) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(1, top)
        form.addRow(label, spin)
        return spin

    def _build_body(self) -> None:
        form_widget = QWidget()
        self._form = form_widget
        layout = QVBoxLayout(form_widget)

        info, _ = self._build_info_group()
        layout.addWidget(info)

        members = QGroupBox("Empalme")
        form = QFormLayout(members)
        self.type = QComboBox()
        for kind in SpliceType:
            self.type.addItem(tr(f"splice.type.{kind.value}", "es"), kind.value)
        self.type.currentIndexChanged.connect(self._type_changed)
        form.addRow("Tipo", self.type)
        self.joint = QComboBox()
        self.joint.currentIndexChanged.connect(self._update_visible)
        form.addRow("Unión", self.joint)
        self._fill_joints(SpliceType.BEAM)
        self.beam = self._section_combo()
        self.beam_label = QLabel("Viga")
        form.addRow(self.beam_label, self.beam)
        self.upper = self._section_combo()
        self.upper_label = QLabel("Columna superior")
        form.addRow(self.upper_label, self.upper)
        self.lower = self._section_combo()
        self.lower_label = QLabel("Columna inferior")
        form.addRow(self.lower_label, self.lower)
        self.member_grade = self._line(form, "Material del perfil")
        self.grade = self._line(form, "Material de las cubreplacas, placa de tope y atiezadores")
        self.electrode = self._line(form, "Electrodo (uniones soldadas)")
        self.gap = self._line(form, "Separación entre extremos (vacío: 1/2 in viga, 0 columna)")
        self.finished = QCheckBox("Extremos fresados (compresión por aplastamiento)")
        form.addRow(self.finished)
        self.developed = QCheckBox("Rellenos extendidos y desarrollados (§J5.2)")
        form.addRow(self.developed)
        layout.addWidget(members)

        flange = self.flange_group = QGroupBox("Cubreplacas de ala")
        form = QFormLayout(flange)
        self.flange_bolt = self._line(form, "Diámetro de perno")
        self.flange_bolt_grade = self._line(form, "Material de los pernos")
        self.flange_rows = self._spin(form, "Pernos por línea a cada lado", 20)
        self._flange = {key: self._line(form, label) for key, label in FLANGE_FIELDS}
        layout.addWidget(flange)

        self.web_group = QGroupBox("Cubreplacas del alma")
        self.web_group.setCheckable(True)
        form = QFormLayout(self.web_group)
        self.web_bolt = self._line(form, "Diámetro de perno")
        self.web_bolt_grade = self._line(form, "Material de los pernos")
        self.web_rows = self._spin(form, "Pernos por línea", 30)
        self.web_columns = self._spin(form, "Líneas a cada lado", 4)
        self._web = {key: self._line(form, label) for key, label in WEB_FIELDS}
        layout.addWidget(self.web_group)

        self.hole_group = QGroupBox("Agujero de acceso de la soldadura (§J1.6)")
        form = QFormLayout(self.hole_group)
        self._hole = {key: self._line(form, label) for key, label in ACCESS_HOLE_FIELDS}
        layout.addWidget(self.hole_group)

        self.plate_group = QGroupBox("Cubreplacas de ala soldadas")
        form = QFormLayout(self.plate_group)
        self._plate = {key: self._line(form, label) for key, label in WELDED_PLATE_FIELDS}
        layout.addWidget(self.plate_group)

        self.weld_group = QGroupBox("Soldaduras de filete de las cubreplacas de ala")
        form = QFormLayout(self.weld_group)
        self._weld = {key: self._line(form, label) for key, label in PLATE_WELD_FIELDS}
        self.weld_transverse = QCheckBox("Soldadura transversal en el extremo de la placa")
        form.addRow(self.weld_transverse)
        layout.addWidget(self.weld_group)

        self.pjp_group = QGroupBox("Soldaduras de penetración parcial (PJP)")
        form = QFormLayout(self.pjp_group)
        self._pjp = {key: self._line(form, label) for key, label in PJP_FIELDS}
        layout.addWidget(self.pjp_group)

        self.butt_group = QGroupBox("Placa de tope entre columnas")
        form = QFormLayout(self.butt_group)
        self._butt = {key: self._line(form, label) for key, label in BUTT_FIELDS}
        self.stiffener_group = QGroupBox("Atiezadores en la columna de menor peralte (DG39)")
        self.stiffener_group.setCheckable(True)
        self.stiffener_group.setChecked(False)
        sform = QFormLayout(self.stiffener_group)
        self._stiffener = {key: self._line(sform, label) for key, label in STIFFENER_FIELDS}
        self.stiffener_count = QSpinBox()
        self.stiffener_count.setRange(2, 8)
        sform.addRow("Atiezadores por ala", self.stiffener_count)
        form.addRow(self.stiffener_group)
        layout.addWidget(self.butt_group)

        layout.addWidget(self._build_cases_group(
            "Casos de carga en el empalme (P de compresión positiva; V débil solo en columnas)",
            ["Nombre", "Tipo", *(label for _, label in CASE_COLUMNS)],
            lambda: self._add_case("", "D", {})))
        self._end_form(layout)
        self._build_results(form_widget)

    def _unit_fields(self):
        """Every quantity field of the form with its magnitude."""
        for group in (self._flange, self._web, self._hole, self._plate, self._weld,
                      self._pjp, self._butt, self._stiffener):
            for name, edit in group.items():
                if isinstance(edit, QLineEdit):
                    yield edit, Kind.THICKNESS if name in THICK else Kind.LENGTH
        for edit in (self.gap, self.flange_bolt, self.web_bolt):
            yield edit, Kind.LENGTH
        kinds = {"V": Kind.FORCE, "M": Kind.MOMENT, "P": Kind.FORCE, "V_weak": Kind.FORCE}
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
    def _kind(self) -> SpliceType:
        return SpliceType(self.type.currentData())

    def _joint(self) -> SpliceJoint:
        return SpliceJoint(self.joint.currentData() or SpliceJoint.BOLTED.value)

    def _fill_joints(self, kind: SpliceType) -> None:
        """Joints of ``kind``, keeping the current one when it applies."""
        current = self.joint.currentData()
        self.joint.blockSignals(True)
        self.joint.clear()
        for joint in BEAM_JOINTS if kind is SpliceType.BEAM else COLUMN_JOINTS:
            self.joint.addItem(tr(f"splice.joint.{joint.value}", "es"), joint.value)
        self.joint.setCurrentIndex(max(self.joint.findData(current), 0))
        self.joint.blockSignals(False)

    def _type_changed(self) -> None:
        self._fill_joints(self._kind())
        self._update_visible()

    def _update_visible(self) -> None:
        column = self._kind() is SpliceType.COLUMN
        J = SpliceJoint
        joint = self._joint()
        for widget in (self.beam, self.beam_label):
            widget.setVisible(not column)
        for widget in (self.upper, self.upper_label, self.lower, self.lower_label,
                       self.finished):
            widget.setVisible(column)
        self.developed.setVisible(column and joint in (J.BOLTED, J.SHOP_WELDED))
        self.flange_group.setVisible(joint in (J.BOLTED, J.SHOP_WELDED))
        self.hole_group.setVisible(not column and joint is J.CJP)
        self.plate_group.setVisible(joint is J.PLATES)
        self.weld_group.setVisible(joint in (J.PLATES, J.SHOP_WELDED))
        self.pjp_group.setVisible(joint is J.PJP)
        self.butt_group.setVisible(joint is J.BUTT_PLATE)
        self.web_group.setVisible(not (not column and joint is J.CJP))
        if not column and joint in (J.BOLTED, J.PLATES):
            self.web_group.setChecked(True)

    def _fill(self, project: Project) -> None:
        self._fill_info(project)
        sp = project.splice
        self.type.setCurrentIndex(self.type.findData(sp.type.value))
        self._fill_joints(sp.type)
        self.joint.setCurrentIndex(max(self.joint.findData(sp.joint.value), 0))
        column = sp.type is SpliceType.COLUMN
        start = (COLUMN_TEMPLATE if column else BEAM_TEMPLATE)["splice"]

        def label(section, default: str) -> str:
            if section is None:
                return default
            return section if isinstance(section, str) else section.label()

        self.beam.setCurrentText(label(sp.beam, "W21X62"))
        self.upper.setCurrentText(label(sp.upper, "W14X90"))
        self.lower.setCurrentText(label(sp.lower, "W14X132"))
        self.member_grade.setText(sp.column_grade if column else sp.beam_grade)
        self.grade.setText(sp.grade)
        self.electrode.setText(sp.electrode)
        self.gap.setText(_text(sp.gap))
        self.finished.setChecked(sp.finished_ends)
        self.developed.setChecked(sp.filler_developed)
        f = sp.flange
        fd = start["flange"]
        self.flange_bolt.setText(_text(f.bolt.diameter) if f else fd["bolt"]["diameter"])
        self.flange_bolt_grade.setText(f.bolt.grade if f else "ASTM F3125 Gr. A325")
        self.flange_rows.setValue(f.rows if f else fd["rows"])
        for key, edit in self._flange.items():
            edit.setText(_text(getattr(f, key)) if f else _text(fd.get(key)))
        for group, block in ((self._hole, sp.access_hole), (self._plate, sp.flange_plate),
                             (self._weld, sp.plate_weld), (self._butt, sp.butt_plate)):
            for key, edit in group.items():
                value = getattr(block, key) if block is not None else None
                edit.setText("" if value in (None, 0, 0.0) and key == "setback"
                             else _text(value))
        self.weld_transverse.setChecked(bool(sp.plate_weld and sp.plate_weld.transverse))
        for key, edit in self._pjp.items():
            edit.setText(_text(getattr(sp, key)))
        st = sp.butt_plate.stiffeners if sp.butt_plate is not None else None
        self.stiffener_group.setChecked(st is not None)
        for key, edit in self._stiffener.items():
            edit.setText(_text(getattr(st, key)) if st else "")
        self.stiffener_count.setValue(st.count if st else 2)
        w = sp.web
        self.web_group.setChecked(w is not None)
        template = BEAM_TEMPLATE["splice"]["web"]
        self.web_bolt.setText(_text(w.bolt.diameter) if w else template["bolt"]["diameter"])
        self.web_bolt_grade.setText(w.bolt.grade if w else "ASTM F3125 Gr. A325")
        self.web_rows.setValue(w.rows if w else template["rows"])
        self.web_columns.setValue(w.columns if w else 1)
        for key, edit in self._web.items():
            edit.setText(_text(getattr(w, key)) if w else _text(template.get(key)))
        self.cases.setRowCount(0)
        for case in project.cases:
            values = {key: _text(getattr(case, key)) for key, _ in CASE_COLUMNS
                      if getattr(case, key) not in (0, 0.0)}
            self._add_case(case.name, case.type.value, values)
        self._update_visible()
        self._update_title()

    def _section(self, combo: QComboBox, key: str):
        """Catalog label, or the project's generic section when its label is kept."""
        text = combo.currentText().strip()
        current = getattr(self.project.splice, key)
        if current is not None and not isinstance(current, str) and text == current.label():
            return current.model_dump()
        return text.upper()

    def project_from_form(self) -> Project:
        kind = self._kind()
        joint = self._joint()
        J = SpliceJoint
        splice: dict = {"type": kind.value, "joint": joint.value,
                        "grade": self.grade.text().strip(),
                        "deformation_considered": self.project.splice.deformation_considered}
        if self.electrode.text().strip():
            splice["electrode"] = self.electrode.text().strip()
        grade = self.member_grade.text().strip()
        if kind is SpliceType.BEAM:
            splice["beam"] = self._section(self.beam, "beam")
            if grade:
                splice["beam_grade"] = grade
        else:
            splice["upper"] = self._section(self.upper, "upper")
            splice["lower"] = self._section(self.lower, "lower")
            splice["finished_ends"] = self.finished.isChecked()
            if joint in (J.BOLTED, J.SHOP_WELDED):
                splice["filler_developed"] = self.developed.isChecked()
            if grade:
                splice["column_grade"] = grade
        if self.gap.text().strip():
            splice["gap"] = self.gap.text().strip()
        flange = {"bolt": {"diameter": self.flange_bolt.text().strip(),
                           "grade": self.flange_bolt_grade.text().strip()
                           or "ASTM F3125 Gr. A325"},
                  "rows": self.flange_rows.value()}
        flange.update({k: e.text().strip() for k, e in self._flange.items()
                       if e.text().strip()})
        if joint in (J.BOLTED, J.SHOP_WELDED):
            splice["flange"] = flange

        def block(fields: dict[str, QLineEdit]) -> dict:
            return {k: e.text().strip() for k, e in fields.items() if e.text().strip()}

        if joint is J.CJP and kind is SpliceType.BEAM:
            splice["access_hole"] = block(self._hole)
        if joint is J.PLATES:
            splice["flange_plate"] = block(self._plate)
        if joint in (J.PLATES, J.SHOP_WELDED):
            splice["plate_weld"] = block(self._weld) | {
                "transverse": self.weld_transverse.isChecked()}
        if joint is J.PJP:
            splice.update(block(self._pjp))
        if joint is J.BUTT_PLATE:
            butt = block(self._butt)
            if self.stiffener_group.isChecked():
                butt["stiffeners"] = block(self._stiffener) | {
                    "count": self.stiffener_count.value()}
            splice["butt_plate"] = butt
        if self.web_group.isChecked() and (kind is SpliceType.COLUMN or joint is not J.CJP):
            web = {"bolt": {"diameter": self.web_bolt.text().strip(),
                            "grade": self.web_bolt_grade.text().strip()
                            or "ASTM F3125 Gr. A325"},
                   "rows": self.web_rows.value(), "columns": self.web_columns.value()}
            web.update({k: e.text().strip() for k, e in self._web.items()
                        if e.text().strip()})
            splice["web"] = web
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
        return self._validated(self._project_data(splice=splice, cases=cases))

    # -- actions -----------------------------------------------------------------------
    def new_project(self, kind: SpliceType = SpliceType.BEAM) -> None:  # type: ignore[override]
        super().new_project(BEAM_TEMPLATE if kind is SpliceType.BEAM else COLUMN_TEMPLATE)
