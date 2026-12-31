# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Single plates, through plates and welded angles on the face of a rectangular HSS column.

The Manual (16th ed., pp. 10-96 to 10-98) keeps the limit states of the connection itself
and adds those of the wall:

* **single plate on the face**: the wall must not be slender, b/t ≤ 1.40 √(E/F_y) with
  b = B − 3t, and must not punch out under the moment of the eccentricity, Eq. 10-10:
  R e ≤ φ F_u t l²/5 (φ = 0.75, Ω = 2.00), e from the wall to the bolt line. The plate
  and its fillets go on the flat;
* **through plate**: the tube is slotted and the plate is welded to the front and to the back
  face, so the eccentricity becomes a couple, R e/H, between the two. The front welds take
  R (H + e)/H (Fig. 10-49). They are checked for strength instead of the 5/8 t_p of the
  single plate, and the wall in shear on both sides of the plate. A slender wall is allowed;
* **double angle welded to the face**: fillets on the flat ("welds B") or, on a narrow tube,
  flare-bevel-groove welds of the angle toes to its corners. Those take the reaction with
  the eccentricity of the bolts of the beam, and count up to the shear rupture of the wall;
  behind the fillets the wall needs the thickness of Eq. 9-6.

An axial force of the beam pulls or pushes the face with a longitudinal plate: yield lines
of the T-connection (AISC Design Guide 24, 2nd ed., Table 8-2) with Q_f of §K1.3, twice for
a through plate. With a plate on the face it is added to the punching ratio, a criterion of
this program.

Validation: AISC Design Guide 24, 2nd ed., Examples 5.1, 5.2, 5.3 and 8.1.
"""

from __future__ import annotations

import math

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.kernel import elements
from openconex.kernel.design import SHEAR_RUPTURE, SPEC, Calc
from openconex.kernel.hss import (
    chord_utilization,
    flare_bevel_throat,
    qf_longitudinal,
    wall_plastification,
)
from openconex.kernel.welds import fillet_size_checks, fillet_weld_per_length
from openconex.units import Kind

from .hss_seat import HSSWall, flat_width

__all__ = ["flare_equivalent_fillet", "plate_on_face_checks", "through_plate_checks"]

MANUAL = "AISC Manual 16th ed., Part 10"
DG24 = "AISC Design Guide 24, 2nd ed."


def _own(r: CheckResult, key: str) -> CheckResult:
    return r.model_copy(update={"id": f"single_plate.{key}",
                                "text_id": f"check.single_plate.{key}"})


def _axial(wall: HSSWall, N: float, thickness: float, length: float, faces: int,
           method: Method, combo: str) -> CheckResult:
    """Yield lines of the face under the axial force of the beam."""
    U = chord_utilization(wall.N, wall.M, wall.area, wall.modulus, wall.Fy, method)
    qf = qf_longitudinal(U, wall.N < 0 or wall.M != 0)
    r = wall_plastification(wall.B, wall.t, wall.Fy, thickness, length, qf, N / faces, method,
                            combo)
    return _own(r.model_copy(update={"clause": f"{DG24}, Table 8-2; {SPEC} §K1.3"}),
                "hss_wall_plastification")


def _fit(wall: HSSWall, thickness: float, weld: float, method: Method,
         combo: str) -> CheckResult:
    c = Calc(method, combo)
    clause = f"{SPEC} §B4.1b(d)"
    need = c.step(r"t_p + 2w", "", thickness + 2 * weld, Kind.LENGTH, clause)
    flat = c.step(r"b_{flat}", "B - 3t", flat_width(wall), Kind.LENGTH, clause,
                  B=(wall.B, Kind.LENGTH), t=(wall.t, Kind.THICKNESS))
    return c.result("single_plate.hss_flat_width", clause, need, flat, Kind.LENGTH)


def plate_on_face_checks(wall: HSSWall, V: float, N: float, *, thickness: float,
                         length: float, weld: float, e: float, method: Method,
                         combo: str = "") -> list[CheckResult]:
    """Limit states of the wall under a single plate; ``e`` from the wall to the bolts."""
    c = Calc(method, combo)
    clause = f"{MANUAL}; {SPEC} Table B4.1a"
    ratio = c.step("b/t", "(B - 3t)/t", flat_width(wall) / wall.t, clause=clause,
                   B=(wall.B, Kind.LENGTH), t=(wall.t, Kind.THICKNESS))
    limit = c.step(r"\lambda_r", r"1.40\sqrt{E/F_y}", 1.40 * math.sqrt(E_STEEL / wall.Fy),
                   clause=clause, F_y=(wall.Fy, Kind.STRESS))
    slender = c.result("single_plate.hss_wall_slenderness", clause, ratio, limit,
                       Kind.DIMENSIONLESS)
    c = Calc(method, combo)
    clause = f"{MANUAL}, Eq. 10-10"
    M = c.step("R e", "", V * e, Kind.MOMENT, clause, e=(e, Kind.LENGTH))
    mn = c.step("M_n", r"\frac{F_u t_{des} l_p^2}{5}", wall.Fu * wall.t * length**2 / 5,
                Kind.MOMENT, clause, F_u=(wall.Fu, Kind.STRESS), t_des=(wall.t, Kind.THICKNESS),
                l_p=(length, Kind.LENGTH))
    cap = c.available(mn, SHEAR_RUPTURE, Kind.MOMENT, clause, "M_n")
    punching = c.result("single_plate.hss_wall_punching", clause, M, cap, Kind.MOMENT)
    out = [slender, _fit(wall, thickness, weld, method, combo), punching]
    if N > 0:
        axial = _axial(wall, N, thickness, length, 1, method, combo)
        c = Calc(method, combo)
        clause = f"{MANUAL}, Eq. 10-10; {DG24}, Table 8-2 (program: linear sum)"
        total = c.step(r"\frac{R e}{M_c} + \frac{N}{N_c}", "", punching.ratio + axial.ratio,
                       clause=clause)
        out += [axial, c.result("single_plate.hss_wall_interaction", clause, total, 1.0,
                                Kind.DIMENSIONLESS)]
    return out


def through_plate_checks(wall: HSSWall, V: float, N: float, *, thickness: float,
                         length: float, weld: float, e: float, FEXX: float, method: Method,
                         combo: str = "") -> list[CheckResult]:
    """Welds of a through plate to the front face, and the wall at both sides of it."""
    c = Calc(method, combo)
    clause = f"{MANUAL}, Fig. 10-49; {DG24}, Example 5.3"
    Vf = c.step("V_f", r"R\,\frac{H + e}{H}", V * (wall.H + e) / wall.H, Kind.FORCE, clause,
                H=(wall.H, Kind.LENGTH), e=(e, Kind.LENGTH))
    # the axial force of the beam goes to both faces
    per_length = c.step("r", r"\sqrt{V_f^2 + (N/2)^2}/(2l)", math.hypot(Vf, N / 2) / (2 * length),
                        Kind.FORCE_PER_LENGTH, clause, l=(length, Kind.LENGTH))
    strength = fillet_weld_per_length(weld, FEXX, 0.0, method).capacity
    out = [c.result("single_plate.through_weld", f"{clause}; {SPEC} §J2.4", per_length, strength,
                    Kind.FORCE_PER_LENGTH)]
    out += [_own(r, "through_weld_min_size")
            for r in fillet_size_checks(weld, length, min(thickness, wall.t))
            if r.id == "weld.min_size"]
    area = 2 * length * wall.t
    out += [_own(elements.shear_yielding(area, wall.Fy, Vf, method, combo),
                 "hss_wall_shear_yielding"),
            _own(elements.shear_rupture(area, wall.Fu, Vf, method, combo),
                 "hss_wall_shear_rupture"),
            _fit(wall, thickness, weld, method, combo)]
    if N > 0:
        out.append(_axial(wall, N, thickness, length, 2, method, combo))
    return out


def flare_equivalent_fillet(t: float, process: str, Fu: float, FEXX: float) -> float:
    """Fillet leg as strong as the flare-bevel-groove weld of Table J2.2 on a wall ``t``.

    A deep groove (5/8 R with GMAW or FCAW-G) is stronger than the wall behind it: the leg is
    then the one of a fillet as strong as the shear rupture of the wall, 0.6 F_u t.
    """
    throat = min(flare_bevel_throat(t, process), t * Fu / FEXX)
    return throat * math.sqrt(2.0)
