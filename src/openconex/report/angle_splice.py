# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Report content of an angle splice project (single angle L or double angle 2L)."""

from __future__ import annotations

import datetime as dt

from openconex import __version__
from openconex.connections.splice.angle import (
    AngleSplice,
    check_angle_splice,
    detailing_checks,
)
from openconex.core.checks import CheckResult, Status
from openconex.core.loads import combine
from openconex.i18n import tr
from openconex.io.angle_splice_project import LegSpliceInput, angle_forces
from openconex.io.project import Project
from openconex.report.builder import Report, Row, _block, factor_expression, fmt
from openconex.units import Kind, UnitSystem

__all__ = ["ANGLE_SPLICE_CODES", "angle_splice_figures", "build_angle_splice_report",
           "check_angle_splice_project"]

ANGLE_SPLICE_CODES = [
    "ANSI/AISC 360-22, Specification for Structural Steel Buildings",
    "AISC Steel Construction Manual, 16th ed., Parts 7 and 9",
    "ASCE/SEI 7-22, Minimum Design Loads and Associated Criteria, Chapter 2",
]


def check_angle_splice_project(project: Project, model: AngleSplice | None = None
                               ) -> list[CheckResult]:
    """Every check of the angle splice in every combination, plus the detailing."""
    model = model or project.angle_splice_model()
    forces = project.case_forces()
    results: list[CheckResult] = []
    for combo in project.load_combinations():
        f = angle_forces(combine(combo, forces))
        results += check_angle_splice(model, f, combo.method, combo.name)
    return results + detailing_checks(model)


def _leg_text(project: Project, leg: LegSpliceInput, nested: bool, units: UnitSystem
              ) -> tuple[str, str]:
    """(bolts, element) of one spliced leg."""
    def q(value, kind=Kind.LENGTH):
        return fmt(project.quantity(value, kind), kind, units)

    lines = f"{leg.lines} × " if leg.lines > 1 else ""
    bolts = (f"2 × {lines}{leg.rows} × Ø {q(leg.bolt.diameter)} {leg.bolt.grade} @ "
             f"{q(leg.spacing)}, g = {q(leg.gage)}"
             + (f" + {q(leg.gage2)}" if leg.lines > 1 else "")
             + f"; l_e {q(leg.lev_member)} / {q(leg.lev_plate)}")
    element = "" if nested else f"PL {q(leg.thickness, Kind.THICKNESS)} × {q(leg.width)}"
    return bolts, element


def _inputs(project: Project, model: AngleSplice, lang: str, units: UnitSystem
            ) -> list[Row]:
    sp = project.require_angle_splice()
    double = "2" if sp.kind.double else ""
    rows = [Row([tr("input.angle_splice_kind", lang), tr(f"angle_splice.kind.{sp.kind}", lang)]),
            Row([tr("input.member_a", lang),
                 f"{double}{model.member_a.name} ({sp.member_grade})"]),
            Row([tr("input.member_b", lang),
                 f"{double}{model.member_b.name} ({sp.member_grade})"]),
            Row([tr("input.gap", lang), fmt(model.joint_gap, Kind.LENGTH, units)])]
    if sp.kind.double:
        rows.append(Row([tr("input.back_gap", lang), fmt(model.back_gap, Kind.LENGTH, units)]))
    rows.append(Row([tr("input.grade", lang), sp.grade]))
    if sp.splice_angle is not None:
        rows.append(Row([tr("input.splice_angle", lang), sp.splice_angle]))
    for name in ("v", "h"):
        leg = getattr(sp, name)
        if leg is None:
            continue
        bolts, element = _leg_text(project, leg, sp.kind.nested, units)
        if element:
            rows.append(Row([tr(f"input.angle_plate_{name}", lang), element]))
        rows.append(Row([tr(f"input.angle_bolts_{name}", lang), bolts]))
    fillers = model.central_filler or model.nested_filler
    if fillers > 0:
        rows.append(Row([tr("input.angle_filler", lang), fmt(fillers, Kind.THICKNESS, units)
                         + (f" ({tr('input.filler_developed', lang)})"
                            if sp.filler_developed else "")]))
    if sp.slip_critical:
        rows.append(Row([tr("input.slip_critical", lang),
                         f"{tr('report.yes', lang)} ({sp.slip_class.value})"]))
    return rows


def angle_splice_figures(project: Project, lang: str, units: UnitSystem) -> list:
    from openconex.drawing.angle_splice import AngleSpliceDrawing, angle_splice_dxf
    from openconex.report.figures import Figure, dxf_to_svg, svg_to_png

    info = project.info
    options = AngleSpliceDrawing(title=info.name, number=info.number,
                                 revision=info.revision, date=info.date)
    svg = dxf_to_svg(angle_splice_dxf(project.angle_splice_model(), units, lang, options))
    figures = [Figure("elevation", tr("report.figure_elevation", lang), svg,
                      png=svg_to_png(svg))]
    from openconex.geometry3d.base_plate import isometric_svg, occ_available
    if occ_available():
        from openconex.geometry3d.angle_splice import angle_splice_parts
        svg = isometric_svg(angle_splice_parts(project.angle_splice_model()))
        if svg:
            figures.append(Figure("isometric", tr("report.figure_isometric", lang), svg,
                                  png=svg_to_png(svg)))
    return figures


def build_angle_splice_report(project: Project, today: dt.date | None = None) -> Report:
    info = project.info
    lang, units = info.language, info.unit_system()
    model = project.angle_splice_model()
    combos = project.load_combinations()
    results = check_angle_splice_project(project, model)
    governing: dict[str, CheckResult] = {}
    for r in results:
        if r.applicable and (r.id not in governing or r.ratio > governing[r.id].ratio):
            governing[r.id] = r
    ok = all(r.status is not Status.NG for r in results if r.applicable)

    def q(value, kind):
        return fmt(value, kind, units)

    sp = project.require_angle_splice()
    forces = project.case_forces()
    cases = [Row([c.name, tr(f"load.{c.type.value}", lang), q(f.P, Kind.FORCE),
                  q(f.V2, Kind.FORCE), q(f.M3, Kind.MOMENT), q(f.V3, Kind.FORCE),
                  q(f.M2, Kind.MOMENT)])
             for c, f in zip(project.cases, forces.values(), strict=True)]
    combinations = [Row([c.name, c.method.value, factor_expression(c.factors),
                         tr("report.custom_source", lang) if c.source == "custom" else c.source])
                    for c in combos]
    summary = [Row([tr(r.text_id, lang), r.combo, q(r.demand, r.kind), q(r.capacity, r.kind),
                    f"{r.ratio:.3f}"], r.status.value) for r in governing.values()]
    assumptions = [tr("report.assumption_angle_splice", lang),
                   tr(f"report.assumption_angle_splice_{sp.kind}", lang),
                   tr("report.assumption_angle_splice_scope", lang)]
    today = today or dt.date.today()
    return Report(
        language=lang, units=units, title=tr("report.title", lang),
        subtitle=f"{tr('report.subtitle_angle_splice', lang)}: "
                 f"{tr(f'angle_splice.kind.{sp.kind}', lang)}",
        info=[(tr("report.project", lang), info.name or "—")] + [
            (tr(f"report.{k}", lang), getattr(info, k) or "—")
            for k in ("number", "client", "engineer", "revision", "date")],
        codes=ANGLE_SPLICE_CODES, assumptions=assumptions,
        inputs=_inputs(project, model, lang, units), cases=cases,
        case_headers=["ID", tr("report.item", lang), "P", "V", "M", "V_weak", "M_weak"],
        combinations=combinations, summary=summary,
        checks=[_block(r, lang, units) for r in governing.values()], ok=ok,
        footer=tr("report.generated", lang, generator=f"OpenConex {__version__}",
                  date=today.isoformat()),
        disclaimer=tr("report.disclaimer", lang), results=results,
        figures=angle_splice_figures(project, lang, units))
