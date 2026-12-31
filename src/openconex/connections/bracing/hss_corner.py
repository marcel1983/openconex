# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Rectangular HSS column of a joint with vertical braces (AISC Design Guide 24, 2nd ed.).

The gusset is a longitudinal plate on the face of the tube. Its edge brings the vertical
component V_c, the horizontal one H_c and the moment M_c of the Uniform Force Method:

* on the face, one wall takes everything: fillets, shear of the wall, and yield lines under
  H_c and M_c (:mod:`.hss_wall`);
* through the tube, H_c is shared by the two faces (Table 8-2, limit state 10; Example
  8.1). V_c and M_c stay with the front face, where they act: a criterion of this program,
  on the safe side for M_c;
* the plates of the braces and of the beam that push the face, or pull it, at the same time
  may join their yield lines in a single mechanism from the first to the last plate, a
  criterion of this program (:func:`axial_group_check`);
* the two walls next to the loaded face take H_c and the shear of the column (§J10.6 with
  the area of §G4).

Limits of Table 8-2A, the flat width B − 3t (§B4.1b) and the end distance of Eq. K1-7 are in
:func:`hss_detailing`.
"""

from __future__ import annotations

from collections.abc import Sequence

from openconex.connections.shear.hss_seat import HSSWall, flat_width
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import SteelGrade
from openconex.core.model import HSSShape
from openconex.kernel import hss
from openconex.kernel.design import SPEC, Calc
from openconex.kernel.local import J10_090
from openconex.units import Kind, to_internal

from .brace import fillet_line, interface_yield
from .hss_wall import DG24, T82, gusset_on_wall

__all__ = ["axial_group_check", "hss_detailing", "hss_gusset_checks", "hss_panel_shear",
           "hss_wall"]

PROGRAM = "program"
MAX_SLENDERNESS = 40.0
"""B/t of a face with a longitudinal plate (Design Guide 24, Table 8-2A)."""


def hss_wall(col: HSSShape, axial: float, moment: float) -> HSSWall:
    """The loaded face, with the ``axial`` force of the column (compression positive) and
    the ``moment`` that compresses it."""
    m = col.material
    return HSSWall(label=col.name, B=col.bf, H=col.d, t=col.t, Fy=m.Fy, Fu=m.Fu, N=-axial,
                   M=moment)


def _stress(wall: HSSWall, method: Method) -> float:
    """Compression of the loaded face over F_c (Eq. K1-6), negative in tension."""
    fc = wall.Fy if method is Method.LRFD else 0.60 * wall.Fy
    return -wall.N / (fc * wall.area) + wall.M / (fc * wall.modulus)


def hss_gusset_checks(wall: HSSWall, column: SteelGrade, N: float, V: float, M: float, L: float,
                      tp: float, gusset: SteelGrade, weld: float, through: bool, FEXX: float,
                      method: Method, combo: str = "") -> dict[str, CheckResult]:
    """Weld of the gusset, the gusset along it and the wall, by identifier."""
    front = 0.5 if through else 1.0
    out = {
        "column_weld": fillet_line(front * N, V, M, L, weld, FEXX, method, combo, "x"),
        "gusset_column_edge": interface_yield(N, V, M, L, tp, gusset.Fy, method, combo, "x"),
    }
    found = gusset_on_wall(wall.B, wall.t, column, tp, L, N, V, M, _stress(wall, method), through,
                           method, combo, front)
    return out | {f"column_wall_{key}": r for key, r in found.items()}


def axial_group_check(wall: HSSWall, parts: Sequence[tuple[float, float, float, float]],
                      method: Method, combo: str = "") -> CheckResult | None:
    """Yield lines around the plates that act together on the loaded face.

    ``parts``: (low end, high end, thickness, normal force on this face, tension positive)
    of each plate. The plates between the first and the last one with the same sign count
    as one plate of that length; None when no two of them act together.
    """
    cases = []
    for sign in (1.0, -1.0):
        group = [p for p in parts if sign * p[3] > 0]
        if len(group) > 1:
            cases.append((sum(abs(p[3]) for p in group),
                          max(p[1] for p in group) - min(p[0] for p in group),
                          min(p[2] for p in group)))
    results = []
    for force, length, tp in cases:
        s = _stress(wall, method)
        U = min(max(s, 0.0), 1.0)
        r = hss.wall_plastification(wall.B, wall.t, wall.Fy, tp, length,
                                    hss.qf_longitudinal(U, s > 0), force, method, combo)
        results.append(r.model_copy(update={
            "clause": f"{T82}; {SPEC} §K1.3 ({PROGRAM}: one mechanism)"}))
    return max(results, key=lambda r: r.ratio, default=None)


def hss_panel_shear(col: HSSShape, axial: float, demand: float, method: Method,
                    combo: str = "") -> CheckResult:
    """Side walls of the tube in shear, §J10.6 with the area of §G4."""
    Fy = col.material.Fy
    clause = f"{SPEC} §J10.6, Eq. J10-9 and J10-10, with A_w of §G4 ({PROGRAM})"
    c = Calc(method, combo)
    aw = c.step("A_w", "2 t (H - 3t)", 2 * col.t * (col.d - 3 * col.t), Kind.AREA, f"{SPEC} §G4",
                H=(col.d, Kind.LENGTH), t=(col.t, Kind.THICKNESS))
    alpha = 1.0 if method is Method.LRFD else 1.6
    load = c.step(r"\alpha P_r/P_y", "", alpha * axial / (Fy * col.area), clause=f"{SPEC} §J10.6")
    rn = c.step("R_n", r"0.60 F_y A_w \min(1,\ 1.4 - \alpha P_r/P_y)",
                0.60 * Fy * aw * max(min(1.0, 1.4 - load), 0.0), Kind.FORCE, clause,
                F_y=(Fy, Kind.STRESS))
    return c.result("x", clause, demand, c.available(rn, J10_090, Kind.FORCE, clause), Kind.FORCE)


def hss_detailing(col: HSSShape, tp: float, weld: float, end: float | None
                  ) -> dict[str, CheckResult]:
    """Limits of the wall with a gusset, by identifier; ``end`` from the gusset to the end of
    the column."""
    wall = hss_wall(col, 0.0, 0.0)
    out = {}

    def add(key: str, need: tuple[str, str, float], have: tuple[str, str, float], clause: str,
            kind: Kind) -> None:
        c = Calc(Method.LRFD)
        a = c.step(*need, kind, clause)
        out[key] = c.result("x", clause, a, c.step(*have, kind, clause), kind)

    add("column_flat_width", ("t_p + 2w", "", tp + 2 * weld),
        ("b_{flat}", "B - 3t", flat_width(wall)), f"{SPEC} §B4.1b(d)", Kind.LENGTH)
    clause = f"{DG24}, Table 8-2A"
    add("column_wall_slenderness", ("B/t", "", wall.B / wall.t),
        ("(B/t)_{max}", "", MAX_SLENDERNESS), clause, Kind.DIMENSIONLESS)
    ratio = wall.Fy / wall.Fu
    if ratio <= 0.8 or col.grade.startswith("ASTM A500"):  # note of the table: A500 is accepted
        ratio = min(ratio, 0.8)
    # a condition, not a demand: its ratio would govern every joint with A500 steel
    c = Calc(Method.LRFD)
    value = c.step(r"\max(F_y/52\ ksi,\ (F_y/F_u)/0.8)", "",
                   max(wall.Fy / to_internal(52, "ksi", Kind.STRESS), ratio / 0.8), clause=clause)
    outside = value > 1.0 + 1e-9
    out["column_material"] = c.result("x", clause, float(outside), float(not outside),
                                      Kind.DIMENSIONLESS)
    if end is not None:
        add("column_end_distance", (r"B\sqrt{1 - \beta}", "",
                                    hss.min_end_distance(wall.B, tp / wall.B)),
            ("l_{end}", "", end), f"{SPEC} Eq. K1-7", Kind.LENGTH)
    return out
