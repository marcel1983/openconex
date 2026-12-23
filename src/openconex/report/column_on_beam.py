# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Report content of a column on beam project (W beam A-1 to A-4, HSS beam B-1)."""

from __future__ import annotations

import datetime as dt

from openconex import __version__
from openconex.connections.column_on_beam.hss_beam import (
    ColumnOnHSSBeam,
    check_column_on_hss_beam,
    hss_beam_detailing_checks,
)
from openconex.connections.column_on_beam.support import (
    ColumnOnBeam,
    check_column_on_beam,
    detailing_checks,
)
from openconex.core.checks import CheckResult, Status
from openconex.i18n import tr
from openconex.io.column_on_beam_project import beam_grade, column_grade, combined_forces
from openconex.io.project import Project
from openconex.report.builder import Report, Row, _block, factor_expression, fmt
from openconex.units import Kind, UnitSystem

__all__ = ["COLUMN_ON_BEAM_CODES", "build_column_on_beam_report",
           "check_column_on_beam_project", "column_on_beam_figures"]

COLUMN_ON_BEAM_CODES = [
    "ANSI/AISC 360-22, Specification for Structural Steel Buildings",
    "AISC Steel Construction Manual, 16th ed., Parts 7, 9 and 14",
    "AISC Design Guide 9, Torsional Analysis of Structural Steel Members",
    "AISC Design Guide 13, Stiffening of Wide-Flange Columns at Moment Connections",
    "AISC Design Guide 24, 2nd ed., Hollow Structural Section Connections",
    "ASCE/SEI 7-22, Minimum Design Loads and Associated Criteria, Chapter 2",
]


def check_column_on_beam_project(project: Project,
                                 model: ColumnOnBeam | ColumnOnHSSBeam | None = None
                                 ) -> list[CheckResult]:
    """Every check in every combination, plus the detailing."""
    model = model or project.column_on_beam_model()
    results: list[CheckResult] = []
    for combo in project.load_combinations():
        column, beam, lower = combined_forces(project, combo)
        if isinstance(model, ColumnOnHSSBeam):
            results += check_column_on_hss_beam(model, column, combo.method, combo.name, beam)
        else:
            results += check_column_on_beam(model, column, combo.method, combo.name, beam,
                                            lower)
    if isinstance(model, ColumnOnHSSBeam):
        return results + hss_beam_detailing_checks(model)
    return results + detailing_checks(model)


def _inputs(project: Project, model: ColumnOnBeam | ColumnOnHSSBeam, lang: str,
            units: UnitSystem) -> list[Row]:
    sp = project.require_column_on_beam()

    def q(value, kind=Kind.LENGTH):
        return fmt(value, kind, units)

    rows = [Row([tr("input.configuration", lang), model.configuration]),
            Row([tr("input.beam", lang), f"{sp.beam} ({beam_grade(sp)})"]),
            Row([tr("input.column", lang),
                 f"{sp.column} ({column_grade(sp)})"
                 + ("" if sp.web_along_beam else f"; {tr('input.column_turned', lang)}")])]
    if sp.through and sp.lower_column:
        rows.append(Row([tr("input.lower_column", lang),
                         f"{sp.lower_column} ({column_grade(sp, sp.lower_column)})"]))
    if model.eccentricity:
        rows.append(Row([tr("input.eccentricity", lang), q(model.eccentricity)]))
    weld = model.weld
    rows.append(Row([tr("input.column_weld", lang),
                     "CJP" if weld.kind == "cjp" else q(weld.size, Kind.THICKNESS)]
                    ))
    if model.milled:
        rows.append(Row([tr("input.milled", lang), tr("report.yes", lang)]))
    plate = model.plate
    if plate is not None:
        text = (f"PL {q(plate.thickness, Kind.THICKNESS)} × {q(plate.length)} × "
                f"{q(plate.width)} ({sp.grade})")
        key = "plate"
        if isinstance(model, ColumnOnHSSBeam) and model.plate is not None:
            text += f"; {q(model.plate.weld_size, Kind.THICKNESS)}"
            key = "cap_plate"
        rows.append(Row([tr(f"input.{key}", lang), text]))
    lay = model.bolts
    if lay is not None:
        rows.append(Row([tr("input.bolts", lang),
                         f"{lay.rows} × {lay.columns} × Ø {q(lay.bolt.diameter)} "
                         f"{lay.bolt.grade} @ {q(lay.pitch)}, g = {q(lay.gage)}"
                         + (f"; {tr('input.slip_critical', lang)}" if lay.slip_critical
                            else "")]))
    st = model.stiffeners
    if st is not None:
        rows.append(Row([tr("input.bearing_stiffeners", lang),
                         f"{st.pairs} × 2 PL {q(st.thickness, Kind.THICKNESS)} × "
                         f"{q(st.width)}"
                         + (f"; {q(st.weld_size, Kind.THICKNESS)}" if st.weld_size else "")]))
    return rows


def column_on_beam_figures(project: Project, lang: str, units: UnitSystem) -> list:
    from openconex.drawing.column_on_beam import ColumnOnBeamDrawing, column_on_beam_dxf
    from openconex.report.figures import Figure, dxf_to_svg, svg_to_png

    info = project.info
    model = project.column_on_beam_model()
    options = ColumnOnBeamDrawing(title=info.name, number=info.number,
                                  revision=info.revision, date=info.date)
    svg = dxf_to_svg(column_on_beam_dxf(model, units, lang, options))
    figures = [Figure("elevation", tr("report.figure_elevation", lang), svg,
                      png=svg_to_png(svg))]
    from openconex.geometry3d.base_plate import isometric_svg, occ_available
    if occ_available():
        from openconex.geometry3d.column_on_beam import column_on_beam_parts
        svg = isometric_svg(column_on_beam_parts(model))
        if svg:
            figures.append(Figure("isometric", tr("report.figure_isometric", lang), svg,
                                  png=svg_to_png(svg)))
    return figures


def build_column_on_beam_report(project: Project, today: dt.date | None = None) -> Report:
    info = project.info
    lang, units = info.language, info.unit_system()
    model = project.column_on_beam_model()
    combos = project.load_combinations()
    results = check_column_on_beam_project(project, model)
    governing: dict[str, CheckResult] = {}
    for r in results:
        if r.applicable and (r.id not in governing or r.ratio > governing[r.id].ratio):
            governing[r.id] = r
    ok = all(r.status is not Status.NG for r in results if r.applicable)

    def q(value, kind):
        return fmt(value, kind, units)

    sp = project.require_column_on_beam()
    F, M = Kind.FORCE, Kind.MOMENT
    cases = [Row([c.name, tr(f"load.{c.type.value}", lang), q(f.P, F), q(f.V2, F),
                  q(f.V3, F), q(f.M3, M), q(f.M2, M), q(f.T, M)])
             for c, f in zip(project.cases, project.case_forces().values(), strict=True)]
    for b in sp.beam_forces:
        cases.append(Row([b.case, tr("report.beam_forces", lang),
                          q(project.quantity(b.N, F), F), "", "",
                          q(project.quantity(b.M, M), M), "", ""]))
    for low in sp.lower_forces:
        cases.append(Row([low.case, tr("report.lower_forces", lang), *(
            q(project.quantity(getattr(low, k), kind), kind)
            for k, kind in (("P", F), ("V", F), ("V_weak", F), ("M", M), ("M_weak", M),
                            ("T", M)))]))
    combinations = [Row([c.name, c.method.value, factor_expression(c.factors),
                         tr("report.custom_source", lang) if c.source == "custom" else c.source])
                    for c in combos]
    summary = [Row([tr(r.text_id, lang), r.combo, q(r.demand, r.kind), q(r.capacity, r.kind),
                    f"{r.ratio:.3f}"], r.status.value) for r in governing.values()]
    beam = "hss" if isinstance(model, ColumnOnHSSBeam) else "w"
    assumptions = [tr("report.assumption_column_on_beam", lang),
                   tr(f"report.assumption_column_on_beam_{beam}", lang),
                   tr("report.assumption_column_on_beam_scope", lang)]
    today = today or dt.date.today()
    return Report(
        language=lang, units=units, title=tr("report.title", lang),
        subtitle=f"{tr('report.subtitle_column_on_beam', lang)} ({model.configuration}): "
                 f"{sp.column} / {sp.beam}",
        info=[(tr("report.project", lang), info.name or "—")] + [
            (tr(f"report.{k}", lang), getattr(info, k) or "—")
            for k in ("number", "client", "engineer", "revision", "date")],
        codes=COLUMN_ON_BEAM_CODES, assumptions=assumptions,
        inputs=_inputs(project, model, lang, units), cases=cases,
        case_headers=["ID", tr("report.item", lang), "P", "V", "V débil" if lang == "es"
                      else "V weak", "M", "M débil" if lang == "es" else "M weak", "T"],
        combinations=combinations, summary=summary,
        checks=[_block(r, lang, units) for r in governing.values()], ok=ok,
        footer=tr("report.generated", lang, generator=f"OpenConex {__version__}",
                  date=today.isoformat()),
        disclaimer=tr("report.disclaimer", lang), results=results,
        figures=column_on_beam_figures(project, lang, units))
