# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Moment connections of W beams to square and rectangular HSS columns.

AISC 360-22 §K2.3 sends concentrated forces on rectangular HSS to Chapter J with the
effective widths of §K1; the Manual (16th ed., Part 11) and Design Guide 24 (2nd ed.,
Chapter 6) describe the load paths. Five details:

* ``welded_directly``: beam flanges welded to the face of the tube. Uneven yielding of the
  flange (Eq. K1-1), plastification and punching of the face, and the side walls. It is
  usually partially restrained: its M-θ curve belongs to the frame analysis.
* ``external_diaphragm``: a plate around the tube at each beam flange, bolted or
  fillet-welded to the flange, or butt-welded to it. The flange force goes around the tube
  through the two strips of width ``w_s``, checked as plates of §J4 (DG24 §6.2).
  Optionally the strips take the strength of a *hollow* RHS column of CIDECT Design Guide
  9, Table 8.3. That equation is not in AISC: it is an ultimate strength without a
  resistance factor, and φ = 0.75 (Ω = 2.00) is the choice of this program.
* ``through_plate``: the tube is cut and a plate passes through it at each beam flange.
* ``wt``: a WT at each flange, its flange welded to the corners of the tube and its stem
  bolted to the beam flange.
* ``internal_diaphragm``: beam flanges welded to the face, with a plate inside the tube at
  each of them, welded to the walls. The plate is a transverse stiffener of §J10.8. DG24
  does not cover it: the tube has to be cut to weld it, and in the test of the UAM (2010)
  that weld fractured without ductility.

The web of the beam goes to a single plate on the face, in direct shear. With
``web_eccentricity`` the moment of the shear on the wall is checked too (Manual Eq. 10-10).

Criteria of this program, where neither AISC 360-22 nor DG24 gives a rule:

* panel zone: §J10.6 with the shear area of §G4, 2t(H − 3t), for the difference between
  the flange forces of both beams less the column shear;
* weld of an external diaphragm to the tube: fillets along the two side walls (2H) take
  the difference between the flange forces of both beams;
* weld of a through plate: the axial force and moment of the column, as DG24 Example 6.4,
  plus that same difference spread over the perimeter;
* CIDECT equation in a rectangular tube: with the smaller of B and H;
* internal diaphragm: it takes the whole flange force (§J10.8 would let the wall take its
  own strength, but the face only reaches it with a deformation that the plate prevents),
  on the flat width B − 3t, or b_f + 5t if it is less; its fillets have no directional
  increase, and the side walls take the difference between the flange forces of both beams.

``B`` is the width of the face the beam frames to, ``H`` the depth of the tube along the
beam and ``t`` its design wall thickness.

Seismic loads: ``omf_checks`` has the requirements of an ordinary moment frame (AISC 341-22
§E1.6). None of these details is prequalified in AISC 358-22 for intermediate or special
moment frames.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum

from openconex.core.checks import CheckResult
from openconex.core.materials import E_STEEL
from openconex.core.model import BoltSpec, HSSKind, HSSShape, IShape, required
from openconex.kernel import elements, hss
from openconex.kernel.bolts import bolt_spacing_checks
from openconex.kernel.design import (
    SPEC,
    TENSION_RUPTURE,
    TENSION_YIELD,
    Calc,
    Method,
    Resistance,
)
from openconex.kernel.hss_section import TubeSection, tube_section
from openconex.kernel.welds import fillet_size_checks, fillet_weld_per_length
from openconex.units import Kind, from_internal, to_internal

from .fr_moment import (
    FlangeDetail,
    FlangePlate,
    MomentConnection,
    WebPlate,
    _bolted,
    _flange_force,
    _web_checks,
    _welded,
)

__all__ = ["OMF", "BeamJoint", "ColumnForces", "DiaphragmMethod", "HSSDetail",
           "HSSMomentConnection", "HSSMomentForces", "OMFRestraint", "Tee", "check_hss_moment",
           "check_hss_moment_envelope", "external_diaphragm_strength", "hss_moment_detailing",
           "omf_checks", "omf_forces", "omf_pr_strength"]

PREFIX = "hss_moment"
MANUAL = "AISC Manual 16th ed."
DG24 = "AISC Design Guide 24, 2nd ed."
CIDECT = "CIDECT Design Guide 9, Table 8.3 (not AISC)"
PROGRAM = "OpenConex criterion"
SEISMIC = "AISC 341-22"
KSI = to_internal(1.0, "ksi", Kind.STRESS)
SIXTEENTH = to_internal(1 / 16, "in", Kind.LENGTH)
TAN30 = math.tan(math.radians(30))

J10_090 = Resistance(0.90, 1.67)
J10_100 = Resistance(1.00, 1.50)
PLASTIFICATION = Resistance(1.00, 1.50)
PJP = Resistance(0.80, 1.88)
WELD = Resistance(0.75, 2.00)
CIDECT_FACTORS = Resistance(0.75, 2.00)
"""Choice of this program: CIDECT gives the ultimate strength without a factor."""


class HSSDetail(StrEnum):
    WELDED_DIRECTLY = "welded_directly"
    EXTERNAL_DIAPHRAGM = "external_diaphragm"
    THROUGH_PLATE = "through_plate"
    WT = "wt"
    INTERNAL_DIAPHRAGM = "internal_diaphragm"


FLANGES_ON_THE_FACE = (HSSDetail.WELDED_DIRECTLY, HSSDetail.INTERNAL_DIAPHRAGM)
"""Details with the beam flanges welded to the tube, without a plate or a WT on them."""


class BeamJoint(StrEnum):
    """How a diaphragm or a through plate is joined to the beam flange."""

    BOLTED = "bolted"
    FILLET = "fillet"
    """Plate lapped over the flange with fillet welds."""
    BUTT = "butt"
    """Plate in the plane of the flange, with a CJP groove weld (diaphragm only)."""


class DiaphragmMethod(StrEnum):
    AISC = "aisc"
    """Strips of §J4, as DG24 §6.2."""
    CIDECT = "cidect"
    """CIDECT Design Guide 9, Table 8.3; not in AISC."""


@dataclass(frozen=True)
class Tee:
    """WT cut from a W shape: stem along the beam flange, flange against the tube."""

    d: float
    tw: float
    bf: float
    tf: float
    k: float
    """k_des, from the outer face of the flange to the toe of the fillet."""
    k1: float
    """From the center of the stem to the toe of the fillet."""
    length: float
    """Across the face of the column."""
    Fy: float
    Fu: float


@dataclass(frozen=True)
class HSSMomentConnection:
    detail: HSSDetail
    beam: IShape
    beam_Sx: float
    column: HSSShape
    """Square or rectangular; ``bf`` is the face the beam frames to and ``d`` the depth
    along the beam. Its ``t`` is the design wall thickness."""
    web: WebPlate | None = None
    web_eccentricity: float = 0.0
    """Bolts of the web plate to the face of the column, for the punching of the wall
    (Manual Eq. 10-10); 0: the flanges take the moment of the shear."""
    plate_Fy: float = 0.0
    plate_Fu: float = 0.0
    """Steel of the diaphragms or through plates."""
    top: FlangePlate | None = None
    """Diaphragm or through plate at the end over the beam flange: width, thickness, free
    length in compression and welds to the flange. ``weld_to_column`` is the fillet to the
    tube: on each of ``diaphragm_weld_sides`` faces of a diaphragm; on each face of a
    through plate, around the tube. An internal diaphragm only reads the thickness and that
    weld, 0 for complete-joint-penetration welds."""
    bottom: FlangePlate | None = None
    """Omitted: like ``top``."""
    joint: BeamJoint = BeamJoint.BOLTED
    strip: float = 0.0
    """External diaphragm: width w_s of the plate on each side of the tube."""
    diaphragm_method: DiaphragmMethod = DiaphragmMethod.AISC
    diaphragm_angle: float = 0.0
    """Angle of the taper between the strip and the beam flange, degrees (CIDECT)."""
    diaphragm_weld_sides: int = 2
    """Faces of the diaphragm welded to the tube: 1 or 2."""
    tee: Tee | None = None
    bolt: BoltSpec | None = None
    rows: int = 0
    """Bolts in each of the two lines along the beam flange."""
    spacing: float = 0.0
    gage: float = 0.0
    plate_lev: float = 0.0
    """End of the plate or of the stem to the first bolt."""
    beam_lev: float = 0.0
    """End of the beam to the first bolt."""
    flange_weld: float = 0.0
    """Welded directly or with an internal diaphragm: fillet on each face of the beam
    flange; 0: CJP groove weld."""
    weld_process: str = "SMAW"
    """WT: process of the flare-bevel welds (Table J2.2)."""
    FEXX: float = to_internal(70.0, "ksi", Kind.STRESS)
    deformation_considered: bool = True
    two_sided: bool = False
    """Beams on both opposite faces, with the same detail."""
    end_distance: float | None = None
    """Beam flange to the nearest unreinforced end of the column (§K1.4); None: far."""

    def __post_init__(self) -> None:
        if self.column.kind is HSSKind.ROUND:
            raise ValueError("the column must be a square or rectangular HSS")
        d = self.detail
        if d in (HSSDetail.EXTERNAL_DIAPHRAGM, HSSDetail.THROUGH_PLATE,
                 HSSDetail.INTERNAL_DIAPHRAGM):
            required(self.top, "top")
            if min(self.plate_Fy, self.plate_Fu) <= 0:
                raise ValueError("plate_Fy and plate_Fu are required")
            if d is not HSSDetail.INTERNAL_DIAPHRAGM and min(
                    p.weld_to_column for p in self.plates) <= 0:
                raise ValueError("the plates need the fillet weld to the column")
        if d is HSSDetail.EXTERNAL_DIAPHRAGM and self.strip <= 0:
            raise ValueError("an external diaphragm needs the width of its strips")
        if self.diaphragm_weld_sides not in (1, 2):
            raise ValueError("diaphragm_weld_sides must be 1 or 2")
        if d is HSSDetail.THROUGH_PLATE and self.joint is BeamJoint.BUTT:
            raise ValueError("a through plate is bolted or fillet-welded to the beam flange")
        if d is HSSDetail.WT:
            required(self.tee, "tee")
        if d is HSSDetail.WT or (d not in FLANGES_ON_THE_FACE
                                 and self.joint is BeamJoint.BOLTED):
            required(self.bolt, "bolt")
            if self.rows < 1:
                raise ValueError("rows must be at least 1")

    @property
    def B(self) -> float:  # noqa: N802
        return self.column.bf

    @property
    def H(self) -> float:  # noqa: N802
        return self.column.d

    @property
    def plates(self) -> tuple[FlangePlate, FlangePlate]:
        top = required(self.top, "top")
        return top, self.bottom or top


@dataclass(frozen=True)
class ColumnForces:
    """Forces of the column at the joint, on the more compressed side (§K1.3)."""

    P: float = 0.0
    """Axial force, positive in compression."""
    M: float = 0.0
    """Moment in the plane of the beam."""
    V: float = 0.0
    """Shear, positive when it relieves the panel zone."""


NO_COLUMN_FORCES = ColumnForces()


@dataclass(frozen=True)
class HSSMomentForces:
    """Forces of one combination."""

    V: float
    """Shear at the end of the beam."""
    M: float
    """Moment at the end of the beam; the sign only matters together with
    ``M_opposite``."""
    P: float = 0.0
    """Axial force of the beam."""
    V_opposite: float = 0.0
    M_opposite: float = 0.0
    """Beam on the opposite face (``two_sided``); with the sign of ``M`` both moments
    balance each other, as under gravity load."""
    column: ColumnForces = ColumnForces()


def _own(r: CheckResult, key: str) -> CheckResult:
    return r.model_copy(update={"id": f"{PREFIX}.{key}", "text_id": f"check.{PREFIX}.{key}"})


def _reduced(r: CheckResult, factor: float) -> CheckResult:
    """Strength of the wall with the reduction of §K1.4."""
    if factor == 1.0:
        return r
    c = Calc(Method.LRFD)
    c.step("R_c", r"0.50\,R_c\ (l < l_{end})", factor * r.capacity, r.kind, f"{SPEC} §K1.4")
    return r.model_copy(update={"capacity": factor * r.capacity,
                                "steps": r.steps + tuple(c.steps)})


def _beam_side(mc: HSSMomentConnection, top: FlangePlate, bottom: FlangePlate,
               Fy: float, Fu: float) -> MomentConnection:
    """The plates on the beam as those of a connection to a W column; ``column`` is a
    placeholder that these checks never read."""
    return MomentConnection(
        detail=(FlangeDetail.WELDED_FLANGE_PLATE if mc.joint is BeamJoint.FILLET
                and mc.detail is not HSSDetail.WT else FlangeDetail.BOLTED_FLANGE_PLATE),
        beam=mc.beam, beam_Sx=mc.beam_Sx, column=mc.beam, web=mc.web, plate_Fy=Fy, plate_Fu=Fu,
        top=top, bottom=bottom, bolt=mc.bolt, rows=mc.rows, spacing=mc.spacing, gage=mc.gage,
        plate_lev=mc.plate_lev, beam_lev=mc.beam_lev, underrun=0.0, FEXX=mc.FEXX,
        deformation_considered=mc.deformation_considered)


def _whitmore(mc: HSSMomentConnection, width: float) -> float:
    """Width of the plate that works at the last bolts (Manual Part 9)."""
    return min(width, mc.gage + 2 * (mc.rows - 1) * mc.spacing * TAN30)


# -- the web ------------------------------------------------------------------------------
def _web(mc: HSSMomentConnection, V: float, method: Method, combo: str) -> list[CheckResult]:
    if mc.web is None:
        return []
    col, w = mc.column, mc.web
    shim = MomentConnection(detail=FlangeDetail.WELDED_FLANGE, beam=mc.beam, beam_Sx=mc.beam_Sx,
                            column=mc.beam, web=w, FEXX=mc.FEXX,
                            deformation_considered=mc.deformation_considered)
    out = [_own(r, r.id.removeprefix("moment."))
           for r in _web_checks(shim, V, method, combo, (col.t, col.material.Fu))]
    if mc.web_eccentricity > 0:
        clause = f"{MANUAL}, Eq. 10-10"
        c = Calc(method, combo)
        mn = c.step("M_n", r"\frac{F_u t l_p^2}{5}",
                    col.material.Fu * col.t * w.length**2 / 5, Kind.MOMENT, clause,
                    F_u=(col.material.Fu, Kind.STRESS), t=(col.t, Kind.THICKNESS),
                    l_p=(w.length, Kind.LENGTH))
        out.append(_own(c.result("x", clause, V * mc.web_eccentricity,
                                 c.available(mn, TENSION_RUPTURE, Kind.MOMENT, clause, "M_n"),
                                 Kind.MOMENT), "web_wall_punching"))
    return out


# -- the tube -----------------------------------------------------------------------------
def _qf(mc: HSSMomentConnection, s: TubeSection, f: ColumnForces, beta: float,
        method: Method) -> tuple[float, float]:
    """(U, Q_f) of a transverse plate (Eq. K1-6 and K1-4)."""
    U = hss.chord_utilization(f.P, f.M, s.A, s.Sy, s.Fy, method)
    tension = f.P < 0 and abs(f.P) / s.A >= abs(f.M) / s.Sy
    return U, hss.qf_transverse(U, beta, compression=not tension)


def _with_qf(r: CheckResult, U: float, beta: float, Qf: float) -> CheckResult:
    c = Calc(Method.LRFD)
    c.step("U", r"\left|\frac{P_{ro}}{F_c A_g} + \frac{M_{ro}}{F_c S}\right| \le 1.0", U,
           clause=f"{SPEC} Eq. K1-6")
    c.step("Q_f", r"0.4 \le 1.3 - 0.4 U/\beta \le 1.0", Qf, clause=f"{SPEC} Eq. K1-4",
           beta=(beta, Kind.DIMENSIONLESS))
    return r.model_copy(update={"steps": tuple(c.steps) + r.steps})


def _end_factor(mc: HSSMomentConnection, beta: float) -> float:
    if mc.end_distance is None:
        return 1.0
    return 0.5 if mc.end_distance < hss.min_end_distance(mc.B, beta) - 1e-6 else 1.0


def _sidewalls(mc: HSSMomentConnection, s: TubeSection, f: ColumnForces, P: float, lb: float,
               k: float, beta: float, method: Method, combo: str) -> list[CheckResult]:
    U, Qf = _qf(mc, s, f, beta, method)
    near = mc.end_distance is not None and mc.end_distance < mc.H
    out = [_own(hss.sidewall_local_yielding(s.t, s.Fy, lb, P, method, k, near, combo),
                "sidewall_yielding"),
           _own(_with_qf(hss.sidewall_crippling(s.t, mc.H, s.Fy, lb, Qf, P, method, combo),
                         U, beta, Qf), "sidewall_crippling")]
    if mc.two_sided:
        out.append(_own(_with_qf(hss.sidewall_buckling(s.t, mc.H, s.Fy, Qf, P, method, combo),
                                 U, beta, Qf), "sidewall_buckling"))
    factor = _end_factor(mc, beta)
    return [_reduced(r, factor) for r in out]


def _panel_zone(mc: HSSMomentConnection, s: TubeSection, f: HSSMomentForces, dm: float,
                method: Method, combo: str) -> CheckResult:
    clause = f"{SPEC} §J10.6, Eq. J10-9 and J10-10, with A_w of §G4 ({PROGRAM})"
    c = Calc(method, combo)
    demand = c.step("V_{pz}", r"\left|\frac{|M - M_{op}|}{d_m} - V_c\right|",
                    abs(_unbalanced(mc, f, dm) - f.column.V), Kind.FORCE, clause,
                    d_m=(dm, Kind.LENGTH))
    aw = c.step("A_w", "2 t (H - 3t)", 2 * s.t * s.flat_depth, Kind.AREA, f"{SPEC} §G4",
                H=(mc.H, Kind.LENGTH), t=(s.t, Kind.THICKNESS))
    alpha = 1.0 if method is Method.LRFD else 1.6
    load = c.step(r"\alpha P_r/P_y", "", alpha * abs(f.column.P) / (s.Fy * s.A),
                  clause=f"{SPEC} §J10.6")
    rn = c.step("R_n", r"0.60 F_y A_w \min(1,\ 1.4 - \alpha P_r/P_y)",
                0.60 * s.Fy * aw * max(min(1.0, 1.4 - load), 0.0), Kind.FORCE, clause,
                F_y=(s.Fy, Kind.STRESS))
    return _own(c.result("x", clause, demand, c.available(rn, J10_090, Kind.FORCE, clause),
                         Kind.FORCE), "panel_zone")


def _unbalanced(mc: HSSMomentConnection, f: HSSMomentForces, dm: float) -> float:
    """Difference between the flange forces of both beams, which goes into the tube."""
    return abs(f.M - (f.M_opposite if mc.two_sided else 0.0)) / dm


# -- welded directly ----------------------------------------------------------------------
def _direct(mc: HSSMomentConnection, s: TubeSection, f: HSSMomentForces, M: float,
            method: Method, combo: str) -> tuple[list[CheckResult], float]:
    beam, B, t = mc.beam, mc.B, s.t
    dm = beam.d - beam.tf
    c = Calc(method, combo)
    P = _flange_force(c, M, dm, "d - t_f", f.P)
    bf = min(beam.bf, B)
    beta = bf / B
    U, Qf = _qf(mc, s, f.column, beta, method)
    out = [_own(hss.transverse_element_yielding(B, t, s.Fy, bf, beam.tf, beam.material.Fy, P,
                                                method, combo), "flange_yielding"),
           _own(_with_qf(hss.wall_plastification(B, t, s.Fy, bf, beam.tf, Qf, P, method, combo),
                         U, beta, Qf), "wall_plastification"),
           # the shear of the face counts for any width narrower than the flat face
           _own(hss.wall_punching(B, t, s.Fy, bf, beam.tf, P, method, combo).model_copy(
               update={"applicable": bf <= B - 2 * t}), "wall_punching")]
    factor = _end_factor(mc, beta)
    out = [_reduced(r, factor) for r in out]
    out += _sidewalls(mc, s, f.column, P, beam.tf, 1.5 * t, beta, method, combo)
    if mc.flange_weld > 0:
        c = Calc(method, combo)
        clause = f"{SPEC} §K5, Eq. K5-1 and K5-4"
        be = c.step("B_e", r"\frac{10}{B/t}\,\frac{F_y t}{F_{yb} t_b}\,B_b \le B_b",
                    hss.effective_width_yielding(B, t, s.Fy, bf, beam.tf, beam.material.Fy),
                    Kind.LENGTH, f"{SPEC} Eq. K1-1")
        le = c.step("l_e", "2 B_e", 2 * be, Kind.LENGTH, f"{SPEC} Eq. K5-4")
        rn = c.step("R_n", r"0.60 F_{EXX}\, 0.707 w\, l_e",
                    0.60 * mc.FEXX * mc.flange_weld / math.sqrt(2) * le, Kind.FORCE, clause,
                    w=(mc.flange_weld, Kind.THICKNESS))
        out.append(_own(c.result("x", clause, P, c.available(rn, WELD, Kind.FORCE, clause),
                                 Kind.FORCE), "flange_weld"))
    return out, dm


# -- external diaphragm -------------------------------------------------------------------
def external_diaphragm_strength(b: float, t: float, h: float, td: float, Fu: float) -> float:
    """Ultimate flange force of an external diaphragm on a *hollow* RHS column (CIDECT
    Design Guide 9, Table 8.3), without a resistance factor.

    ``b`` and ``t`` are the width and wall of the column, ``h`` the width of the plate
    beside it, ``td`` its thickness and ``Fu`` its tensile strength. The factor of a column
    filled with concrete (3.74, Table 9.2) is not for this case.
    """
    return 3.17 * (t / b) ** (2 / 3) * (td / b) ** (2 / 3) * ((t + h) / b) ** (1 / 3) \
        * b * b * Fu


def _strips(mc: HSSMomentConnection, plate: FlangePlate, P: float, method: Method,
            combo: str) -> list[CheckResult]:
    """The two strips beside the tube (DG24 §6.2 and Example 6.2)."""
    ws, tp, Fy, Fu = mc.strip, plate.thickness, mc.plate_Fy, mc.plate_Fu
    clause = f"{SPEC} §J4.1; {DG24}, §6.2"
    out = []
    for key, sub, F, factors in (("diaphragm_yielding", "y", Fy, TENSION_YIELD),
                                 ("diaphragm_rupture", "u", Fu, TENSION_RUPTURE)):
        c = Calc(method, combo)
        rn = c.step("R_n", rf"F_{sub} (2 w_s) t_p", F * 2 * ws * tp, Kind.FORCE, clause,
                    w_s=(ws, Kind.LENGTH), t_p=(tp, Kind.THICKNESS))
        out.append(_own(c.result("x", clause, P, c.available(rn, factors, Kind.FORCE, clause),
                                 Kind.FORCE), key))
    clause = f"{SPEC} §J4.4, Eq. J4-6; {DG24}, §6.2"
    c = Calc(method, combo)
    rn = c.step("P_n", "F_y w_s t_p", Fy * ws * tp, Kind.FORCE, clause,
                w_s=(ws, Kind.LENGTH), t_p=(tp, Kind.THICKNESS))
    out.append(_own(c.result("x", clause, c.step("P_f/2", "", P / 2, Kind.FORCE, clause),
                             c.available(rn, TENSION_YIELD, Kind.FORCE, clause, "P_n"),
                             Kind.FORCE), "diaphragm_compression"))
    return out


def _cidect(mc: HSSMomentConnection, s: TubeSection, plate: FlangePlate, P: float,
            method: Method, combo: str) -> CheckResult:
    b = min(mc.B, mc.H)
    c = Calc(method, combo)
    rn = c.step("P_{b,f}", r"3.17 \left(\frac{t}{b}\right)^{2/3}\left(\frac{t_d}{b}\right)"
                r"^{2/3}\left(\frac{t + h_d}{b}\right)^{1/3} b^2 F_u",
                external_diaphragm_strength(b, s.t, mc.strip, plate.thickness, mc.plate_Fu),
                Kind.FORCE, CIDECT, b=(b, Kind.LENGTH), t=(s.t, Kind.THICKNESS),
                t_d=(plate.thickness, Kind.THICKNESS), h_d=(mc.strip, Kind.LENGTH),
                F_u=(mc.plate_Fu, Kind.STRESS))
    return _own(c.result("x", CIDECT, P,
                         c.available(rn, CIDECT_FACTORS, Kind.FORCE,
                                     f"{PROGRAM}: φ = 0.75, Ω = 2.00", "P_{b,f}"),
                         Kind.FORCE), "diaphragm_cidect")


def _diaphragm(mc: HSSMomentConnection, s: TubeSection, f: HSSMomentForces, M: float,
               method: Method, combo: str) -> tuple[list[CheckResult], float]:
    top, bottom = mc.plates
    plate = min(top, bottom, key=lambda p: p.thickness)
    out, P, dm = _beam_plates(mc, M, f.P, method, combo)
    if mc.diaphragm_method is DiaphragmMethod.CIDECT:
        out.append(_cidect(mc, s, plate, P, method, combo))
    else:
        out += _strips(mc, plate, P, method, combo)
    w = min(top.weld_to_column, bottom.weld_to_column)
    demand = _unbalanced(mc, f, dm)
    if w > 0:
        n, length = mc.diaphragm_weld_sides, 2 * mc.H
        clause = f"{SPEC} §J2.4 ({PROGRAM})"
        c = Calc(method, combo)
        rw = fillet_weld_per_length(w, mc.FEXX, 0.0, method).capacity
        rn = c.step("R_c", "n r_w (2H)", n * rw * length, Kind.FORCE, clause,
                    n=(n, Kind.DIMENSIONLESS), w=(w, Kind.THICKNESS), H=(mc.H, Kind.LENGTH))
        out.append(_own(c.result("x", clause, demand, rn, Kind.FORCE), "column_weld"))
        out.append(_own(elements.shear_rupture(n * s.t * length, s.Fu, demand, method, combo),
                        "column_wall_rupture"))
    return out, dm


# -- plates on the beam -------------------------------------------------------------------
def _beam_plates(mc: HSSMomentConnection, M: float, N: float, method: Method,
                 combo: str) -> tuple[list[CheckResult], float, float]:
    """The joint of a diaphragm or a through plate to the beam flange: its checks, the flange
    force and its lever arm."""
    beam = mc.beam
    top, bottom = mc.plates
    if mc.joint is BeamJoint.BUTT:
        dm = beam.d - beam.tf
        c = Calc(method, combo)
        P = _flange_force(c, M, dm, "d - t_f", N)
        plate = elements.tension_yielding(
            min(top.thickness, bottom.thickness) * min(top.width, bottom.width, beam.bf),
            mc.plate_Fy, P, method, combo)
        flange = elements.tension_yielding(min(top.width, bottom.width, beam.bf) * beam.tf,
                                           beam.material.Fy, P, method, combo)
        return [_own(plate, "flange_plate_tension_yielding"),
                _own(flange, "beam_flange_yielding")], P, dm
    if mc.joint is BeamJoint.BOLTED:
        gross = _beam_side(mc, top, bottom, mc.plate_Fy, mc.plate_Fu)
        checks, P = _bolted(gross, M, method, combo, N)
        # yielding, rupture and compression on the width that the bolts reach
        net = replace(gross, top=replace(top, width=_whitmore(mc, top.width)),
                      bottom=replace(bottom, width=_whitmore(mc, bottom.width)))
        narrow = {r.id: r for r in _bolted(net, M, method, combo, N)[0]}
        plate_ids = {f"moment.flange_plate_{k}" for k in ("tension_yielding", "tension_rupture",
                                                          "compression")}
        checks = [narrow[r.id] if r.id in plate_ids else r for r in checks]
        dm = beam.d + top.thickness
    else:
        checks, P = _welded(_beam_side(mc, top, bottom, mc.plate_Fy, mc.plate_Fu), M, method,
                            combo, N)
        dm = beam.d + (top.thickness + bottom.thickness) / 2
    skip = {"moment.flange_plate_weld", "moment.top_plate_weld_to_column",
            "moment.bottom_plate_weld_to_column"}
    return [_own(r, r.id.removeprefix("moment.")) for r in checks if r.id not in skip], P, dm


# -- through plate ------------------------------------------------------------------------
def _through(mc: HSSMomentConnection, s: TubeSection, f: HSSMomentForces, M: float,
             method: Method, combo: str) -> tuple[list[CheckResult], float]:
    out, _, dm = _beam_plates(mc, M, f.P, method, combo)
    top, bottom = mc.plates
    w = min(top.weld_to_column, bottom.weld_to_column)
    B, H = mc.B, mc.H
    two = mc.two_sided
    V = abs(f.V) + (abs(f.V_opposite) if two else 0.0)
    clause = f"{DG24}, Example 6.4; {MANUAL}, Part 8 (elastic method)"
    c = Calc(method, combo)
    axial = c.step("P", "P_c + V + V_{op}", abs(f.column.P) + V, Kind.FORCE, clause)
    dV = abs(abs(f.V) - (abs(f.V_opposite) if two else 0.0))
    joint = (abs(f.M - (f.M_opposite if two else 0.0)) + H / 2 * dV) / 2
    moment = c.step("M", r"\max\left[M_c,\ \frac{|M - M_{op}| + (H/2)|V - V_{op}|}{2}\right]",
                    max(abs(f.column.M), joint), Kind.MOMENT, clause)
    length = 2 * (B + H)
    inertia = 2 * H**3 / 12 + 2 * B * (H / 2) ** 2
    normal = c.step("r_n", r"\frac{P}{2(B + H)} + \frac{M (H/2)}{H^3/6 + B H^2/2}",
                    axial / length + moment * (H / 2) / inertia, Kind.FORCE_PER_LENGTH, clause,
                    B=(B, Kind.LENGTH), H=(H, Kind.LENGTH))
    shear = c.step("r_v", r"\frac{|M - M_{op}|/d_m}{2(B + H)}", _unbalanced(mc, f, dm) / length,
                   Kind.FORCE_PER_LENGTH, PROGRAM)
    demand = c.step("r", r"\sqrt{r_n^2 + r_v^2}", math.hypot(normal, shear),
                    Kind.FORCE_PER_LENGTH, clause)
    rw = c.step("r_w", "\\phi\\, 0.60 F_{EXX}\\, 0.707 w",
                fillet_weld_per_length(w, mc.FEXX, 0.0, method).capacity,
                Kind.FORCE_PER_LENGTH, f"{SPEC} §J2.4; {MANUAL}, Eq. 8-2",
                w=(w, Kind.THICKNESS))
    out.append(_own(c.result("x", clause, demand, rw, Kind.FORCE_PER_LENGTH), "column_weld"))
    c = Calc(method, combo)
    clause = f"{MANUAL}, Eq. 9-6"
    D = w / SIXTEENTH
    need = c.step("t_{min}", r"\frac{3.09 D}{F_u}",
                  to_internal(3.09 * D / from_internal(s.Fu, Kind.STRESS, "ksi"), "in",
                              Kind.LENGTH), Kind.THICKNESS, clause,
                  D=(D, Kind.DIMENSIONLESS))
    # the wall only has to match the part of the weld that is used
    ratio = min(demand / rw, 1.0) if rw > 0 else 1.0
    need = c.step("t_{req}", r"t_{min}\, r/r_w", need * ratio, Kind.THICKNESS, clause)
    out.append(_own(c.result("x", clause, need, s.t, Kind.THICKNESS), "column_wall_thickness"))
    return out, dm


# -- WT -----------------------------------------------------------------------------------
def _wt(mc: HSSMomentConnection, s: TubeSection, f: HSSMomentForces, M: float,
        method: Method, combo: str) -> tuple[list[CheckResult], float]:
    """DG24 §6.3 and Example 6.5. Prying is not included there, nor here: the flange of the
    WT bends between the two walls of the tube, with no bolts through it."""
    tee, beam = required(mc.tee, "tee"), mc.beam
    stem = FlangePlate(width=tee.length, thickness=tee.tw, weld_to_column=0.0,
                       unbraced_length=max(mc.spacing, tee.d - mc.plate_lev
                                           - (mc.rows - 1) * mc.spacing - tee.k))
    gross = _beam_side(mc, stem, stem, tee.Fy, tee.Fu)
    checks, P = _bolted(gross, M, method, combo, f.P)
    width = min(_whitmore(mc, tee.length), beam.bf)
    net = replace(stem, width=width)
    narrow = {r.id: r for r in _bolted(replace(gross, top=net, bottom=net), M, method, combo,
                                       f.P)[0]}
    keys = {"moment.flange_plate_tension_yielding": "stem_yielding",
            "moment.flange_plate_tension_rupture": "stem_rupture",
            "moment.flange_plate_block_shear": "stem_block_shear",
            "moment.flange_plate_compression": "stem_compression"}
    out = [_own(r if r.id.endswith("block_shear") else narrow[r.id],
                keys.get(r.id, r.id.removeprefix("moment."))) for r in checks]
    dm = beam.d + tee.tw
    # flange bending between the walls: §J10.1, near an end, for each wall
    clause = f"{SPEC} §J10.1, Eq. J10-1; {DG24}, Example 6.5"
    c = Calc(method, combo)
    full = c.step("l_{eff}", r"\min(L,\ 20 t_f)", min(tee.length, 20 * tee.tf), Kind.LENGTH,
                  clause, L=(tee.length, Kind.LENGTH), t_f=(tee.tf, Kind.THICKNESS))
    rn = c.step("R_n", r"2 (0.50)\, 6.25 F_y t_f^2\, \frac{l_{eff}}{20 t_f}",
                6.25 * tee.Fy * tee.tf**2 * full / (20 * tee.tf), Kind.FORCE, clause,
                F_y=(tee.Fy, Kind.STRESS))
    out.append(_own(c.result("x", clause, P, c.available(rn, J10_090, Kind.FORCE, clause),
                             Kind.FORCE), "tee_flange_bending"))
    # stem at the two walls: §J10.2 near an end
    clause = f"{SPEC} §J10.2, Eq. J10-3; {DG24}, Example 6.5"
    c = Calc(method, combo)
    lb = c.step("l_b", "2t", 2 * s.t, Kind.LENGTH, clause, t=(s.t, Kind.THICKNESS))
    rn = c.step("R_n", r"2 F_y t_w (2.5k + l_b)",
                2 * tee.Fy * tee.tw * (2.5 * tee.k + lb), Kind.FORCE, clause,
                k=(tee.k, Kind.LENGTH), t_w=(tee.tw, Kind.THICKNESS))
    out.append(_own(c.result("x", clause, P, c.available(rn, J10_100, Kind.FORCE, clause),
                             Kind.FORCE), "tee_stem_yielding"))
    beta = min(tee.length / mc.B, 1.0)
    out += _sidewalls(mc, s, f.column, P, 2 * tee.k1, 1.5 * s.t + tee.tf, beta, method, combo)
    clause = f"{SPEC} §J4.1(b); {DG24}, §6.3"
    c = Calc(method, combo)
    rn = c.step("R_n", r"2 F_u t\, b_f", 2 * s.Fu * s.t * tee.bf, Kind.FORCE, clause,
                F_u=(s.Fu, Kind.STRESS), t=(s.t, Kind.THICKNESS), b_f=(tee.bf, Kind.LENGTH))
    out.append(_own(c.result("x", clause, P, c.available(rn, TENSION_RUPTURE, Kind.FORCE,
                                                         clause), Kind.FORCE),
                    "column_wall_rupture"))
    clause = f"{SPEC} §J2.4, Tables J2.2 and J2.5; {DG24}, Example 6.5"
    c = Calc(method, combo)
    throat = c.step("E", r"\frac{5}{16}(2t)\ \text{or}\ \frac{5}{8}(2t)",
                    hss.flare_bevel_throat(s.t, mc.weld_process), Kind.THICKNESS,
                    f"{SPEC} Table J2.2")
    rn = c.step("R_n", r"0.60 F_{EXX} E (2 b_f)", 0.60 * mc.FEXX * throat * 2 * tee.bf,
                Kind.FORCE, clause, b_f=(tee.bf, Kind.LENGTH))
    out.append(_own(c.result("x", clause, P, c.available(rn, PJP, Kind.FORCE, clause),
                             Kind.FORCE), "column_weld"))
    return out, dm


# -- internal diaphragm -------------------------------------------------------------------
def _internal_width(mc: HSSMomentConnection) -> float:
    """Width of the internal plate that the flange force reaches: 2.5 to 1 through the wall
    of the tube, as in §J10.2, within the flat of the face."""
    t = mc.column.t
    return min(mc.B - 3 * t, mc.beam.bf + 5 * t)


def _internal(mc: HSSMomentConnection, s: TubeSection, f: HSSMomentForces, M: float,
              method: Method, combo: str) -> tuple[list[CheckResult], float]:
    beam, t = mc.beam, s.t
    top, bottom = mc.plates
    tp, w = min(top.thickness, bottom.thickness), min(top.weld_to_column, bottom.weld_to_column)
    dm = beam.d - beam.tf
    c = Calc(method, combo)
    P = _flange_force(c, M, dm, "d - t_f", f.P)
    bf, width, flat = min(beam.bf, mc.B), _internal_width(mc), mc.H - 3 * t
    n = mc.diaphragm_weld_sides
    rw = fillet_weld_per_length(w, mc.FEXX, 0.0, method).capacity if w > 0 else 0.0
    out = [_own(elements.tension_yielding(bf * beam.tf, beam.material.Fy, P, method, combo),
                "beam_flange_yielding")]
    if mc.flange_weld > 0:
        clause = f"{SPEC} §J2.4"
        c = Calc(method, combo)
        r = fillet_weld_per_length(mc.flange_weld, mc.FEXX, 0.0, method).capacity
        rn = c.step("R_c", "2 r_w b_f", 2 * r * bf, Kind.FORCE, clause,
                    w=(mc.flange_weld, Kind.THICKNESS), b_f=(bf, Kind.LENGTH))
        out.append(_own(c.result("x", clause, P, rn, Kind.FORCE), "flange_weld"))
    slenderness = 0.65 * flat / (tp / math.sqrt(12))
    out += [_own(r.model_copy(update={"clause": f"{r.clause}; {SPEC} §J10.8"}), key)
            for key, r in (
                ("internal_yielding", elements.tension_yielding(width * tp, mc.plate_Fy, P,
                                                                method, combo)),
                ("internal_rupture", elements.tension_rupture(width * tp, mc.plate_Fu, P,
                                                              method, combo)),
                ("internal_compression", elements.compression(width * tp, mc.plate_Fy,
                                                              slenderness, P, method, combo)))]
    clause = f"{SPEC} §J10.8 and §J2.4 ({PROGRAM})"
    if w > 0:
        c = Calc(method, combo)
        rn = c.step("R_c", "n r_w b", n * rw * width, Kind.FORCE, clause,
                    n=(n, Kind.DIMENSIONLESS), w=(w, Kind.THICKNESS), b=(width, Kind.LENGTH))
        out.append(_own(c.result("x", clause, P, rn, Kind.FORCE), "internal_front_weld"))
    # the side walls take what the other beam does not balance
    demand = _unbalanced(mc, f, dm)
    out += [_own(elements.shear_yielding(2 * flat * tp, mc.plate_Fy, demand, method, combo),
                 "internal_shear_yielding"),
            _own(elements.shear_rupture(2 * flat * tp, mc.plate_Fu, demand, method, combo),
                 "internal_shear_rupture")]
    if w > 0:
        c = Calc(method, combo)
        rn = c.step("R_c", "n r_w 2 (H - 3t)", n * rw * 2 * flat, Kind.FORCE, clause,
                    n=(n, Kind.DIMENSIONLESS), w=(w, Kind.THICKNESS), H=(mc.H, Kind.LENGTH),
                    t=(t, Kind.THICKNESS))
        out.append(_own(c.result("x", clause, demand, rn, Kind.FORCE), "column_weld"))
    planes = n if w > 0 else 2
    out.append(_own(elements.shear_rupture(planes * t * 2 * flat, s.Fu, demand, method, combo),
                    "column_wall_rupture"))
    return out, dm


_DETAILS = {HSSDetail.WELDED_DIRECTLY: _direct, HSSDetail.EXTERNAL_DIAPHRAGM: _diaphragm,
            HSSDetail.THROUGH_PLATE: _through, HSSDetail.WT: _wt,
            HSSDetail.INTERNAL_DIAPHRAGM: _internal}


def check_hss_moment(mc: HSSMomentConnection, forces: HSSMomentForces, method: Method,
                     combo: str = "") -> list[CheckResult]:
    """Limit states of one combination. With beams on both faces, the larger shear and the
    larger moment are checked on the beam side."""
    s = tube_section(mc.column)
    two = mc.two_sided
    V = max(abs(forces.V), abs(forces.V_opposite) if two else 0.0)
    M = max(abs(forces.M), abs(forces.M_opposite) if two else 0.0)
    out, dm = _DETAILS[mc.detail](mc, s, forces, M, method, combo)
    return [*_web(mc, V, method, combo), *out, _panel_zone(mc, s, forces, dm, method, combo)]


# -- detailing ----------------------------------------------------------------------------
def _limit(key: str, clause: str, symbol: str, value: float, limit: float) -> CheckResult:
    c = Calc(Method.LRFD)
    c.step(symbol, "", value, clause=clause)
    return _own(c.result("x", clause, value, limit, Kind.DIMENSIONLESS), key)


def _room(key: str, clause: str, need: float, have: float) -> CheckResult:
    return _own(Calc(Method.LRFD).result("x", clause, need, have, Kind.LENGTH), key)


def _weld_limits(key: str, w: float, length: float, thinner: float) -> list[CheckResult]:
    if w <= 0:
        return []
    return [_own(r, f"{key}_min_size") for r in fillet_size_checks(w, length, thinner)
            if r.id == "weld.min_size"]


def _cidect_range(mc: HSSMomentConnection, plate: FlangePlate) -> list[CheckResult]:
    b, t, h, td = min(mc.B, mc.H), mc.column.t, mc.strip, plate.thickness
    low_high = (("cidect_wall", "b/t", b / t, 17.0, 67.0),
                ("cidect_strip", "h_d/b", h / b, 0.07, 0.4),
                ("cidect_thickness", "t_d/t", td / t, 0.75, 2.0))
    out = []
    for key, symbol, value, low, high in low_high:
        # one ratio for both ends of the range
        c = Calc(Method.LRFD)
        c.step(symbol, f"{low:g} \\le {symbol} \\le {high:g}", value, clause=CIDECT)
        out.append(_own(c.result("x", CIDECT, max(value / high, low / value), 1.0,
                                 Kind.DIMENSIONLESS), key))
    out.append(_limit("cidect_angle", CIDECT, r"\theta", mc.diaphragm_angle, 30.0))
    out.append(_limit("cidect_slenderness", CIDECT, r"(b/2 + h_d)/t_d", (b / 2 + h) / td,
                      240 / math.sqrt(mc.plate_Fy)))
    return out


def _internal_limits(mc: HSSMomentConnection) -> list[CheckResult]:
    """§J10.8, with each half of the plate as one of the two stiffeners of a W column."""
    top, bottom = mc.plates
    tp, t = min(top.thickness, bottom.thickness), mc.column.t
    clause = f"{SPEC} §J10.8"
    width = mc.B - 3 * t
    return [_room("internal_width", f"{clause}(a)", 2 / 3 * mc.beam.bf, width),
            _own(Calc(Method.LRFD).result("x", f"{clause}(b)",
                                          max(mc.beam.tf / 2, width / 2 / 16), tp,
                                          Kind.THICKNESS), "internal_thickness"),
            *_weld_limits("column_weld", min(top.weld_to_column, bottom.weld_to_column),
                          mc.H - 3 * t, min(tp, t))]


def hss_moment_detailing(mc: HSSMomentConnection) -> list[CheckResult]:
    """Limits of applicability and of the detail; they do not depend on the loads."""
    col, B, H, t = mc.column, mc.B, mc.H, mc.column.t
    Fy, Fu = col.material.Fy, col.material.Fu
    limits = f"{SPEC} §K1.3; {DG24}, Table 8-2A"
    out = [_limit("limit_yield_stress", limits, r"F_y\ (ksi)", Fy / KSI, 52.0)]
    if not col.grade.startswith("ASTM A500 Gr. C"):  # accepted by the note of §K1.3
        out.append(_limit("limit_ductility", limits, "F_y/F_u", Fy / Fu, 0.8))
    if mc.detail in (HSSDetail.WELDED_DIRECTLY, HSSDetail.WT):
        out.append(_limit("limit_wall_slenderness", limits, r"\max(B, H)/t", max(B, H) / t,
                          35.0))
    if mc.web is not None:
        out.append(_limit("web_wall_slenderness", f"{MANUAL}, Part 10; {SPEC} Table B4.1a",
                          "b/t", (B - 3 * t) / t, 1.40 * math.sqrt(E_STEEL / Fy)))
        out.append(_room("web_plate_fit", f"{SPEC} §B4.1b", mc.web.thickness + 2 * mc.web.weld,
                         B - 3 * t))
        out += _weld_limits("web_weld", mc.web.weld, mc.web.length, min(mc.web.thickness, t))
    if mc.detail in FLANGES_ON_THE_FACE:
        out.append(_room("flange_width", f"{DG24}, §6.4 and Table 8-2A (B_b/B ≤ 1)",
                         mc.beam.bf, B))
        out += _weld_limits("flange_weld", mc.flange_weld, mc.beam.bf, min(mc.beam.tf, t))
        if mc.detail is HSSDetail.INTERNAL_DIAPHRAGM:
            out += _internal_limits(mc)
    elif mc.detail is HSSDetail.WT:
        tee = required(mc.tee, "tee")
        out.append(_room("tee_fit", f"{DG24}, §6.3 (the welds reach the corners)", B,
                         tee.length))
    else:
        top, bottom = mc.plates
        thin = min(top, bottom, key=lambda p: p.thickness)
        out += _weld_limits("column_weld",
                            min(top.weld_to_column, bottom.weld_to_column), H,
                            min(thin.thickness, t))
        if mc.detail is HSSDetail.THROUGH_PLATE:
            narrow = min(top, bottom, key=lambda p: p.width)
            out.append(_room("through_plate_fit", f"{DG24}, Example 6.4 (fillets on the sides)",
                             B + 2 * narrow.weld_to_column, narrow.width))
        else:
            if mc.diaphragm_method is DiaphragmMethod.CIDECT:
                out += _cidect_range(mc, thin)
            else:
                out.append(_limit("diaphragm_slenderness",
                                  f"{SPEC} Table B4.1a, case 3; {DG24}, §6.2", "w_s/t_p",
                                  mc.strip / thin.thickness,
                                  0.45 * math.sqrt(E_STEEL / mc.plate_Fy)))
    if mc.bolt is not None and mc.detail not in FLANGES_ON_THE_FACE and (
            mc.detail is HSSDetail.WT or mc.joint is BeamJoint.BOLTED):
        if mc.detail is HSSDetail.WT:
            tee = required(mc.tee, "tee")
            width, tp = tee.length, tee.tw
        else:
            width, tp = min(p.width for p in mc.plates), min(p.thickness for p in mc.plates)
        edge = min(mc.plate_lev, mc.beam_lev, (width - mc.gage) / 2, (mc.beam.bf - mc.gage) / 2)
        pitches = [mc.gage] if mc.rows == 1 else sorted((mc.spacing, mc.gage))
        thin_part = min(tp, mc.beam.tf)
        out += [_own(r, r.id.replace(".", "_"))
                for r in bolt_spacing_checks(mc.bolt, pitches[0], edge, thin_part)
                if r.id != "bolt.max_spacing"]
        out += [_own(r, r.id.replace(".", "_"))
                for r in bolt_spacing_checks(mc.bolt, pitches[-1], None, thin_part)
                if r.id == "bolt.max_spacing"]
    return out


def check_hss_moment_envelope(mc: HSSMomentConnection,
                              cases: Iterable[tuple[str, Method, HSSMomentForces]],
                              ) -> list[CheckResult]:
    """Every combination ``(name, method, forces)``, plus the detailing once."""
    out: list[CheckResult] = []
    for name, method, forces in cases:
        out += check_hss_moment(mc, forces, method, name)
    return out + hss_moment_detailing(mc)


# -- ordinary moment frames ---------------------------------------------------------------
class OMFRestraint(StrEnum):
    FR = "fr"
    PR = "pr"


@dataclass(frozen=True)
class OMF:
    """The beam as part of an ordinary moment frame (AISC 341-22 §E1.6)."""

    restraint: OMFRestraint
    beam_Zx: float
    Ry: float
    Rt: float
    """Expected strengths of the steel of the beam (AISC 341-22 Table A3.2)."""
    clear_length: float
    """L_cf, between the faces of the columns."""
    V_gravity: float = 0.0
    """Shear of the gravity loads in the seismic combination."""


OMF_COMBO = "AISC 341 OMF"
_OF_THE_BEAM = "beam_flange_yielding"
"""The seismic demand comes from the yielding of the beam: it is not a limit of its joint."""


def _alpha(method: Method) -> float:
    return 1.0 if method is Method.LRFD else 1.5


def _expected(mc: HSSMomentConnection, omf: OMF) -> HSSMomentConnection:
    """The beam with its expected strengths: §A3.2 allows them for the limit states of the
    member that gives the required strength."""
    beam = mc.beam
    steel = beam.material
    expected = steel.model_copy(update={"Fy": omf.Ry * steel.Fy, "Fu": omf.Rt * steel.Fu})
    return replace(mc, beam=beam.model_copy(
        update={"materials": {**beam.materials, beam.grade: expected}}))


def omf_forces(mc: HSSMomentConnection, omf: OMF, method: Method,
               column: ColumnForces = NO_COLUMN_FORCES, Mn_PR: float = 0.0) -> HSSMomentForces:
    """Required strengths of §E1.6b(a): 1.1 R_y M_p/α_s and the shear of Eq. E1-1. For a PR
    connection only the shear, with M_n,PR in place of M_p (§E1.6c(d)). With beams on both
    faces the earthquake bends them in opposite directions."""
    a = _alpha(method)
    Mp = mc.beam.material.Fy * omf.beam_Zx
    fr = omf.restraint is OMFRestraint.FR
    full = 1.1 * omf.Ry * (Mp if fr else Mn_PR)
    V = abs(omf.V_gravity) + 2 * full / omf.clear_length / a
    M = full / a if fr else 0.0
    two = mc.two_sided
    return HSSMomentForces(V=V, M=M, V_opposite=V if two else 0.0,
                           M_opposite=-M if two else 0.0, column=column)


def _nominal(r: CheckResult) -> float:
    """Nominal strength of a check in LRFD, from the φ of its trace; without it, φR_n."""
    values = {s.symbol: s for s in r.steps}
    for symbol, step in values.items():
        name = symbol.removeprefix(r"\phi ")
        if name != symbol and name in values and step.value > 0:
            return r.capacity * values[name].value / step.value
    return r.capacity


def omf_pr_strength(mc: HSSMomentConnection, omf: OMF,
                    column: ColumnForces = NO_COLUMN_FORCES) -> float:
    """M_n,PR: nominal strength of the joint by its weakest limit state, at 0.5 M_p."""
    M = 0.5 * mc.beam.material.Fy * omf.beam_Zx
    forces = HSSMomentForces(V=0.0, M=M, M_opposite=-M if mc.two_sided else 0.0, column=column)
    ratios = [r.demand / _nominal(r) if _nominal(r) > 0 else math.inf
              for r in check_hss_moment(mc, forces, Method.LRFD)
              if r.applicable and r.demand > 0 and r.id != f"{PREFIX}.column_wall_thickness"]
    return M / max(ratios)


def omf_checks(mc: HSSMomentConnection, omf: OMF, method: Method,
               column: ColumnForces = NO_COLUMN_FORCES, combo: str = OMF_COMBO,
               ) -> list[CheckResult]:
    """Requirements of the connection in an ordinary moment frame (AISC 341-22 §E1.6).

    FR: every limit state with 1.1 R_y M_p. The panel zone stays with the forces of the
    analysis, as the user note of §E1.6b says. PR: M_n,PR ≥ 0.5 M_p and the shear of
    M_n,PR; its moments come from the load combinations.
    """
    if omf.clear_length <= 0:
        raise ValueError("clear_length must be positive")
    if omf.restraint is OMFRestraint.FR:
        forces = omf_forces(mc, omf, method, column)
        skip = {f"{PREFIX}.panel_zone", f"{PREFIX}.{_OF_THE_BEAM}"}
        return [r.model_copy(update={"clause": f"{r.clause}; {SEISMIC} §E1.6b(a)"})
                for r in check_hss_moment(_expected(mc, omf), forces, method, combo)
                if r.id not in skip]
    Mn = omf_pr_strength(mc, omf, column)
    clause = f"{SEISMIC} §E1.6c(c)"
    c = Calc(method, combo)
    Mp = c.step("M_p", "F_y Z_x", mc.beam.material.Fy * omf.beam_Zx, Kind.MOMENT, clause)
    need = c.step("0.5 M_p", "", 0.5 * Mp, Kind.MOMENT, clause)
    c.step("M_{n,PR}", r"\min(M_n)", Mn, Kind.MOMENT, clause)
    out = [_own(c.result("x", clause, need, Mn, Kind.MOMENT), "omf_pr_strength")]
    forces = omf_forces(mc, omf, method, column, Mn)
    out += [r.model_copy(update={"clause": f"{r.clause}; {SEISMIC} §E1.6c(d)"})
            for r in _web(mc, forces.V, method, combo)]
    return out
