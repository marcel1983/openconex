# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Bolt detailing data from AISC 360-22 §J3 (U.S. customary bolt sizes).

Tables are stored in inches as in the specification and converted to internal
units (mm, N) by the accessor functions.
"""

from __future__ import annotations

import math
from enum import StrEnum
from fractions import Fraction as Fr

from openconex.units import Kind, to_internal

__all__ = [
    "BOLT_DIAMETERS_IN",
    "HoleType",
    "bolt_area",
    "edge_increment",
    "hole_size",
    "min_edge_distance",
    "min_edge_distance_hole",
    "min_pretension",
    "min_spacing",
]


class HoleType(StrEnum):
    STANDARD = "STD"
    OVERSIZED = "OVS"
    SHORT_SLOT = "SSL"
    LONG_SLOT = "LSL"


BOLT_DIAMETERS_IN: tuple[Fr, ...] = (
    Fr(1, 2), Fr(5, 8), Fr(3, 4), Fr(7, 8), Fr(1), Fr(9, 8), Fr(5, 4), Fr(11, 8), Fr(3, 2),
)

# Table J3.3 — nominal hole dimensions [in]: (width, length); slots list both.
_HOLES: dict[Fr, dict[HoleType, tuple[Fr, Fr]]] = {
    Fr(1, 2): {HoleType.STANDARD: (Fr(9, 16),) * 2, HoleType.OVERSIZED: (Fr(5, 8),) * 2,
               HoleType.SHORT_SLOT: (Fr(9, 16), Fr(11, 16)),
               HoleType.LONG_SLOT: (Fr(9, 16), Fr(5, 4))},
    Fr(5, 8): {HoleType.STANDARD: (Fr(11, 16),) * 2, HoleType.OVERSIZED: (Fr(13, 16),) * 2,
               HoleType.SHORT_SLOT: (Fr(11, 16), Fr(7, 8)),
               HoleType.LONG_SLOT: (Fr(11, 16), Fr(25, 16))},
    Fr(3, 4): {HoleType.STANDARD: (Fr(13, 16),) * 2, HoleType.OVERSIZED: (Fr(15, 16),) * 2,
               HoleType.SHORT_SLOT: (Fr(13, 16), Fr(1)),
               HoleType.LONG_SLOT: (Fr(13, 16), Fr(15, 8))},
    Fr(7, 8): {HoleType.STANDARD: (Fr(15, 16),) * 2, HoleType.OVERSIZED: (Fr(17, 16),) * 2,
               HoleType.SHORT_SLOT: (Fr(15, 16), Fr(9, 8)),
               HoleType.LONG_SLOT: (Fr(15, 16), Fr(35, 16))},
    Fr(1): {HoleType.STANDARD: (Fr(9, 8),) * 2, HoleType.OVERSIZED: (Fr(5, 4),) * 2,
            HoleType.SHORT_SLOT: (Fr(9, 8), Fr(21, 16)),
            HoleType.LONG_SLOT: (Fr(9, 8), Fr(5, 2))},
}

# Table J3.4 — minimum edge distance from center of standard hole to edge [in].
_EDGE: dict[Fr, Fr] = {
    Fr(1, 2): Fr(3, 4), Fr(5, 8): Fr(7, 8), Fr(3, 4): Fr(1), Fr(7, 8): Fr(9, 8),
    Fr(1): Fr(5, 4), Fr(9, 8): Fr(3, 2), Fr(5, 4): Fr(13, 8),
}

# Table J3.1 — minimum bolt pretension [kips]: (Group 120 / A325, Group 150 / A490).
_PRETENSION: dict[Fr, tuple[int, int]] = {
    Fr(1, 2): (12, 15), Fr(5, 8): (19, 24), Fr(3, 4): (28, 35), Fr(7, 8): (39, 49),
    Fr(1): (51, 64), Fr(9, 8): (64, 80), Fr(5, 4): (81, 102), Fr(11, 8): (97, 121),
    Fr(3, 2): (118, 148),
}


def _not_tabulated(d: Fr, table: str) -> ValueError:
    """Error for a bolt size that the U.S. customary tables of AISC 360-22 do not list."""
    mm = float(d) * 25.4
    sizes = ", ".join(str(x) for x in BOLT_DIAMETERS_IN[:5])
    return ValueError(
        f"bolt diameter {float(d):.3f} in ({mm:.1f} mm) is not in AISC 360-22 {table}: "
        f"use a U.S. customary size ({sizes} in, or 1 1/8 in and larger); "
        "metric bolts are not supported")


def _inch(d_in: Fr) -> float:
    return to_internal(float(d_in), "in", Kind.LENGTH)


def _as_fraction(d_in: float | Fr) -> Fr:
    frac = Fr(d_in).limit_denominator(64)
    if frac <= 0:
        raise ValueError(f"bolt diameter must be positive: {d_in}")
    return frac


def bolt_area(d: float) -> float:
    """Nominal unthreaded body area A_b = π d²/4 [mm²] for diameter ``d`` [mm]."""
    return math.pi * d * d / 4.0


def hole_size(d_in: float | Fr, hole: HoleType = HoleType.STANDARD) -> tuple[float, float]:
    """Nominal hole (width, length) [mm] for a bolt of diameter ``d_in`` [in], Table J3.3."""
    d = _as_fraction(d_in)
    if d in _HOLES:
        width, length = _HOLES[d][hole]
    elif d >= Fr(9, 8):
        width, length = {
            HoleType.STANDARD: (d + Fr(1, 8), d + Fr(1, 8)),
            HoleType.OVERSIZED: (d + Fr(5, 16), d + Fr(5, 16)),
            HoleType.SHORT_SLOT: (d + Fr(1, 8), d + Fr(3, 8)),
            HoleType.LONG_SLOT: (d + Fr(1, 8), Fr(5, 2) * d),
        }[hole]
    else:
        raise _not_tabulated(d, "Table J3.3")
    return _inch(width), _inch(length)


def min_edge_distance(d_in: float | Fr) -> float:
    """Minimum edge distance [mm] for a standard hole, Table J3.4."""
    d = _as_fraction(d_in)
    if d in _EDGE:
        return _inch(_EDGE[d])
    if d > Fr(5, 4):
        return _inch(Fr(5, 4) * d)
    raise _not_tabulated(d, "Table J3.4")


# Table J3.5 — edge distance increment C2 [in] by nominal diameter:
# (oversized, short slot perpendicular to the edge); long slots perpendicular to the
# edge add 3/4 d; slots parallel to the edge add nothing.
_C2: tuple[tuple[Fr, Fr, Fr], ...] = (
    (Fr(7, 8), Fr(1, 16), Fr(1, 8)),
    (Fr(1), Fr(1, 8), Fr(1, 8)),
)
_C2_LARGE = (Fr(1, 8), Fr(3, 16))


def edge_increment(d_in: float | Fr, hole: HoleType = HoleType.STANDARD) -> float:
    """Edge distance increment C2 [mm] of AISC 360-22 Table J3.5 (§J3.4).

    Slots are taken perpendicular to the edge (the larger increment), because the
    connections do not record the slot direction; this is conservative for a slot
    parallel to the edge, whose C2 is 0.
    """
    d = _as_fraction(d_in)
    if hole is HoleType.STANDARD:
        return 0.0
    if hole is HoleType.LONG_SLOT:
        return _inch(Fr(3, 4) * d)
    oversized, short = next(((o, sh) for limit, o, sh in _C2 if d <= limit), _C2_LARGE)
    return _inch(oversized if hole is HoleType.OVERSIZED else short)


def min_edge_distance_hole(d_in: float | Fr, hole: HoleType = HoleType.STANDARD) -> float:
    """Minimum edge distance [mm]: Table J3.4 plus C2 of Table J3.5 for the hole type."""
    return min_edge_distance(d_in) + edge_increment(d_in, hole)


def min_spacing(d: float) -> float:
    """Minimum center-to-center spacing 2⅔ d [mm] (AISC 360-22 §J3.3); 3d is preferred."""
    return 8.0 * d / 3.0


def min_pretension(d_in: float | Fr, group: int = 120) -> float:
    """Minimum bolt pretension T_b [N], Table J3.1 (group 120 = A325, 150 = A490)."""
    d = _as_fraction(d_in)
    if d not in _PRETENSION:
        raise _not_tabulated(d, "Table J3.1")
    kips = _PRETENSION[d][{120: 0, 150: 1}[group]]
    return to_internal(kips, "kip", Kind.FORCE)


# AISC Manual 16th ed., Table 14-2: recommended anchor rod hole and plate washer
# sizes in base plates [in.]: diameter -> (hole, washer size, min. washer thickness).
_BASE_PLATE_HOLES: dict[Fr, tuple[Fr, Fr, Fr]] = {
    Fr(3, 4): (Fr(21, 16), Fr(2), Fr(1, 4)),
    Fr(7, 8): (Fr(25, 16), Fr(5, 2), Fr(5, 16)),
    Fr(1): (Fr(15, 8), Fr(3), Fr(3, 8)),
    Fr(5, 4): (Fr(17, 8), Fr(7, 2), Fr(1, 2)),
    Fr(3, 2): (Fr(19, 8), Fr(4), Fr(1, 2)),
    Fr(7, 4): (Fr(23, 8), Fr(9, 2), Fr(5, 8)),
    Fr(2): (Fr(13, 4), Fr(5), Fr(3, 4)),
    Fr(5, 2): (Fr(15, 4), Fr(11, 2), Fr(7, 8)),
}


def base_plate_hole(d_in: float | Fr) -> tuple[float, float, float]:
    """Recommended (hole diameter, washer size, minimum washer thickness) [mm] for an
    anchor rod of diameter ``d_in`` [in.] in a base plate (AISC Manual Table 14-2).

    Circular or square washers of the given size are acceptable.
    """
    d = _as_fraction(d_in)
    if d not in _BASE_PLATE_HOLES:
        raise ValueError(f"no AISC Manual Table 14-2 entry for a {d} in. anchor rod")
    hole, washer, washer_t = _BASE_PLATE_HOLES[d]
    return _inch(hole), _inch(washer), _inch(washer_t)
