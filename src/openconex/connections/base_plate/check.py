# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Complete check of an exposed column base plate for one load combination.

The plate is rectangular, N along the strong-axis moment and B across it.
Anchors are placed in two rows parallel to B at ±f from the column axis,
``rods_per_side`` in each row, spread over ``rod_spacing``. ACI 318 anchorage
checks are strength design and run only for LRFD combinations; with ASD the
anchor rods are checked as threaded parts with AISC 360-22 §J3.

Biaxial bending (DG1 §4.3.7, Example 4.7-14): with a weak-axis moment M2 each
axis is checked separately with the rectangular bearing model (the weak axis
with N and B swapped and the outer rods of each row at ±rod_spacing/2), and
the moment strengths with the anchor rods of the tension face at their
available steel strength are combined with Eq. 4-69,
(Mx/Mx,cap)² + (My/My,cap)² ≤ 1.0. The shear is the resultant of V2 and V3.

Shear lug (DG1 §4.5, Example 4.7-5; ACI 318-19 §17.11): the lug takes the
shear component across its width (V2 for a lug along B, V3 for a lug along N,
both for a cruciform lug); the rest goes to friction or to the rods. Its
moment V e, with e = grout + h_sl/2, is added to the plate moment about the
same axis and resisted by bearing and the rods. Checks: concrete bearing down to
2 t_sl (ψbrg,sl from the axial load) and breakout toward an edge (when ca1 is given),
shear and flexure of the lug plate, its fillet welds, and hef ≥ 2.5 h_sl.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum

from openconex.core.checks import CheckResult, Status, governing
from openconex.core.loads import Forces, LoadCombination, Method, combine
from openconex.core.materials import STEELS, SteelGrade, WeldElectrode
from openconex.core.model import BoltSpec, FilletWeld, HSSKind, HSSShape, IShape, required
from openconex.kernel import anchors, bolts
from openconex.kernel.design import Calc
from openconex.units import Kind, to_internal

from . import pedestal as ped_mod
from . import plate as bpl
from . import seismic, transfer
from .pedestal import Pedestal, PedestalShape

__all__ = [
    "BasePlate",
    "BearingAreaModel",
    "EmbeddedBase",
    "EmbeddedRebar",
    "EmbeddedType",
    "Pedestal",
    "PedestalRebar",
    "PressureModel",
    "Reinforcement",
    "ShearLug",
    "WeakBase",
    "check_base_plate",
    "check_envelope",
    "optimize_base_plate",
]

DG1 = "AISC DG1 3rd ed."


class PressureModel(StrEnum):
    RECTANGULAR = "rectangular"
    """Uniform bearing stress over the compression block (DG1 §4.3)."""
    TRIANGULAR = "triangular"
    """Linear bearing stress over the compression block (DG1 Appendix B)."""


class BearingAreaModel(StrEnum):
    PLATE = "plate"
    """Bearing capacity over the full plate area B × N."""
    EFFECTIVE = "effective"
    """Bearing capacity over the effective area under the column (DG1 App. B.3)."""


@dataclass(frozen=True)
class ShearLug:
    width: float
    """b_sl, across the shear."""
    embedment: float
    """h_sl, depth inside the concrete (below the grout); only 2 t_sl of it bears."""
    thickness: float
    weld: float
    """Fillet weld size on both faces of the lug."""
    direction: str = "strong"
    """"strong": resists V2 (lug along B); "weak": V3 (along N); "both": cruciform."""
    grade: str = "ASTM A572 Gr. 50"
    FEXX: float = 482.633  # E70XX
    grout: float = 0.0
    ca1: float | None = None
    """Edge distance in the shear direction for concrete breakout (None: not checked)."""
    ca2: tuple[float | None, float | None] = (None, None)
    """Edge distances at both sides of the lug (None: far)."""

    def resisted(self, V2: float, V3: float) -> tuple[float, float]:
        """Shear components (strong, weak) taken by the lug."""
        return (abs(V2) if self.direction in ("strong", "both") else 0.0,
                abs(V3) if self.direction in ("weak", "both") else 0.0)


@dataclass(frozen=True)
class Reinforcement:
    """Hooked anchor reinforcement developed on both sides of the breakout."""

    area: float
    fy: float
    db: float
    clear_cover: float
    anchor_to_bar: float
    """Horizontal distance from the anchor to the reinforcing bar."""
    le: float
    """Available development length."""
    bars: str = ""
    hook_spacing: float = 0.0
    """Center-to-center spacing of the hooked bars (ψ_r of ACI 318-19 Table 25.4.3.2)."""
    side_cover: float = 0.0
    """Side cover normal to the plane of the hook (ψ_o of Table 25.4.3.2)."""
    tied: bool = False
    """Ties around the hooks with A_th ≥ 0.4 A_hs (ψ_r = 1.0)."""
    in_core: bool = False
    """Hooks end inside the pedestal core (ψ_o = 1.0 with side cover ≥ 2.5 in)."""


@dataclass(frozen=True)
class PedestalRebar:
    """Longitudinal pedestal bar at a plan position, relative to the column axis."""

    x: float
    y: float
    diameter: float


@dataclass(frozen=True)
class EmbeddedRebar:
    """Horizontal reinforcement layer of an embedded base."""

    area: float
    fy: float
    depth: float


class EmbeddedType(StrEnum):
    TYPE_I = "I"
    """Foundation below the embedded plate not designed for vertical forces (DG1 §5.2.1)."""
    TYPE_II = "II"
    """Foundation below the embedded plate designed for vertical forces (DG1 §5.2.2)."""


@dataclass(frozen=True)
class EmbeddedBase:
    """Embedded base, DG1 Chapter 5.

    ``embedment`` is the depth of the column in the footing and
    ``foundation_width`` the footing width. Type I transfers compression through
    the face bearing plates; Type II through the embedded base plate, which it
    requires (``base_plate_width`` and ``base_plate_thickness``).
    """

    embedment: float
    foundation_width: float
    face_plate_thickness: float
    beta1: float = 0.85
    base_plate_width: float | None = None
    base_plate_thickness: float | None = None
    rebar_top: EmbeddedRebar | None = None
    rebar_bottom: EmbeddedRebar | None = None
    damage_limit: bool = False
    type: EmbeddedType = EmbeddedType.TYPE_I
    face_plate_weld: float | None = None
    """Fillet weld of the face bearing plates (None: CJP or a detail developing the plate)."""


@dataclass(frozen=True)
class WeakBase:
    """Weak base with ductile (upset-thread) anchor rods, DG1 §6.4."""

    reduced_diameter: float
    stretch_length: float
    Rt: float = 1.2


@dataclass(frozen=True)
class BasePlate:
    column: IShape | HSSShape
    N: float
    B: float
    tp: float
    fc: float
    rod: BoltSpec
    f: float
    """Column axis to each anchor row."""
    rods_per_side: int = 2
    rod_spacing: float = 0.0
    """Distance between the outer rods of one row."""
    hef: float = 0.0
    plate_grade: str = "ASTM A572 Gr. 50"
    A2_over_A1: float = 1.0
    edges: anchors.Edges = field(default_factory=anchors.Edges)
    bearing_area: float | None = None
    """Bearing area of the embedded nut or plate; default: heavy hex nut."""
    washer_thickness: float | None = None
    """Welded plate washers: shear goes to all rods, with rod bending."""
    grout_pad: bool = True
    flange_weld: float | None = None
    """Fillet weld size on the column flanges (None: not checked)."""
    electrode: str = "E70XX"
    electrodes: Mapping[str, WeldElectrode] = field(default_factory=dict, repr=False)
    """Project electrode library; the built-in library is the fallback."""
    friction_mu: float = 0.4
    cracked: bool = True
    seismic: bool = False
    shear_lug: ShearLug | None = None
    materials: Mapping[str, SteelGrade] = field(default_factory=lambda: dict(STEELS), repr=False)
    """Steel library used by the plate and the shear lug; defaults to the built-ins."""
    pressure_model: PressureModel = PressureModel.RECTANGULAR
    bearing_area_model: BearingAreaModel = BearingAreaModel.PLATE
    rod_bending_lever: float | None = None
    """Distance from the anchor to the supporting web/flange for plate bending at the rods."""
    reinforcement: Reinforcement | None = None
    pedestal_rebars: tuple[PedestalRebar, ...] = ()
    weak_base: WeakBase | None = None
    embedded_base: EmbeddedBase | None = None
    pedestal_N: float | None = None
    """Pedestal size along N (None: not given; edges then come only from ``edges``)."""
    pedestal_B: float | None = None
    pedestal: Pedestal | None = None
    """Pedestal designed as a short column; ``None``: the pedestal is not checked."""

    @property
    def pedestal_shape(self) -> str:
        return self.pedestal.shape if self.pedestal else PedestalShape.RECTANGULAR

    @property
    def Fy(self) -> float:
        return self.materials[self.plate_grade].Fy

    @property
    def rods(self) -> int:
        return 2 * self.rods_per_side


def _thickness(check_id: str, required: float, provided: float, method: Method, combo: str,
               clause: str, steps: list | None = None, expression: str = "") -> CheckResult:
    c = Calc(method, combo)
    c.steps.extend(steps or [])
    c.step("t_{p,req}", expression, required, Kind.THICKNESS, clause)
    return c.result(check_id, clause, required, provided, Kind.THICKNESS)


def _compression_steps(method: Method, fp: float, Y: float, m: float, n: float,
                       Fy: float) -> tuple[float, list]:
    """Required thickness at the bearing interface with its trace (DG1 Eq. 4-47 to 4-52)."""
    c = Calc(method)
    lc = c.step("l", r"\max(m, n)", max(m, n), Kind.LENGTH, f"{DG1} Eq. 4-10, 4-11",
                m=(m, Kind.LENGTH), n=(n, Kind.LENGTH))
    c.step("f_p", "", fp, Kind.STRESS, DG1)
    c.step("Y", "", Y, Kind.LENGTH, DG1)
    expr = (r"\frac{f_p l^2}{2}" if Y >= lc else r"f_p Y\left(l - \frac{Y}{2}\right)")
    mpl = fp * lc**2 / 2 if Y >= lc else fp * Y * (lc - Y / 2)
    c.step("M_{pl}", expr, mpl, Kind.FORCE, f"{DG1} Eq. 4-47")
    return bpl.plate_thickness_compression(fp, Y, lc, Fy, method), c.steps


def _tp_expression(method: Method, moment: str) -> str:
    k = r"\sqrt{4/\phi_b}" if method is Method.LRFD else r"\sqrt{4\Omega_b}"
    return k + moment


def _cantilevers(column: IShape | HSSShape, N: float, B: float) -> tuple[float, float]:
    """Critical plate projections m and n (DG1 Eq. 4-10, 4-11 and §4.3.3)."""
    if isinstance(column, HSSShape):
        coefficient = 0.8 if column.kind is HSSKind.ROUND else 0.95
        return (N - coefficient * column.d) / 2, (B - coefficient * column.bf) / 2
    return (N - 0.95 * column.d) / 2, (B - 0.8 * column.bf) / 2


def _cantilevers_weak(column: IShape | HSSShape, N: float, B: float) -> tuple[float, float]:
    """Critical projections m and n for M2, with the column rotated 90°.

    The plate bending direction is now B, so m is measured against the flange
    width and n against the depth (DG1 §4.3.7).
    """
    if isinstance(column, HSSShape):
        coefficient = 0.8 if column.kind is HSSKind.ROUND else 0.95
        return (B - coefficient * column.bf) / 2, (N - coefficient * column.d) / 2
    return (B - 0.95 * column.bf) / 2, (N - 0.8 * column.d) / 2


def _tension_lever(bp: BasePlate, weak: bool) -> float:
    """Anchor row to the plate bending line at the tension face (DG1 Eq. 4-61)."""
    col = bp.column
    if not weak:
        return bp.f - col.d / 2 + col.tf / 2
    wall = col.tf / 2 if isinstance(col, HSSShape) else 0.0  # I shape: flange tips
    return bp.rod_spacing / 2 - col.bf / 2 + wall


def _weak_anchors(bp: BasePlate) -> bool:
    return bp.rods_per_side >= 2 and bp.rod_spacing > 0


def _triangular_bending(t: bpl.TriangularResult, P_: float, B: float) -> bpl.BendingResult:
    """Adapt the triangular model to the common bending result."""
    if t.case == "not_possible":
        return bpl.BendingResult("not_possible", t.e, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    if t.case == "low_moment":
        return bpl.BendingResult(
            "low_moment", t.e, t.e_kern, t.fp_available * B, t.fp_max, t.bearing_length,
            P_ / t.bearing_length, 0.0, M_plate=t.M_plate, M_plate_tension=0.0,
            bearing_stress=t.fp_max, bearing_capacity=t.fp_available)
    return bpl.BendingResult(
        "large_moment", t.e, t.e_kern, t.fp_available * B, t.fp_max, t.bearing_length,
        t.fp_available * B, t.T, M_plate=t.M_plate,
        M_plate_tension=t.M_plate_tension, bearing_stress=t.fp_max,
        bearing_capacity=t.fp_available)


def _bending_checks(bp: BasePlate, P_: float, M: float, N: float, B: float, f: float,
                    x: float, m: float, n: float, method: Method, combo: str,
                    suffix: str, pressure_model: PressureModel = PressureModel.RECTANGULAR,
                    rod_edge: float = 0.0, rods_in_tension: int = 2,
                    tension_demand: float | None = None
                    ) -> tuple[bpl.BendingResult, float, list[CheckResult]]:
    """Bearing and plate thickness about one axis; returns (model, T, results)."""
    col = bp.column
    results: list[CheckResult] = []
    if pressure_model is PressureModel.TRIANGULAR:
        triangular = bpl.triangular_bending(
            P_, M, N, B, m, n, bp.fc, bp.A2_over_A1, method, rod_edge=rod_edge,
            rods_in_tension=rods_in_tension)
        bend = _triangular_bending(triangular, P_, B)
    else:
        bend = bpl.rectangular_bending(P_, M, N, B, f, bp.fc, bp.A2_over_A1, method)
    T = 0.0
    if bend.case == "not_possible":
        c = Calc(method, combo)
        c.step("q_{max}", "f_{p(max)} B", bend.q_max, Kind.FORCE_PER_LENGTH, DG1)
        results.append(c.result(f"base_plate.bearing{suffix}", f"{DG1} §4.3.6", math.inf,
                                0.0, Kind.FORCE))
        return bend, T, results
    if bend.case == "compression_only":
        comp = bpl.compression_design(P_, col.d, col.bf, N, B, bp.Fy, bp.fc,
                                    bp.A2_over_A1, method,
                                    col.kind if isinstance(col, HSSShape) else None)
        c = Calc(method, combo)
        c.step("f_{p(max)}", r"\phi_c 0.85 f'_c \sqrt{A_2/A_1}", comp.fp_max, Kind.STRESS,
               "AISC 360-22 §J8")
        if bp.bearing_area_model is BearingAreaModel.EFFECTIVE:
            if isinstance(col, HSSShape):
                raise ValueError("effective bearing area is only defined for I-shapes")
            _, area = bpl.effective_area(col.d, col.bf, col.tf, col.tw, bp.tp, N, B)
            c.step("A_{eff}", "", area, Kind.AREA, f"{DG1} App. B.3")
            capacity = comp.fp_max * area
        else:
            capacity = comp.Pp_available
        results.append(c.result(f"base_plate.bearing{suffix}", "AISC 360-22 §J8", P_,
                                capacity, Kind.FORCE))
        results.append(_thickness(f"base_plate.thickness_compression{suffix}", comp.tp_req,
                                  bp.tp,
                                  method, combo, f"{DG1} Eq. 4-15"))
    elif bend.case == "low_moment":
        c = Calc(method, combo)
        if bend.bearing_stress is not None:
            c.step("f_{p,max}", "", bend.bearing_stress, Kind.STRESS, f"{DG1} App. B.2")
            results.append(c.result(f"base_plate.bearing{suffix}", f"{DG1} App. B.2",
                                    bend.bearing_stress,
                                    required(bend.bearing_capacity, "bearing capacity"),
                                    Kind.STRESS))
        else:
            c.step("e", "M/P", bend.e, Kind.LENGTH, f"{DG1} Eq. 4-39")
            c.step("e_{crit}", r"\frac{N}{2} - \frac{P}{2 q_{max}}", bend.e_crit,
                   Kind.LENGTH, f"{DG1} Eq. 4-40")
            c.step("Y", "N - 2e", bend.Y, Kind.LENGTH, f"{DG1} Eq. 4-42")
            c.step("q", "P/Y", bend.q, Kind.FORCE_PER_LENGTH, f"{DG1} Eq. 4-43")
            c.step("q_{max}", "f_{p(max)} B", bend.q_max, Kind.FORCE_PER_LENGTH,
                   f"{DG1} Eq. 4-37")
            results.append(c.result(f"base_plate.bearing{suffix}", f"{DG1} §4.3.3", bend.q,
                                    bend.q_max, Kind.FORCE_PER_LENGTH))
        if bend.M_plate is not None:
            c.step("M_{pl}", "", bend.M_plate, Kind.MOMENT, f"{DG1} App. B.2")
            tp_req = bpl.plate_thickness_from_moment(bend.M_plate, bp.Fy, method)
            results.append(_thickness(
                f"base_plate.thickness_compression{suffix}", tp_req, bp.tp, method, combo,
                f"{DG1} App. B.2", c.steps, _tp_expression(method, r"\sqrt{M_{pl}/F_y}")))
        else:
            tp_req, steps = _compression_steps(method, bend.q / B, bend.Y, m, n, bp.Fy)
            results.append(_thickness(f"base_plate.thickness_compression{suffix}", tp_req,
                                      bp.tp, method, combo, f"{DG1} Eq. 4-51", steps,
                                      _tp_expression(method, r"\sqrt{M_{pl}/F_y}")))
    else:
        T = bend.T
        c = Calc(method, combo)
        c.step("q_{max}", "f_{p(max)} B", bend.q_max, Kind.FORCE_PER_LENGTH, f"{DG1} Eq. 4-37")
        c.step("Y", r"\left(f + \frac{N}{2}\right) - \sqrt{\left(f + \frac{N}{2}\right)^2 - "
               r"\frac{2(Pf + M)}{q_{max}}}", bend.Y, Kind.LENGTH, f"{DG1} Eq. 4-58")
        c.step("T", "q_{max} Y - P", T, Kind.FORCE, f"{DG1} Eq. 4-55")
        bearing_steps = list(c.steps)
        if bend.bearing_stress is not None:
            results.append(c.result(f"base_plate.bearing{suffix}", f"{DG1} App. B.2",
                                    bend.bearing_stress,
                                    required(bend.bearing_capacity, "bearing capacity"),
                                    Kind.STRESS))
        if bend.M_plate is not None:
            c.step("M_{pl}", "", bend.M_plate, Kind.MOMENT, f"{DG1} App. B.2")
            tp_req = bpl.plate_thickness_from_moment(bend.M_plate, bp.Fy, method)
            results.append(_thickness(
                f"base_plate.thickness_compression{suffix}", tp_req, bp.tp, method, combo,
                f"{DG1} App. B.2", bearing_steps + c.steps,
                _tp_expression(method, r"\sqrt{M_{pl}/F_y}")))
        elif bend.Y > 0:
            tp_req, steps = _compression_steps(method, bend.fp_max, bend.Y, m, n, bp.Fy)
            results.append(_thickness(f"base_plate.thickness_compression{suffix}", tp_req,
                                      bp.tp, method, combo, f"{DG1} Eq. 4-51",
                                      bearing_steps + steps,
                                      _tp_expression(method, r"\sqrt{M_{pl}/F_y}")))
        if bend.M_plate_tension is not None and bend.M_plate_tension > 0:
            c = Calc(method, combo)
            c.step("M_{pl,t}", "", bend.M_plate_tension, Kind.MOMENT, f"{DG1} App. B.2")
            tp_req = bpl.plate_thickness_from_moment(bend.M_plate_tension, bp.Fy, method)
            results.append(_thickness(
                f"base_plate.thickness_tension{suffix}", tp_req, bp.tp, method, combo,
                f"{DG1} App. B.2", bearing_steps + c.steps,
                _tp_expression(method, r"\sqrt{M_{pl,t}/F_y}")))
        else:
            c = Calc(method, combo)
            c.step("x", "" if suffix else r"f - \frac{d}{2} + \frac{t_f}{2}", x, Kind.LENGTH,
                   f"{DG1} Eq. 4-61")
            tension = T if tension_demand is None else tension_demand
            if tension != T:
                c.step("T_{req}", "", tension, Kind.FORCE, f"{DG1} §6.4")
            results.append(_thickness(
                f"base_plate.thickness_tension{suffix}",
                bpl.plate_thickness_tension(tension, x, B, bp.Fy, method), bp.tp, method,
                combo, f"{DG1} Eq. 4-62", bearing_steps + c.steps,
                _tp_expression(method, r"\sqrt{\frac{T x}{B F_y}}")))

    return bend, T, results


def _weak_axis_without_anchors(bp: BasePlate, P_: float, M2: float, method: Method,
                               combo: str) -> CheckResult:
    """Weak-axis moment resisted by bearing only (no rods off the axis): e ≤ e_crit."""
    c = Calc(method, combo)
    q_max = c.step("q_{max}", "f_{p(max)} N", bpl.bearing_stress(bp.fc, bp.A2_over_A1, method)
                   * bp.N, Kind.FORCE_PER_LENGTH, f"{DG1} Eq. 4-37")
    capacity = max(P_, 0.0) * (bp.B / 2 - max(P_, 0.0) / (2 * q_max))
    c.step("M_{2,cap}", r"P\left(\frac{B}{2} - \frac{P}{2 q_{max}}\right)", capacity,
           Kind.MOMENT, f"{DG1} Eq. 4-40")
    return c.result("base_plate.bearing_weak", f"{DG1} §4.3.3", M2, capacity, Kind.MOMENT)


def _rod_positions(bp: BasePlate) -> list[tuple[float, float]]:
    k = bp.rods_per_side
    ys = ([-bp.rod_spacing / 2 + j * bp.rod_spacing / (k - 1) for j in range(k)] if k > 1
          else [0.0])
    return [(x, y) for x in (bp.f, -bp.f) for y in ys]


def _elastic_rod_forces(bp: BasePlate, P_: float, M: float, M2: float) -> list[float]:
    """Rod forces without bearing: -P/n + M x/Σx² + M2 y/Σy² (tension positive)."""
    rods = _rod_positions(bp)
    sx = sum(x * x for x, _ in rods)
    sy = sum(y * y for _, y in rods)
    return [-P_ / len(rods) + M * x / sx + (M2 * y / sy if sy else 0.0) for x, y in rods]


def _face_tension_capacity(bp: BasePlate, rods: int, method: Method) -> float:
    """Available tensile steel strength of the rods of one face (DG1 Example 4.7-14)."""
    if method is Method.LRFD:
        Fu = bp.rod.material.Fu
        per_rod = anchors.steel_tension(bp.rod.diameter, Fu, Fu, 0.0, method).capacity
    else:
        per_rod = bolts.bolt_tension(bp.rod, 0.0, method).capacity
    return rods * per_rod


def _biaxial_interaction(bp: BasePlate, P_: float, M: float, M2: float, method: Method,
                         combo: str) -> CheckResult:
    """(Mx/Mx,cap)² + (My/My,cap)² ≤ 1.0 (DG1 Eq. 4-69)."""
    c = Calc(method, combo)
    caps = []
    for label, moment, N, B, f, rods in (("x", M, bp.N, bp.B, bp.f, bp.rods_per_side),
                                          ("y", M2, bp.B, bp.N, bp.rod_spacing / 2, 2)):
        T_cap = c.step(f"T_{{{label},cap}}", "", _face_tension_capacity(bp, rods, method),
                       Kind.FORCE, f"{DG1} Example 4.7-14")
        Y, cap = bpl.biaxial_capacity(P_, N, B, f, bp.fc, bp.A2_over_A1, T_cap, method)
        c.step(f"Y_{{{label}}}", r"\frac{T_{cap} + P}{q_{max}}", Y, Kind.LENGTH,
               f"{DG1} §4.3.7")
        caps.append(c.step(f"M_{{{label},cap}}",
                           r"q_{max} Y\left(f + \frac{N}{2} - \frac{Y}{2}\right) - P f",
                           cap, Kind.MOMENT, f"{DG1} §4.3.7"))
        c.step(f"M_{{u{label}}}" if method is Method.LRFD else f"M_{{a{label}}}", "", moment,
               Kind.MOMENT)
    ratio = (sum((m_ / cap) ** 2 for m_, cap in zip((M, M2), caps, strict=True))
             if min(caps) > 0 else math.inf)
    c.step(r"\sum (M/M_{cap})^2", "", ratio, clause=f"{DG1} Eq. 4-69")
    return c.result("base_plate.biaxial", f"{DG1} Eq. 4-69", ratio, 1.0, Kind.DIMENSIONLESS)


_LUG_IDS = {"element.shear_yielding": "lug_shear_yielding",
            "element.shear_rupture": "lug_shear_rupture",
            "element.flexural_yielding": "lug_flexural_yielding",
            "element.flexural_rupture": "lug_flexural_rupture"}


def _renamed(check: CheckResult, key: str, steps: tuple = ()) -> CheckResult:
    return check.model_copy(update={"id": f"base_plate.{key}",
                                    "text_id": f"check.base_plate.{key}",
                                    "steps": (*steps, *check.steps)})


def _lug_plate_moment(c: Calc, M_sl: float, N: float, B: float, f: float, bp: BasePlate,
                      method: Method, axis: str) -> float:
    """Plate moment at the lug from the lug moment alone, DG1 Example 4.7-5.

    The concentrated moment M_sl = V e enters the plate at the lug and is resisted by the
    tension rods and a bearing block at the opposite edge, as in the Guide (P = 0, large
    moment). The plate moment on either side of the lug is T f or q Y (N/2 - Y/2), and
    the two add up to M_sl. The column axial load and moment are left out: they reach the
    plate through the column, and the plate cantilevers beyond it are checked by the
    plate thickness checks; inside the column footprint the column itself
    stiffens the plate. Using q_max Y with the whole bearing block of the column loads
    gave a bearing force far above P and plate moments 10 to 20 times too large.
    """
    clause = f"{DG1} Example 4.7-5"
    c.step(f"M_{{sl,{axis}}}", "V e", M_sl, Kind.MOMENT, clause)
    bend = bpl.rectangular_bending(0.0, M_sl, N, B, f, bp.fc, bp.A2_over_A1, method)
    if bend.case == "not_possible" or not bend.Y > 0:
        return c.step(f"M_{{pl,{axis}}}", r"M_{sl}", M_sl, Kind.MOMENT, clause)
    c.step(f"q_{{max,{axis}}}", r"f_{p(max)} B", bend.q_max, Kind.FORCE_PER_LENGTH, clause)
    Y = c.step(f"Y_{{sl,{axis}}}", r"\left(f + \frac{N}{2}\right) - "
               r"\sqrt{\left(f + \frac{N}{2}\right)^2 - \frac{2 M_{sl}}{q_{max}}}",
               bend.Y, Kind.LENGTH, clause)
    T = c.step(f"T_{{sl,{axis}}}", r"q_{max} Y", bend.T, Kind.FORCE, clause)
    return c.step(f"M_{{pl,{axis}}}",
                  r"\max\left[T f,\ q_{max} Y \left(\frac{N}{2} - \frac{Y}{2}\right)\right]",
                  max(T * f, bend.q_max * Y * (N / 2 - Y / 2)), Kind.MOMENT, clause)


def _shear_lug_checks(bp: BasePlate, P_: float, shears: tuple[float, float], method: Method,
                      combo: str) -> list[CheckResult]:
    lug = required(bp.shear_lug, "shear lug")
    steel = bp.materials[lug.grade]
    out: list[CheckResult] = []
    for V in (v for v in shears if v > 0):
        c = Calc(method, combo)
        e = c.step("e", r"g + \frac{h_{sl}}{2}", lug.grout + lug.embedment / 2, Kind.LENGTH,
                   f"{DG1} Example 4.7-5", g=(lug.grout, Kind.LENGTH),
                   h_sl=(lug.embedment, Kind.LENGTH))
        M = c.step("M_{sl}", "V e", V * e, Kind.MOMENT, f"{DG1} Example 4.7-5")
        if method is Method.LRFD:
            out.append(_lug_bearing(bp, P_, V, method, combo))
            if lug.ca1:
                out.append(anchors.shear_lug_breakout(lug.width, lug.embedment, lug.ca1, bp.fc,
                                                      V, method, ca2=lug.ca2, combo=combo))
        for check in transfer.lug_steel_checks(lug.width, lug.thickness, steel.Fy, steel.Fu, V,
                                               M, method, combo):
            out.append(_renamed(check, _LUG_IDS[check.id], tuple(c.steps)))
        out.append(_renamed(transfer.lug_weld(lug.width, lug.thickness, lug.weld, lug.FEXX, V, M,
                                              method, combo), "lug_weld", tuple(c.steps)))
    c = Calc(method, combo)
    e = lug.grout + lug.embedment / 2
    moments = []
    if shears[0] > 0:
        moments.append(_lug_plate_moment(c, shears[0] * e, bp.N, bp.B, bp.f, bp, method, "x"))
    if shears[1] > 0:
        moments.append(_lug_plate_moment(c, shears[1] * e, bp.B, bp.N, bp.rod_spacing / 2, bp,
                                         method, "y"))
    if moments:
        check = transfer.lug_plate_bending(lug.width, bp.tp, bp.Fy, max(moments), method, combo)
        out.append(check.model_copy(update={"steps": (*c.steps, *check.steps)}))
    if bp.hef:
        c = Calc(method, combo)
        need = c.step(r"2.5 h_{sl}", "", 2.5 * lug.embedment, Kind.LENGTH,
                      "ACI 318-19 §17.11.1")
        out.append(c.result("base_plate.lug_anchor_embedment", "ACI 318-19 §17.11.1", need,
                            bp.hef, Kind.LENGTH))
    return out


def _concrete_not_checked(check_id: str, demand: float, method: Method, combo: str,
                          clause: str, applicable: bool) -> CheckResult:
    """A concrete limit state of the anchors that is not computed, shown in the report.

    ``applicable`` True gives a result that does not pass (capacity 0): the rods
    carry load and the data to check the concrete is missing. False marks a state
    that the method does not cover (ACI 318 with ASD loads); the LRFD combinations
    check it.
    """
    c = Calc(method, combo)
    c.step("N", "", demand, Kind.FORCE, clause)
    return c.result(check_id, clause, demand, 0.0, Kind.FORCE, applicable=applicable)


def _rod_strengths(bp: BasePlate) -> tuple[float, float]:
    """(F_u, F_y) of the rod for f_uta = min(F_u, 1.9 F_y, 125 ksi) (ACI 318-19 §17.6.1.2).

    A grade without a yield stress (AISC 360 bolt grades) takes F_y = F_u, so only F_u
    and 125 ksi limit f_uta.
    """
    grade = bp.rod.material
    return grade.Fu, grade.Fy if grade.Fy is not None else grade.Fu


def _lug_bearing(bp: BasePlate, P_: float, V: float, method: Method,
                 combo: str) -> CheckResult:
    """Bearing of the lug down to 2 t_sl (ACI 318-19 §17.11.2.1.1), with ψbrg,sl from the
    axial load (§17.11.2.2)."""
    lug = required(bp.shear_lug, "shear lug")
    c = Calc(method, combo)
    if P_ < 0:
        nsa = anchors.tensile_stress_area(bp.rod.diameter) * anchors.futa(*_rod_strengths(bp))
        psi = c.step(r"\psi_{brg,sl}", r"1 + \frac{P_u}{n N_{sa}} \le 1",
                     max(min(1 + P_ / (bp.rods * nsa), 1.0), 0.0), clause="ACI 318-19 §17.11.2.2")
    else:
        psi = c.step(r"\psi_{brg,sl}", r"1 + \frac{4 P_u}{A_{bp} f'_c} \le 2",
                     min(1 + 4 * P_ / (bp.N * bp.B * bp.fc), 2.0),
                     clause="ACI 318-19 §17.11.2.2")
    crossed = lug.direction == "both"
    depth = anchors.shear_lug_bearing_depth(lug.width, lug.embedment, lug.thickness, crossed)
    stiffened = depth > min(lug.embedment, 2 * lug.thickness)
    c.step("h_{ef,sl}", r"2 t_{sl} + (h_{sl} - 2 t_{sl}) \min(5 t_{sl}/b_{sl},\ 1)" if stiffened
           else r"\min(h_{sl},\ 2 t_{sl})", depth, Kind.LENGTH, "ACI 318-19 §17.11.2.1.1",
           h_sl=(lug.embedment, Kind.LENGTH), t_sl=(lug.thickness, Kind.THICKNESS))
    check = anchors.shear_lug_bearing(lug.width, depth, bp.fc, V, method, psi, combo)
    return check.model_copy(update={"steps": (*c.steps, *check.steps)})


def _embedded_base_checks(bp: BasePlate, forces: Forces, P_: float, V: float, M: float,
                          M2: float, method: Method, combo: str) -> list[CheckResult]:
    """Checks of a Type I or Type II embedded base (DG1 Chapter 5)."""
    if method is not Method.LRFD:
        raise ValueError("embedded base requires LRFD")
    if isinstance(bp.column, HSSShape):
        raise ValueError("embedded base is only defined for I-shapes")
    if M2:
        raise ValueError("embedded base does not support weak-axis moment yet")
    if bp.weak_base is not None:
        raise ValueError("embedded base and weak base cannot be combined")
    if bp.shear_lug is not None:
        raise ValueError("embedded base does not support a shear lug yet")
    embedded = required(bp.embedded_base, "embedded base")
    if embedded.type == EmbeddedType.TYPE_II:
        return _type2_checks(bp, P_, V, M, method, combo)
    if P_ < 0 and embedded.base_plate_width is None:
        raise ValueError("embedded base with net uplift needs an embedded base plate "
                         "(base_plate_width and base_plate_thickness)")
    col = bp.column
    bj = (col.bf + embedded.base_plate_width) / 2 if embedded.base_plate_width else None
    results = [_horizontal_bearing(bp, V, M, combo, bj)]
    face = seismic.face_plate_design(P_, col.d, col.bf, col.tf, col.tw, bp.fc, bp.Fy)
    if P_ > 0:
        c = Calc(method, combo)
        c.step("A_1", r"(b_f - t_w)(d - 2t_f)", face["A1"], Kind.AREA, f"{DG1} §5.3")
        c.step(r"\phi P_p", "0.65 (1.7 f'_c) A_1", face["phiPp"], Kind.FORCE,
               f"{DG1} §5.3")
        results.append(c.result("base_plate.face_plate_bearing", f"{DG1} §5.3",
                                P_, face["phiPp"], Kind.FORCE))
        c = Calc(method, combo)
        c.step("l", r"\frac{\sqrt{db_f}}{4}", face["l"], Kind.LENGTH, f"{DG1} §5.3")
        c.step("t_{p,min}", r"l\sqrt{\frac{2P}{0.9F_y A_1}}", face["tp_min"],
               Kind.THICKNESS, f"{DG1} §5.3")
        results.append(c.result("base_plate.face_plate_thickness", f"{DG1} §5.3",
                                face["tp_min"], embedded.face_plate_thickness,
                                Kind.THICKNESS))
        if embedded.face_plate_weld:
            results.append(_face_plate_weld(bp, P_, method, combo))
    c = Calc(method, combo)
    c.step("t_{p,min,seismic}", r"\max(0.75t_w,\ 3/8\ in)", face["tp_min_seismic"],
           Kind.THICKNESS, "AISC 341-22 §F3.5b.4")
    results.append(c.result("base_plate.face_plate_seismic",
                            "AISC 341-22 §F3.5b.4", face["tp_min_seismic"],
                            embedded.face_plate_thickness, Kind.THICKNESS))
    if embedded.base_plate_width:
        results += _embedded_plate_checks(bp, P_, method, combo)
    return results


def _horizontal_bearing(bp: BasePlate, V: float, M: float, combo: str,
                        bj: float | None) -> CheckResult:
    """φM_HB of the embedment (DG1 Eq. 5-6) with the optional horizontal reinforcement."""
    embedded, col = required(bp.embedded_base, "embedded base"), bp.column
    fields = {}
    for name, layer in (("top", embedded.rebar_top), ("bottom", embedded.rebar_bottom)):
        fields[f"F_rebar_{name}"] = layer.area * layer.fy if layer else 0.0
        fields[f"d_rebar_{name}"] = layer.depth if layer else 0.0
    return seismic.embedded_base_moment(
        V, embedded.embedment, col.bf, embedded.foundation_width, bp.fc, M,
        embedded.beta1, combo, bj=bj, damage_limit=embedded.damage_limit, **fields)


def _electrode_strength(bp: BasePlate) -> float:
    from openconex.core.materials import ELECTRODES
    library = {**ELECTRODES, **bp.electrodes}
    return library[bp.electrode].FEXX


def _face_plate_weld(bp: BasePlate, P_: float, method: Method, combo: str) -> CheckResult:
    """Fillet welds of the face bearing plates to the column (AISC 360-22 §J2.4).

    Each of the two plates is welded along the web and the inside faces of both
    flanges, L = 2(d - 2t_f) + 2(b_f - t_w); the welds carry the bearing force P.
    The directional strength increase is not used (k_ds = 1.0).
    """
    embedded = required(bp.embedded_base, "embedded base")
    col, w = bp.column, required(embedded.face_plate_weld, "face_plate_weld")
    c = Calc(method, combo)
    length = c.step("L_w", r"2(d - 2t_f) + 2(b_f - t_w)",
                    2 * (col.d - 2 * col.tf) + 2 * (col.bf - col.tw), Kind.LENGTH,
                    f"{DG1} §5.3")
    fexx = c.step("F_{EXX}", "", _electrode_strength(bp), Kind.STRESS, "AISC 360-22 §J2.4")
    rn = c.step("R_n", r"0.60 F_{EXX} (0.707 w) L_w", 0.6 * fexx * 0.707 * w * length,
                Kind.FORCE, "AISC 360-22 Eq. J2-4", w=(w, Kind.THICKNESS))
    cap = c.step(r"\phi R_n", r"0.75 R_n", 0.75 * rn, Kind.FORCE, "AISC 360-22 §J2.4")
    return c.result("base_plate.face_plate_weld", "AISC 360-22 §J2.4", P_, cap, Kind.FORCE)


def _embedded_plate_checks(bp: BasePlate, P_: float, method: Method,
                           combo: str) -> list[CheckResult]:
    """Embedded base plate at the bottom of the column: bearing, bending and uplift."""
    embedded, col = required(bp.embedded_base, "embedded base"), bp.column
    width = required(embedded.base_plate_width, "base_plate_width")
    tp = embedded.base_plate_thickness
    if tp is None:
        raise ValueError("embedded base plate needs base_plate_thickness")
    out: list[CheckResult] = []
    load = abs(P_)
    if load == 0:
        return out
    comp = bpl.compression_design(load, col.d, col.bf, width, width, bp.Fy, bp.fc,
                                  bp.A2_over_A1, method)
    c = Calc(method, combo)
    c.step("N = B", "", width, Kind.LENGTH, f"{DG1} §5.2")
    c.step("m", r"\frac{N - 0.95d}{2}", comp.m, Kind.LENGTH, f"{DG1} Eq. 4-10")
    c.step("n", r"\frac{B - 0.8b_f}{2}", comp.n, Kind.LENGTH, f"{DG1} Eq. 4-11")
    c.step(r"\lambda n'", "", comp.lambda_n_prime, Kind.LENGTH, f"{DG1} Eq. 4-12")
    c.step("l", r"\max(m, n, \lambda n')", comp.l_crit, Kind.LENGTH, f"{DG1} §4.3.1")
    if P_ > 0:
        cb = Calc(method, combo)
        cb.step("f_{p(max)}", r"\phi_c 0.85 f'_c \sqrt{A_2/A_1}", comp.fp_max, Kind.STRESS,
                "AISC 360-22 §J8")
        out.append(cb.result("base_plate.embedded_plate_bearing", "AISC 360-22 §J8", P_,
                             comp.Pp_available, Kind.FORCE))
        c.step("t_{p,req}", r"l\sqrt{\frac{2P_u}{\phi F_y B N}}", comp.tp_req,
               Kind.THICKNESS, f"{DG1} Eq. 4-15")
        out.append(c.result("base_plate.embedded_plate_thickness", f"{DG1} Eq. 4-15",
                            comp.tp_req, tp, Kind.THICKNESS))
        return out
    T = load
    c.step("T_u", "-P_u", T, Kind.FORCE)
    c.step("t_{p,req}", r"l\sqrt{\frac{2T_u}{\phi F_y B N}}", comp.tp_req, Kind.THICKNESS,
           f"{DG1} Eq. 4-15")
    out.append(c.result("base_plate.embedded_plate_thickness", f"{DG1} Eq. 4-15",
                        comp.tp_req, tp, Kind.THICKNESS))
    side = max((embedded.foundation_width - width) / 2, 0.0)
    edges = anchors.Edges(left=side, right=side, bottom=side, top=side)
    breakout = anchors.breakout_tension(embedded.embedment, bp.fc, T, method, span_x=width,
                                        span_y=width, edges=edges, cracked=bp.cracked,
                                        seismic=bp.seismic, combo=combo)
    out.append(_renamed(breakout, "embedded_uplift_breakout"))
    column_area = 2 * col.bf * col.tf + (col.d - 2 * col.tf) * col.tw
    pull = anchors.pullout(width * width - column_area, bp.fc, T, method, bp.cracked,
                           bp.seismic, combo)
    out.append(_renamed(pull, "embedded_uplift_pullout"))
    return out


def _type2_checks(bp: BasePlate, P_: float, V: float, M: float, method: Method,
                  combo: str) -> list[CheckResult]:
    """Type II embedded base (DG1 §5.2.2), conservative.

    The foundation below the embedded base plate is designed for vertical
    forces, so the plate carries the whole axial force: compression bearing
    down on it, tension bearing up on the concrete above. DG1 gives no
    definitive method for the vertical-bearing moment M_VB and notes that it may
    be negligible when horizontal reinforcement is attached (Scenario 2), so
    OpenConex takes M_VB = 0 and the moment is resisted by φM_HB (Eq. 5-6) alone.
    Without attached reinforcement, the breakout force F_t of Eq. 5-9 (Scenario
    1) is reported in the trace for information only.
    """
    embedded, col = required(bp.embedded_base, "embedded base"), bp.column
    if embedded.base_plate_width is None or embedded.base_plate_thickness is None:
        raise ValueError("embedded base Type II needs the embedded base plate "
                         "(base_plate_width and base_plate_thickness)")
    bj = (col.bf + embedded.base_plate_width) / 2
    mhb = _horizontal_bearing(bp, V, M, combo, bj)
    c = Calc(method, combo)
    c.step("M_{VB}", r"0\ \text{(neglected, conservative)}", 0.0, Kind.MOMENT,
           f"{DG1} §5.2.2")
    if embedded.rebar_top is None and embedded.rebar_bottom is None:
        c.step("A_{35}", "", type2_breakout_area(bp), Kind.AREA, f"{DG1} §5.2.2")
        c.step("F_t", r"\frac{40}{9} A_{35} \sqrt{\frac{f'_c}{d_{embed}}}",
               type2_breakout_force(bp), Kind.FORCE, f"{DG1} Eq. 5-9 (information only)")
    results = [mhb.model_copy(update={"steps": (*mhb.steps, *c.steps)})]
    if P_ != 0:
        results += _embedded_plate_checks(bp, P_, method, combo)
    return results


def type2_breakout_area(bp: BasePlate) -> float:
    """A_35 of DG1 Eq. 5-9: projected area of the 35° cone above the tension-side block.

    The block is 0.3N long (N = embedded plate width, along the bending) at the
    plate edge and as wide as the plate; the cone rises d_embed at 35° from the
    horizontal on every side, limited by the foundation width in both directions.
    """
    embedded = required(bp.embedded_base, "embedded base")
    width = required(embedded.base_plate_width, "base_plate_width")
    depth = embedded.embedment
    spread = depth / math.tan(math.radians(35.0))
    side = max((embedded.foundation_width - width) / 2, 0.0)
    along = 0.3 * width + spread + min(spread, side)
    across = width + 2 * min(spread, side)
    return along * across


def type2_breakout_force(bp: BasePlate) -> float:
    """F_t of DG1 Eq. 5-9 (CCD method, f'c in psi and lengths in in, result in lb) [N]."""
    fc_psi = bp.fc / to_internal(1.0, "psi", Kind.STRESS)
    inch = to_internal(1.0, "in", Kind.LENGTH)
    area = type2_breakout_area(bp) / inch**2
    depth = required(bp.embedded_base, "embedded base").embedment / inch
    lb = 40 / 9 * area * math.sqrt(fc_psi / depth)
    return to_internal(lb, "lbf", Kind.FORCE)


def concrete_edges(bp: BasePlate, both_rows: bool = False) -> anchors.Edges:
    """Edge distances of the anchors in tension: ``edges`` if given, else from the pedestal.

    left/right are along B from the outer rods of a row; bottom is along N from the
    tension row to its edge, top to the opposite edge (from the other row when
    ``both_rows``). Without either, the concrete is taken as unbounded.
    """
    if bp.edges.values() or not (bp.pedestal_N and bp.pedestal_B):
        return bp.edges
    if bp.pedestal_shape == PedestalShape.ROUND:
        e = ped_mod.round_edges(bp.pedestal_N / 2, bp.f, bp.rod_spacing / 2)
        return anchors.Edges(left=e, right=e, bottom=e, top=e if both_rows else e + 2 * bp.f)
    side = max((bp.pedestal_B - bp.rod_spacing) / 2, 0.0)
    near = max(bp.pedestal_N / 2 - bp.f, 0.0)
    far = near if both_rows else bp.pedestal_N / 2 + bp.f
    return anchors.Edges(left=side, right=side, bottom=near, top=far)


def _a2_over_a1(bp: BasePlate, method: Method, combo: str) -> CheckResult:
    """A2/A1 used ≤ the largest concentric, similar area inside the pedestal (§J8)."""
    c = Calc(method, combo)
    ped_N = required(bp.pedestal_N, "pedestal_N")
    if bp.pedestal_shape == PedestalShape.ROUND:
        k = c.step("k", r"\frac{D_{ped}}{\sqrt{N^2 + B^2}}",
                   ped_N / math.hypot(bp.N, bp.B), clause="AISC 360-22 §J8")
    else:
        ped_B = required(bp.pedestal_B, "pedestal_B")
        k = c.step("k", r"\min(N_{ped}/N,\ B_{ped}/B)",
                   min(ped_N / bp.N, ped_B / bp.B), clause="AISC 360-22 §J8")
    limit = c.step(r"(A_2/A_1)_{max}", r"\min(k^2,\ 4)", min(k * k, 4.0), clause="AISC 360-22 §J8")
    return c.result("base_plate.a2_over_a1", "AISC 360-22 §J8", bp.A2_over_A1, limit,
                    Kind.DIMENSIONLESS)


def _side_face_blowout(bp: BasePlate, area: float, demand: float, method: Method,
                       combo: str) -> CheckResult | None:
    """Side-face blowout of the tension rods near an edge (ACI 318-19 §17.6.4)."""
    edges = concrete_edges(bp)
    candidates = [(c, other) for c, other in ((edges.left, edges.bottom),
                                               (edges.bottom, edges.left)) if c is not None]
    if not bp.hef or not candidates:
        return None
    ca1, ca2 = min(candidates, key=lambda e: e[0])
    if bp.hef <= 2.5 * ca1:
        return None
    return anchors.side_face_blowout(ca1, area, bp.fc, demand, method, bp.hef, ca2,
                                     seismic=bp.seismic, combo=combo)


def _concrete_shear(bp: BasePlate, components: tuple[float, float], V: float,
                    previous: list[CheckResult], method: Method,
                    combo: str) -> list[CheckResult]:
    """Breakout toward the edge, pryout and tension-shear interaction (ACI 318-19 §17.7, §17.8).

    The row nearest the edge takes the whole shear (ACI Fig. R17.7.2.1b, case 3;
    DG1 Example 4.7-4).
    """
    out: list[CheckResult] = []
    edges = concrete_edges(bp)
    hef = bp.hef or 8 * bp.rod.diameter
    # (shear, ca1 toward the edge, spacing of the front row, side distances, front anchors)
    cases = ((components[0], edges.bottom, bp.rod_spacing, (edges.left, edges.right),
              bp.rods_per_side),
             (components[1], edges.left, 2 * bp.f, (edges.bottom, edges.top), 2))
    for v, ca1, spacing, ca2, front in cases:
        if v > 0 and ca1:
            out.append(anchors.breakout_shear(bp.rod.diameter, hef, ca1, bp.fc, v, method,
                                              spacing=spacing, ca2=ca2, cracked=bp.cracked,
                                              combo=combo, anchors=front))
    if bp.hef:
        whole = anchors.breakout_tension(bp.hef, bp.fc, 0.0, method, span_x=bp.rod_spacing,
                                         span_y=2 * bp.f, edges=concrete_edges(bp, True),
                                         cracked=bp.cracked, seismic=bp.seismic, combo=combo,
                                         anchors=bp.rods)
        ncbg = next(s.value for s in reversed(whole.steps) if s.symbol == "N_{cbg}")
        out.append(anchors.pryout(ncbg, bp.hef, V, method, combo))
    tension = [r.ratio for r in previous if r.id in (
        "anchor.steel_tension", "anchor.concrete_breakout_tension", "anchor.pullout",
        "anchor.side_face_blowout")]
    shear = [r.ratio for r in (*previous, *out) if r.id in (
        "anchor.steel_shear", "anchor.concrete_breakout_shear", "anchor.pryout")]
    if tension and shear:
        out.append(anchors.tension_shear_interaction(max(tension), 1.0, max(shear), 1.0,
                                                     method, combo))
    return out


@dataclass(frozen=True)
class _Demand:
    """Forces of one combination on the plate, after the shear lug takes its share."""

    P: float
    V: float
    """Shear on the rods, √(V2² + V3²) less the lug's share."""
    M: float
    M2: float
    lug_shear: tuple[float, float] = (0.0, 0.0)
    rod_shear: tuple[float, float] = (0.0, 0.0)


@dataclass(frozen=True)
class _RodTension:
    rod: float
    """Tension of the most loaded rod."""
    rod_nd: float
    """Rod tension for the non-ductile concrete modes (pullout, side-face blowout)."""
    group: float
    """Tension of the rod group (concrete breakout)."""


def _validate_forces(bp: BasePlate, P_: float, M: float, M2: float) -> None:
    if bp.bearing_area_model is BearingAreaModel.EFFECTIVE and (M or M2 or P_ < 0):
        raise ValueError("effective bearing area is only defined for concentric compression")
    col = bp.column
    if isinstance(col, HSSShape) and col.kind is HSSKind.ROUND and (M or M2):
        raise ValueError(
            "round HSS with moment is not supported; only axial compression is validated")


def _demand(bp: BasePlate, forces: Forces, P_: float, V: float, M: float,
            M2: float) -> _Demand:
    """Shear and moments left to the plate and rods after the shear lug takes its share."""
    rod_shear = (abs(forces.V2), abs(forces.V3))
    if not bp.shear_lug:
        return _Demand(P_, V, M, M2, rod_shear=rod_shear)
    lug_shear = bp.shear_lug.resisted(forces.V2, forces.V3)
    e = bp.shear_lug.grout + bp.shear_lug.embedment / 2
    rod_shear = (abs(forces.V2) - lug_shear[0], abs(forces.V3) - lug_shear[1])
    return _Demand(P_, math.hypot(*rod_shear), M + lug_shear[0] * e, M2 + lug_shear[1] * e,
                   lug_shear, rod_shear)


def _ductile_anchors(bp: BasePlate, d: _Demand,
                     method: Method) -> seismic.DuctileAnchors | None:
    """Ductile anchors of a weak base (DG1 §6.4.2), sized for the preliminary rod tension."""
    weak = bp.weak_base if method is Method.LRFD else None
    if weak is None:
        return None
    if bp.pressure_model is not PressureModel.RECTANGULAR:
        raise ValueError("weak base requires the rectangular pressure model")
    if d.M2:
        raise ValueError("weak base does not support weak-axis moment yet")
    if bp.rod.material.Fy is None:
        raise ValueError("weak base requires an anchor grade with a defined yield stress")
    preliminary = bpl.rectangular_bending(d.P, d.M, bp.N, bp.B, bp.f, bp.fc,
                                          bp.A2_over_A1, method)
    if preliminary.T <= 0:
        return None
    return seismic.ductile_anchors(
        preliminary.T, bp.rods_per_side, bp.rod.material.Fy, bp.rod.material.Fu,
        weak.reduced_diameter, bp.f, bp.rod.diameter, weak.Rt)


def _weak_base_checks(weak: WeakBase, ductile: seismic.DuctileAnchors, method: Method,
                      combo: str) -> list[CheckResult]:
    """Reduced area and stretch length of the ductile anchors (DG1 §6.4.2)."""
    c = Calc(method, combo)
    c.step(r"T_{red}", r"\frac{\pi d_r^2}{4}F_u", ductile.T_reduced, Kind.FORCE,
           f"{DG1} §6.4.2")
    c.step(r"R_t T_{red}", "", ductile.RtT_reduced, Kind.FORCE, f"{DG1} §6.4.2")
    c.step("N_{req}", r"n R_t T_{red}", ductile.N_required, Kind.FORCE,
           f"{DG1} §6.4.2")
    c.step("A_{s,red,req}", r"\frac{T}{n\phi F_y}", ductile.A_reduced_min,
           Kind.AREA, f"{DG1} §6.4.2")
    provided = math.pi * weak.reduced_diameter**2 / 4
    out = [c.result("base_plate.weak_base_area", f"{DG1} §6.4.2",
                    ductile.A_reduced_min, provided, Kind.AREA)]
    c = Calc(method, combo)
    c.step("L_{stretch,min}", r"\max(8d_a,\ f)", ductile.L_stretch_min, Kind.LENGTH,
           f"{DG1} §6.4.2")
    out.append(c.result("base_plate.weak_base_stretch", f"{DG1} §6.4.2",
                        ductile.L_stretch_min, weak.stretch_length, Kind.LENGTH))
    return out


def _weak_axis(bp: BasePlate, d: _Demand, model: PressureModel, method: Method,
               combo: str) -> tuple[bpl.BendingResult | None, float, list[CheckResult]]:
    """Bending about the weak axis (M2): with anchors across B, or bearing only."""
    if not d.M2:
        return None, 0.0, []
    if not _weak_anchors(bp):
        return None, 0.0, [_weak_axis_without_anchors(bp, d.P, d.M2, method, combo)]
    m_weak, n_weak = _cantilevers_weak(bp.column, bp.N, bp.B)
    return _bending_checks(
        bp, d.P, d.M2, bp.B, bp.N, bp.rod_spacing / 2,
        _tension_lever(bp, True), m_weak, n_weak, method, combo, "_weak", model,
        rod_edge=bp.B / 2 - bp.rod_spacing / 2, rods_in_tension=2)


def _rod_tension(bp: BasePlate, d: _Demand, bend: bpl.BendingResult, T: float,
                 bend_weak: bpl.BendingResult | None, T_weak: float,
                 ductile: seismic.DuctileAnchors | None) -> _RodTension:
    """Tension of one rod and of the group, each axis separately (DG1 §4.3.7)."""
    if bend.case == "uplift" and bend.Y == 0:
        forces_row = bpl.uplift_low_moment(d.P, d.M, [bp.f, -bp.f])
        rod_t = max(forces_row) / bp.rods_per_side
        group_t = -d.P
    else:
        rod_t = T / bp.rods_per_side
        group_t = T
    if d.M2 and bend_weak is not None:
        # each axis separately (DG1 §4.3.7); with uplift, elastic biaxial rod forces
        if not (bend_weak.case == "uplift" and bend_weak.Y == 0):  # all rods in tension
            rod_t = max(rod_t, T_weak / 2)
        group_t = max(group_t, T_weak)
        if d.P < 0:
            elastic = _elastic_rod_forces(bp, d.P, d.M, d.M2)
            rod_t = max(rod_t, max(elastic))
            group_t = max(group_t, sum(r for r in elastic if r > 0))
    rod_t_nd = rod_t
    if ductile is not None:
        rod_t_nd = max(rod_t, ductile.RtT_reduced)
        group_t = max(group_t, ductile.N_required)
    return _RodTension(rod_t, rod_t_nd, group_t)


def _anchor_tension_aci(bp: BasePlate, t: _RodTension, both_rows: bool, method: Method,
                        combo: str) -> list[CheckResult]:
    """Rod steel, concrete breakout or anchor reinforcement, pullout and side-face
    blowout in tension (ACI 318-19 §17.6)."""
    Fu, Fy = _rod_strengths(bp)
    out = [anchors.steel_tension(bp.rod.diameter, Fu, Fy, t.rod, method, combo)]
    if bp.reinforcement is not None:
        reinforcement = bp.reinforcement
        out += anchors.anchor_reinforcement_design(
            t.group, reinforcement.fy, reinforcement.area, reinforcement.db,
            reinforcement.clear_cover, reinforcement.anchor_to_bar, bp.fc,
            bp.hef, reinforcement.le, method, combo,
            spacing=reinforcement.hook_spacing, side_cover=reinforcement.side_cover,
            tied=reinforcement.tied, in_core=reinforcement.in_core)
    elif bp.hef:
        out.append(anchors.breakout_tension(bp.hef, bp.fc, t.group, method,
                                            span_x=bp.rod_spacing,
                                            span_y=2 * bp.f if both_rows else 0.0,
                                            edges=concrete_edges(bp, both_rows),
                                            cracked=bp.cracked, seismic=bp.seismic,
                                            combo=combo,
                                            anchors=bp.rods if both_rows else bp.rods_per_side))
    area = bp.bearing_area or anchors.heavy_hex_bearing_area(bp.rod.diameter)
    out.append(anchors.pullout(area, bp.fc, t.rod_nd, method, bp.cracked,
                               bp.seismic, combo))
    blowout = _side_face_blowout(bp, area, t.rod_nd, method, combo)
    if blowout is not None:
        out.append(blowout)
    return out


def _anchor_checks(bp: BasePlate, d: _Demand, t: _RodTension, both_rows: bool,
                   previous: list[CheckResult], method: Method,
                   combo: str) -> list[CheckResult]:
    """Anchor rods in tension and shear: ACI 318 in LRFD, AISC §J3 bolts in ASD."""
    out: list[CheckResult] = []
    if t.rod > 0 and bp.rods_per_side > 1 and bp.rod_spacing <= 0:
        # the rods of a row would coincide: tension shared at one point, one cone
        c = Calc(method, combo)
        c.step("s", "rod_spacing", bp.rod_spacing, Kind.LENGTH, f"{DG1} §4.3.4")
        out.append(c.result("base_plate.rod_spacing_missing", f"{DG1} §4.3.4", t.group, 0.0,
                            Kind.FORCE))
    if bp.rod_bending_lever is not None and t.rod > 0:
        out.append(transfer.plate_bending_at_rods(
            t.rod, bp.rod_bending_lever, bp.tp, bp.Fy, method, combo))
    shear_rods = bp.rods if bp.washer_thickness else max(bp.rods_per_side, 1)
    rod_v = d.V / shear_rods
    use_friction = d.P > 0 and method is Method.LRFD and not bp.washer_thickness
    Fu, Fy = _rod_strengths(bp)
    if method is Method.LRFD:
        if t.rod > 0:
            out += _anchor_tension_aci(bp, t, both_rows, method, combo)
        if d.V > 0 and use_friction:
            out.append(transfer.friction(d.P, bp.N * bp.B, bp.fc, d.V, bp.friction_mu, combo))
            if bp.friction_mu > transfer.DG1_MU + 1e-9:
                out.append(transfer.friction_mu_note(bp.friction_mu, combo))
        elif d.V > 0:
            out.append(anchors.steel_shear(bp.rod.diameter, Fu, Fy, rod_v, method,
                                           bp.grout_pad, combo))
            out += _concrete_shear(bp, d.rod_shear, d.V, [*previous, *out], method, combo)
        rods_in_shear = d.V > 0 and not use_friction
        if not bp.hef and ((t.rod > 0 and bp.reinforcement is None) or rods_in_shear):
            out.append(_concrete_not_checked(
                "anchor.embedment_missing", t.group if t.rod > 0 else d.V, method, combo,
                "ACI 318-19 §17.6.2, §17.6.4, §17.7.3 (h_ef not given)", applicable=True))
    else:
        if t.rod > 0:
            out.append(bolts.bolt_tension(bp.rod, t.rod, method, combo))
        if d.V > 0:
            out.append(bolts.bolt_shear(bp.rod, rod_v, method, combo=combo))
        if t.rod > 0 or d.V > 0:
            out.append(_concrete_not_checked(
                "anchor.concrete_asd", t.group if t.rod > 0 else d.V, method, combo,
                "ACI 318-19 Chapter 17 (strength design: LRFD combinations only)",
                applicable=False))
    if d.V > 0 and bp.washer_thickness:
        out.append(transfer.rod_tension_shear_bending(
            bp.rod, bp.rods, max(t.group, t.rod_nd * bp.rods_per_side), d.V, bp.tp,
            bp.washer_thickness, method, combo))
    return out


def _weld_and_pedestal(bp: BasePlate, forces: Forces, d: _Demand, method: Method,
                       combo: str) -> list[CheckResult]:
    """Flange welds for the moment and the concrete pedestal."""
    out: list[CheckResult] = []
    col = bp.column
    if d.M > 0 and bp.flange_weld:
        weld = FilletWeld(size=bp.flange_weld, length=col.bf, electrode=bp.electrode,
                          electrodes=bp.electrodes)
        out.append(transfer.flange_weld_for_moment(d.M, col.d, weld, method, combo))
    if bp.pedestal is not None:
        if not (bp.pedestal_N and bp.pedestal_B):
            raise ValueError("pedestal design needs pedestal_N and pedestal_B")
        out += ped_mod.pedestal_checks(
            bp.pedestal, bp.pedestal_N, bp.pedestal_B,
            [(bar.x, bar.y, bar.diameter) for bar in bp.pedestal_rebars], bp.fc, d.P,
            forces.V2, forces.V3, forces.M3, forces.M2, method, combo)
    return out


def check_base_plate(bp: BasePlate, forces: Forces, method: Method,
                     combo: str = "") -> list[CheckResult]:
    """All base plate checks for one set of forces (P, V = √(V2² + V3²), M = M3, M2)."""
    P_, V = forces.P, math.hypot(forces.V2, forces.V3)
    M, M2 = abs(forces.M3), abs(forces.M2)
    _validate_forces(bp, P_, M, M2)
    if bp.embedded_base is not None:
        return _embedded_base_checks(bp, forces, P_, V, M, M2, method, combo)
    d = _demand(bp, forces, P_, V, M, M2)
    results: list[CheckResult] = []
    if bp.pedestal_N and bp.pedestal_B:
        results.append(_a2_over_a1(bp, method, combo))
    m, n = _cantilevers(bp.column, bp.N, bp.B)
    ductile = _ductile_anchors(bp, d, method)
    triangular = bp.pressure_model is PressureModel.TRIANGULAR and d.P > 0
    model = PressureModel.TRIANGULAR if triangular else PressureModel.RECTANGULAR

    bend, T, axis = _bending_checks(
        bp, d.P, d.M, bp.N, bp.B, bp.f, _tension_lever(bp, False), m, n, method, combo, "",
        model, rod_edge=bp.N / 2 - bp.f, rods_in_tension=bp.rods_per_side,
        tension_demand=None if ductile is None else ductile.N_required)
    results += axis
    from . import interference
    results += interference.anchor_interference(bp, method, combo)
    if ductile is not None and bp.weak_base is not None:
        results += _weak_base_checks(bp.weak_base, ductile, method, combo)
    if bend.case == "not_possible":
        return results
    bend_weak, T_weak, axis = _weak_axis(bp, d, model, method, combo)
    results += axis

    tension = _rod_tension(bp, d, bend, T, bend_weak, T_weak, ductile)
    both_rows = bend.case == "uplift" and bend.Y == 0
    results += _anchor_checks(bp, d, tension, both_rows, results, method, combo)
    if d.M2 and bend_weak is not None:
        results.append(_biaxial_interaction(bp, d.P, d.M, d.M2, method, combo))
    if bp.shear_lug and any(d.lug_shear):
        results += _shear_lug_checks(bp, d.P, d.lug_shear, method, combo)
    return results + _weld_and_pedestal(bp, forces, d, method, combo)


def check_envelope(bp: BasePlate, combinations: Iterable[LoadCombination],
                   case_forces: Mapping[str, Forces]
                   ) -> tuple[list[CheckResult], CheckResult | None]:
    """Run every combination; return all results and the governing one (None if none)."""
    results: list[CheckResult] = []
    for combo in combinations:
        results += check_base_plate(bp, combine(combo, case_forces), combo.method, combo.name)
    return results, governing(results)


def optimize_base_plate(bp: BasePlate, combinations: Iterable[LoadCombination],
                        case_forces: Mapping[str, Forces], step: float | None = None) -> BasePlate:
    """Reduce N, B and tp while every combination remains satisfied.

    The search is a deterministic coordinate descent from the current plate:
    it tries one dimension step at a time and keeps the reduction only if the
    complete envelope, including interference checks, still passes.
    """
    if bp.embedded_base is not None:
        return bp
    combos = list(combinations)
    step = step or to_internal(1.0, "in", Kind.LENGTH)
    tp_step = to_internal(0.25, "in", Kind.THICKNESS)
    col = bp.column
    min_n = max(col.d, col.bf) + 2 * step
    min_b = max(col.d, col.bf) + 2 * step
    min_tp = to_internal(0.25, "in", Kind.THICKNESS)

    def passes(candidate: BasePlate) -> bool:
        results, _ = check_envelope(candidate, combos, case_forces)
        return not any(result.status is Status.NG for result in results)

    if not passes(bp):
        return bp
    settings = {"N": (min_n, step), "B": (min_b, step), "tp": (min_tp, tp_step)}
    best = bp
    for order in itertools.permutations(("N", "B", "tp")):
        candidate = bp
        changed = True
        while changed:
            changed = False
            for field_name in order:
                limit, increment = settings[field_name]
                while getattr(candidate, field_name) - increment >= limit:
                    trial = replace(
                        candidate, **{field_name: getattr(candidate, field_name) - increment})
                    if not passes(trial):
                        break
                    candidate = trial
                    changed = True
        if candidate.N * candidate.B * candidate.tp < best.N * best.B * best.tp:
            best = candidate
    return best
