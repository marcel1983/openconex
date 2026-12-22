# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Report content of an HSS splice project."""

from __future__ import annotations

import datetime as dt

from openconex import __version__
from openconex.connections.splice.hss import HSSSplice, check_hss_splice, detailing_checks
from openconex.core.checks import CheckResult, Status
from openconex.core.loads import combine
from openconex.core.model import HSSKind
from openconex.i18n import tr
from openconex.io.hss_splice_project import hss_forces, tube_grade
from openconex.io.project import Project
from openconex.report.builder import Report, Row, _block, factor_expression, fmt
from openconex.units import Kind, UnitSystem

__all__ = ["HSS_SPLICE_CODES", "build_hss_splice_report", "check_hss_splice_project",
           "hss_splice_figures"]

HSS_SPLICE_CODES = [
    "ANSI/AISC 360-22, Specification for Structural Steel Buildings",
    "AISC Design Guide 24, 2nd ed., Hollow Structural Section Connections",
    "AISC Design Guide 39, Stiffening of Wide-Flange Columns at Moment Connections "
    "(stiffener detailing)",
    "ASCE/SEI 7-22, Minimum Design Loads and Associated Criteria, Chapter 2",
]


def check_hss_splice_project(project: Project, model: HSSSplice | None = None
                             ) -> list[CheckResult]:
    """Every check of the HSS splice in every combination, plus the detailing."""
    model = model or project.hss_splice_model()
    forces = project.case_forces()
    results: list[CheckResult] = []
    for combo in project.load_combinations():
        f = hss_forces(combine(combo, forces))
        results += check_hss_splice(model, f, combo.method, combo.name)
    return results + detailing_checks(model)


def _inputs(project: Project, s: HSSSplice, lang: str, units: UnitSystem) -> list[Row]:
    sp = project.require_hss_splice()

    def q(value, kind=Kind.LENGTH):
        return fmt(value, kind, units)

    round_ = s.tube_a.kind is HSSKind.ROUND
    rows = [Row([tr("input.hss_splice_kind", lang), tr(f"hss_splice.kind.{s.kind}", lang)]),
            Row([tr("input.tube_a", lang), f"{s.tube_a.name} ({tube_grade(sp)})"]),
            Row([tr("input.tube_b", lang), f"{s.tube_b.name} ({tube_grade(sp)})"]),
            Row([tr("input.grade", lang), sp.grade]),
            Row([tr("input.electrode", lang), sp.electrode]),
            Row([tr("input.finished_ends", lang),
                 tr("report.yes" if sp.finished_ends else "report.no", lang)])]

    def size(width: float, depth: float) -> str:
        return f"Ø {q(width)}" if round_ else f"{q(width)} × {q(depth)}"

    if s.flange is not None:
        f = s.flange
        rows.append(Row([tr("input.end_plates", lang),
                         f"PL {q(f.plate_a.thickness, Kind.THICKNESS)} / "
                         f"{q(f.plate_b.thickness, Kind.THICKNESS)} × {size(f.width, f.depth)}"]))
        if round_:
            layout = f"{f.count}"
        else:
            parts = []
            if f.rows_y:
                parts.append(f"2 × {f.rows_y} @ {q(f.pitch_y)}")
            if f.rows_z:
                parts.append(f"2 × {f.rows_z} @ {q(f.pitch_z)}")
            layout = " + ".join(parts)
        rows.append(Row([tr("input.bolts", lang),
                         f"{layout} × Ø {q(f.bolt.diameter)} {f.bolt.grade}, b = {q(f.b)}"
                         + (f"; {tr('input.slip_critical', lang)} ({f.slip_class.value})"
                            if f.slip_critical else "")]))
        rows.append(Row([tr("input.tube_weld", lang),
                         f"{q(f.weld_a.size, Kind.THICKNESS)} / "
                         f"{q(f.weld_b.size, Kind.THICKNESS)}"]))
    if s.groove is not None:
        g = s.groove
        rows.append(Row([tr("input.groove_weld", lang),
                         g.weld.upper() + (f", E = {q(g.throat, Kind.THICKNESS)}"
                                           if g.weld == "pjp" else "")]))
    if s.butt is not None:
        p = s.butt
        rows.append(Row([tr("input.hss_butt_plate", lang),
                         f"PL {q(p.plate.thickness, Kind.THICKNESS)} × {size(p.width, p.depth)}"]))
        rows.append(Row([tr("input.tube_weld", lang),
                         f"{q(p.weld_a.size, Kind.THICKNESS)} / "
                         f"{q(p.weld_b.size, Kind.THICKNESS)}"]))
    if s.through is not None:
        p = s.through
        text = f"PL {q(p.plate.thickness, Kind.THICKNESS)} × {q(p.width)}"
        if p.cross_width:
            text += f" + PL {q(p.plate.thickness, Kind.THICKNESS)} × {q(p.cross_width)}"
        rows.append(Row([tr("input.through_plate", lang), text + f"; g = {q(p.gap)}"]))
        rows.append(Row([tr("input.tube_weld", lang),
                         f"{q(p.weld_size, Kind.THICKNESS)} × 4 × {q(p.weld_length)}"]))
    if s.side is not None:
        sd = s.side
        for name, pair in (("z", sd.plates_z), ("y", sd.plates_y)):
            if pair is None:
                continue
            rows.append(Row([tr(f"input.side_plates_{name}", lang),
                             f"2 PL {q(pair.plate.thickness, Kind.THICKNESS)} × "
                             f"{q(pair.width)}; 2 × {pair.lines} × {pair.rows} @ "
                             f"{q(pair.spacing)}"]))
        bolt = f"Ø {q(sd.bolt.diameter)} {sd.bolt.grade}"
        if sd.blind is not None:
            bolt = f"{tr('input.blind_bolt', lang)} {sd.blind.name or ''} Ø {q(sd.bolt.diameter)}"
        rows.append(Row([tr("input.bolts", lang), bolt]))
    st = (s.flange.stiffeners if s.flange else s.butt.stiffeners if s.butt else None)
    if st is not None:
        rows.append(Row([tr("input.hss_stiffeners", lang),
                         f"PL {q(st.thickness, Kind.THICKNESS)}"]))
    return rows


def hss_splice_figures(project: Project, lang: str, units: UnitSystem) -> list:
    from openconex.drawing.hss_splice import HSSSpliceDrawing, hss_splice_dxf
    from openconex.report.figures import Figure, dxf_to_svg, svg_to_png

    info = project.info
    options = HSSSpliceDrawing(title=info.name, number=info.number, revision=info.revision,
                               date=info.date)
    svg = dxf_to_svg(hss_splice_dxf(project.hss_splice_model(), units, lang, options))
    figures = [Figure("elevation", tr("report.figure_elevation", lang), svg,
                      png=svg_to_png(svg))]
    from openconex.geometry3d.base_plate import isometric_svg, occ_available
    if occ_available():
        from openconex.geometry3d.hss_splice import hss_splice_parts
        svg = isometric_svg(hss_splice_parts(project.hss_splice_model()))
        if svg:
            figures.append(Figure("isometric", tr("report.figure_isometric", lang), svg,
                                  png=svg_to_png(svg)))
    return figures


def build_hss_splice_report(project: Project, today: dt.date | None = None) -> Report:
    info = project.info
    lang, units = info.language, info.unit_system()
    model = project.hss_splice_model()
    combos = project.load_combinations()
    results = check_hss_splice_project(project, model)
    governing: dict[str, CheckResult] = {}
    for r in results:
        if r.applicable and (r.id not in governing or r.ratio > governing[r.id].ratio):
            governing[r.id] = r
    ok = all(r.status is not Status.NG for r in results if r.applicable)

    def q(value, kind):
        return fmt(value, kind, units)

    sp = project.require_hss_splice()
    forces = project.case_forces()
    cases = [Row([c.name, tr(f"load.{c.type.value}", lang), q(f.P, Kind.FORCE),
                  q(f.V2, Kind.FORCE), q(f.M3, Kind.MOMENT), q(f.V3, Kind.FORCE),
                  q(f.M2, Kind.MOMENT), q(f.T, Kind.MOMENT)])
             for c, f in zip(project.cases, forces.values(), strict=True)]
    combinations = [Row([c.name, c.method.value, factor_expression(c.factors),
                         tr("report.custom_source", lang) if c.source == "custom" else c.source])
                    for c in combos]
    summary = [Row([tr(r.text_id, lang), r.combo, q(r.demand, r.kind), q(r.capacity, r.kind),
                    f"{r.ratio:.3f}"], r.status.value) for r in governing.values()]
    group = "flange" if sp.kind.flange else sp.kind.value
    assumptions = [tr("report.assumption_hss_splice", lang),
                   tr(f"report.assumption_hss_splice_{group}", lang),
                   tr("report.assumption_hss_splice_scope", lang)]
    today = today or dt.date.today()
    return Report(
        language=lang, units=units, title=tr("report.title", lang),
        subtitle=f"{tr('report.subtitle_hss_splice', lang)}: "
                 f"{tr(f'hss_splice.kind.{sp.kind}', lang)}",
        info=[(tr("report.project", lang), info.name or "—")] + [
            (tr(f"report.{k}", lang), getattr(info, k) or "—")
            for k in ("number", "client", "engineer", "revision", "date")],
        codes=HSS_SPLICE_CODES, assumptions=assumptions,
        inputs=_inputs(project, model, lang, units), cases=cases,
        case_headers=["ID", tr("report.item", lang), "P", "V", "M", "V_weak", "M_weak", "T"],
        combinations=combinations, summary=summary,
        checks=[_block(r, lang, units) for r in governing.values()], ok=ok,
        footer=tr("report.generated", lang, generator=f"OpenConex {__version__}",
                  date=today.isoformat()),
        disclaimer=tr("report.disclaimer", lang), results=results,
        figures=hss_splice_figures(project, lang, units))
