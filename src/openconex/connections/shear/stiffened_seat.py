# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded stiffened seated connection (AISC Manual Part 10; Examples II.A-14, II.A-15).

A seat plate on a vertical stiffener plate of width W and length l, both
welded to the support. Limit states for the beam end reaction R:

* minimum stiffener width for web local crippling and web local yielding of
  the beam, W_min = (R − φR_a)/φR_b + setback + underrun, with the constants of
  Manual Table 9-4 (AISC 360-22 Eq. J10-3 and J10-5);
* the welds of the stiffener to the support, two lines of length l with the
  seat-plate weld 0.2 l: R_n = 2 r_w 1.2 l^2 / sqrt(l^2 + 16 e^2), e = 0.8 W
  (elastic method of Manual Table 10-8);
* stiffener thickness t ≥ max(1.5 w, F_y,beam t_w / F_y,stiffener) (Manual Part
  10; the 1.5 w rule is for 50 ksi plates with 70 ksi electrodes);
* support thickness that develops the welds, 3.09 D/F_u, or 6.19 D/F_u when
  both sides of a web carry a seat (Manual Eq. 9-6, 9-7);
* seat plate bearing on the stiffener, 1.8 F_y W t (§J7.1);
* seat plate detail: 3/8 in. thick, at least 1 in. wider than the stiffener,
  3/16 in. weld and a weld length of at least 0.2 l (Manual Part 10 and
  Design Example II.A-14).

With ``stiffener="angles"`` the stiffening element is a pair of angles bolted to
the support through their vertical legs (Manual Figure 10-11(a), Table 10-7)
instead of a welded plate:

* bearing of the two outstanding legs under the seat, 1.8 F_y (2 t (W − 3/4 in.))
  (§J7; the 3/4 in. is the setback plus the underrun, as in Table 10-7);
* shear transfer at the bolt holes, the sum over the bolts of the least of bolt
  shear (§J3.7), bearing or tearout on the angle and bearing on the support
  (§J3.11, User Note of §J3.7). The angle is pushed down against the bolts, so
  the tearout runs to the top end of the angle (top bolt) or to the bolt above;
* on a web support the reaction at 0.8 W is eccentric to the bolts (Manual Part
  10): the moment R·0.8W puts the bolts above the centre of the group in
  tension (Manual Part 7, Case II), checked with shear (§J3.7, Eq. J3-3a/b) and
  prying of the angle leg (Manual Part 9). On a column flange the eccentricity
  is not considered, as the Manual says.

A seat on one side of a column web (``web_support`` set) also checks the simplified
criterion of Manual Part 10 under which punching shear of the column web is not
critical (Sputo and Ellifritt, 1991): column within the listed W sizes, beam bolts
on the seat no farther than the greater of W/2 and 2 1/2 in. from the web face,
outside the cases the Manual refers back to the paper, and a 1/4 in. top angle.
Outside those limits the check fails and asks for a detailed analysis.

On a rectangular HSS column (``hss`` set, welded stiffener plate only) the support
thickness check becomes the proportional weld reduction of Manual p. 10-97 and the
wall adds the checks of :mod:`openconex.connections.shear.hss_seat` (workable flat,
Table 10-15); the column-web punching criterion does not apply.

The top angle is the standard stability detail shared with the unstiffened
seat; it carries no part of the reaction.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import BoltSpec
from openconex.kernel import bolts as kbolts
from openconex.kernel.design import Calc, Resistance
from openconex.kernel.prying import prying_tension
from openconex.kernel.welds import fillet_weld_per_length
from openconex.units import Kind, from_internal, to_internal

from .hss_seat import HSSWall, stiffened_hss_checks, weld_reduction
from .seated import (
    PART10,
    TOP_ANGLE_BOLTS,
    TOP_ANGLE_LEG,
    TOP_ANGLE_LENGTH,
    TOP_ANGLE_THICKNESS,
    TOP_ANGLE_WELD,
    WEB_CRIPPLING,
    WEB_YIELDING,
    top_angle_checks,
)

__all__ = ["StiffenedSeat", "check_stiffened_seat", "punching_columns", "seat_plate_width"]

SPEC = "AISC 360-22"

BEARING = Resistance(0.75, 2.00)
SEAT_PLATE_THICKNESS = to_internal(0.375, "in", Kind.THICKNESS)
SEAT_PLATE_WELD = to_internal(0.3125, "in", Kind.THICKNESS)
SEAT_PLATE_EDGE = to_internal(0.5, "in", Kind.LENGTH)
"""Minimum extension of the seat plate beyond each side of the stiffener."""


@dataclass(frozen=True)
class StiffenedSeat:
    width: float
    """Stiffener width W (outstanding)."""
    length: float
    """Stiffener length l (vertical)."""
    thickness: float
    """Stiffener thickness."""
    stiffener_Fy: float
    weld: float
    """Fillet weld size of the stiffener to the support (each side)."""
    beam_d: float
    beam_tw: float
    beam_tf: float
    beam_kdes: float
    beam_Fy: float
    support_t: float
    support_Fu: float
    two_sided: bool = False
    """Seats on both sides of the support web."""
    setback: float = to_internal(0.5, "in", Kind.LENGTH)
    underrun: float = to_internal(0.25, "in", Kind.LENGTH)
    FEXX: float = to_internal(70.0, "ksi", Kind.STRESS)
    seat_plate_width: float = 0.0
    """Seat plate width across the beam; 0 uses the stiffener width plus 1 in."""
    seat_plate_thickness: float = SEAT_PLATE_THICKNESS
    seat_plate_weld: float = SEAT_PLATE_WELD
    top_angle_leg: float = TOP_ANGLE_LEG
    top_angle_thickness: float = TOP_ANGLE_THICKNESS
    top_angle_length: float = TOP_ANGLE_LENGTH
    top_angle_bolts: int = TOP_ANGLE_BOLTS
    top_angle_weld: float = TOP_ANGLE_WELD
    stiffener: str = "plate"
    """``plate`` (welded stiffener plate) or ``angles`` (pair of bolted angles)."""
    bolt: BoltSpec | None = None
    """Bolts of the stiffener angles to the support (``angles`` only)."""
    bolts_per_row: int = 0
    """Bolts in each of the two vertical rows (one row per angle)."""
    bolt_spacing: float = 0.0
    bolt_top: float = 0.0
    """Top end of the stiffener angles to the first bolt."""
    angle_leg: float = 0.0
    """Leg of each stiffener angle against the support."""
    angle_gage: float = 0.0
    """Heel of the angle (back of the outstanding leg) to its bolt row."""
    stiffener_Fu: float = 0.0
    web_support: str = ""
    """Support label (e.g. ``W14X90``) when the seat is on one side of a column web."""
    on_web: bool = False
    """The support element is a web (eccentric bolts of the ``angles`` stiffener)."""
    beam_bolts: float = 0.0
    """Distance B from the support face to the beam bolts on the seat; 0 takes W/2."""
    hss: HSSWall | None = None
    """Loaded face of a rectangular HSS column (welded stiffener plate only,
    :mod:`.hss_seat`)."""

    def __post_init__(self) -> None:
        if self.hss is not None and (self.stiffener != "plate" or self.two_sided):
            raise ValueError("a stiffened seat on an HSS column must have a welded "
                             "stiffener plate on one face: the Manual covers only that case")


def _available(method: Method, nominal: float, r: Resistance) -> float:
    return r.phi * nominal if method is Method.LRFD else nominal / r.omega


def _width(ss: StiffenedSeat, R: float, method: Method, combo: str) -> CheckResult:
    c = Calc(method, combo)
    clause = "AISC Manual 16th ed., Part 9, Table 9-4; AISC 360-22 §J10"
    tw, tf, d, Fy = ss.beam_tw, ss.beam_tf, ss.beam_d, ss.beam_Fy
    extra = ss.setback + ss.underrun
    r1 = c.step(r"R_1", r"2.5 k F_y t_w", _available(method, 2.5 * ss.beam_kdes * Fy * tw,
                                                     WEB_YIELDING), Kind.FORCE, clause)
    r2 = c.step(r"R_2", r"F_y t_w", _available(method, Fy * tw, WEB_YIELDING),
                Kind.FORCE_PER_LENGTH, clause)
    yielding = c.step(r"W_{min,yielding}", r"\frac{R - R_1}{R_2} + \mathrm{setback}"
                      r" + \mathrm{underrun}", (R - r1) / r2 + extra, Kind.LENGTH, clause)
    root = 0.40 * tw**2 * math.sqrt(E_STEEL * Fy * tf / tw)
    slender = (tw / tf) ** 1.5
    if (ss.width - extra) / d > 0.2:
        ra = root * (1 - 0.2 * slender)
        rb = root * 4 / d * slender
        names = ("R_5", "R_6")
    else:
        ra, rb = root, root * 3 / d * slender
        names = ("R_3", "R_4")
    ra = c.step(names[0], "", _available(method, ra, WEB_CRIPPLING), Kind.FORCE, clause)
    rb = c.step(names[1], "", _available(method, rb, WEB_CRIPPLING), Kind.FORCE_PER_LENGTH,
                clause)
    crippling = c.step(r"W_{min,crippling}", rf"\frac{{R - {names[0]}}}{{{names[1]}}}"
                       r" + \mathrm{setback} + \mathrm{underrun}", (R - ra) / rb + extra,
                       Kind.LENGTH, clause)
    w_min = c.step(r"W_{min}", r"\max", max(yielding, crippling), Kind.LENGTH, clause)
    return c.result("stiffened_seat.width", clause, w_min, ss.width, Kind.LENGTH)


def seat_plate_width(ss: StiffenedSeat) -> float:
    """Seat plate width; the default extends 1/2 in. beyond each stiffener edge."""
    return ss.seat_plate_width or ss.width + 2 * SEAT_PLATE_EDGE


def _seat_plate(ss: StiffenedSeat, R: float, method: Method,
                combo: str) -> list[CheckResult]:
    """Bearing on the stiffener and the standard seat-plate detail."""
    c = Calc(method, combo)
    clause = "AISC 360-22 §J7.1; AISC Manual 16th ed., Part 10"
    area = ss.width * ss.thickness
    bearing = c.result("stiffened_seat.seat_plate_bearing", clause, R,
                       c.available(1.8 * ss.stiffener_Fy * area, BEARING, Kind.FORCE,
                                   clause), Kind.FORCE)

    checks = [bearing]
    clause = f"{PART10}, seat plate detail"
    for check_id, required, actual, kind in (
            ("stiffened_seat.seat_plate_width", ss.width + 2 * SEAT_PLATE_EDGE,
             seat_plate_width(ss), Kind.LENGTH),
            ("stiffened_seat.seat_plate_thickness", SEAT_PLATE_THICKNESS,
             ss.seat_plate_thickness, Kind.THICKNESS),
            ("stiffened_seat.seat_plate_weld", SEAT_PLATE_WELD,
             ss.seat_plate_weld, Kind.THICKNESS),
            ("stiffened_seat.seat_plate_weld_length", 0.2 * ss.length,
             ss.width, Kind.LENGTH)):
        c = Calc(method, combo)
        c.step("required", "", required, kind, clause)
        checks.append(c.result(check_id, clause, required, actual, kind))
    return checks


def check_stiffened_seat(ss: StiffenedSeat, R: float, method: Method,
                         combo: str = "") -> list[CheckResult]:
    """All limit states of the stiffened seat for the beam end reaction ``R``."""
    if ss.stiffener == "angles":
        return _bolted(ss, R, method, combo)
    if ss.stiffener != "plate":
        raise ValueError(f"unknown stiffener {ss.stiffener!r}: use 'plate' or 'angles'")
    c = Calc(method, combo)
    clause = f"{PART10}, Table 10-8"
    e = c.step("e", "0.8 W", 0.8 * ss.width, Kind.LENGTH, clause)
    rw = fillet_weld_per_length(ss.weld, ss.FEXX, 0.0, method).capacity
    L = ss.length
    rn = c.step("R_n", r"\frac{2 r_w\,1.2 l^2}{\sqrt{l^2 + 16 e^2}}",
                2 * rw * 1.2 * L**2 / math.sqrt(L**2 + 16 * e**2), Kind.FORCE, clause,
                l=(L, Kind.LENGTH), w=(ss.weld, Kind.THICKNESS))
    if ss.hss is not None:
        t_req, reduction = weld_reduction(ss.hss, ss.weld)
        c.step("t_{min}", r"\frac{3.09 D}{F_u}", t_req, Kind.THICKNESS,
               f"{PART10}, Seated Connections to HSS; Manual Eq. 9-6")
        rn = c.step(r"R_{n,red}", r"R_n \min(1, t_{des}/t_{min})", rn * reduction, Kind.FORCE,
                    f"{PART10}, Seated Connections to HSS", t_des=(ss.hss.t, Kind.THICKNESS))
    weld = c.result("stiffened_seat.weld", clause, R, rn, Kind.FORCE)

    c = Calc(method, combo)
    t_min = c.step("t_{min}", r"\max(1.5 w, \frac{F_{y,b}}{F_{y,s}} t_w)",
                   max(1.5 * ss.weld, ss.beam_Fy / ss.stiffener_Fy * ss.beam_tw),
                   Kind.THICKNESS, PART10)
    stiffener = c.result("stiffened_seat.stiffener_thickness", PART10, t_min, ss.thickness,
                         Kind.THICKNESS)

    c = Calc(method, combo)
    factor, eq = (6.19, "9-7") if ss.two_sided else (3.09, "9-6")
    clause = f"AISC Manual 16th ed., Eq. {eq}"
    D = from_internal(ss.weld, Kind.LENGTH, "in") * 16
    t_sup = c.step("t_{min}", rf"\frac{{{factor} D}}{{F_u}}",
                   to_internal(factor * D / from_internal(ss.support_Fu, Kind.STRESS, "ksi"),
                               "in", Kind.LENGTH), Kind.THICKNESS, clause)
    support = c.result("stiffened_seat.support_thickness", clause, t_sup, ss.support_t,
                       Kind.THICKNESS)
    top = top_angle_checks(method, combo, leg=ss.top_angle_leg,
                           thickness=ss.top_angle_thickness, length=ss.top_angle_length,
                           bolts=ss.top_angle_bolts, weld=ss.top_angle_weld, welded=True)
    if ss.hss is not None:
        return [_width(ss, R, method, combo), weld, stiffener,
                *_seat_plate(ss, R, method, combo), *top,
                *stiffened_hss_checks(ss.hss, R, width=ss.width, length=ss.length,
                                      thickness=ss.thickness, method=method, combo=combo)]
    return [_width(ss, R, method, combo), weld, stiffener,
            *_seat_plate(ss, R, method, combo), *top, support,
            *_punching(ss, method, combo)]


# Column sizes of the simplified punching-shear criterion (Manual Part 10, after
# Sputo and Ellifritt 1991): nominal depth -> (lightest, heaviest) weight in lb/ft.
PUNCHING_COLUMNS = {14: (43, 873), 12: (40, 336), 10: (33, 112), 8: (24, 67), 6: (20, 25),
                    5: (16, 19)}
_PUNCHING_SINGLE = {6: (20, 25), 5: (16, 19)}
"""Series where only the two listed weights qualify ("W6x20 and 25")."""


def punching_columns(label: str) -> bool:
    """The W column is within the sizes of the simplified punching criterion."""
    m = re.fullmatch(r"\s*W(\d+)\s*[Xx×]\s*([\d.]+)\s*", label or "")
    if not m:
        return False
    depth, weight = int(m.group(1)), float(m.group(2))
    if depth not in PUNCHING_COLUMNS:
        return False
    lo, hi = PUNCHING_COLUMNS[depth]
    if depth in _PUNCHING_SINGLE:
        return weight in (lo, hi)
    return lo <= weight <= hi


def _punching(ss: StiffenedSeat, method: Method, combo: str) -> list[CheckResult]:
    """Simplified check that punching shear of a column web is not critical."""
    if not ss.web_support or ss.two_sided:
        return []
    c = Calc(method, combo)
    clause = f"{PART10}, stiffened seats to column webs (Sputo and Ellifritt, 1991)"
    inch = to_internal(1.0, "in", Kind.LENGTH)
    W = ss.width
    B = c.step("B", r"\mathrm{beam\ bolts\ to\ web\ face}", ss.beam_bolts or W / 2,
               Kind.LENGTH, clause)
    b_max = c.step(r"B_{max}", r"\max(W/2,\ 2\tfrac{1}{2}\ in.)", max(W / 2, 2.5 * inch),
                   Kind.LENGTH, clause)
    w_in = round(from_internal(W, Kind.LENGTH, "in"), 3)
    b_in = from_internal(B, Kind.LENGTH, "in")
    label = ss.web_support.upper().replace(" ", "")
    referred = ((w_in in (8.0, 9.0) and 3.5 < b_in <= w_in / 2 + 1e-9)
                or (w_in == 7.0 and label == "W14X43" and 3.0 < b_in <= w_in / 2 + 1e-9))
    top_ok = abs(ss.top_angle_thickness - TOP_ANGLE_THICKNESS) < 1e-6
    covered = punching_columns(label) and not referred and top_ok
    c.step(r"\mathrm{covered}", r"\mathrm{column,\ W,\ B,\ top\ angle\ 1/4\ in.}",
           1.0 if covered else 0.0, Kind.DIMENSIONLESS, clause)
    return [c.result("stiffened_seat.column_web_punching", clause, B,
                     b_max if covered else 0.0, Kind.LENGTH)]


def _bolted(ss: StiffenedSeat, R: float, method: Method, combo: str) -> list[CheckResult]:
    """Stiffened seat with a pair of bolted angles as the stiffening element."""
    if ss.bolt is None or ss.bolts_per_row < 1:
        raise ValueError("a bolted stiffener needs its bolts (bolt, bolts_per_row)")
    out = [_width(ss, R, method, combo)]
    c = Calc(method, combo)
    clause = f"{SPEC} §J7; {PART10}, Table 10-7"
    lb = c.step(r"l_b", r"W - \mathrm{setback} - \mathrm{underrun}",
                ss.width - ss.setback - ss.underrun, Kind.LENGTH, clause)
    apb = c.step(r"A_{pb}", r"2 t\, l_b", 2 * ss.thickness * lb, Kind.AREA, clause)
    rn = c.step("R_n", r"1.8 F_y A_{pb}", 1.8 * ss.stiffener_Fy * apb, Kind.FORCE, clause)
    out.append(c.result("stiffened_seat.angle_bearing", clause, R,
                        c.available(rn, BEARING, Kind.FORCE, clause), Kind.FORCE))
    out.append(_bolt_transfer(ss, R, method, combo))
    if ss.on_web:
        out += _bolt_tension(ss, R, method, combo)
    c = Calc(method, combo)
    clause = f"{PART10}, Table 10-7 note"
    c.step("required", "", SEAT_PLATE_THICKNESS, Kind.THICKNESS, clause)
    out.append(c.result("stiffened_seat.seat_plate_thickness", clause, SEAT_PLATE_THICKNESS,
                        ss.seat_plate_thickness, Kind.THICKNESS))
    c = Calc(method, combo)
    need = c.step("b_{min}", r"2 t + 2 \cdot 1/2\ in.", 2 * ss.thickness + 2 * SEAT_PLATE_EDGE,
                  Kind.LENGTH, clause)
    out.append(c.result("stiffened_seat.seat_plate_width", clause, need,
                        ss.seat_plate_width or need, Kind.LENGTH))
    out += top_angle_checks(method, combo, leg=ss.top_angle_leg,
                            thickness=ss.top_angle_thickness, length=ss.top_angle_length,
                            bolts=ss.top_angle_bolts, weld=ss.top_angle_weld, welded=False)
    out += _punching(ss, method, combo)
    return out


def _bolt_transfer(ss: StiffenedSeat, R: float, method: Method,
                   combo: str) -> CheckResult:
    """Available shear transfer at the bolt holes (User Note of §J3.7)."""
    b = ss.bolt
    assert b is not None
    c = Calc(method, combo)
    clause = f"{SPEC} §J3.7, §J3.11"
    n = ss.bolts_per_row
    shear = c.step(r"r_{n,v}", r"F_{nv} A_b", kbolts.bolt_shear(b, 0.0, method).capacity,
                   Kind.FORCE, clause)
    bearing = c.step(r"r_{n,brg}", r"2.4 d t F_u", kbolts.bolt_bearing(
        b, ss.thickness, ss.stiffener_Fu, 0.0, method).capacity, Kind.FORCE, clause)
    support = c.step(r"r_{n,sup}", r"2.4 d t_{sup} F_u", kbolts.bolt_bearing(
        b, ss.support_t, ss.support_Fu, 0.0, method).capacity, Kind.FORCE, clause)
    top = c.step(r"r_{n,top}", r"1.2 l_{c,top} t F_u", kbolts.bolt_tearout(
        b, ss.thickness, ss.stiffener_Fu,
        kbolts.clear_distance(b, ss.bolt_top, to_edge=True), 0.0, method).capacity,
        Kind.FORCE, clause)
    between = (c.step(r"r_{n,s}", r"1.2 (s - d_h) t F_u", kbolts.bolt_tearout(
        b, ss.thickness, ss.stiffener_Fu,
        kbolts.clear_distance(b, ss.bolt_spacing, to_edge=False), 0.0, method).capacity,
        Kind.FORCE, clause) if n > 1 else math.inf)
    first = min(shear, bearing, support, top)
    others = min(shear, bearing, support, between)
    total = c.step(r"\sum r_n", r"2 [r_{n,1} + (n - 1) r_{n,i}]",
                   2 * (first + (n - 1) * others if n > 1 else first), Kind.FORCE, clause,
                   n=(n, Kind.DIMENSIONLESS))
    return c.result("stiffened_seat.bolts", clause, R, total, Kind.FORCE)


def _bolt_tension(ss: StiffenedSeat, R: float, method: Method,
                  combo: str) -> list[CheckResult]:
    """Bolts above the centre of the group under the moment R·0.8W (Case II)."""
    b = ss.bolt
    assert b is not None
    n = ss.bolts_per_row
    c = Calc(method, combo)
    clause = "AISC Manual 16th ed., Part 7, Case II; " + PART10
    zs = [ss.bolt_top + i * ss.bolt_spacing for i in range(n)]
    zc = sum(zs) / n
    upper = [z for z in zs if z < zc - 1e-9]
    if not upper:
        return []
    e = c.step("e", "0.8 W", 0.8 * ss.width, Kind.LENGTH, clause)
    n_t = c.step(r"n'", r"\mathrm{bolts\ above\ the\ c.g.}", 2 * len(upper),
                 Kind.DIMENSIONLESS, clause)
    dm = c.step(r"d_m", r"2 (\bar z - \bar z_t)", 2 * (zc - sum(upper) / len(upper)),
                Kind.LENGTH, clause)
    rt = c.step(r"r_{rt}", r"\frac{R e}{n' d_m}", R * e / (n_t * dm), Kind.FORCE, clause)
    rv = c.step(r"r_{rv}", r"R/n", R / (2 * n), Kind.FORCE, clause)
    combined = kbolts.bolt_tension_shear(b, rt, rv, method, combo=combo)
    hole = b.hole_dimensions[0]
    pry = prying_tension(combined.capacity, ss.thickness, max(ss.angle_gage - ss.thickness,
                         1e-6), max(ss.angle_leg - ss.angle_gage, 0.0),
                         ss.bolt_spacing if n > 1 else 2 * ss.bolt_top, b.diameter, hole,
                         ss.stiffener_Fu, rt, method, combo)
    steps = (*c.steps, *combined.steps, *pry.steps)
    return [pry.model_copy(update={
        "id": "stiffened_seat.bolt_tension", "text_id": "check.stiffened_seat.bolt_tension",
        "clause": f"{clause}; {SPEC} §J3.8; AISC Manual 16th ed., Part 9",
        "steps": steps})]
