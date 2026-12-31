# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Generate the traceability matrix for the verification manual.

The catalog in ``docs/tecnico/04-verificaciones.md`` is the source of the
check identifiers and clauses.  This tool adds the evidence columns that the
catalog does not carry: the published reference, the automated test, the
independent calculation, the external comparison, the status and the risk.

Run from the repository root::

    python tools/generate_verification_matrix.py

The output is ``docs/verificacion/matriz-verificacion.csv``.  It is checked by
``tests/test_docs.py`` so every ``check.*`` message in the translation
catalogs has a row.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from openconex.i18n import catalog

ROOT = Path(__file__).parents[1]
CATALOG = ROOT / "docs" / "tecnico" / "04-verificaciones.md"
OUTPUT = ROOT / "docs" / "verificacion" / "matriz-verificacion.csv"

COLUMNS = ("check_id", "familia", "clausula", "formula", "referencia_publicada",
           "test", "calculo_independiente", "software_externo", "estado", "riesgo",
           "notas")

FAMILY = {
    "Placa base": "placa_base",
    "Placa embebida en concreto": "placa_embebida",
    "Doble ángulo apernado": "doble_angulo",
    "Doble ángulo con carga axial": "doble_angulo_axial",
    "Conexión sesgada de doble placa doblada": "placa_doblada",
    "Placa simple convencional": "placa_simple",
    "Placa sobre una columna HSS": "placa_hss",
    "Placa simple con carga axial": "placa_simple_axial",
    "Viga con destaje": "viga_destajada",
    "Refuerzo del destaje": "refuerzo_destaje",
    "Placa simple extendida": "placa_extendida",
    "Placa simple extendida con carga axial": "placa_extendida_axial",
    "Placa de extremo de corte": "placa_extremo",
    "Asiento no rigidizado apernado": "asiento",
    "Asiento rigidizado soldado": "asiento_rigidizado",
    "Conexión de corte: resultados comunes": "conexion_corte",
    "Conexiones de momento": "momento",
    "Momento a columnas HSS": "momento_hss",
    "Placas de extremo de momento": "placa_extremo_momento",
    "Conexiones al alma de la columna": "alma_columna",
    "Rigidización de la columna": "rigidizacion_columna",
    "Empalmes": "empalmes",
    "Apoyo de armadura": "apoyo_armadura",
    "Nudos de armadura HSS": "nudos_hss",
    "Viga sobre columna": "viga_sobre_columna",
    "Nudos de armadura con cartela": "nudos_cartela",
    "Cordón de armadura empalmado": "cordon_empalmado",
    "Apoyo de armadura sobre un asiento": "apoyo_armadura_asiento",
    "Apoyo de armadura contra una columna": "apoyo_armadura_columna",
    "Columna sobre viga": "columna_sobre_viga",
    "Arriostres": "arriostres",
    "Paredes de HSS": "hss",
    "Anclajes": "anclajes",
    "Pernos": "pernos",
    "Soldaduras": "soldaduras",
    "Elementos de conexión": "elementos",
    "Fuerzas concentradas": "fuerzas_concentradas",
}

REFERENCE = {
    "placa_base": "DG1 3.ª ed. (2024), ejemplos 4.7-1 a 4.7-15, B.2/B.3 y 5.3-1",
    "doble_angulo": "AISC DE v16.1, II.A-1A/1B, II.A-2A y II.A-3",
    "doble_angulo_axial": "AISC DE v16.1, II.A-1B",
    "placa_doblada": "AISC DE v16.1, II.A-10",
    "placa_hss": "AISC DG24 2.ª ed., ejemplos 5.1, 5.3 y 8.1; Manual Ec. 10-10",
    "placa_simple": "AISC DE v16.1, II.A-17A",
    "placa_simple_axial": "AISC DE v16.1, II.A-17B",
    "viga_destajada": "AISC DE v16.1, II.A-4, II.A-6 A/B y II.A-7",
    "refuerzo_destaje": "AISC DE v16.1, II.A-6 C/D",
    "placa_extendida": "AISC DE v16.1, II.A-19A",
    "placa_extendida_axial": "AISC DE v16.1, II.A-19B",
    "placa_extremo": "AISC DE v16.1, II.A-11A/B",
    "asiento": "AISC DE v16.1, II.A-12A, II.A-13 y II.A-16",
    "asiento_rigidizado": "AISC DE v16.1, II.A-14 y II.A-15",
    "conexion_corte": "—",
    "momento_hss": "AISC DG24 2.ª ed. (2024), ejemplos 6.2 a 6.5",
    "momento": "AISC DE v16.1, II.B-1, II.B-2 y II.B-3",
    "rigidizacion_columna": "AISC DG13 (1999, rev. 2003), ejemplos 6-1 y 6-3",
    "alma_columna": "AISC DG13, Apéndice D (reglas de detalle; sin ejemplo resuelto)",
    "placa_extremo_momento": ("AISC DG16 (2002, rev. 2016), ejemplos 3.2.1 a 4.2.5; "
                              "AISC DG4 2.ª ed., ejemplos 4E A, 4E B y 8ES"),
    "empalmes": "sin ejemplo publicado en el proyecto (AISC 360-22 Cap. J y F13)",
    "apoyo_armadura": ("sin ejemplo publicado: núcleo validado con AISC DG24 2.ª ed.; "
                       "grupo de pernos y líneas de fluencia con cálculo manual"),
    "viga_sobre_columna": ("AISC DG24 2.ª ed., ejemplo 6.1; sujeción lateral y otros casos con "
                           "cálculo manual"),
    "columna_sobre_viga": ("sin ejemplo publicado: §J10, pernos, palanca y soldaduras con "
                           "cálculo manual"),
    "arriostres": "AISC DG29 (2014), ejemplos 5.1 a 5.7",
    "placa_embebida": "ACI 349.2R-07, ejemplos B1(b) y B2(a); ACI 355.3R-11, ejemplos 10 y 12; "
                      "ensayos de Smithaniuk (2022)",
    "hss": "AISC DG24 2.ª ed., ejemplos 3.2, 3.3, 4.1 y 8.3",
    "anclajes": "ACI 318-19 Cap. 17; DG1 4.7-3 a 4.7-6 y 4.7-15",
    "pernos": "AISC 360-22 §J3; Manual Tablas 7-6 a 7-14 y 14-2",
    "soldaduras": "AISC 360-22 §J2; Manual Tablas 8-3 a 8-11",
    "elementos": "AISC 360-22 §J4",
    "fuerzas_concentradas": "AISC 360-22 §J10",
    "nudos_hss": "AISC DG24 2.ª ed., ejemplos 3.4, 3.5, 9.1 a 9.5 y 10.1 a 10.4",
    "cordon_empalmado": "NCHRP Project 12-84, Apéndice J",
    "nudos_cartela": "AISC DG29 (2014), ejemplo 5.9; AISC DG24 2.ª ed., ejemplos 7.2 y 8.1",
}

TEST = {
    "placa_base": "tests/base_plate/test_dg1_acceptance.py",
    "doble_angulo": "tests/connections/test_double_angle.py",
    "doble_angulo_axial": "tests/connections/test_double_angle_axial.py",
    "placa_doblada": "tests/connections/test_bent_plate.py",
    "placa_hss": "tests/connections/test_hss_face.py",
    "placa_simple": "tests/connections/test_single_plate.py",
    "placa_simple_axial": "tests/connections/test_single_plate_axial.py",
    "viga_destajada": "tests/connections/test_coped_beam.py",
    "refuerzo_destaje": "tests/connections/test_cope_reinforcement.py",
    "placa_extendida": "tests/connections/test_extended_single_plate.py",
    "placa_extendida_axial": "tests/connections/test_extended_single_plate_axial.py",
    "placa_extremo": "tests/connections/test_end_plate.py",
    "asiento": "tests/connections/test_seated.py; tests/connections/test_shear_project.py",
    "asiento_rigidizado": "tests/connections/test_stiffened_seat.py",
    "conexion_corte": "tests/connections/test_shear_project.py",
    "momento_hss": "tests/moment/test_hss_column.py",
    "momento": "tests/moment/test_fr_moment.py",
    "rigidizacion_columna": "tests/moment/test_column_stiffening_dg13.py",
    "alma_columna": "tests/moment/test_column_web.py",
    "placa_extremo_momento": ("tests/moment/test_end_plate_dg16.py; "
                              "tests/moment/test_end_plate_dg4.py"),
    "empalmes": "tests/splice/test_splice.py",
    "apoyo_armadura": "tests/truss/test_support.py",
    "nudos_hss": "tests/truss/test_hss_joint.py",
    "viga_sobre_columna": "tests/beam_on_column/test_support.py",
    "nudos_cartela": "tests/truss/test_gusset_joint.py",
    "cordon_empalmado": "tests/truss/test_chord_splice.py",
    "apoyo_armadura_asiento": "tests/truss/test_truss_seat.py",
    "apoyo_armadura_columna": "tests/truss/test_column_gusset.py",
    "columna_sobre_viga": "tests/column_on_beam/test_support.py",
    "arriostres": "tests/bracing/test_corner.py; tests/bracing/test_brace.py",
    "hss": "tests/kernel/test_hss_dg24.py",
    "anclajes": "tests/kernel/test_anchors.py; tests/kernel/test_studs.py",
    "placa_embebida": "tests/embedded_plate/test_check.py; tests/embedded_plate/test_plate.py; "
                      "tests/embedded_plate/test_experiments.py",
    "pernos": "tests/kernel/test_bolts.py",
    "soldaduras": "tests/kernel/test_welds.py",
    "elementos": "tests/kernel/test_elements.py",
    "fuerzas_concentradas": "tests/kernel/test_local.py",
}

# Beam on column: checks compared with AISC DG24 (2nd ed.) Example 6.1.
BEAM_ON_COLUMN_DG24 = {f"beam_on_column.{k}" for k in (
    "bolt_tension", "flange_prying", "plate_prying", "web_yielding", "web_crippling",
    "column_wall_yielding", "column_wall_crippling", "column_weld")}

# Specific overrides for tests that live in another file.
BUTT_TEST = "tests/splice/test_butt_plate.py"

_HSS_SEAT_PARTIAL = ("sin ejemplo resuelto de asiento sobre HSS: valores de la tabla 10-15 "
                     "y espesores mínimos (ec. 9-6) del Manual 16.ª ed., ec. 10-5 con "
                     "cálculo manual")

BRACING_SEISMIC = {f"bracing.{k}" for k in (
    "seismic_force", "ductility", "web_ductility", "slenderness", "net_area", "reinforcement_grade",
    "hinge_clearance", "beam_weld_ductility", "column_weld_ductility", "rotation_gap",
    "seismic_web_bolts", "seismic_web_plate_shear_yielding", "seismic_web_plate_shear_rupture",
    "seismic_web_plate_block_shear", "seismic_web_weld", "seismic_web_support_rupture")}

BRACING_BOLTED = {f"bracing.{k}" for k in (
    "bolts_lap", "lap_shear_yield", "lap_shear_rupture", "lap_yield", "lap_rupture",
    "lap_block_shear", "lap_eccentric", "gusset_eccentric", "tube_clearance", "lap_width",
    "bolt_gage_min_spacing", "bolt_gage_max_spacing", "gusset_beam_rupture",
    "gusset_beam_block_shear", "gusset_beam_block_shear_axial",
    "gusset_beam_block_shear_interaction", "beam_flange_prying", "beam_flange_gage",
    "beam_bolts_inside", "clearance_beam_connection", "clearance_angles",
    *(f"{part}_bolt_{key}" for part in ("gusset_beam", "beam_flange")
      for key in ("min_spacing", "max_spacing", "min_edge", "max_edge")))}

# Bracing checks compared with the seismic examples of the Seismic Design Manual and DG29.
BRACING_SEISMIC_EXAMPLES = {f"bracing.{k}" for k in (
    "brace_weld", "hss_wall_shear", "whitmore_yield", "whitmore_buckling",
    "column_web_yielding", "column_web_crippling", "seismic_force", "ductility",
    "slenderness", "net_area", "hinge_clearance", "beam_weld_ductility",
    "column_weld_ductility")}
_SEISMIC_EXAMPLES = ("AISC Seismic Design Manual 3.ª ed., ejemplos 5.2.4, 5.3.9 y 5.3.10; "
                     "AISC DG29 (2014), ejemplo 6.1a")

# W-shape braces, and those compared with a published example.
BRACING_W = {f"bracing.{k}" for k in (
    "bolts_brace_web", "bolts_web_part", "web_block_shear", "web_part_yield",
    "web_part_rupture", "web_part_block_shear", "web_part_compression", "web_part_fit",
    "web_part_weld", "web_part_base_metal", "web_part_weld_min_size",
    "web_part_weld_max_size", "web_part_weld_min_length", "bolts_gusset_claw",
    "gusset_claw_block_shear", "gusset_claw_strip", "bolts_brace_flange", "bolts_claw",
    "flange_block_shear", "claw_yield", "claw_rupture", "claw_block_shear",
    "claw_compression", "claw_weld", "claw_base_metal", "claw_weld_min_size",
    "claw_weld_max_size", "claw_weld_min_length", "claw_eccentricity", "claw_fit",
    "brace_flange_gage", "brace_gap")}
BRACING_W_EXAMPLES = {f"bracing.{k}" for k in (
    "bolts_brace_web", "web_block_shear", "web_part_yield", "web_part_rupture")}
_W_EXAMPLES = "AISC DG29 (2014), ejemplo 5.5"

# Chevron joints (beam midspan) and those compared with a published example.
BRACING_CHEVRON = {f"bracing.{k}" for k in (
    "gusset_middle", "gusset_free_edge", "clearance_braces", "angles_on_gusset",
    "stiffener_compression", "stiffener_bearing", "stiffener_tension",
    "stiffener_flange_weld", "stiffener_weld", "stiffener_web_shear",
    "stiffener_width", "stiffener_thickness", "stiffener_weld_min_size",
    "stiffener_weld_min_length", "beam_shear", "beam_flexure", "beam_compression",
    "beam_interaction")}
BRACING_CHEVRON_EXAMPLES = {f"bracing.{k}" for k in (
    "gusset_middle", "gusset_free_edge", "beam_shear", "beam_flexure", "beam_interaction")}
_CHEVRON_EXAMPLES = ("AISC DG29 (2014), ejemplo 5.9; AISC Seismic Design Manual 3.ª ed., "
                     "ejemplos 5.3.4 y 5.3.7; Sabelli y Saxey (2021)")

# Seismic design of the chevron joints and of their beam.
BRACING_CHEVRON_SEISMIC = {f"bracing.{k}" for k in (
    "beam_unbalanced_force", "beam_flange_ductility", "beam_web_ductility",
    "beam_brace_spacing", "beam_bracing_strength", "beam_bracing_stiffness")}
BRACING_CHEVRON_SEISMIC_EXAMPLES = {f"bracing.{k}" for k in (
    "beam_unbalanced_force", "beam_bracing_strength", "beam_bracing_stiffness")}
_CHEVRON_SEISMIC_EXAMPLES = "AISC Seismic Design Manual 3.ª ed., ejemplos 5.3.2 a 5.3.4"

HSS_FACE = (
    *(f"single_plate.{k}" for k in (
        "hss_wall_slenderness", "hss_flat_width", "hss_wall_punching",
        "hss_wall_plastification", "hss_wall_interaction", "hss_wall_shear_yielding",
        "hss_wall_shear_rupture", "through_weld", "through_weld_min_size")),
    "double_angle.hss_flat_width", "double_angle.hss_corner_reach")
"""Limit states of the wall of an HSS column (DG24 Examples 5.1 to 5.3)."""
TEST_OVERRIDE = {
    **dict.fromkeys(BRACING_W, "tests/bracing/test_wbrace.py"),
    **dict.fromkeys(("bracing.angle_base_metal", "bracing.weld_max_size"),
                    "tests/truss/test_gusset_joint.py"),
    **dict.fromkeys(BRACING_CHEVRON, "tests/bracing/test_chevron.py"),
    **dict.fromkeys(BRACING_CHEVRON_SEISMIC, "tests/bracing/test_chevron_seismic.py"),
    **dict.fromkeys(BRACING_BOLTED, "tests/bracing/test_bolted.py"),
    **dict.fromkeys(BRACING_SEISMIC, "tests/bracing/test_seismic.py"),
    "bracing.web_ductility": "tests/bracing/test_seismic_wbrace.py",
    **dict.fromkeys(BRACING_SEISMIC_EXAMPLES, "tests/bracing/test_seismic_examples.py"),
    **dict.fromkeys(HSS_FACE, "tests/connections/test_hss_face.py"),
    **{k: "tests/connections/test_hss_seat.py" for k in (
        "seated.hss_flat_width", "seated.hss_wall_rupture", "stiffened_seat.hss_flat_width",
        "stiffened_seat.hss_wall")},
    "base_plate.biaxial": "tests/base_plate/test_biaxial.py",
    "base_plate.embedded_moment": "tests/base_plate/test_embedded_base.py",
    "base_plate.face_plate_bearing": "tests/base_plate/test_embedded_base.py",
    "base_plate.face_plate_thickness": "tests/base_plate/test_embedded_base.py",
    "base_plate.face_plate_seismic": "tests/base_plate/test_embedded_base.py",
    "base_plate.lug_shear_yielding": "tests/base_plate/test_shear_lug.py",
    "base_plate.lug_shear_rupture": "tests/base_plate/test_shear_lug.py",
    "base_plate.lug_flexural_yielding": "tests/base_plate/test_shear_lug.py",
    "base_plate.lug_flexural_rupture": "tests/base_plate/test_shear_lug.py",
    "base_plate.lug_weld": "tests/base_plate/test_shear_lug.py",
    "base_plate.lug_plate_bending": "tests/base_plate/test_shear_lug.py",
    "base_plate.lug_anchor_embedment": "tests/base_plate/test_shear_lug.py",
    "base_plate.anchor_rebar_clearance": "tests/base_plate/test_anchor_reinforcement.py",
    "bolt_group.eccentric": "tests/kernel/test_bolt_group_manual.py",
    "shear_connection.beam_shear_yielding": "tests/connections/test_beam_web_shear.py",
    "moment.column_web_compression_buckling": "tests/moment/test_end_plate_dg4.py",
    "moment.column_panel_zone": "tests/moment/test_column_stiffening_dg13.py",
    "weld_group.eccentric": "tests/kernel/test_weld_group.py",
    "prying.tension": "tests/kernel/test_prying.py",
    "prying.min_thickness": "tests/kernel/test_prying.py",
    "plate.yield_line": "tests/kernel/test_bolt_normal.py",
}

# Checks with a documented difference or a partial reference.
DIFFERENCE = {
    "single_plate.bolts": ("C = 3,556/4,06 frente a 3,54/4,07 interpolado (II.A-17A/17B); "
                           "el cálculo independiente de II.A-17A da C = 3,556 y 58,7/39,1 kip"),
    "double_angle.block_shear_axial": "forma U en vez de L (II.A-1B), algo conservador",
    "extended_plate.flexural_rupture": "Z_net = 12,75 in³ frente a 12,8 in³ (II.A-19A)",
    "moment.end_plate_bolt_shear": (
        "agujeros de AISC 360-22 y desgarro hacia el borde en todas las filas exteriores "
        "(DG4 4E B y 8ES no lo consideran); ver docs/tecnico/07-validacion.md"),
    "moment.continuity_plate_web_shear": (
        "DG13 6-3 Solución A omite el recorte en l_min (1,23 in); la Solución B lo suma"),
    "moment.end_plate_bolt_rupture": (
        "DG16 3.2.4 y 4.2.3: la Guía publica un valor distinto del que da su diagrama del "
        "Apéndice B; ver docs/tecnico/07-validacion.md"),
}

_DG16_PARTIAL = ("los ejemplos de la DG16 no la calculan; usa las fórmulas de AISC 360-22 "
                 "validadas en tests/kernel")
_WEB_PARTIAL = ("sin ejemplo publicado: fórmulas de AISC 360-22 contrastadas con cálculos "
                "manuales en tests/moment/test_column_web.py")
_EMBEDDED_PARTIAL = "sin ejemplo publicado: cálculo manual en tests/embedded_plate y test_studs.py"
PARTIAL: dict[str, str] = {
    **{f"embedded_plate.{k}": _EMBEDDED_PARTIAL for k in (
        "breakout_shear_side", "breakout_shear_couple", "bearing", "plate_bending",
        "plate_bearing_bending", "member_flexure", "stud_spacing", "stud_diameter",
        "stud_back_cover", "stud_side_cover", "tab_on_plate", "reinforcement_distance",
        "stretch_length")},
    "anchor.shear_reinforcement": _EMBEDDED_PARTIAL,
    "anchor.shear_reinforcement_development": _EMBEDDED_PARTIAL,
    **{k: _HSS_SEAT_PARTIAL for k in (
        "seated.hss_flat_width", "seated.hss_wall_rupture", "stiffened_seat.hss_flat_width",
        "stiffened_seat.hss_wall")},
    **dict.fromkeys(("single_plate.hss_wall_interaction", "double_angle.hss_corner_reach"),
                    "criterio geométrico o del programa: cálculo manual en test_hss_face.py"),
    "double_angle.compression": ("sin ejemplo publicado: modelo de la placa simple en "
                                 "compresión (II.A-19B) con cálculo manual"),
    "local.web_sidesway_buckling": ("sin ejemplo publicado en el proyecto: Ec. J10-6 y "
                                    "J10-7 contrastadas con cálculo manual"),
    "plate.yield_line": ("sin ejemplo publicado: mecanismo de líneas de fluencia "
                         "contrastado con cálculo manual"),
    **{f"moment.web_connection_{k}": _WEB_PARTIAL for k in (
        "plate_yielding_top", "plate_yielding_bottom", "weld_top", "weld_bottom", "fit")},
    "moment.end_plate_shear_yielding": _DG16_PARTIAL,
    "moment.end_plate_shear_rupture": _DG16_PARTIAL,
    "moment.end_plate_web_weld_shear": _DG16_PARTIAL,
    "moment.end_plate_web_weld_tension": _DG16_PARTIAL,
    "moment.end_plate_flange_weld": _DG16_PARTIAL,
}

_SPLICE_PARTIAL = ("sin ejemplo publicado: comparado con el cálculo independiente "
                   "docs/verificacion/calculos/empalmes.py o con las fórmulas del núcleo")
SPLICE_CALC = "docs/verificacion/calculos/empalmes.py"
SPLICE_INDEPENDENT = (
    "flange_bolts", "upper_flange_bolts", "lower_flange_bolts",
    "flange_plate_tension_yielding", "flange_plate_tension_rupture",
    "flange_plate_compression", "beam_flange_block_shear", "beam_flexural_rupture",
    "web_plate_shear_yielding", "web_plate_shear_rupture", "web_plate_block_shear",
    "web_plate_flexural_yielding", "web_plate_flexural_rupture", "column_flange_bearing",
    "column_web_bearing")

_ANGLE_PARTIAL = ("sin ejemplo publicado del empalme: cálculo manual del empalme de cuerda "
                  "2L de una nave (contrastado con un modelo de elementos finitos de otro "
                  "programa); U y rotura del angular con AISC Design Examples D.2")
ANGLE_TEST = "tests/splice/test_angle.py"
ANGLE_INDEPENDENT = (
    "v_bolts_a", "v_bolts_b", "h_bolts_a", "h_bolts_b", "member_a_tension_yielding",
    "member_b_tension_yielding", "member_a_tension_rupture", "member_b_tension_rupture",
    "h_block_shear_a", "h_block_shear_b", "v_element_tension_rupture",
    "h_element_tension_rupture", "h_element_interaction", "v_element_compression")

HSS_TEST = "tests/splice/test_hss.py"
HSS_REFERENCE = "AISC DG24 2.ª ed., ejemplos 7.2, 7.3 y 7.4"
_HSS_PARTIAL = ("sin ejemplo publicado del empalme completo con momento: bridas con "
                "momento, dos lados, soldadura directa, placa intermedia y placa en cruz "
                "por comportamiento y cálculo manual")
STIFFENER_TEST = "tests/kernel/test_stiffener_dg39.py"
STIFFENER_REFERENCE = "AISC DG39, ejemplo 5.3-2 (rigidizador 4ES)"
STIFFENER_RULES = ("thickness", "length", "slenderness", "weld_plate", "weld_flange",
                   "weld_member")
HSS_STIFFENER_TEST = "tests/splice/test_hss_stiffeners.py"
_PANEL_PARTIAL = ("interpretación del programa: no hay ejemplo publicado de brida HSS "
                  "rigidizada; mecanismos de líneas de fluencia con cálculo manual y "
                  "comparación con CalculiX en OpenFEMConex")


def _stiffener_rule(check_id: str) -> bool:
    """Stiffener rules validated with Design Guide 39 Example 5.3-2."""
    if check_id.startswith("moment.end_plate_stiffener_"):
        return True
    key = check_id.removeprefix("hss_splice.stiffener_")
    return check_id.startswith("hss_splice.stiffener_") and key.rsplit("_", 1)[0] in \
        STIFFENER_RULES


SIDE_TEST = "tests/splice/test_hss_side_plates.py"
SIDE_REFERENCE = ("AISC Manual 16.ª ed., Tabla 7-1 (corte del perno); ecuaciones de "
                  "§J3.11, §J4, §J5.2 y §D3")
_SIDE_PARTIAL = ("sin ejemplo publicado del empalme HSS con cubreplacas laterales: "
                 "cálculo manual de las ecuaciones y equilibrio del reparto")


HSS_VALIDATED = (
    "round_plate_a", "round_plate_b", "bolts_tension", "weld_a_develops_wall",
    "weld_b_develops_wall", "prying_a", "prying_b", "prying_limit_a", "prying_limit_b",
    "tributary_a", "tributary_b", "weld_a", "weld_b", "tube_a_net_rupture",
    "tube_b_net_rupture", "through_plate_weld_a", "through_plate_weld_b")

NO_APLICA = {"shear_connection.axial_compression", "shear_connection.axial_unsupported"}

CROSS = "docs/verificacion/calculos/placa_extendida_viga_destajada.py"

INDEPENDENT = {
    "seated.bearing_length": "docs/verificacion/calculos/asientos.py",
    "seated.shear_yielding": "docs/verificacion/calculos/asientos.py",
    "seated.flexural_yielding": "docs/verificacion/calculos/asientos.py",
    "seated.bolts": "docs/verificacion/calculos/asientos.py",
    "seated.weld": "docs/verificacion/calculos/asientos.py",
    "stiffened_seat.weld": "docs/verificacion/calculos/asientos.py",
    "double_angle.bolts_beam": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "double_angle.bolts_support": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "double_angle.angle_shear_yielding": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "double_angle.angle_shear_rupture": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "double_angle.block_shear_beam": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "double_angle.block_shear_support": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "single_plate.bolts": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "single_plate.shear_yielding": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "single_plate.shear_rupture": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "single_plate.block_shear": "docs/verificacion/calculos/doble_angulo_placa_simple.py",
    "base_plate.bearing": "docs/verificacion/calculos/placa_base.py",
    "base_plate.thickness_compression": "docs/verificacion/calculos/placa_base.py",
    "base_plate.thickness_tension": "docs/verificacion/calculos/placa_base.py",
    "base_plate.biaxial": "docs/verificacion/calculos/placa_base.py",
    "anchor.steel_tension": "docs/verificacion/calculos/anclajes.py",
    "anchor.concrete_breakout_tension": "docs/verificacion/calculos/anclajes.py",
    "anchor.pullout": "docs/verificacion/calculos/anclajes.py",
    "anchor.concrete_breakout_shear": "docs/verificacion/calculos/anclajes.py",
    "anchor.reinforcement": "docs/verificacion/calculos/anclajes.py",
    "anchor.reinforcement_development": "docs/verificacion/calculos/anclajes.py",
    "anchor.reinforcement_straight_development": "docs/verificacion/calculos/anclajes.py",
    "anchor.reinforcement_embedment": "docs/verificacion/calculos/anclajes.py",
    "coped_beam.flexure": CROSS,
    "coped_beam.shear_yielding": CROSS,
    "coped_beam.shear_rupture": CROSS,
    "coped_beam.block_shear": CROSS,
    "extended_plate.bolts": CROSS,
    "extended_plate.max_thickness": CROSS,
    "extended_plate.shear_yielding": CROSS,
    "extended_plate.shear_rupture": CROSS,
    "extended_plate.block_shear": CROSS,
    "extended_plate.flexural_yielding": CROSS,
    "extended_plate.flexural_ltb": CROSS,
    "extended_plate.interaction": CROSS,
    "extended_plate.flexural_rupture": CROSS,
    "local.flange_bending": "tests/kernel/test_local.py (valores manuales)",
    "local.web_yielding": "tests/kernel/test_local.py (valores manuales)",
    "local.web_crippling": "tests/kernel/test_local.py (valores manuales)",
    "local.web_compression_buckling": "tests/kernel/test_local.py (valores manuales)",
    "local.panel_zone": "tests/kernel/test_local.py (valores manuales)",
}

NOTES = {
    "shear_connection.axial_compression": "No implementado; capacidad 0 y estado no cumple.",
    "shear_connection.axial_unsupported": "Tipo sin procedimiento axial; capacidad 0.",
    "base_plate.face_plate_seismic": "AISC 341-22; no forma parte de los 20 ejemplos DG1.",
    "prying.tension": "Biblioteca; usado por el doble ángulo con carga axial.",
    "prying.min_thickness": "Biblioteca; usado por el doble ángulo con carga axial.",
    "seated.top_angle_leg": "Detalle de estabilidad; no toma carga.",
    "seated.top_angle_thickness": "Detalle de estabilidad; no toma carga.",
    "seated.top_angle_length": "Detalle de estabilidad; no toma carga.",
    "seated.top_angle_bolts": "Detalle de estabilidad; no toma carga.",
    "seated.top_angle_weld": "Detalle de estabilidad; no toma carga.",
    "stiffened_seat.seat_plate_width": "Detalle estándar de II.A-14.",
    "stiffened_seat.seat_plate_thickness": "Detalle estándar de II.A-14.",
    "stiffened_seat.seat_plate_weld": "Detalle estándar de II.A-14.",
    "stiffened_seat.seat_plate_weld_length": "Detalle estándar de II.A-14.",
    "coped_beam.block_shear": ("Fórmula validada con II.A-4; el doble destaje de II.A-18 "
                               "no cambia la geometría del bloque de corte."),
    "coped_beam.flexure": ("Rama λ > 2λ_p contrastada con un caso sintético de alma "
                           "delgada; no hay ejemplo publicado."),
}

DETAIL = (
    "top_angle", "weld_size", "weld_max_size", "max_thickness", "leh", "lev",
    "min_spacing", "max_spacing", "min_edge", "max_edge", "clearance",
    "support_thickness", "beam_web_thickness", "plate_thickness", "compact",
    "seat_plate_width", "seat_plate_thickness", "seat_plate_weld_length",
    "stud_spacing", "stud_diameter", "stud_back_cover", "stud_side_cover", "tab_on_plate",
    "reinforcement_distance", "stiffener_thickness", "anchor_plate_edge", "anchor_column_clearance",
    "anchor_lug_clearance", "anchor_rebar_clearance", "a2_over_a1",
)

# Bracing checks whose value is compared with a published example.
BRACING_VALIDATED = {f"bracing.{k}" for k in (
    "member_yield", "member_rupture", "bolts_gusset", "angle_block_shear",
    "gusset_block_shear", "beam_weld", "gusset_beam_edge", "beam_web_yielding",
    "beam_web_crippling", "column_web_yield_line")} | BRACING_SEISMIC_EXAMPLES | \
    BRACING_CHEVRON_EXAMPLES | BRACING_W_EXAMPLES | BRACING_CHEVRON_SEISMIC_EXAMPLES
_BRACING_PARTIAL = ("la DG29 no da un valor comparable: cálculo manual o fórmulas del núcleo "
                    "ya validadas")

_BRACING_SEISMIC_PARTIAL = "sin ejemplo publicado contrastado: cálculo manual"

# HSS truss joints without a published value to compare with.
_JOINT_PARTIAL = "la DG24 no da un valor comparable: cálculo manual"
JOINT_PARTIAL = {f"hss_joint.{k}" for k in (
    "chord_shear", "chord_distortion", "chord_section", "weld_min_size")}

# Truss joints with a gusset: only these are compared with a published value.
GUSSET_JOINT_VALIDATED = {f"gusset_joint.{k}" for k in (
    "member_yield", "member_rupture", "gusset_free_edge", "chord_plastification",
    "chord_end_distance")}
_GUSSET_JOINT_PARTIAL = "sin ejemplo publicado del nudo completo: cálculo manual o fórmulas " \
    "de los arriostres ya validadas"

# Moment connections to HSS columns: only these are compared with a published value.
HSS_MOMENT_VALIDATED = {f"hss_moment.{k}" for k in (
    "beam_flexural_rupture", "flange_bolts", "flange_plate_tension_yielding",
    "flange_plate_tension_rupture", "flange_plate_block_shear", "beam_flange_block_shear",
    "wall_plastification", "wall_punching", "sidewall_yielding", "sidewall_crippling",
    "flange_yielding", "diaphragm_yielding", "diaphragm_rupture", "diaphragm_compression",
    "column_weld", "column_wall_thickness", "stem_yielding", "stem_rupture",
    "stem_block_shear", "tee_flange_bending", "tee_stem_yielding")}
_HSS_MOMENT_PARTIAL = "sin valor publicado comparable: cálculo manual, criterio del programa o " \
    "fórmula ya validada en otra conexión"

# Spliced chords and truss supports: no published example, each with what it is compared to.
TRUSS_END_PARTIAL = {
    "cordon_empalmado": "sin ejemplo publicado: fórmula de NCHRP 12-84, estática y cálculo manual",
    "apoyo_armadura_asiento": "sin ejemplo publicado: estática, cálculo manual y funciones ya "
                              "validadas",
    "apoyo_armadura_columna": "sin ejemplo publicado del nudo: cálculo manual o unión de los "
                              "arriostres ya validada",
}

HIGH_FAMILIES = set(FAMILY.values()) - {"conexion_corte"}

# The catalog uses a wildcard for the five stability-angle checks.
WILDCARD = {
    "seated.top_angle_*": [
        ("seated.top_angle_leg", "Ala del ángulo superior ≥ 4 in",
         "Manual Parte 10, detalle estándar"),
        ("seated.top_angle_thickness", "Espesor ≥ 1/4 in",
         "Manual Parte 10, detalle estándar"),
        ("seated.top_angle_length", "Largo ≥ 4 in",
         "Manual Parte 10, detalle estándar"),
        ("seated.top_angle_bolts", "Pernos por ala ≥ 2 (asiento apernado)",
         "Manual Parte 10, detalle estándar"),
        ("seated.top_angle_weld", "Soldadura ≥ 3/16 in (asiento soldado)",
         "Manual Parte 10, detalle estándar"),
    ],
}


def parse_catalog() -> dict[str, tuple[str, str, str]]:
    """Return check_id -> (family, description, clause)."""
    text = CATALOG.read_text(encoding="utf-8")
    section = ""
    info: dict[str, tuple[str, str, str]] = {}
    for line in text.splitlines():
        heading = re.match(r"^#{2,3}\s+(.*)$", line)
        if heading:
            section = heading.group(1).strip()
            continue
        row = re.match(r"^\|\s*`([^`]+)`", line)
        if not row:
            continue
        if row.group(1) == "id":
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        description = cells[1] if len(cells) > 1 else ""
        clause = cells[2] if len(cells) > 2 else "—"
        # a row may list several ids that share description and clause
        for check_id in re.findall(r"`([^`]+)`", cells[0]):
            if check_id in WILDCARD:
                for expanded, text_id, text_clause in WILDCARD[check_id]:
                    info[expanded] = (section, text_id, text_clause)
                continue
            info[check_id] = (section, description, clause)
    return info


def family_of(section: str) -> str:
    for prefix, family in FAMILY.items():
        if section.startswith(prefix):
            return family
    return "otros"


def status_of(check_id: str, family: str) -> str:
    if check_id in NO_APLICA:
        return "no aplica"
    if check_id in DIFFERENCE:
        return "diferencia aceptada"
    if check_id.startswith("hss_splice.") and check_id.removeprefix(
            "hss_splice.") in HSS_VALIDATED:
        return "validado"
    if _stiffener_rule(check_id):
        return "validado"
    if family == "arriostres":
        return "validado" if check_id in BRACING_VALIDATED else "parcial"
    if check_id in JOINT_PARTIAL:
        return "parcial"
    if family == "viga_sobre_columna":
        return "validado" if check_id in BEAM_ON_COLUMN_DG24 else "parcial"
    if family == "nudos_cartela":
        return "validado" if check_id in GUSSET_JOINT_VALIDATED else "parcial"
    if family == "momento_hss":
        return "validado" if check_id in HSS_MOMENT_VALIDATED else "parcial"
    if family in TRUSS_END_PARTIAL:
        return "parcial"
    if check_id in PARTIAL or family in {"empalmes", "apoyo_armadura",
                                         "columna_sobre_viga"}:
        return "parcial"
    if family in {"pernos", "soldaduras", "elementos", "fuerzas_concentradas"}:
        return "validado"
    if family == "anclajes":
        return "validado"
    if family == "conexion_corte":
        return "no aplica"
    return "validado"


def risk_of(check_id: str, family: str, status: str) -> str:
    if status == "no aplica":
        return "bajo"
    if any(token in check_id for token in DETAIL):
        return "bajo"
    if family == "fuerzas_concentradas":
        return "bajo"
    if family in {"pernos", "soldaduras", "elementos"}:
        return "medio" if status == "validado" else "alto"
    if status in {"parcial", "pendiente"}:
        return "alto"
    if status == "diferencia aceptada":
        return "medio"
    return "medio"


def main() -> int:
    info = parse_catalog()
    ids = [key.removeprefix("check.") for key in catalog("es")
           if key.startswith("check.")]
    rows = []
    for check_id in ids:
        section, description, clause = info.get(
            check_id, ("Otros", "Ver catálogo técnico", "—"))
        family = family_of(section)
        status = status_of(check_id, family)
        angle = check_id.startswith("angle_splice.")
        hss = check_id.startswith("hss_splice.")
        side = check_id.startswith("hss_splice.side_")
        rule = _stiffener_rule(check_id)
        ribs = check_id.startswith(("hss_splice.stiffener", "hss_splice.stiffened"))
        note = DIFFERENCE.get(check_id) or PARTIAL.get(check_id) or (
            _PANEL_PARTIAL if check_id.startswith("hss_splice.stiffened_panel") else None) or (
            None if status == "validado" else _ANGLE_PARTIAL if angle else _SIDE_PARTIAL
            if side else _HSS_PARTIAL
            if hss else _SPLICE_PARTIAL if family == "empalmes"
            else _BRACING_SEISMIC_PARTIAL if check_id in BRACING_SEISMIC
            else _BRACING_SEISMIC_PARTIAL if check_id in BRACING_CHEVRON
            else _BRACING_PARTIAL if family == "arriostres"
            else _JOINT_PARTIAL if check_id in JOINT_PARTIAL
            else _GUSSET_JOINT_PARTIAL if family == "nudos_cartela"
            else _HSS_MOMENT_PARTIAL if family == "momento_hss"
            else TRUSS_END_PARTIAL.get(family))
        if note:
            description = f"{description} ({note})"
        notes = NOTES.get(check_id, "")
        if check_id.startswith("local."):
            notes = ("Solo biblioteca; no integrado en las rutas de diseño actuales. "
                     "Validado con valores manuales de §J10.")
        rows.append({
            "check_id": check_id,
            "familia": family,
            "clausula": clause,
            "formula": description,
            "referencia_publicada": "—" if check_id == "bracing.web_ductility"
            else STIFFENER_REFERENCE if rule else SIDE_REFERENCE if side
            else HSS_REFERENCE if hss
            else _SEISMIC_EXAMPLES if check_id in BRACING_SEISMIC_EXAMPLES
            else _CHEVRON_EXAMPLES if check_id in BRACING_CHEVRON
            else _CHEVRON_SEISMIC_EXAMPLES if check_id in BRACING_CHEVRON_SEISMIC_EXAMPLES
            else _W_EXAMPLES if check_id in BRACING_W
            else REFERENCE.get(family, "—"),
            "test": BUTT_TEST if check_id.startswith("splice.butt_") else STIFFENER_TEST
            if rule else HSS_STIFFENER_TEST if ribs else SIDE_TEST if side else ANGLE_TEST
            if angle else HSS_TEST if hss else TEST_OVERRIDE.get(
                check_id, TEST.get(family, "—")),
            "calculo_independiente": INDEPENDENT.get(check_id) or (
                BUTT_TEST if check_id.startswith("splice.butt_") else None) or (
                ANGLE_TEST if angle and check_id.removeprefix("angle_splice.")
                in ANGLE_INDEPENDENT else None) or (
                SIDE_TEST if side else HSS_TEST if hss else None) or (
                SPLICE_CALC if check_id.removeprefix("splice.") in SPLICE_INDEPENDENT
                and check_id.startswith("splice.") else "pendiente"),
            "software_externo": "pendiente",
            "estado": status,
            "riesgo": risk_of(check_id, family, status),
            "notas": notes,
        })
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["estado"]] = counts.get(row["estado"], 0) + 1
    print(f"{OUTPUT.relative_to(ROOT)}: {len(rows)} checks")
    print(", ".join(f"{key}={value}" for key, value in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
