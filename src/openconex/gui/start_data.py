# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Connection families, subtypes and starter projects for the gallery.

The gallery is a UI layer: it only builds a valid :class:`Project` with sensible
defaults and then opens the existing editor.  The calculation engine is not
touched.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from openconex.io.project import Project

BASE_PLATE_EXPOSED: dict[str, Any] = {
    "info": {"name": "Placa base expuesta", "language": "es", "units": "US"},
    "base_plate": {
        "column": "W14X90", "column_grade": "ASTM A992",
        "plate_grade": "ASTM A572 Gr. 50",
        "N": "24 in", "B": "22 in", "tp": "1.5 in", "fc": "4 ksi",
        "A2_over_A1": 1.0, "grout": "1.5 in", "rod_diameter": "3/4 in",
        "rod_grade": "ASTM F1554 Gr. 36", "rods_per_side": 2,
        "f": "9 in", "rod_spacing": "12 in", "hef": "18 in",
    },
    "cases": [
        {"name": "D", "type": "D", "P": "100 kip", "M": "500 kip*in"},
        {"name": "L", "type": "L", "P": "160 kip", "M": "800 kip*in"},
    ],
    "combinations": {"methods": ["LRFD", "ASD"]},
}

BASE_PLATE_EMBEDDED: dict[str, Any] = {
    "info": {"name": "Base empotrada Tipo I", "language": "es", "units": "US"},
    "base_plate": {
        "connection_type": "embedded", "column": "W14X176",
        "column_grade": "ASTM A992", "plate_grade": "ASTM A572 Gr. 50",
        "pressure_model": "rectangular", "bearing_area_model": "plate",
        "fc": "4 ksi",
        "embedded_base": {
            "embedment": "22 in", "foundation_width": "60 in",
            "face_plate_thickness": "1 in", "beta1": 0.85,
        },
    },
    "cases": [{"name": "S1", "type": "E", "P": "250 kip", "M": "700 kip*ft",
               "V": "96 kip"}],
    "combinations": {
        "include_code": False,
        "custom": [{"name": "S1-LRFD", "method": "LRFD",
                    "factors": {"S1": 1.0}, "source": "DG1 5.3-1"}],
    },
}

BASE_PLATE_WEAK: dict[str, Any] = {
    "info": {"name": "Base débil sísmica", "language": "es", "units": "US"},
    "base_plate": {
        "column": "W12X96", "column_grade": "ASTM A992",
        "N": "20 in", "B": "20 in", "tp": "2.5 in",
        "plate_grade": "ASTM A572 Gr. 50", "pressure_model": "rectangular",
        "bearing_area_model": "plate", "fc": "4 ksi", "A2_over_A1": 4.0,
        "bearing_area": "3.21 in**2", "grout": "1.5 in",
        "rod_diameter": "1 in", "rod_grade": "ASTM F1554 Gr. 55",
        "rods_per_side": 3, "f": "8 in", "rod_spacing": "16 in", "hef": "24 in",
        "seismic": True,
        "weak_base": {"reduced_diameter": "0.75 in", "stretch_length": "8 in",
                      "Rt": 1.2},
    },
    "cases": [{"name": "S1", "type": "E", "P": "376 kip", "M": "3600 kip*in",
               "V": "50 kip"}],
    "combinations": {
        "include_code": False,
        "custom": [{"name": "S1-LRFD", "method": "LRFD",
                    "factors": {"S1": 1.0}, "source": "DG1 6.4-1"}],
    },
}

SHEAR_BASE: dict[str, Any] = {
    "info": {"name": "Conexión de corte", "language": "es", "units": "US"},
    "shear_connection": {
        "type": "single_plate", "beam": "W16X50", "support": "W14X90",
        "support_element": "flange", "grade": "ASTM A572 Gr. 50",
        "electrode": "E70XX", "bolt": {"diameter": "3/4 in"},
        "rows": 4, "spacing": "3 in", "length": "11.5 in",
        "thickness": "1/4 in", "lev": "1.25 in", "leh": "1.5 in",
        "a": "3 in", "weld": "3/16 in",
    },
    "cases": [
        {"name": "D", "type": "D", "V": "8 kip"},
        {"name": "L", "type": "L", "V": "25 kip"},
    ],
    "combinations": {"methods": ["LRFD", "ASD"]},
}

SHEAR_OVERRIDES: dict[str, dict[str, Any]] = {
    "double_angle": {
        # Three rows fit the 8.5 in angle: 2 x 1.25 + 2 x 3 = 8.5 in.
        "rows": 3, "length": "8.5 in", "leh": "1.25 in",
        "leh_support": "1.25 in", "support_element": "web",
    },
    "single_plate": {},
    "extended_single_plate": {
        "rows": 5, "length": "14.5 in", "thickness": "3/4 in",
        "leh": "1.75 in", "a": "9.75 in", "lines": 2, "gage": "3 in",
        "weld": "1/2 in", "beam_leh": "1.75 in", "support_element": "web",
    },
    "end_plate": {
        "length": "11.5 in", "leh": "1.5 in", "weld": "3/16 in",
    },
    "seated": {
        "length": "8 in", "thickness": "5/8 in", "leg": "4 in", "bolts": 4,
        "support_element": "web",
    },
    "stiffened_seat": {
        "width": "7 in", "length": "15 in", "thickness": "5/8 in",
        "weld": "5/16 in", "support_element": "web",
    },
    "skewed_bent_plate": {
        "beam": "W16X77", "support": "W27X94", "support_element": "web",
        "grade": "ASTM A36", "bolt": {"diameter": "7/8 in"}, "rows": 3,
        "length": "8 1/2 in", "thickness": "7/16 in", "lev": "1 1/4 in",
        "leh": "1 1/4 in", "weld": "1/4 in", "weld_return": "2 1/2 in",
        "weld_offset": "3 5/8 in", "row_distance": "6 in",
        "load_offset": "2 1/4 in", "share_b": 0.66,
        "plate_a_width": "7 1/4 in", "plate_b_width": "6 3/4 in",
        "plate_a_leg": "4 7/16 in", "plate_b_leg": "3 9/16 in",
        "bend_radius": "9/16 in", "skew": "6:12",
    },
}


@dataclass(frozen=True)
class Subtype:
    id: str
    label: str
    description: str
    asset: str


@dataclass(frozen=True)
class Family:
    id: str
    label: str
    description: str
    asset: str
    subtypes: tuple[Subtype, ...] = ()
    enabled: bool = True
    badge: str = ""


def _subtypes(definitions: tuple[tuple[str, str, str, str], ...]) -> tuple[Subtype, ...]:
    return tuple(Subtype(*definition) for definition in definitions)


BASE_PLATE_SUBTYPES = _subtypes((
    ("exposed", "Placa base expuesta",
     "Columna sobre una placa de acero apoyada en concreto.",
     "base_plate_exposed"),
    ("embedded", "Base empotrada Tipo I",
     "La columna se empotra en el concreto y el momento se resiste por apoyo "
     "horizontal.",
     "base_plate_embedded"),
    ("weak", "Base débil sísmica",
     "Anclajes dúctiles de sección reducida para formar una rótula.",
     "base_plate_weak"),
))

SHEAR_SUBTYPES = _subtypes((
    ("double_angle", "Doble ángulo apernado",
     "Dos ángulos apernados al alma de la viga y al apoyo.",
     "shear_double_angle"),
    ("single_plate", "Placa simple",
     "Una placa soldada al apoyo y apernada al alma de la viga.",
     "shear_single_plate"),
    ("extended_single_plate", "Placa simple extendida",
     "Placa alta con una o dos líneas de pernos, para mayor excentricidad.",
     "shear_extended_plate"),
    ("end_plate", "Placa de extremo de corte",
     "Placa soldada al extremo del alma de la viga y apernada al apoyo.",
     "shear_end_plate"),
    ("seated", "Asiento no rigidizado",
     "La viga apoya en un ángulo de asiento; el ángulo superior estabiliza.",
     "shear_seated"),
    ("stiffened_seat", "Asiento rigidizado",
     "Placa de asiento sobre un rigidizador soldado al apoyo.",
     "shear_stiffened_seat"),
    ("skewed_bent_plate", "Placa doblada en esviaje",
     "Dos placas dobladas para vigas que llegan con esviaje.",
     "shear_skewed_bent_plate"),
))

SHEAR_BEAM_SUBTYPES = tuple(
    Subtype(subtype.id, subtype.label, subtype.description,
            f"shear_beam_{subtype.id}")
    for subtype in SHEAR_SUBTYPES
)

SPLICE_BEAM: dict[str, Any] = {
    "info": {"name": "Empalme de viga", "language": "es", "units": "US"},
    "splice": {
        "type": "beam", "beam": "W21X62",
        "flange": {"bolt": {"diameter": "7/8 in"}, "rows": 4, "spacing": "3 in",
                   "gage": "5.5 in", "width": "8 in", "thickness": "5/8 in",
                   "lev_member": "1.5 in", "lev_plate": "1.5 in"},
        "web": {"bolt": {"diameter": "7/8 in"}, "rows": 5, "spacing": "3 in",
                "height": "15 in", "thickness": "3/8 in", "lev_member": "1.5 in",
                "leh_plate": "1.5 in"}},
    "cases": [{"name": "D", "type": "D", "V": "15 kip", "M": "75 kip*ft"},
              {"name": "L", "type": "L", "V": "30 kip", "M": "150 kip*ft"}],
    "combinations": {"methods": ["LRFD", "ASD"]},
}
SPLICE_COLUMN: dict[str, Any] = {
    "info": {"name": "Empalme de columna", "language": "es", "units": "US"},
    "splice": {
        "type": "column", "upper": "W14X90", "lower": "W14X132", "grade": "ASTM A36",
        "flange": {"bolt": {"diameter": "7/8 in"}, "rows": 3, "spacing": "3 in",
                   "gage": "5.5 in", "width": "14 in", "thickness": "1/2 in",
                   "lev_member": "1.5 in", "lev_plate": "1.5 in"},
        "web": {"bolt": {"diameter": "7/8 in"}, "rows": 3, "spacing": "3 in",
                "height": "9 in", "thickness": "3/8 in", "lev_member": "1.5 in",
                "leh_plate": "1.5 in"}},
    "cases": [{"name": "D", "type": "D", "P": "180 kip", "V": "4 kip", "M": "20 kip*ft"},
              {"name": "L", "type": "L", "P": "120 kip", "V": "6 kip", "M": "30 kip*ft"},
              {"name": "W", "type": "W", "P": "-60 kip", "V": "15 kip",
               "M": "140 kip*ft", "V_weak": "10 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
_ANGLE_LEG: dict[str, Any] = {
    "bolt": {"diameter": "3/4 in"}, "rows": 3, "spacing": "3 in", "gage": "2.5 in",
    "lev_member": "1.5 in", "lev_plate": "1.5 in", "width": "3 in", "thickness": "3/8 in"}
ANGLE_SPLICE_L: dict[str, Any] = {
    "info": {"name": "Empalme de angular", "language": "es", "units": "US"},
    "angle_splice": {
        "kind": "both_legs", "member_a": "L4X4X1/2", "grade": "ASTM A36",
        "v": copy.deepcopy(_ANGLE_LEG), "h": copy.deepcopy(_ANGLE_LEG)},
    "cases": [{"name": "D", "type": "D", "P": "-15 kip"},
              {"name": "L", "type": "L", "P": "-25 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
ANGLE_SPLICE_2L: dict[str, Any] = {
    "info": {"name": "Empalme de doble angular", "language": "es", "units": "US"},
    "angle_splice": {
        "kind": "double_plates", "member_a": "L6X6X3/8", "back_gap": "3 in",
        "v": {"bolt": {"diameter": "5/8 in"}, "rows": 3, "spacing": "2 in",
              "gage": "3 in", "lev_member": "1 1/8 in", "lev_plate": "1 1/4 in",
              "width": "5 1/2 in", "thickness": "5/8 in"},
        "h": {"bolt": {"diameter": "5/8 in"}, "rows": 2, "lines": 2, "spacing": "2 in",
              "gage": "2 in", "gage2": "2 1/2 in", "lev_member": "1 in",
              "lev_plate": "1 3/8 in", "width": "5 1/2 in", "thickness": "5/8 in"}},
    "cases": [{"name": "D", "type": "D", "P": "-27 kip"},
              {"name": "L", "type": "L", "P": "-34 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
HSS_SPLICE_ROUND: dict[str, Any] = {
    "info": {"name": "Empalme de HSS redondo", "language": "es", "units": "US"},
    "hss_splice": {
        "kind": "round_flange", "tube_a": "HSS6.625X0.375",
        "flange": {"bolt": {"diameter": "7/8 in"}, "count": 6, "b": "1.5 in",
                   "width": "12.625 in", "thickness": "3/4 in", "weld": "1/2 in"}},
    "cases": [{"name": "D", "type": "D", "P": "-25 kip"},
              {"name": "L", "type": "L", "P": "-75 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
HSS_SPLICE_RECT: dict[str, Any] = {
    "info": {"name": "Empalme de HSS rectangular", "language": "es", "units": "US"},
    "hss_splice": {
        "kind": "flange_four_sides", "tube_a": "HSS6X6X3/8",
        "flange": {"bolt": {"diameter": "3/4 in"}, "rows_y": 2, "rows_z": 2,
                   "pitch_y": "3 in", "pitch_z": "3 in", "b": "1.5 in", "width": "12 in",
                   "depth": "12 in", "thickness": "1/2 in", "weld": "5/16 in"}},
    "cases": [{"name": "D", "type": "D", "P": "-30 kip"},
              {"name": "L", "type": "L", "P": "-80 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
SPLICE_SUBTYPES = _subtypes((
    ("beam", "Empalme de viga",
     "Cubreplacas apernadas en las alas y en el alma.",
     "splice_beam"),
    ("column", "Empalme de columna",
     "Cubreplacas de ala apernadas, con rellenos y extremos fresados.",
     "splice_column"),
    ("angle_l", "Empalme de angular (L)",
     "Cubreplacas o ángulo de empalme apernados en las alas de un angular.",
     "splice_angle_l"),
    ("angle_2l", "Empalme de doble angular (2L)",
     "Cordones y diagonales de armaduras de dos angulares espalda con espalda.",
     "splice_angle_2l"),
    ("hss_round", "Empalme de HSS redondo",
     "Bridas circulares, soldadura directa, placa intermedia o placa pasante.",
     "splice_hss_round"),
    ("hss_rect", "Empalme de HSS rectangular",
     "Bridas con pernos en dos o cuatro lados, placas soldadas o cubreplacas laterales.",
     "splice_hss_rect"),
))

_TRUSS_MEMBERS: list[dict[str, Any]] = [
    {"name": "top", "role": "top_chord", "angle": 0, "z": "1050 mm", "area": "4735 mm^2",
     "weld": "5/16 in", "weld_length": "1200 mm", "weld_modulus": "60000 mm^2"},
    {"name": "bottom", "role": "bottom_chord", "angle": 0, "z": "-1150 mm",
     "area": "5652 mm^2", "weld": "5/16 in", "weld_length": "1200 mm",
     "weld_modulus": "60000 mm^2"},
    {"name": "diagonal", "role": "diagonal", "angle": 53.9, "z": "-1150 mm",
     "area": "1219 mm^2", "grade": "ASTM A500 Gr. B (rectangular)", "weld": "1/4 in",
     "weld_length": "600 mm", "weld_modulus": "15000 mm^2"},
]
_TRUSS_FORCES: list[dict[str, Any]] = [
    {"case": "D", "member": "top", "N": "100 kN", "V": "17 kN"},
    {"case": "D", "member": "bottom", "N": "-160 kN", "V": "-37 kN"},
    {"case": "D", "member": "diagonal", "N": "-54 kN"},
    {"case": "L", "member": "top", "N": "80 kN", "V": "13 kN"},
    {"case": "L", "member": "bottom", "N": "-130 kN", "V": "-30 kN"},
    {"case": "L", "member": "diagonal", "N": "-44 kN"},
]
_TRUSS_PLATE: dict[str, Any] = {"width": "800 mm", "thickness": "3/4 in", "top": "1197 mm",
                                "bottom": "1267 mm"}
TRUSS_SUPPORT_HSS: dict[str, Any] = {
    "info": {"name": "Apoyo de armadura en columna HSS", "language": "es",
             "units": "SI_kN_m"},
    "truss_support": {
        "column": "HSS12X12X1/2", "bolt": {"diameter": "1 1/4 in"}, "rows": 9,
        "columns": 2, "pitch": "270 mm", "gage": "600 mm",
        "column_plate": {"width": "800 mm", "thickness": "3/4 in", "top": "1138 mm",
                         "bottom": "1138 mm"},
        "truss_plate": _TRUSS_PLATE, "column_c": "147.6 mm", "truss_c": "110 mm",
        "stiffener": {"thickness": "3/8 in", "plate_leg": "247.6 mm", "wall_leg": "250 mm",
                      "weld": "5/16 in"},
        "corner_weld_length": "2276 mm",
        "members": _TRUSS_MEMBERS, "member_forces": _TRUSS_FORCES},
    "cases": [{"name": "D", "type": "D", "P": "150 kN"},
              {"name": "L", "type": "L", "P": "120 kN"}],
    "combinations": {"methods": ["LRFD"]},
}
TRUSS_SUPPORT_W: dict[str, Any] = {
    "info": {"name": "Apoyo de armadura en columna W", "language": "es", "units": "SI_kN_m"},
    "truss_support": {
        "column": "W14X132", "bolt": {"diameter": "1 1/4 in"}, "rows": 9, "columns": 2,
        "pitch": "270 mm", "gage": "5 1/2 in", "truss_plate": _TRUSS_PLATE,
        "truss_c": "110 mm", "members": _TRUSS_MEMBERS, "member_forces": _TRUSS_FORCES},
    "cases": [{"name": "D", "type": "D", "P": "150 kN"},
              {"name": "L", "type": "L", "P": "120 kN"}],
    "combinations": {"methods": ["LRFD"]},
}
TRUSS_SUBTYPES = _subtypes((
    ("truss_hss", "Apoyo en columna HSS",
     "Placa de armadura apernada a una placa soldada a la cara de una HSS rectangular.",
     "truss_hss"),
    ("truss_w", "Apoyo en el ala de una columna W",
     "Placa de armadura apernada directamente al ala de la columna.",
     "truss_w"),
))

COLUMN_ON_BEAM_BOLTED: dict[str, Any] = {
    "info": {"name": "Columna sobre viga W apernada", "language": "es", "units": "US"},
    "column_on_beam": {
        "beam": "W18X50", "column": "W10X49", "weld": {"size": "5/16 in"},
        "plate": {"length": "16 in", "width": "12 in", "thickness": "1 in"},
        "bolts": {"bolt": {"diameter": "3/4 in"}, "rows": 2, "columns": 2,
                  "pitch": "13 in", "gage": "4 in"},
        "unbraced_length": "10 ft", "torsion_span": "20 ft",
        "beam_forces": [{"case": "D", "M": "60 kip*ft"}, {"case": "L", "M": "80 kip*ft"}]},
    "cases": [{"name": "D", "type": "D", "P": "40 kip"},
              {"name": "L", "type": "L", "P": "60 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
COLUMN_ON_BEAM_WELDED: dict[str, Any] = {
    "info": {"name": "Columna soldada sobre viga W", "language": "es", "units": "US"},
    "column_on_beam": {
        "beam": "W18X50", "column": "HSS6X6X1/2", "weld": {"size": "5/16 in"},
        "flanges_braced_at_load": True, "torsion_span": "20 ft"},
    "cases": [{"name": "D", "type": "D", "P": "30 kip"},
              {"name": "L", "type": "L", "P": "40 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
COLUMN_ON_BEAM_THROUGH: dict[str, Any] = {
    "info": {"name": "Viga W entre dos columnas", "language": "es", "units": "US"},
    "column_on_beam": {
        "beam": "W18X50", "column": "HSS8X8X1/2", "weld": {"size": "5/16 in"},
        "plate": {"length": "16 in", "width": "12 in", "thickness": "1 in"},
        "bolts": {"bolt": {"diameter": "3/4 in"}, "rows": 2, "columns": 2,
                  "pitch": "13 in", "gage": "4 in"},
        "stiffeners": {"thickness": "5/8 in", "width": "3 1/4 in", "clip": "3/4 in",
                       "weld": "1/4 in"},
        "through": True, "flanges_braced_at_load": True, "torsion_span": "20 ft",
        "lower_forces": [{"case": "D", "P": "55 kip"}, {"case": "L", "P": "45 kip"}]},
    "cases": [{"name": "D", "type": "D", "P": "40 kip"},
              {"name": "L", "type": "L", "P": "35 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
COLUMN_ON_BEAM_HSS: dict[str, Any] = {
    "info": {"name": "Columna sobre viga HSS", "language": "es", "units": "US"},
    "column_on_beam": {
        "beam": "HSS12X8X1/2", "column": "HSS6X6X1/2", "weld": {"size": "3/8 in"},
        "beam_forces": [{"case": "D", "M": "20 kip*ft"}, {"case": "L", "M": "30 kip*ft"}]},
    "cases": [{"name": "D", "type": "D", "P": "15 kip"},
              {"name": "L", "type": "L", "P": "25 kip"}],
    "combinations": {"methods": ["LRFD"]},
}
COLUMN_ON_BEAM_SUBTYPES = _subtypes((
    ("cob_bolted", "Columna apernada sobre viga W",
     "Placa base soldada a la columna y apernada a través del ala superior (A-1, A-2).",
     "cob_bolted"),
    ("cob_welded", "Columna soldada sobre viga W",
     "Columna soldada directamente al ala superior, sin placa ni pernos (A-3).",
     "cob_welded"),
    ("cob_through", "Viga W entre dos columnas",
     "Columnas arriba y abajo de la viga, con placas, pernos y atiezadores (A-4).",
     "cob_through"),
    ("cob_hss", "Columna sobre viga HSS",
     "Columna soldada a la cara superior de una viga HSS rectangular (B-1).",
     "cob_hss"),
))

FAMILIES = (
    Family("base_plate", "Placa base",
           "Columna apoyada en concreto, con anclajes y placa de acero.",
           "family_base_plate", BASE_PLATE_SUBTYPES),
    Family("shear_column", "Corte viga-columna",
           "El extremo de una viga llega a una columna y transmite cortante.",
           "family_shear_column", SHEAR_SUBTYPES),
    Family("shear_beam", "Corte viga-viga",
           "El extremo de una viga llega al alma de una viga de apoyo.",
           "family_shear_beam", SHEAR_BEAM_SUBTYPES),
    Family("moment", "Momento viga-columna",
           "Unión a momento entre viga y columna.", "family_moment",
           enabled=False, badge="Próximamente"),
    Family("splice", "Empalmes",
           "Unión de dos tramos de viga, de columna, de angulares o de HSS.", "family_splice",
           SPLICE_SUBTYPES),
    Family("truss", "Apoyos de armadura",
           "Armadura apernada al costado de una columna HSS o W.", "family_truss",
           TRUSS_SUBTYPES),
    Family("column_on_beam", "Columna sobre viga",
           "Columna W o HSS apoyada sobre una viga W o HSS rectangular.",
           "family_column_on_beam", COLUMN_ON_BEAM_SUBTYPES),
)


def family_by_id(family_id: str) -> Family:
    for family in FAMILIES:
        if family.id == family_id:
            return family
    raise KeyError(f"unknown connection family: {family_id!r}")


def subtype_by_id(family: Family, subtype_id: str) -> Subtype:
    for subtype in family.subtypes:
        if subtype.id == subtype_id:
            return subtype
    raise KeyError(f"unknown subtype {subtype_id!r} for {family.id!r}")


def build_project(family_id: str, subtype_id: str) -> Project:
    """Build a valid starter project for a gallery selection."""
    family = family_by_id(family_id)
    subtype = subtype_by_id(family, subtype_id)
    if family_id == "base_plate":
        template = {
            "exposed": BASE_PLATE_EXPOSED,
            "embedded": BASE_PLATE_EMBEDDED,
            "weak": BASE_PLATE_WEAK,
        }[subtype_id]
        data = copy.deepcopy(template)
        data["info"]["name"] = f"Placa base — {subtype.label}"
        return Project.model_validate(data)
    if family_id in {"shear_column", "shear_beam"}:
        data = copy.deepcopy(SHEAR_BASE)
        connection = data["shear_connection"]
        connection["type"] = subtype_id
        connection.update(copy.deepcopy(SHEAR_OVERRIDES[subtype_id]))
        if family_id == "shear_beam":
            connection["support"] = ("W27X94" if subtype_id == "skewed_bent_plate"
                                     else "W21X62")
            connection["support_element"] = "web"
        data["info"]["name"] = f"Conexión de corte — {subtype.label}"
        return Project.model_validate(data)
    if family_id == "splice":
        data = copy.deepcopy({"beam": SPLICE_BEAM, "column": SPLICE_COLUMN,
                              "angle_l": ANGLE_SPLICE_L,
                              "angle_2l": ANGLE_SPLICE_2L, "hss_round": HSS_SPLICE_ROUND,
                              "hss_rect": HSS_SPLICE_RECT}[subtype_id])
        data["info"]["name"] = subtype.label
        return Project.model_validate(data)
    if family_id == "truss":
        data = copy.deepcopy({"truss_hss": TRUSS_SUPPORT_HSS,
                              "truss_w": TRUSS_SUPPORT_W}[subtype_id])
        data["info"]["name"] = subtype.label
        return Project.model_validate(data)
    if family_id == "column_on_beam":
        data = copy.deepcopy({"cob_bolted": COLUMN_ON_BEAM_BOLTED,
                              "cob_welded": COLUMN_ON_BEAM_WELDED,
                              "cob_through": COLUMN_ON_BEAM_THROUGH,
                              "cob_hss": COLUMN_ON_BEAM_HSS}[subtype_id])
        data["info"]["name"] = subtype.label
        return Project.model_validate(data)
    raise ValueError(f"{family.label} todavía no está disponible")
