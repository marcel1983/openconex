# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Report content of a beam-to-column moment connection project."""

from __future__ import annotations

import datetime as dt

from openconex import __version__
from openconex.connections.moment.fr_moment import FlangeDetail, check_moment_envelope
from openconex.core.checks import CheckResult, Status
from openconex.i18n import tr
from openconex.io.project import Project
from openconex.report.builder import Report, Row, _block, factor_expression, fmt
from openconex.units import Kind, UnitSystem

__all__ = ["MOMENT_CODES", "build_moment_report", "moment_figures"]

MOMENT_CODES = [
    "ANSI/AISC 360-22, Specification for Structural Steel Buildings",
    "AISC Steel Construction Manual, 16th ed., Parts 7 to 12",
    "AISC Design Guide 16, Flush and Extended Multiple-Row Moment End-Plate Connections "
    "(2002, rev. 2016)",
    "ASCE/SEI 7-22, Minimum Design Loads and Associated Criteria, Chapter 2",
]
SEISMIC_CODES = [
    "ANSI/AISC 358-22, Prequalified Connections for Special and Intermediate Steel Moment "
    "Frames for Seismic Applications",
    "ANSI/AISC 341-22, Seismic Provisions for Structural Steel Buildings",
]


def _plate_weld(project: Project, plate, units: UnitSystem) -> str:
    """Size of the fillets of a flange plate at the column, or CJP without them."""
    size = plate.weld_to_column
    size = 0.0 if size is None else project.quantity(size, Kind.THICKNESS)
    return fmt(size, Kind.THICKNESS, units) if size > 0 else "CJP"


def _inputs(project: Project, lang: str, units: UnitSystem) -> list[Row]:
    mc = project.require_moment_connection()
    model = project.moment_model()

    def q(value, kind=Kind.LENGTH):
        return fmt(project.quantity(value, kind), kind, units)

    rows = [
        Row([tr("input.mc_type", lang), tr(f"moment.type.{mc.type.value}", lang)]),
        Row([tr("input.beam", lang), f"{model.beam.name} ({model.beam.grade})"]),
        Row([tr("input.column", lang), f"{model.column.name} ({model.column.grade})"]),
        Row([tr("input.support", lang), tr(f"input.support_{mc.support.value}", lang)]),
        Row([tr("input.grade", lang), mc.grade]),
        Row([tr("input.electrode", lang), mc.electrode]),
    ]
    w = mc.web
    if w is not None:
        rows.append(Row([tr("input.web_plate", lang),
                         f"PL {q(w.thickness, Kind.THICKNESS)} × {q(w.length)}; {w.rows} × Ø "
                         f"{q(w.bolt.diameter)} {w.bolt.grade} @ {q(w.spacing)}; "
                         f"l_ev {q(w.lev)}, l_eh {q(w.leh)}; {q(w.weld, Kind.THICKNESS)}"]))
    e = mc.end_plate
    if mc.type is FlangeDetail.END_PLATE and e is not None:
        ep = model.end_plate
        rows.append(Row([tr("input.end_plate_layout", lang),
                         tr(f"moment.layout.{e.layout.value}", lang)]))
        dims = [f"b_p = {q(e.width)}", f"g = {q(e.gage)}", f"p_f = {q(e.pf)}"]
        for name, label in (("pb", "p_b"), ("pf_o", "p_f,o"), ("pext", "p_ext"),
                            ("ps_o", "p_s,o"), ("stiffener_thickness", "t_s"), ("ps", "p_s")):
            if getattr(e, name) is not None:
                dims.append(f"{label} = {q(getattr(e, name))}")
        rows.append(Row([tr("input.moment_end_plate", lang),
                         f"PL {q(e.thickness, Kind.THICKNESS)} × {q(e.width)}; "
                         + ", ".join(dims)]))
        tight = tr("input.snug_tight" if e.snug_tight else "input.pretensioned", lang)
        rows.append(Row([tr("input.bolts", lang),
                         f"{ep.tension_bolts} × Ø {q(e.bolt.diameter)} {e.bolt.grade} "
                         f"({tight})"]))
        welds = [f"{tr('input.weld_web', lang)}: "
                 + (q(e.web_weld, Kind.THICKNESS) if e.web_weld is not None else "CJP"),
                 f"{tr('input.weld_flanges', lang)}: "
                 + (q(e.flange_weld, Kind.THICKNESS) if e.flange_weld is not None else "CJP")]
        if e.flange_weld is None and e.weld_reinforcement is not None:
            welds.append(f"{tr('input.weld_reinforcement', lang)}: "
                         f"{q(e.weld_reinforcement, Kind.THICKNESS)}")
        rows.append(Row([tr("input.weld", lang), "; ".join(welds)]))
        if mc.doubler_plate is not None:
            rows.append(Row([tr("input.doubler_plate", lang),
                             q(mc.doubler_plate, Kind.THICKNESS)]))
        if mc.continuity_plate is not None:
            rows.append(Row([tr("input.continuity_plate", lang),
                             q(mc.continuity_plate, Kind.THICKNESS)]))
    for key, plate in (("top_plate", mc.top), ("bottom_plate", mc.bottom)):
        if plate is None:
            continue
        text = (f"PL {q(plate.thickness, Kind.THICKNESS)} × {q(plate.width)}; "
                f"{_plate_weld(project, plate, units)} → {tr('input.column', lang)}")
        if plate.weld_to_beam is not None:
            text += (f"; {q(plate.weld_to_beam, Kind.THICKNESS)} × "
                     f"{q(plate.weld_length)} → {tr('input.beam', lang)}")
        rows.append(Row([tr(f"input.{key}", lang), text]))
    if mc.type is FlangeDetail.BOLTED_FLANGE_PLATE:
        rows.append(Row([tr("input.flange_bolts", lang),
                         f"2 × {mc.rows} × Ø {q(mc.bolt.diameter)} {mc.bolt.grade} @ "
                         f"{q(mc.spacing)}, g = {q(mc.gage)}, l_ev {q(mc.plate_lev)} / "
                         f"{q(mc.beam_lev)}"]))
    sz = mc.seismic
    if sz is not None:
        sm = model.seismic
        rows.append(Row([tr("input.seismic_connection", lang),
                         f"{tr(f'seismic.connection.{sz.connection.value}', lang)}; "
                         f"{tr(f'seismic.system.{sz.system.value}', lang)}"]))
        data = [f"L_cf = {q(sz.span)}",
                f"w_u = {fmt(sm.gravity_load, Kind.FORCE_PER_LENGTH, units)}",
                f"V_g = {fmt(sm.gravity_shear, Kind.FORCE, units)}",
                f"P_uc = {fmt(sm.column_axial, Kind.FORCE, units)}",
                f"R_y = {sm.Ry_beam:g} / {sm.Ry_column:g}"]
        for name, label in (("rbs_a", "a"), ("rbs_b", "b"), ("rbs_c", "c"), ("bfp_s1", "S_1"),
                            ("stiffener_thickness", "t_s")):
            if getattr(sz, name) is not None:
                data.append(f"{label} = {q(getattr(sz, name))}")
        rows.append(Row([tr("input.seismic_data", lang), ", ".join(data)]))
    return rows


def moment_figures(project: Project, lang: str, units: UnitSystem) -> list:
    from openconex.drawing.moment import MomentDrawing, moment_dxf
    from openconex.report.figures import Figure, dxf_to_svg, svg_to_png

    info = project.info
    options = MomentDrawing(title=info.name, number=info.number, revision=info.revision,
                            date=info.date)
    svg = dxf_to_svg(moment_dxf(project.moment_model(), units, lang, options))
    figures = [Figure("elevation", tr("report.figure_elevation", lang), svg,
                      png=svg_to_png(svg))]
    from openconex.geometry3d.base_plate import isometric_svg, occ_available
    if occ_available():
        from openconex.geometry3d.moment import moment_parts
        svg = isometric_svg(moment_parts(project.moment_model()))
        if svg:
            figures.append(Figure("isometric", tr("report.figure_isometric", lang), svg,
                                  png=svg_to_png(svg)))
    return figures


def build_moment_report(project: Project, today: dt.date | None = None) -> Report:
    info = project.info
    lang, units = info.language, info.unit_system()
    model = project.moment_model()
    combos = project.load_combinations()
    results = check_moment_envelope(model, combos, project.case_forces(),
                                    project.column_forces())
    governing: dict[str, CheckResult] = {}
    for r in results:
        if r.applicable and (r.id not in governing or r.ratio > governing[r.id].ratio):
            governing[r.id] = r
    ok = all(r.status is not Status.NG for r in results if r.applicable)

    def q(value, kind):
        return fmt(value, kind, units)

    forces = project.case_forces()
    mc = project.require_moment_connection()
    end_plate = mc.type is FlangeDetail.END_PLATE
    column = project.column_forces()
    cases = [Row([c.name, tr(f"load.{c.type.value}", lang), q(f.V2, Kind.FORCE),
                  q(f.M3, Kind.MOMENT)] + ([q(f.P, Kind.FORCE)] if end_plate else [])
                 + ([q(column[c.name].V2, Kind.FORCE), q(column[c.name].P, Kind.FORCE)]
                    if mc.panel_zone else []))
             for c, f in zip(project.cases, forces.values(), strict=True)]
    combinations = [Row([c.name, c.method.value, factor_expression(c.factors),
                         tr("report.custom_source", lang) if c.source == "custom" else c.source])
                    for c in combos]
    summary = [Row([tr(r.text_id, lang), r.combo, q(r.demand, r.kind), q(r.capacity, r.kind),
                    f"{r.ratio:.3f}"], r.status.value) for r in governing.values()]
    if end_plate:
        assumptions = [tr("report.assumption_end_plate", lang),
                       tr("report.assumption_end_plate_column", lang),
                       tr("report.assumption_moment_scope", lang)]
    else:
        assumptions = [tr("report.assumption_moment_force", lang),
                       tr("report.assumption_moment_scope", lang)]
    if mc.type is FlangeDetail.WELDED_FLANGE:
        assumptions.append(tr("report.assumption_moment_cjp", lang))
    if mc.seismic is not None:
        assumptions += [tr("report.assumption_aisc358", lang),
                        tr("report.assumption_aisc358_scope", lang)]
    today = today or dt.date.today()
    return Report(
        language=lang, units=units, title=tr("report.title", lang),
        subtitle=f"{tr('report.subtitle_moment', lang)}: "
                 f"{tr(f'moment.type.{mc.type.value}', lang)}",
        info=[(tr("report.project", lang), info.name or "—")] + [
            (tr(f"report.{k}", lang), getattr(info, k) or "—")
            for k in ("number", "client", "engineer", "revision", "date")],
        codes=MOMENT_CODES + (SEISMIC_CODES if mc.seismic else []),
        assumptions=assumptions, inputs=_inputs(project, lang, units),
        cases=cases,
        case_headers=["ID", tr("report.item", lang), "V", "M"] + (["P"] if end_plate else [])
        + (["V_c", "P_c"] if mc.panel_zone else []),
        combinations=combinations, summary=summary,
        checks=[_block(r, lang, units) for r in governing.values()], ok=ok,
        footer=tr("report.generated", lang, generator=f"OpenConex {__version__}",
                  date=today.isoformat()),
        disclaimer=tr("report.disclaimer", lang), results=results,
        figures=moment_figures(project, lang, units))
