# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Report content of a truss support project."""

from __future__ import annotations

import datetime as dt

from openconex import __version__
from openconex.connections.truss.support import (
    TrussSupport,
    WColumnSide,
    check_truss_support,
    detailing_checks,
)
from openconex.core.checks import CheckResult, Status
from openconex.i18n import tr
from openconex.io.project import Project
from openconex.io.truss_project import column_grade, combined_member_forces
from openconex.report.builder import Report, Row, _block, factor_expression, fmt
from openconex.units import Kind, UnitSystem

__all__ = ["TRUSS_CODES", "build_truss_support_report", "check_truss_support_project",
           "truss_support_figures"]

TRUSS_CODES = [
    "ANSI/AISC 360-22, Specification for Structural Steel Buildings",
    "AISC Steel Construction Manual, 16th ed., Parts 7, 9 and 13",
    "AISC Design Guide 24, 2nd ed., Hollow Structural Section Connections",
    "ASCE/SEI 7-22, Minimum Design Loads and Associated Criteria, Chapter 2",
]


def check_truss_support_project(project: Project, model: TrussSupport | None = None
                                ) -> list[CheckResult]:
    """Every check of the truss support in every combination, plus the detailing."""
    model = model or project.truss_model()
    results: list[CheckResult] = []
    for combo in project.load_combinations():
        members, column = combined_member_forces(project, combo)
        results += check_truss_support(model, members, column, combo.method, combo.name)
    return results + detailing_checks(model)


def _inputs(project: Project, model: TrussSupport, lang: str, units: UnitSystem
            ) -> list[Row]:
    sp = project.require_truss_support()

    def q(value, kind=Kind.LENGTH):
        return fmt(value, kind, units)

    lay = model.bolts
    rows = [Row([tr("input.column", lang), f"{sp.column} ({column_grade(sp)})"]),
            Row([tr("input.grade", lang), sp.grade]),
            Row([tr("input.electrode", lang), sp.electrode]),
            Row([tr("input.bolts", lang),
                 f"{lay.rows} × {lay.columns} × Ø {q(lay.bolt.diameter)} {lay.bolt.grade} @ "
                 f"{q(lay.pitch)}, g = {q(lay.gage)}"
                 + (f"; {tr('input.slip_critical', lang)}" if lay.slip_critical else "")])]
    for key, plate in (("column_plate", model.column_plate), ("truss_plate", model.truss_plate)):
        if key == "column_plate" and isinstance(model.column, WColumnSide):
            continue
        rows.append(Row([tr(f"input.{key}", lang),
                         f"PL {q(plate.thickness, Kind.THICKNESS)} × {q(plate.width)} × "
                         f"{q(plate.top + plate.bottom)}"]))
    if not isinstance(model.column, WColumnSide) and model.column.stiffener is not None:
        st = model.column.stiffener
        rows.append(Row([tr("input.truss_stiffeners", lang),
                         f"PL {q(st.thickness, Kind.THICKNESS)}; "
                         f"{q(st.weld_size, Kind.THICKNESS)} × {q(st.plate_leg)} / "
                         f"{q(st.wall_leg)}"]))
    for m in model.members:
        rows.append(Row([f"{tr('input.truss_member', lang)} {m.name}",
                         f"{tr(f'truss.role.{m.role}', lang)}, θ = {m.angle:g}°, "
                         f"z = {q(m.z)}, A = {q(m.area, Kind.AREA)}; "
                         f"{q(m.weld_size, Kind.THICKNESS)} × {q(m.weld_length)}"]))
    return rows


def truss_support_figures(project: Project, lang: str, units: UnitSystem) -> list:
    from openconex.drawing.truss_support import TrussDrawing, truss_support_dxf
    from openconex.report.figures import Figure, dxf_to_svg, svg_to_png

    info = project.info
    options = TrussDrawing(title=info.name, number=info.number, revision=info.revision,
                           date=info.date)
    svg = dxf_to_svg(truss_support_dxf(project.truss_model(), units, lang, options))
    figures = [Figure("elevation", tr("report.figure_elevation", lang), svg,
                      png=svg_to_png(svg))]
    from openconex.geometry3d.base_plate import isometric_svg, occ_available
    if occ_available():
        from openconex.geometry3d.truss_support import truss_support_parts
        svg = isometric_svg(truss_support_parts(project.truss_model()))
        if svg:
            figures.append(Figure("isometric", tr("report.figure_isometric", lang), svg,
                                  png=svg_to_png(svg)))
    return figures


def build_truss_support_report(project: Project, today: dt.date | None = None) -> Report:
    info = project.info
    lang, units = info.language, info.unit_system()
    model = project.truss_model()
    combos = project.load_combinations()
    results = check_truss_support_project(project, model)
    governing: dict[str, CheckResult] = {}
    for r in results:
        if r.applicable and (r.id not in governing or r.ratio > governing[r.id].ratio):
            governing[r.id] = r
    ok = all(r.status is not Status.NG for r in results if r.applicable)

    def q(value, kind):
        return fmt(value, kind, units)

    sp = project.require_truss_support()
    forces = project.case_forces()
    cases = [Row([c.name, tr(f"load.{c.type.value}", lang), q(f.P, Kind.FORCE), "—",
                  q(f.M3, Kind.MOMENT)])
             for c, f in zip(project.cases, forces.values(), strict=True)]
    F, M = Kind.FORCE, Kind.MOMENT
    for mf in sp.member_forces:
        cases.append(Row([f"{mf.case} · {mf.member}", "", *(
            q(project.quantity(getattr(mf, k), kind), kind)
            for k, kind in (("N", F), ("V", F), ("M", M)))]))
    combinations = [Row([c.name, c.method.value, factor_expression(c.factors),
                         tr("report.custom_source", lang) if c.source == "custom" else c.source])
                    for c in combos]
    summary = [Row([tr(r.text_id, lang), r.combo, q(r.demand, r.kind), q(r.capacity, r.kind),
                    f"{r.ratio:.3f}"], r.status.value) for r in governing.values()]
    column = "w" if isinstance(model.column, WColumnSide) else "hss"
    assumptions = [tr("report.assumption_truss", lang),
                   tr(f"report.assumption_truss_{column}", lang),
                   tr("report.assumption_truss_scope", lang)]
    today = today or dt.date.today()
    return Report(
        language=lang, units=units, title=tr("report.title", lang),
        subtitle=f"{tr('report.subtitle_truss', lang)}: {sp.column}",
        info=[(tr("report.project", lang), info.name or "—")] + [
            (tr(f"report.{k}", lang), getattr(info, k) or "—")
            for k in ("number", "client", "engineer", "revision", "date")],
        codes=TRUSS_CODES, assumptions=assumptions,
        inputs=_inputs(project, model, lang, units), cases=cases,
        case_headers=["ID", tr("report.item", lang), "P / N", "V", "M"],
        combinations=combinations, summary=summary,
        checks=[_block(r, lang, units) for r in governing.values()], ok=ok,
        footer=tr("report.generated", lang, generator=f"OpenConex {__version__}",
                  date=today.isoformat()),
        disclaimer=tr("report.disclaimer", lang), results=results,
        figures=truss_support_figures(project, lang, units))
