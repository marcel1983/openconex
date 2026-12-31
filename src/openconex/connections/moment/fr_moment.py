# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Fully restrained moment connections to a column flange (AISC Manual Parts 9-12).

Design Examples II.B-1, II.B-2 and II.B-3. The beam end moment ``M`` is
resolved into a flange force P_f = M / d_m (Manual Eq. 11-1) and the shear
``V`` is carried by a single plate on the web. Three flange details:

* ``bolted_flange_plate`` (II.B-1): plates bolted to the beam flanges and
  welded to the column with fillets or CJP groove welds. d_m = d for the bolts and the beam flange,
  d + t_p for the plates. Checks: beam flexural rupture at the holes (§F13.1),
  bolts, plate tensile yielding and rupture, plate and beam flange block
  shear, plate compression (§J4.4, K = 0.65 between bolts) and the plate weld
  to the column (k_ds = 1.5).
* ``welded_flange_plate`` (II.B-2): plates fillet-welded to the beam flanges.
  d_m = d + (t_top + t_bot)/2 for the plates, d for the welds to the beam.
  Checks: top plate tensile yielding, its longitudinal and transverse welds
  (§J2.4(b), Eq. J2-6), the base metal for those welds (Manual Eq. 9-6), the
  bottom plate in compression, its longitudinal welds and the beam flange
  rupture along them, and both plate welds to the column.
* ``welded_flange`` (II.B-3): flanges welded with CJP groove welds; the welds
  develop the flanges and only the web connection and the column are checked.

All types check the single-plate web connection in direct shear (bolts, plate
shear yielding, rupture and block shear, the fillet welds to the column and
the column flange rupture at them) and the column under the flange force
(§J10.1 flange local bending, §J10.2 web local yielding, §J10.3 web local
crippling, and §J10.5 web compression buckling when beams frame into both
flanges). Panel zone shear (§J10.6) is checked when the column shear and
axial force are given.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from openconex.core.checks import CheckResult
from openconex.core.loads import Forces, LoadCombination, Method, combine
from openconex.core.model import BoltSpec, IShape, required
from openconex.kernel import bolts, elements, local
from openconex.kernel.bolts import clear_distance
from openconex.kernel.design import FLEXURE, Calc, Resistance
from openconex.kernel.welds import (
    fillet_size_checks,
    fillet_weld_group_concentric,
    fillet_weld_per_length,
)
from openconex.units import Kind, from_internal, to_internal

from .column_stiffening import doubler_checks, stiffener_checks
from .end_plate import EndPlate, end_plate_checks, end_plate_column_checks
from .panel_zone import panel_zone_check
from .seismic import Seismic, seismic_checks

__all__ = ["AccessHole", "ColumnFace", "EndPlate", "FlangeDetail", "FlangePlate",
           "MomentConnection", "WebPlate", "check_moment_connection", "check_moment_envelope",
           "detailing_checks"]

SPEC = "AISC 360-22"
MANUAL = "AISC Manual 16th ed."
INCH = to_internal(1.0, "in", Kind.LENGTH)


class ColumnFace(StrEnum):
    FLANGE = "flange"
    WEB = "web"
    """Beam framing to the column web (weak axis); AISC Design Guide 13, Appendix D."""


class FlangeDetail(StrEnum):
    BOLTED_FLANGE_PLATE = "bolted_flange_plate"
    WELDED_FLANGE_PLATE = "welded_flange_plate"
    WELDED_FLANGE = "welded_flange"
    END_PLATE = "end_plate"


@dataclass(frozen=True)
class WebPlate:
    """Single plate on the beam web, bolted to the web and welded to the column flange."""

    bolt: BoltSpec
    rows: int
    spacing: float
    length: float
    thickness: float
    lev: float
    leh: float
    weld: float
    Fy: float
    Fu: float


@dataclass(frozen=True)
class FlangePlate:
    width: float
    thickness: float
    weld_to_column: float
    """Fillet weld size on each side of the plate at the column flange. 0 (bolted plates
    to the column flange): CJP groove weld, which develops the plate and is not checked."""
    unbraced_length: float
    """Length for the compression check: bolt spacing, or the free length to the welds."""
    weld_to_beam: float = 0.0
    """Welded plates: fillet weld size along the beam flange."""
    weld_length: float = 0.0
    """Welded plates: length of each longitudinal weld along the beam flange."""
    transverse_weld: bool = False
    """Welded plates: weld across the plate end as well (top plate of II.B-2)."""


@dataclass(frozen=True)
class AccessHole:
    """Weld access hole in the beam web at the CJP flange welds (AISC 360-22 §J1.6)."""

    length: float
    """From the toe of the weld preparation to the end of the hole."""
    height: float
    radius: float
    """Smallest radius of the arcs of the hole."""


@dataclass(frozen=True)
class MomentConnection:
    detail: FlangeDetail
    beam: IShape
    beam_Sx: float
    column: IShape
    web: WebPlate | None = None
    """Single plate on the web (not used by end plates)."""
    plate_Fy: float = 0.0
    plate_Fu: float = 0.0
    top: FlangePlate | None = None
    bottom: FlangePlate | None = None
    bolt: BoltSpec | None = None
    """Bolted flange plates: flange bolts."""
    rows: int = 0
    """Bolted flange plates: bolts in each of the two lines along the beam."""
    spacing: float = 0.0
    gage: float = 0.0
    plate_lev: float = 0.0
    """Bolted flange plates: plate end to the first bolt (far from the column)."""
    beam_lev: float = 0.0
    """Bolted flange plates: beam end to the first bolt, before the length underrun."""
    underrun: float = to_internal(0.25, "in", Kind.LENGTH)
    FEXX: float = to_internal(70.0, "ksi", Kind.STRESS)
    deformation_considered: bool = True
    column_near_end: bool = False
    """The flange force is near the column end: every end reduction of §J10 applies.
    Ignored when ``column_end_distance`` is given."""
    """Flange force applied near the column end (§J10: reduced strengths)."""
    two_sided: bool = False
    """Beams frame into both column flanges (§J10.5 web compression buckling)."""
    end_plate: EndPlate | None = None
    """End-plate connections (Design Guides 16 and 4)."""
    panel_zone: bool = False
    """Check the panel zone (§J10.6) with the column forces of each case."""
    panel_zone_inelastic: bool = False
    """Panel zone deformation considered in the stability analysis (Eq. J10-11, J10-12)."""
    doubler_plate: float = 0.0
    """Total thickness of the web doubler plates in the panel zone (plate steel)."""
    continuity_plate: float = 0.0
    """Thickness of the column continuity plates (transverse stiffeners) at the beam
    flanges, a pair at each flange; 0: none (Design Guides 13 and 4)."""
    continuity_plate_width: float = 0.0
    """Width b_s of each stiffener; 0: (b_fc - t_wc)/2."""
    continuity_plate_clip: float = to_internal(0.75, "in", Kind.LENGTH)
    """Corner clip of the stiffeners."""
    continuity_plate_full_depth: bool = True
    continuity_plate_length: float = 0.0
    """Stiffener length; 0: the clear web depth (full depth) or half of it (partial)."""
    continuity_plate_weld: float = 0.0
    """Double-sided fillet weld of the stiffeners to the column flanges; 0: CJP."""
    continuity_plate_web_weld: float = 0.0
    """Double-sided fillet weld of the stiffeners to the column web; 0: not checked."""
    support: ColumnFace = ColumnFace.FLANGE
    """Column face the beam frames to."""
    plate_extension: float = to_internal(0.75, "in", Kind.LENGTH)
    """Column web connections: extension of the connection plates past the column flange
    tips."""
    doubler_weld: float = 0.0
    """Fillet weld of the doubler plate to the column flanges (bevel = thickness); 0: CJP."""
    seismic: Seismic | None = None
    """Prequalified seismic connection (AISC 358-22): capacity-design checks."""
    access_hole: AccessHole | None = None
    """Welded flanges: weld access hole geometry (checked when given)."""
    column_end_distance: float | None = None
    """Distance from the column end to the outer face of the beam flange checked (the
    nearest one, or the other flange when a cap plate stiffens the column at the nearest).
    Each limit state then compares it with its own limit (see :meth:`near_end`)."""

    def near_end(self, limit: float, inclusive: bool = False) -> bool:
        """Whether the flange force is closer than ``limit`` to the column end
        (``inclusive``: or exactly at it)."""
        x = self.column_end_distance
        if x is None:
            return self.column_near_end
        return x < limit or (inclusive and x == limit)


def _rename(check: CheckResult, key: str) -> CheckResult:
    return check.model_copy(update={"id": f"moment.{key}", "text_id": f"check.moment.{key}"})


def _hole_net(bolt: BoltSpec) -> float:
    return bolt.hole_dimensions[0] + to_internal(1 / 16, "in", Kind.LENGTH)


def _bearing_tearout(bolt: BoltSpec, t: float, Fu: float, lc: float, method: Method,
                     deformation: bool) -> float:
    deform = deformation
    return min(bolts.bolt_bearing(bolt, t, Fu, 0.0, method, deform).capacity,
               bolts.bolt_tearout(bolt, t, Fu, lc, 0.0, method, deform).capacity)


# -- web connection --------------------------------------------------------------------
def _web_checks(mc: MomentConnection, V: float, method: Method, combo: str,
                support: tuple[float, float] | None = None) -> list[CheckResult]:
    """Single plate on the web in direct shear; ``support`` is the thickness and F_u of the
    base metal at its welds (by default, the column flange or web)."""
    w, beam = required(mc.web, "web"), mc.beam
    deform = mc.deformation_considered
    c = Calc(method, combo)
    clause = f"{SPEC} §J3.7, §J3.11"
    shear = c.step("r_{n,bolt}", "", bolts.bolt_shear(w.bolt, 0.0, method).capacity, Kind.FORCE,
                   f"{SPEC} §J3.7")
    inner = clear_distance(w.bolt, w.spacing, to_edge=False)
    edge = clear_distance(w.bolt, w.lev, to_edge=True)
    plate_inner = c.step("r_{n,plate}", r"\min(2.4dtF_u, 1.2l_ctF_u)",
                         _bearing_tearout(w.bolt, w.thickness, w.Fu, inner, method, deform),
                         Kind.FORCE, clause)
    plate_edge = c.step("r_{n,plate,edge}", r"\min(2.4dtF_u, 1.2l_ctF_u)",
                        _bearing_tearout(w.bolt, w.thickness, w.Fu, edge, method, deform),
                        Kind.FORCE, clause, l_c=(edge, Kind.LENGTH))
    web = c.step("r_{n,web}", r"\min(2.4dt_wF_u, 1.2l_ct_wF_u)",
                 _bearing_tearout(w.bolt, beam.tw, beam.material.Fu, inner, method, deform),
                 Kind.FORCE, clause)
    rows = [min(shear, plate_edge if i == w.rows - 1 else plate_inner, web)
            for i in range(w.rows)]
    rn = c.step(r"\sum r_{n,i}", "", sum(rows), Kind.FORCE, clause)
    out = [c.result("moment.web_bolts", clause, V, rn, Kind.FORCE)]
    hole = _hole_net(w.bolt)
    t = w.thickness
    out.append(_rename(elements.shear_yielding(w.length * t, w.Fy, V, method, combo),
                       "web_plate_shear_yielding"))
    out.append(_rename(elements.shear_rupture((w.length - w.rows * hole) * t, w.Fu, V, method,
                                              combo), "web_plate_shear_rupture"))
    agv = (w.length - w.lev) * t
    out.append(_rename(elements.block_shear(agv, agv - (w.rows - 0.5) * hole * t,
                                            (w.leh - 0.5 * hole) * t, w.Fy, w.Fu, V, method,
                                            Ubs=1.0, combo=combo), "web_plate_block_shear"))
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4; {MANUAL}, Eq. 8-2"
    rw = fillet_weld_per_length(w.weld, mc.FEXX, 0.0, method).capacity
    rn = c.step("R_n", "2 r_w l", 2 * rw * w.length, Kind.FORCE, clause,
                w=(w.weld, Kind.THICKNESS), l=(w.length, Kind.LENGTH))
    out.append(c.result("moment.web_weld", clause, V, rn, Kind.FORCE))
    # base metal at the welds: the column flange, or the column web for weak-axis framing
    t_support, Fu_support = support or (
        mc.column.tw if mc.support is ColumnFace.WEB else mc.column.tf, mc.column.material.Fu)
    out.append(_rename(elements.shear_rupture(2 * w.length * t_support, Fu_support, V, method,
                                              combo),
                       "web_support_rupture"))
    return out


# -- flange connection -----------------------------------------------------------------
def _flange_force(c: Calc, M: float, dm: float, expression: str, P: float = 0.0) -> float:
    """Flange force M/d_m (Manual Eq. 11-1) plus half of the beam axial force ``P``, taken
    on both flanges (Manual Part 12: P_uf = M_u/d_m ± P_u/2, the larger sign)."""
    if P:
        return c.step("P_f", f"M/d_m + |P|/2,\\ d_m = {expression}", M / dm + abs(P) / 2,
                      Kind.FORCE, f"{MANUAL}, Eq. 11-1 and Part 12", d_m=(dm, Kind.LENGTH),
                      P=(abs(P), Kind.FORCE))
    return c.step("P_f", f"M/d_m,\\ d_m = {expression}", M / dm, Kind.FORCE,
                  f"{MANUAL}, Eq. 11-1", d_m=(dm, Kind.LENGTH))


def _plate_to_column_weld(key: str, plate: FlangePlate, P: float, mc: MomentConnection,
                          method: Method, combo: str) -> CheckResult:
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-5; {MANUAL}, Eq. 8-2"
    kds = c.step("k_{ds}", r"1.0 + 0.50\sin^{1.5}90°", 1.5, clause=clause)
    rw = fillet_weld_per_length(plate.weld_to_column, mc.FEXX, 0.0, method).capacity
    rn = c.step("R_n", "2 k_{ds} r_w b", 2 * kds * rw * plate.width, Kind.FORCE, clause,
                w=(plate.weld_to_column, Kind.THICKNESS), b=(plate.width, Kind.LENGTH))
    return c.result(f"moment.{key}", clause, P, rn, Kind.FORCE)


def _weaker_fillet(mc: MomentConnection) -> FlangePlate | None:
    """The bolted flange plate with the weaker fillet weld to the column; None when both
    plates have CJP groove welds."""
    plates = [p for p in (mc.top, mc.bottom) if p is not None and p.weld_to_column > 0]
    return min(plates, key=lambda p: p.weld_to_column * p.width, default=None)


def _plate_compression(key: str, plate: FlangePlate, P: float, mc: MomentConnection,
                       method: Method, combo: str) -> CheckResult:
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.4; Commentary Table C-A-7.1 (K = 0.65)"
    r = c.step("r", r"t/\sqrt{12}", plate.thickness / math.sqrt(12), Kind.LENGTH, clause)
    slenderness = c.step(r"\frac{L_c}{r}", r"\frac{0.65 L}{r}", 0.65 * plate.unbraced_length / r,
                         clause=clause, L=(plate.unbraced_length, Kind.LENGTH))
    check = elements.compression(plate.width * plate.thickness, mc.plate_Fy, slenderness, P,
                                 method, combo)
    return check.model_copy(update={"id": f"moment.{key}", "text_id": f"check.moment.{key}",
                                    "clause": clause, "steps": tuple(c.steps) + check.steps})


def _beam_flexural_rupture(mc: MomentConnection, M: float, method: Method,
                           combo: str) -> CheckResult:
    c = Calc(method, combo)
    clause = f"{SPEC} §F13.1, Eq. F13-1"
    beam = mc.beam
    Fy, Fu = beam.material.Fy, beam.material.Fu
    afg = c.step("A_{fg}", "b_f t_f", beam.bf * beam.tf, Kind.AREA, clause)
    hole = _hole_net(required(mc.bolt, "bolt"))
    afn = c.step("A_{fn}", "A_{fg} - 2 (d_h + 1/16) t_f", afg - 2 * hole * beam.tf,
                 Kind.AREA, clause)
    yt = c.step("Y_t", r"1.0\ (F_y/F_u \le 0.8),\ 1.1", 1.0 if Fy / Fu <= 0.8 else 1.1,
                clause=clause)
    applies = Fu * afn < yt * Fy * afg
    mn = c.step("M_n", r"\frac{F_u A_{fn}}{A_{fg}} S_x", Fu * afn / afg * mc.beam_Sx,
                Kind.MOMENT, clause, S_x=(mc.beam_Sx, Kind.SECTION_MODULUS))
    return c.result("moment.beam_flexural_rupture", clause, M,
                    c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT,
                    applicable=applies)


def _bolted(mc: MomentConnection, M: float, method: Method,
            combo: str, N: float = 0.0) -> tuple[list[CheckResult], float]:
    beam, plate, b = mc.beam, required(mc.top, "top"), required(mc.bolt, "bolt")
    t, n, hole = plate.thickness, mc.rows, _hole_net(required(mc.bolt, "bolt"))
    deform = mc.deformation_considered
    out = [_beam_flexural_rupture(mc, M, method, combo)]

    c = Calc(method, combo)
    clause = f"{SPEC} §J3.7, §J3.11"
    P_bolt = _flange_force(c, M, beam.d, "d", N)
    shear = c.step("r_{n,bolt}", "", bolts.bolt_shear(b, 0.0, method).capacity, Kind.FORCE,
                   f"{SPEC} §J3.7")
    inner = clear_distance(b, mc.spacing, to_edge=False)
    plate_edge = clear_distance(b, mc.plate_lev, to_edge=True)
    beam_edge = clear_distance(b, mc.beam_lev - mc.underrun, to_edge=True)
    per = []
    for i in range(n):
        plate_rn = _bearing_tearout(b, t, mc.plate_Fu, plate_edge if i == 0 else inner,
                                    method, deform)
        flange_rn = _bearing_tearout(b, beam.tf, beam.material.Fu,
                                     beam_edge if i == n - 1 else inner, method, deform)
        per.append(min(shear, plate_rn, flange_rn))
    rn = c.step(r"2\sum r_{n,i}", "", 2 * sum(per), Kind.FORCE, clause,
                n=(2 * n, Kind.DIMENSIONLESS))
    out.append(c.result("moment.flange_bolts", clause, P_bolt, rn, Kind.FORCE))

    c = Calc(method, combo)
    P = _flange_force(c, M, beam.d + t, "d + t_p", N)
    out.append(_rename(elements.tension_yielding(plate.width * t, mc.plate_Fy, P, method,
                                                 combo), "flange_plate_tension_yielding"))
    out.append(_rename(elements.tension_rupture((plate.width - 2 * hole) * t, mc.plate_Fu, P,
                                                method, combo), "flange_plate_tension_rupture"))
    leh = (plate.width - mc.gage) / 2
    length = (n - 1) * mc.spacing + mc.plate_lev
    agv1 = 2 * length * t
    case1 = elements.block_shear(agv1, agv1 - 2 * (n - 0.5) * hole * t,
                                 2 * (leh - 0.5 * hole) * t, mc.plate_Fy, mc.plate_Fu, P,
                                 method, Ubs=1.0, combo=combo)
    agv2 = 2 * length * t
    case2 = elements.block_shear(agv2, agv2 - 2 * (n - 0.5) * hole * t,
                                 (mc.gage - hole) * t, mc.plate_Fy, mc.plate_Fu, P, method,
                                 Ubs=1.0, combo=combo)
    agv3 = length * t
    case3 = elements.block_shear(agv3, agv3 - (n - 0.5) * hole * t,
                                 (mc.gage + leh - 1.5 * hole) * t, mc.plate_Fy, mc.plate_Fu,
                                 P, method, Ubs=1.0, combo=combo)
    out.append(_rename(min(case1, case2, case3, key=lambda r: r.capacity),
                       "flange_plate_block_shear"))
    beam_leh = (beam.bf - mc.gage) / 2
    blen = (n - 1) * mc.spacing + mc.beam_lev - mc.underrun
    agv = 2 * blen * beam.tf
    out.append(_rename(elements.block_shear(
        agv, agv - 2 * (n - 0.5) * hole * beam.tf, 2 * (beam_leh - 0.5 * hole) * beam.tf,
        beam.material.Fy, beam.material.Fu, P_bolt, method, Ubs=1.0, combo=combo),
        "beam_flange_block_shear"))
    fillet = _weaker_fillet(mc)
    if fillet is not None:
        out.append(_plate_to_column_weld("flange_plate_weld", fillet, P, mc, method, combo))
    out.append(_plate_compression("flange_plate_compression", mc.bottom or plate, P, mc, method,
                                  combo))
    return out, P


def _welded(mc: MomentConnection, M: float, method: Method,
            combo: str, N: float = 0.0) -> tuple[list[CheckResult], float]:
    beam, top, bottom = mc.beam, required(mc.top, "top"), required(mc.bottom, "bottom")
    out = []
    c = Calc(method, combo)
    P = _flange_force(c, M, beam.d + (top.thickness + bottom.thickness) / 2,
                      "d + (t_{top} + t_{bot})/2", N)
    out.append(_rename(elements.tension_yielding(top.width * top.thickness, mc.plate_Fy, P,
                                                 method, combo), "flange_plate_tension_yielding"))
    c = Calc(method, combo)
    P_weld = _flange_force(c, M, beam.d, "d", N)
    weld = fillet_weld_group_concentric(top.weld_to_beam, mc.FEXX, 2 * top.weld_length,
                                        top.width if top.transverse_weld else 0.0, P_weld,
                                        method, combo)
    out.append(_rename(weld, "top_plate_weld_to_beam"))
    c = Calc(method, combo)
    clause = f"{MANUAL}, Eq. 9-6"
    D = from_internal(top.weld_to_beam, Kind.LENGTH, "in") * 16
    Fu_min = min(beam.material.Fu, mc.plate_Fu)
    t_min = c.step("t_{min}", r"\frac{3.09 D}{F_u}",
                   to_internal(3.09 * D / from_internal(Fu_min, Kind.STRESS, "ksi"), "in",
                               Kind.LENGTH), Kind.THICKNESS, clause)
    out.append(c.result("moment.weld_base_metal", clause, t_min, min(beam.tf, top.thickness),
                        Kind.THICKNESS))
    out.append(_plate_to_column_weld("top_plate_weld_to_column", top, P, mc, method, combo))
    out.append(_plate_compression("flange_plate_compression", bottom, P, mc, method, combo))
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4; {MANUAL}, Eq. 8-2"
    rw = fillet_weld_per_length(bottom.weld_to_beam, mc.FEXX, 0.0, method).capacity
    rn = c.step("R_n", "2 r_w l", 2 * rw * bottom.weld_length, Kind.FORCE, clause,
                l=(bottom.weld_length, Kind.LENGTH))
    out.append(c.result("moment.bottom_plate_weld_to_beam", clause, P_weld, rn, Kind.FORCE))
    out.append(_rename(elements.shear_rupture(2 * beam.tf * bottom.weld_length,
                                              beam.material.Fu, P_weld, method, combo),
                       "beam_flange_rupture_at_welds"))
    out.append(_plate_to_column_weld("bottom_plate_weld_to_column", bottom, P, mc, method,
                                     combo))
    return out, P


# -- column ------------------------------------------------------------------------------
def _column_checks(mc: MomentConnection, P: float, lb: float, method: Method, combo: str,
                   column_shear: float | None, column_axial: float,
                   panel_force: float | None = None,
                   panel_resistance: Resistance | None = None) -> list[CheckResult]:
    """Column limit states for the flange force ``P``; the panel zone takes
    ``panel_force`` when given (AISC 341 §E3.6f.1 reduces only the local force)."""
    col = mc.column
    # §J10.1: less than 10 t_f from the end; §J10.2: d or less; §J10.3, §J10.5: less than d/2
    half = mc.near_end(col.d / 2)
    local_checks = [
        _rename(local.flange_local_bending(col, P, method, mc.near_end(10 * col.tf), combo),
                "column_flange_local_bending"),
        _rename(local.web_local_yielding(col, lb, P, method, mc.near_end(col.d, True), combo),
                "column_web_local_yielding"),
        _rename(local.web_local_crippling(col, lb, P, method, half, combo),
                "column_web_crippling"),
    ]
    if mc.two_sided:
        local_checks.append(_rename(local.web_compression_buckling(col, P, method, half, combo),
                                    "column_web_compression_buckling"))
    plates = mc.continuity_plate > 0
    out = [r.model_copy(update={"applicable": not plates}) for r in local_checks]
    if plates:
        if mc.detail is FlangeDetail.WELDED_FLANGE:
            b, t = mc.beam.bf, mc.beam.tf
        else:
            top = required(mc.top, "top")
            b, t = top.width, max(top.thickness, (mc.bottom or top).thickness)
        out += stiffener_checks(mc, P, [r.capacity for r in local_checks], b, t, method,
                                combo)
    if mc.doubler_plate > 0:
        out += doubler_checks(mc, method, combo)
    if column_shear is not None:
        out += panel_zone_check(mc, P if panel_force is None else panel_force, column_shear,
                                column_axial, method, combo, panel_resistance)
    return out


def _column_web_connection(mc: MomentConnection, M: float, method: Method,
                           combo: str, N: float = 0.0) -> list[CheckResult]:
    """Moment connection to the column web (AISC Design Guide 13, Appendix D; Ferrell, 1998).

    The flange forces reach the column through connection plates fitted between the column
    flanges and fillet-welded to them; the welds are designed for shear only (the force
    is not transferred through the column web). Directly welded flanges: plates of
    thickness t_f + 1/4 in. (tension flange) and t_f + 3/8 in. (compression flange), CJP
    welded to the beam flanges. Bolted flange plates: the flange plates themselves.
    """
    col, beam = mc.column, mc.beam
    out: list[CheckResult] = []
    if mc.detail is FlangeDetail.BOLTED_FLANGE_PLATE:
        flange, P = _bolted(mc, M, method, combo, N)
        out += [r for r in flange if r.id != "moment.flange_plate_weld"]
    else:
        c = Calc(method, combo)
        P = _flange_force(c, M, beam.d - beam.tf, "d - t_f", N)
    clear = col.d - 2 * col.tf
    clause_d = "AISC Design Guide 13, Appendix D"
    top = required(mc.top, "top")
    for key, plate in (("top", top), ("bottom", mc.bottom or top)):
        c = Calc(method, combo)
        clause = f"{SPEC} §J4.1(a); {clause_d}"
        b = c.step("b_p", "d_c - 2t_{fc}", clear, Kind.LENGTH, clause)
        if mc.detail is FlangeDetail.WELDED_FLANGE:
            out.append(_rename(elements.tension_yielding(b * plate.thickness, mc.plate_Fy, P,
                                                         method, combo),
                               f"web_connection_plate_yielding_{key}"))
            c = Calc(method, combo)
            extra = 0.25 if key == "top" else 0.375
            need = c.step("t_{p,min}", rf"t_f + {extra:g}\,in",
                          beam.tf + to_internal(extra, "in", Kind.LENGTH), Kind.THICKNESS,
                          f"{clause_d} (Ferrell, 1998)")
            out.append(c.result(f"moment.web_connection_plate_thickness_{key}",
                                f"{clause_d} (Ferrell, 1998)", need, plate.thickness,
                                Kind.THICKNESS))
        c = Calc(method, combo)
        clause = f"{SPEC} §J2.4; {clause_d}"
        w = plate.weld_to_column
        lw = c.step("l_w", r"\frac{b_{fc} - t_{wc}}{2} - clip - 2w",
                    (col.bf - col.tw) / 2 - mc.continuity_plate_clip - 2 * w, Kind.LENGTH,
                    clause, w=(w, Kind.THICKNESS))
        rw = fillet_weld_per_length(w, mc.FEXX, 0.0, method).capacity
        rn = c.step("R_n", "4 r_w l_w", 4 * rw * max(lw, 0.0), Kind.FORCE, clause)
        out.append(c.result(f"moment.web_connection_weld_{key}", clause, P, rn, Kind.FORCE))
        if mc.bottom is None and mc.detail is FlangeDetail.BOLTED_FLANGE_PLATE:
            break
    c = Calc(method, combo)
    clause = f"{clause_d} (Driscoll et al., 1983)"
    need = c.step("e_{min}", r"3/4\,in", to_internal(0.75, "in", Kind.LENGTH), Kind.LENGTH,
                  clause)
    out.append(c.result("moment.web_connection_plate_extension", clause, need,
                        mc.plate_extension, Kind.LENGTH))
    c = Calc(method, combo)
    clause = clause_d
    width = top.width if mc.detail is FlangeDetail.BOLTED_FLANGE_PLATE else beam.bf
    c.step("d_c - 2t_{fc}", "", clear, Kind.LENGTH, clause)
    out.append(c.result("moment.web_connection_fit", clause, width, clear, Kind.LENGTH))
    return out


def check_moment_connection(mc: MomentConnection, V: float, M: float, method: Method,
                            combo: str = "", column_shear: float | None = None,
                            column_axial: float = 0.0, P: float = 0.0) -> list[CheckResult]:
    """Limit states for the beam end shear ``V`` and moment ``M`` (absolute values used).

    ``column_shear`` (story shear in the column above the connection) enables the
    panel zone check; ``column_axial`` is the column axial force for it. ``P``
    is the beam axial force (positive in compression). End plates resolve it into
    the bolt rows; the other details add |P|/2 to the flange force of both flanges
    (Manual Part 12), except for the panel zone, which takes the moment couple only.
    """
    V, M = abs(V), abs(M)
    if mc.detail is FlangeDetail.END_PLATE:
        out, Pf, N = end_plate_checks(mc, V, M, P, method, combo)
        return out + end_plate_column_checks(mc, Pf, N, method, combo, column_shear,
                                             column_axial)
    out = _web_checks(mc, V, method, combo)
    if mc.support is ColumnFace.WEB:
        return out + _column_web_connection(mc, M, method, combo, P)
    if mc.detail is FlangeDetail.BOLTED_FLANGE_PLATE:
        flange, Pf = _bolted(mc, M, method, combo, P)
        lb = required(mc.top, "top").thickness
    elif mc.detail is FlangeDetail.WELDED_FLANGE_PLATE:
        flange, Pf = _welded(mc, M, method, combo, P)
        lb = required(mc.top, "top").thickness
    else:
        c = Calc(method, combo)
        Pf = _flange_force(c, M, mc.beam.d - mc.beam.tf, "d - t_f", P)
        flange, lb = [], mc.beam.tf
    panel = Pf - abs(P) / 2 if P else None
    return out + flange + _column_checks(mc, Pf, lb, method, combo, column_shear,
                                         column_axial, panel_force=panel)


def _min_check(key: str, clause: str, need: float, have: float, c: Calc) -> CheckResult:
    return c.result(f"moment.{key}", clause, need, have, Kind.LENGTH)


def _access_hole_checks(mc: MomentConnection) -> list[CheckResult]:
    """Geometry of the weld access holes of CJP-welded flanges (AISC 360-22 §J1.6 (b), (c)
    and (f)); the material with the hole is the beam web."""
    hole = mc.access_hole
    if hole is None or mc.detail is not FlangeDetail.WELDED_FLANGE \
            or mc.support is ColumnFace.WEB:
        return []
    clause = f"{SPEC} §J1.6"
    tw = mc.beam.tw
    out = []
    c = Calc(Method.LRFD)
    need = c.step("l_{min}", r"\max(1.5 t_w,\ 1\tfrac{1}{2}\,in.)",
                  max(1.5 * tw, 1.5 * INCH), Kind.LENGTH, f"{clause}(b)", t_w=(tw, Kind.THICKNESS))
    out.append(_min_check("access_hole_length", f"{clause}(b)", need, hole.length, c))
    c = Calc(Method.LRFD)
    need = c.step("h_{min}", r"\min[\max(t_w,\ 3/4\,in.),\ 2\,in.]",
                  min(max(tw, 0.75 * INCH), 2.0 * INCH), Kind.LENGTH, f"{clause}(c)",
                  t_w=(tw, Kind.THICKNESS))
    out.append(_min_check("access_hole_height", f"{clause}(c)", need, hole.height, c))
    c = Calc(Method.LRFD)
    need = c.step("R_{min}", r"3/8\,in.", 0.375 * INCH, Kind.LENGTH, f"{clause}(f)")
    out.append(_min_check("access_hole_radius", f"{clause}(f)", need, hole.radius, c))
    return out


def _fillet_limits(key: str, size: float, length: float, thinner: float,
                   edge: float | None, min_length: bool = False) -> list[CheckResult]:
    """§J2.2b limits of one fillet weld, renamed ``moment.<key>_min_size`` and so on;
    the minimum length 4w only for the longitudinal welds of welded flange plates."""
    if size <= 0:
        return []
    names = {"weld.min_size": "min_size", "weld.max_size": "max_size",
             "weld.min_length": "min_length"}
    return [_rename(r, f"{key}_{names[r.id]}")
            for r in fillet_size_checks(size, length, thinner, edge)
            if min_length or r.id != "weld.min_length"]


def detailing_checks(mc: MomentConnection) -> list[CheckResult]:
    """Checks of the detail that do not depend on the loads, run once: geometry of the
    weld access holes (§J1.6) and the size limits of the fillet welds (§J2.2b, Table
    J2.4) of the web plate and of the flange plates. End plates: none here."""
    if mc.detail is FlangeDetail.END_PLATE:
        return []
    out = _access_hole_checks(mc)
    beam, col = mc.beam, mc.column
    support_t = col.tw if mc.support is ColumnFace.WEB else col.tf
    if mc.web is not None:
        w = mc.web
        out += _fillet_limits("web_weld", w.weld, w.length, min(w.thickness, support_t), None)
    if mc.support is ColumnFace.WEB:
        return out
    if mc.detail is FlangeDetail.WELDED_FLANGE_PLATE:
        for name in ("top", "bottom"):
            plate = required(getattr(mc, name), name)
            # the longitudinal welds run along the edge of the narrower part
            edge = plate.thickness if plate.width <= beam.bf else beam.tf
            out += _fillet_limits(f"{name}_plate_weld_to_beam", plate.weld_to_beam,
                                  plate.weld_length, min(plate.thickness, beam.tf), edge,
                                  min_length=True)
            out += _fillet_limits(f"{name}_plate_weld_to_column", plate.weld_to_column,
                                  plate.width, min(plate.thickness, support_t), None)
    elif mc.detail is FlangeDetail.BOLTED_FLANGE_PLATE:
        fillet = _weaker_fillet(mc)
        if fillet is not None:
            out += _fillet_limits("flange_plate_weld", fillet.weld_to_column, fillet.width,
                                  min(fillet.thickness, support_t), None)
    return out


def check_moment_envelope(mc: MomentConnection, combinations: Iterable[LoadCombination],
                          case_forces: Mapping[str, Forces],
                          column_forces: Mapping[str, Forces] | None = None,
                          ) -> list[CheckResult]:
    """Run every combination: ``V2`` is the beam end shear, ``M3`` its moment and ``P`` its
    axial force. With ``mc.panel_zone``, ``column_forces`` gives for each case the story
    shear (``V2``) and axial force (``P``) of the column. With ``mc.seismic``, the AISC 358
    checks are added once (combination ``AISC 358``)."""
    results: list[CheckResult] = []
    for combo in combinations:
        forces = combine(combo, case_forces)
        column_shear, column_axial = None, 0.0
        if mc.panel_zone:
            col = combine(combo, column_forces or {name: Forces() for name in case_forces})
            column_shear, column_axial = col.V2, abs(col.P)
        results += check_moment_connection(mc, forces.V2, forces.M3, combo.method, combo.name,
                                           column_shear=column_shear,
                                           column_axial=column_axial, P=forces.P)
    results += detailing_checks(mc)
    if mc.seismic is not None:
        results += seismic_checks(mc)
    return results
