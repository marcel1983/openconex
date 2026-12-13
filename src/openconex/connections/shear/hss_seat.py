# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded seats on the wall of a rectangular or square HSS column (AISC Manual Part 10).

The Manual (16th ed., p. 10-97, "Seated Connections to HSS") keeps the limit states
of the seat itself (Tables 10-6 and 10-8) and adds those of the HSS wall:

* **workable flat**: the seat and its welds must fit on the flat of the loaded
  face. The flat is taken as B − 3t, the flat width of AISC 360-22 §B4.1b(d) when
  the corner radius is not known. For the unstiffened seat the welds run down
  both ends of the vertical leg (L + 2w); for the stiffened seat the seat plate
  is welded 0.2 l on each side of the stiffener (t_s + 0.4 l).
* **unstiffened seat, shear rupture of the wall** at the two welds, two planes
  per weld (toe and heel): t_min = R / (4 φ 0.60 F_u l) (Manual Eq. 10-5a/b,
  AISC 360-22 Eq. J4-4), with l the vertical leg (the weld length).
* **stiffened seat, yield-line mechanism of the wall** (Manual Table 10-15):
  R_a or φR_n = (tabulated factor) · t_des² / W, with W the stiffener width. The
  factors are the numeric values of the table for F_y = 50 ksi, cited and not
  interpolated, as the Manual warns: l is rounded down to a tabulated length
  and, between two tabulated widths B, the smaller factor of the two governs.
  Outside the table the HSS has no flat for the welds and the check fails.
  Program interpretations, stated in the trace: for F_y < 50 ksi the factor is
  scaled by F_y/50 ksi (the yield line is proportional to F_y; never scaled up),
  and the chord-stress parameter Q_f of AISC 360-22 §K1.3 (Eq. K1-4) reduces it
  when the column load puts the face in compression.
* **stiffened seat, wall thickness for the weld**: below the minimum thickness
  3.09 D/F_u (Manual Eq. 9-6, the minimum thicknesses listed in Table 10-15) the
  weld strength is reduced in proportion (Manual p. 10-97), instead of failing.

Bolted seats are not covered by the Manual on HSS (bolts in tension through an
HSS wall need a rational analysis, §J3.13) and are rejected, as are seats on
round HSS (no flat face).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.kernel.design import Calc, Resistance
from openconex.kernel.hss import chord_utilization, qf_transverse
from openconex.units import Kind, from_internal, to_internal

__all__ = [
    "TABLE_10_15",
    "HSSWall",
    "flat_width",
    "stiffened_hss_checks",
    "table_10_15_factor",
    "unstiffened_hss_checks",
    "weld_reduction",
]

PART10_HSS = "AISC Manual 16th ed., Part 10, Seated Connections to HSS"
TABLE = "AISC Manual 16th ed., Table 10-15"
SHEAR_RUPTURE = Resistance(0.75, 2.00)
WALL_YIELD = Resistance(1.00, 1.50)
"""Table 10-15 lists LRFD = 1.5 ASD: yield limit state, φ = 1.00, Ω = 1.50."""
TABLE_FY_KSI = 50.0

# Manual 16th ed., Table 10-15: HSS wall strength factor R·W/t_des² [kip/in.] for
# F_y = 50 ksi, by HSS width B [in.] and stiffener length l [in.]; (ASD, LRFD).
# Only numeric data with its citation; a missing l means the table gives "–" (no
# flat for the welds).
_B = (5, 5.5, 6, 7, 8, 9, 10, 12, 14, 16, 18, 20)
_ROWS: dict[int, tuple[tuple[int, int] | None, ...]] = {
    6: ((607, 912), (592, 890), (582, 875), (572, 860), (570, 857), (573, 862),
        (580, 872), (600, 902), (610, 916), (534, 802), (475, 713), (427, 641)),
    7: ((747, 1120), (721, 1080), (702, 1060), (679, 1020), (668, 1000), (665, 1000),
        (667, 1000), (680, 1020), (700, 1050), (725, 1090), (646, 970), (581, 873)),
    8: (None, (867, 1300), (837, 1260), (798, 1200), (776, 1170), (765, 1150),
        (760, 1140), (765, 1150), (779, 1170), (800, 1200), (825, 1240), (759, 1140)),
    9: (None, None, (989, 1490), (930, 1400), (894, 1340), (873, 1310),
        (861, 1290), (855, 1290), (863, 1300), (879, 1320), (900, 1350), (925, 1390)),
    10: (None, None, (1160, 1740), (1080, 1620), (1020, 1540), (991, 1490),
         (970, 1460), (952, 1430), (952, 1430), (962, 1450), (979, 1470), (1000, 1500)),
    11: (None, None, None, (1240, 1860), (1170, 1750), (1120, 1680),
         (1090, 1630), (1050, 1590), (1050, 1570), (1050, 1580), (1060, 1590), (1080, 1620)),
    12: (None, None, None, (1410, 2120), (1320, 1980), (1260, 1890),
         (1210, 1820), (1160, 1750), (1140, 1720), (1140, 1710), (1150, 1720), (1160, 1740)),
    13: (None, None, None, None, (1490, 2230), (1410, 2110),
         (1350, 2030), (1280, 1930), (1250, 1880), (1240, 1860), (1240, 1860), (1250, 1870)),
    14: (None, None, None, None, (1670, 2510), (1570, 2350),
         (1490, 2240), (1400, 2110), (1360, 2040), (1340, 2010), (1330, 2000), (1330, 2000)),
    15: (None, None, None, None, (1870, 2810), (1740, 2610),
         (1650, 2480), (1540, 2310), (1470, 2220), (1440, 2170), (1430, 2150), (1430, 2140)),
    16: (None, None, None, None, None, (1930, 2890),
         (1820, 2730), (1670, 2520), (1600, 2400), (1550, 2330), (1530, 2300), (1520, 2290)),
    17: (None, None, None, None, None, (2130, 3190),
         (1990, 3000), (1820, 2740), (1720, 2590), (1670, 2510), (1640, 2460), (1620, 2430)),
    18: (None,) * 6 + ((2180, 3280), (1980, 2970), (1860, 2800), (1790, 2690), (1750, 2630),
                       (1720, 2590)),
    19: (None,) * 6 + ((2380, 3580), (2140, 3220), (2000, 3010), (1920, 2880), (1860, 2800),
                       (1830, 2750)),
    20: (None,) * 6 + ((2600, 3910), (2320, 3490), (2150, 3230), (2050, 3080), (1980, 2980),
                       (1940, 2920)),
    21: (None,) * 7 + ((2500, 3760), (2310, 3470), (2190, 3290), (2110, 3170), (2060, 3090)),
    22: (None,) * 7 + ((2700, 4060), (2470, 3720), (2330, 3500), (2240, 3360), (2170, 3270)),
    23: (None,) * 7 + ((2900, 4360), (2650, 3980), (2480, 3730), (2370, 3560), (2300, 3450)),
    24: (None,) * 7 + ((3120, 4690), (2830, 4250), (2640, 3970), (2510, 3780), (2430, 3650)),
    25: (None,) * 7 + ((3340, 5030), (3020, 4530), (2800, 4210), (2660, 4000), (2560, 3850)),
    26: (None,) * 8 + ((3220, 4830), (2970, 4470), (2810, 4220), (2700, 4050)),
    27: (None,) * 8 + ((3420, 5140), (3150, 4740), (2970, 4460), (2840, 4270)),
    28: (None,) * 8 + ((3640, 5470), (3340, 5020), (3130, 4710), (2990, 4490)),
    29: (None,) * 8 + ((3860, 5810), (3530, 5310), (3300, 4960), (3140, 4720)),
    30: (None,) * 8 + ((4090, 6150), (3730, 5610), (3480, 5230), (3300, 4960)),
    31: (None,) * 9 + ((3940, 5920), (3660, 5500), (3460, 5200)),
    32: (None,) * 9 + ((4160, 6250), (3850, 5790), (3630, 5460)),
}
TABLE_10_15: dict[tuple[float, int], tuple[int, int]] = {
    (B, length): value for length, row in _ROWS.items()
    for B, value in zip(_B, row, strict=False) if value is not None}
"""(B [in.], l [in.]) → (ASD, LRFD) factor R·W/t_des² [kip/in.], Manual Table 10-15."""


@dataclass(frozen=True)
class HSSWall:
    """The loaded face of a rectangular HSS column that carries the seat."""

    label: str
    B: float
    """Outside width of the loaded face."""
    H: float
    """Outside width of the other faces (depth of the sidewalls)."""
    t: float
    """Design wall thickness t_des."""
    Fy: float
    Fu: float
    N: float = 0.0
    """Column axial force at the connection, tension positive."""
    M: float = 0.0
    """Column bending moment at the connection that compresses the loaded face."""

    @property
    def area(self) -> float:
        return 2 * self.t * (self.B + self.H) - 4 * self.t**2

    @property
    def modulus(self) -> float:
        """Elastic section modulus for bending that compresses the loaded face (the
        stress varies across the depth H, the face is an extreme fibre)."""
        b, h = self.B, self.H
        inertia = (b * h**3 - (b - 2 * self.t) * (h - 2 * self.t) ** 3) / 12
        return inertia / (h / 2)


def flat_width(wall: HSSWall) -> float:
    """Flat of the loaded face, B − 3t (AISC 360-22 §B4.1b(d))."""
    return wall.B - 3 * wall.t


def table_10_15_factor(B_in: float, l_in: float, method: Method) -> tuple[float, str]:
    """Table 10-15 factor [kip/in.] and how it was read; 0 outside the table.

    l is rounded down to a whole tabulated inch; between two tabulated widths the
    smaller factor of the two governs (the Manual warns against interpolating).
    """
    col = 1 if method is Method.LRFD else 0
    l_row = math.floor(l_in + 1e-6)
    if l_row < 6:
        return 0.0, "l < 6 in."
    l_row = min(l_row, 32)
    widths = [b for b in _B if abs(b - B_in) < 1e-6]
    if not widths:
        lower = [b for b in _B if b < B_in]
        upper = [b for b in _B if b > B_in]
        if not lower or not upper:
            return 0.0, f"B = {B_in:g} in. outside 5 to 20 in."
        widths = [lower[-1], upper[0]]
    values = [TABLE_10_15.get((b, l_row)) for b in widths]
    if any(v is None for v in values):
        return 0.0, f"B = {B_in:g} in., l = {l_row} in.: no flat for the welds (–)"
    factor = min(v[col] for v in values)  # type: ignore[index]
    where = " and ".join(f"B = {b:g}" for b in widths)
    return float(factor), f"{where} in., l = {l_row} in."


def _flat_check(wall: HSSWall, required: float, expression: str, check_id: str,
                method: Method, combo: str) -> CheckResult:
    c = Calc(method, combo)
    c.step(r"b_{req}", expression, required, Kind.LENGTH, PART10_HSS)
    flat = c.step(r"b_{flat}", "B - 3t", flat_width(wall), Kind.LENGTH,
                  "AISC 360-22 §B4.1b(d)", B=(wall.B, Kind.LENGTH), t=(wall.t, Kind.THICKNESS))
    return c.result(check_id, PART10_HSS, required, flat, Kind.LENGTH)


def unstiffened_hss_checks(wall: HSSWall, R: float, *, length: float, weld: float,
                           weld_length: float, method: Method,
                           combo: str = "") -> list[CheckResult]:
    """Flat width and shear rupture of the wall for a welded seat angle."""
    flat = _flat_check(wall, length + 2 * weld, "L + 2 w", "seated.hss_flat_width",
                       method, combo)
    c = Calc(method, combo)
    clause = f"{PART10_HSS}; Manual Eq. 10-5a/b; AISC 360-22 Eq. J4-4"
    per_t = 4 * 0.60 * wall.Fu * weld_length
    nominal = c.step(r"t_{min}", r"\frac{R}{4 \cdot \phi\,0.60 F_u l}" if method is Method.LRFD
                     else r"\frac{\Omega R}{4 \cdot 0.60 F_u l}",
                     R / (SHEAR_RUPTURE.phi * per_t) if method is Method.LRFD
                     else SHEAR_RUPTURE.omega * R / per_t, Kind.THICKNESS, clause,
                     l=(weld_length, Kind.LENGTH), F_u=(wall.Fu, Kind.STRESS))
    rupture = c.result("seated.hss_wall_rupture", clause, nominal, wall.t, Kind.THICKNESS)
    return [flat, rupture]


def weld_reduction(wall: HSSWall, weld: float) -> tuple[float, float]:
    """(minimum wall thickness 3.09 D/F_u, reduction factor ≤ 1) for the seat weld."""
    D = from_internal(weld, Kind.LENGTH, "in") * 16
    t_min = to_internal(3.09 * D / from_internal(wall.Fu, Kind.STRESS, "ksi"), "in",
                        Kind.LENGTH)
    return t_min, min(1.0, wall.t / t_min) if t_min > 0 else 1.0


def qf_factor(wall: HSSWall, beta: float, method: Method) -> tuple[float, float]:
    """(U, Q_f) for the column load on the face (AISC 360-22 §K1.3, Eq. K1-4)."""
    U = chord_utilization(wall.N, wall.M, wall.area, wall.modulus, wall.Fy, method)
    compression = wall.N < 0 or abs(wall.M) > 0
    return U, qf_transverse(U, beta, compression)


def stiffened_hss_checks(wall: HSSWall, R: float, *, width: float, length: float,
                         thickness: float, method: Method,
                         combo: str = "") -> list[CheckResult]:
    """Flat width and wall strength (Table 10-15) for a welded stiffened seat."""
    flat = _flat_check(wall, thickness + 0.4 * length, r"t_s + 2 \cdot 0.2\,l",
                       "stiffened_seat.hss_flat_width", method, combo)
    c = Calc(method, combo)
    B_in = from_internal(wall.B, Kind.LENGTH, "in")
    l_in = from_internal(length, Kind.LENGTH, "in")
    factor, where = table_10_15_factor(round(B_in, 3), l_in, method)
    clause = f"{TABLE} ({where})"
    k = c.step(r"k_{T}", r"\mathrm{Table\ 10-15}",
               to_internal(factor, "kip/in", Kind.FORCE_PER_LENGTH), Kind.FORCE_PER_LENGTH,
               clause)
    fy_ratio = c.step(r"F_y/50\,\mathrm{ksi}", r"\min(1, F_y/50\,\mathrm{ksi})",
                      min(1.0, from_internal(wall.Fy, Kind.STRESS, "ksi") / TABLE_FY_KSI),
                      Kind.DIMENSIONLESS, f"{TABLE} (program: F_y scaling)")
    beta = c.step(r"\beta", r"(t_s + 0.4 l)/B", min((thickness + 0.4 * length) / wall.B, 1.0),
                  Kind.DIMENSIONLESS, "AISC 360-22 §K1.3 (program: line load width)")
    U, qf = qf_factor(wall, beta, method)
    c.step("U", r"\left|\frac{P_r}{F_c A_g}\right| + \left|\frac{M_r}{F_c S}\right|", U,
           Kind.DIMENSIONLESS, "AISC 360-22 Eq. K1-6", P_r=(wall.N, Kind.FORCE),
           M_r=(wall.M, Kind.MOMENT))
    qf = c.step("Q_f", r"1.3 - 0.4 U/\beta", qf, Kind.DIMENSIONLESS,
                "AISC 360-22 Eq. K1-4 (program: applied to Table 10-15)")
    capacity = c.step(r"\phi R_n" if method is Method.LRFD else r"R_n/\Omega",
                      r"k\,\frac{t_{des}^2}{W}\,\frac{F_y}{50}\,Q_f",
                      k * wall.t**2 / width * fy_ratio * qf, Kind.FORCE, clause,
                      t_des=(wall.t, Kind.THICKNESS), W=(width, Kind.LENGTH))
    strength = c.result("stiffened_seat.hss_wall", clause, R, capacity, Kind.FORCE)
    return [flat, strength]
