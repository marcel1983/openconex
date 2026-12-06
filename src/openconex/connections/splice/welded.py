# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Welded beam and column splices, AISC 360-22 Chapters J and M.

Beam splices (``WeldedBeamSplice``):

* ``joint="cjp"``: flanges and web joined by complete-joint-penetration groove
  welds. Their strength is that of the base metal (Table J2.5): the flanges are
  checked for the flange force T, C = M/d -/+ P A_f/A (tension yielding of the
  thinner flange, §J4.1(a)) and the web for the shear V on the welded length
  between the access holes (§J4.2(a)). The weld access holes are checked for the
  minimum dimensions of §J1.6.
* ``joint="plates"``: a plate fillet-welded to the outer face of each flange on
  both sides of the splice (two longitudinal welds and an optional transverse
  weld at the plate end, Eq. J2-6) and bolted web plates (the checks of the
  bolted splice). The plates are checked in tension (U from Table D3.1, case 4,
  with longitudinal welds alone) and in compression across the gap (K = 0.65),
  and the base metal along the welds in shear rupture (§J4.2(b)).

Column splices (``WeldedColumnSplice``):

* ``joint="pjp"`` or ``"cjp"``: the upper column welded directly to the lower one
  with groove welds at the flanges and, optionally, at the web. With finished
  ends (§J1.4(a)) the compression is transferred by bearing (§J7) and the flange
  welds take the tension T = M/d - P A_f/A (or M/d + |P|/2 under net tension) plus
  the weak-axis moment, T + 3 M_weak/b_f, as the peak force on each flange
  (Table J2.5: PJP in tension normal to the axis, phi = 0.80). Without finished
  ends the flange welds take the compression as well. The weak-axis shear goes to
  the flange welds and the strong-axis shear to the web weld (or bolted web
  plates, ``web``).
* ``joint="shop_welded"``: flange plates fillet-welded in the shop to the lower
  column and bolted in the field to the upper column, with fillers on the upper
  column when it is shallower. The bolted side is checked as a bolted splice
  (§J3, §J5.2 fillers) and the welded side as the beam splice plates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from openconex.connections.splice.splice import (
    INCH,
    SPEC,
    FlangeSplice,
    WebSplice,
    _bearing,
    _detailing,
    _flange_bolts,
    _flange_forces,
    _member_flange_block_shear,
    _plate_tension,
    _rename,
    _web_checks,
    filler_factor,
    plate_weak_force,
)
from openconex.core.checks import CheckResult
from openconex.core.loads import Forces, LoadCombination, Method, combine
from openconex.core.model import IShape
from openconex.kernel import elements, welds
from openconex.kernel.design import Calc
from openconex.units import Kind, to_internal

__all__ = ["AccessHole", "PlateWeld", "WeldedBeamSplice", "WeldedColumnSplice",
           "WeldedPlate", "check_welded_beam_splice", "check_welded_column_splice",
           "check_welded_splice_envelope", "min_pjp_throat", "shear_lag_welded_plate"]


@dataclass(frozen=True)
class AccessHole:
    """Weld access hole in the web next to each flange (§J1.6)."""

    length: float
    """From the toe of the weld preparation."""
    height: float


@dataclass(frozen=True)
class PlateWeld:
    """Fillet welds of a flange plate to the member, on one side of the splice.

    Two longitudinal welds of ``length`` along the plate edges and, with
    ``transverse``, one across the plate end.
    """

    size: float
    length: float
    FEXX: float
    transverse: bool = False
    setback: float = 0.0
    """Member end to the start of the welds (free length of the plate)."""


@dataclass(frozen=True)
class WeldedPlate:
    """Flange plate welded to the outer face of the flange."""

    width: float
    thickness: float
    Fy: float
    Fu: float
    weld: PlateWeld


@dataclass(frozen=True)
class WeldedBeamSplice:
    beam: IShape
    joint: Literal["cjp", "plates"]
    plate: WeldedPlate | None = None
    """``plates``: flange plates and their welds."""
    web: WebSplice | None = None
    """``plates``: bolted web plates."""
    access_hole: AccessHole | None = None
    """``cjp``: weld access holes."""
    gap: float = INCH / 2
    """``plates``: gap between the beam ends."""
    deformation_considered: bool = True

    def __post_init__(self) -> None:
        if self.joint == "plates" and (self.plate is None or self.web is None):
            raise ValueError("welded flange plate splice needs plate and web")
        if self.joint == "cjp" and self.access_hole is None:
            raise ValueError("CJP beam splice needs access_hole")


@dataclass(frozen=True)
class WeldedColumnSplice:
    upper: IShape
    lower: IShape
    joint: Literal["pjp", "cjp", "shop_welded"]
    FEXX: float = 0.0
    """``pjp``: weld metal (CJP welds develop the base metal)."""
    flange_throat: float = 0.0
    """``pjp``: effective throat E of the flange welds (Table J2.1)."""
    web_throat: float = 0.0
    """``pjp``: effective throat of the web weld; 0 = web not welded."""
    flange: FlangeSplice | None = None
    """``shop_welded``: plates and their bolts to the upper column."""
    weld: PlateWeld | None = None
    """``shop_welded``: fillet welds of the plates to the lower column."""
    web: WebSplice | None = None
    """Bolted web plates for the strong-axis shear (optional)."""
    finished_ends: bool = True
    filler_developed: bool = False
    deformation_considered: bool = True
    gap: float = 0.0

    def __post_init__(self) -> None:
        if self.joint == "shop_welded":
            if self.flange is None or self.weld is None:
                raise ValueError("shop-welded column splice needs flange and weld")
            if self.lower.d < self.upper.d:
                raise ValueError("shop-welded column splice: the plates are welded to the "
                                 "lower column, which must be the deeper one")
        if self.joint == "pjp" and (self.flange_throat <= 0 or self.FEXX <= 0):
            raise ValueError("PJP column splice needs flange_throat and FEXX")

    @property
    def filler(self) -> float:
        return abs(self.lower.d - self.upper.d) / 2

    @property
    def shallow(self) -> IShape:
        return self.upper if self.upper.d <= self.lower.d else self.lower


# -- helpers -----------------------------------------------------------------------------
def shear_lag_welded_plate(length: float, width: float, transverse: bool) -> float:
    """Shear lag factor of a plate welded along its edges (Table D3.1, case 4).

    With a transverse weld the whole plate is connected (U = 1.0); with
    longitudinal welds alone U = 1.0 (l >= 2w), 0.87 (l >= 1.5w), 0.75 (l >= w).
    Shorter welds are rejected by §J2.2b and get U = 0.75 here.
    """
    if transverse or length >= 2 * width:
        return 1.0
    if length >= 1.5 * width:
        return 0.87
    return 0.75


_PJP_THROAT = ((0.25, 1 / 8), (0.5, 3 / 16), (0.75, 1 / 4), (1.5, 5 / 16), (2.25, 3 / 8),
               (6.0, 1 / 2))


def min_pjp_throat(t: float) -> float:
    """Minimum effective throat of a PJP groove weld, Table J2.3, by the thinner part."""
    t_in = t / INCH
    for limit, throat in _PJP_THROAT:
        if t_in <= limit:
            return throat * INCH
    return 5 / 8 * INCH


def _plate_welds(key: str, weld: PlateWeld, plate_width: float, plate_t: float,
                 plate_Fu: float, member: IShape, force: float, method: Method, combo: str,
                 extra: tuple = ()) -> list[CheckResult]:
    """Fillet welds of one flange plate on one side, their size limits and the base
    metal along them."""
    transverse = plate_width if weld.transverse else 0.0
    group = welds.fillet_weld_group_concentric(weld.size, weld.FEXX, 2 * weld.length,
                                               transverse, force, method, combo)
    out = [_rename(group, f"{key}_weld", steps=tuple(extra) + group.steps)]
    for r in welds.fillet_size_checks(weld.size, weld.length, min(plate_t, member.tf),
                                      plate_t):
        out.append(_rename(r, f"{key}_weld_{r.id.removeprefix('weld.')}", combo=combo))
    if not weld.transverse:
        c = Calc(method, combo)
        clause = f"{SPEC} §J2.2b(e)"
        w = c.step("b_p", "", plate_width, Kind.LENGTH, clause)
        out.append(c.result(f"splice.{key}_weld_length_vs_width", clause, w, weld.length,
                            Kind.LENGTH))
    # base metal in shear along the two longitudinal welds: the weaker of the plate
    # and the member flange (§J4.2(b))
    if plate_Fu * plate_t <= member.material.Fu * member.tf:
        t, Fu = plate_t, plate_Fu
    else:
        t, Fu = member.tf, member.material.Fu
    rupture = elements.shear_rupture(2 * weld.length * t, Fu, max(force, 0.0), method, combo)
    out.append(_rename(rupture, f"{key}_weld_base_metal"))
    return out


def _flange_compression(key: str, area: float, t: float, Fy: float, length: float, C: float,
                        method: Method, combo: str, applicable: bool) -> CheckResult:
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.4; Commentary Table C-A-7.1 (K = 0.65)"
    L = c.step("L", "g_{ap} + 2 l_s", length, Kind.LENGTH, clause)
    r = c.step("r", r"t/\sqrt{12}", t / math.sqrt(12), Kind.LENGTH, clause)
    kl = c.step(r"\frac{L_c}{r}", r"\frac{0.65 L}{r}", 0.65 * L / r, clause=clause)
    check = elements.compression(area, Fy, kl, max(C, 0.0), method, combo)
    return _rename(check, key, clause=clause, steps=tuple(c.steps) + check.steps,
                   applicable=applicable and C > 0)


def _welded_plate_tension(p: WeldedPlate, T: float, method: Method, combo: str,
                          extra: tuple = ()) -> list[CheckResult]:
    Ag = p.width * p.thickness
    c = Calc(method, combo)
    clause = f"{SPEC} §D3, Table D3.1 (case 4)"
    U = c.step("U", r"l \ge 2w: 1.0;\ l \ge 1.5w: 0.87;\ l \ge w: 0.75",
               shear_lag_welded_plate(p.weld.length, p.width, p.weld.transverse), clause=clause,
               l=(p.weld.length, Kind.LENGTH), w=(p.width, Kind.LENGTH))
    ty = elements.tension_yielding(Ag, p.Fy, max(T, 0.0), method, combo)
    tr = elements.tension_rupture(elements.effective_net_area(Ag, U), p.Fu, max(T, 0.0),
                                  method, combo)
    return [_rename(ty, "flange_plate_tension_yielding", applicable=T > 0,
                    steps=tuple(extra) + ty.steps),
            _rename(tr, "flange_plate_tension_rupture", applicable=T > 0,
                    steps=tuple(extra) + tuple(c.steps) + tr.steps)]


def _access_hole(hole: AccessHole, tw: float, method: Method, combo: str
                 ) -> list[CheckResult]:
    clause = f"{SPEC} §J1.6"
    c = Calc(method, combo)
    length = c.step("l_{min}", r"\max(1.5 t_w,\ 1\tfrac{1}{2}\ in.)",
                    max(1.5 * tw, 1.5 * INCH), Kind.LENGTH, clause, t_w=(tw, Kind.THICKNESS))
    out = [c.result("splice.access_hole_length", clause, length, hole.length, Kind.LENGTH)]
    c = Calc(method, combo)
    height = c.step("h_{min}", r"\min(\max(t_w,\ 3/4\ in.),\ 2\ in.)",
                    min(max(tw, 0.75 * INCH), 2 * INCH), Kind.LENGTH, clause)
    out.append(c.result("splice.access_hole_height", clause, height, hole.height,
                        Kind.LENGTH))
    return out


def _cjp_checks(shape: IShape, other: IShape | None, T: float, V: float, web_length: float,
                method: Method, combo: str, extra: tuple = ()) -> list[CheckResult]:
    """CJP groove welds: base metal of the thinner flange in tension and of the thinner
    web in shear (Table J2.5)."""
    tf = shape.tf if other is None else min(shape.tf, other.tf)
    bf = shape.bf if other is None else min(shape.bf, other.bf)
    tw = shape.tw if other is None else min(shape.tw, other.tw)
    Fy = shape.material.Fy if other is None else min(shape.material.Fy, other.material.Fy)
    clause = f"{SPEC} §J2.4, Table J2.5 (CJP); §J4.1(a)"
    ty = elements.tension_yielding(bf * tf, Fy, max(T, 0.0), method, combo)
    out = [_rename(ty, "cjp_flange", clause=clause, steps=tuple(extra) + ty.steps)]
    clause = f"{SPEC} §J2.4, Table J2.5 (CJP); §J4.2(a)"
    sy = elements.shear_yielding(web_length * tw, Fy, V, method, combo)
    out.append(_rename(sy, "cjp_web_shear", clause=clause, applicable=web_length > 0))
    return out


# -- beam ---------------------------------------------------------------------------------
def check_welded_beam_splice(bs: WeldedBeamSplice, V: float, M: float, P: float,
                             method: Method, combo: str = "") -> list[CheckResult]:
    """Limit states of a welded beam splice for V, M and P (P compression positive)."""
    beam = bs.beam
    V, M = abs(V), abs(M)
    c = Calc(method, combo)
    T, C = _flange_forces(c, M, P, beam, net_tension_flanges=False)
    if bs.joint == "cjp":
        hole = bs.access_hole
        assert hole is not None
        web_length = beam.d - 2 * beam.tf - 2 * hole.height
        out = _cjp_checks(beam, None, max(T, C), V, web_length, method, combo, tuple(c.steps))
        return out + _access_hole(hole, beam.tw, method, combo)
    p = bs.plate
    assert p is not None and bs.web is not None
    force = max(T, C)
    out = _plate_welds("flange", p.weld, p.width, p.thickness, p.Fu, beam, force, method,
                       combo, tuple(c.steps))
    out += _welded_plate_tension(p, T, method, combo)
    out.append(_flange_compression("flange_plate_compression", p.width * p.thickness,
                                   p.thickness, p.Fy, bs.gap + 2 * p.weld.setback, C, method,
                                   combo, True))
    c = Calc(method, combo)
    Pw = c.step("P_w", r"P\frac{A - 2A_f}{A}", P * (beam.area - 2 * beam.bf * beam.tf)
                / beam.area, Kind.FORCE)
    out += _web_checks(bs.web, beam, bs.gap, V, Pw, method, combo, bs.deformation_considered)
    return out


# -- column -------------------------------------------------------------------------------
def _groove_flanges(cs: WeldedColumnSplice, T: float, C: float, Vf: float, M_weak: float,
                    method: Method, combo: str, extra: tuple) -> list[CheckResult]:
    up, lo = cs.upper, cs.lower
    bf = min(up.bf, lo.bf)
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Table J2.5"
    force = max(T, 0.0) if cs.finished_ends else max(T, C, 0.0)
    peak = c.step("T_{eq}", r"T + \frac{3 M_{weak}}{b_f}", force + 3 * M_weak / bf,
                  Kind.FORCE, clause, M_weak=(M_weak, Kind.MOMENT), b_f=(bf, Kind.LENGTH))
    if cs.joint == "cjp":
        web_length = min(up.d - 2 * up.tf, lo.d - 2 * lo.tf)
        return _cjp_checks(up, lo, math.hypot(peak, Vf), 0.0, web_length, method, combo,
                           tuple(extra) + tuple(c.steps))[:1]
    demand = math.hypot(peak, Vf)
    if Vf:
        c.step("V_f", r"V_{weak}/2", Vf, Kind.FORCE, clause)
    weld = welds.pjp_weld(cs.flange_throat, bf, cs.FEXX, demand, method,
                          tension_normal=not Vf, combo=combo)
    out = [_rename(weld, "flange_pjp", applicable=demand > 0,
                   steps=tuple(extra) + tuple(c.steps) + weld.steps)]
    tf = min(up.tf, lo.tf)
    Fy = min(up.material.Fy, lo.material.Fy)
    base = elements.tension_yielding(bf * tf, Fy, demand, method, combo)
    out.append(_rename(base, "flange_pjp_base_metal", applicable=demand > 0))
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.1b, Table J2.3"
    need = c.step("E_{min}", "Table J2.3", min_pjp_throat(tf), Kind.THICKNESS, clause,
                  t=(tf, Kind.THICKNESS))
    out.append(c.result("splice.flange_pjp_min_throat", clause, need, cs.flange_throat,
                        Kind.THICKNESS))
    return out


def _groove_web(cs: WeldedColumnSplice, V: float, method: Method, combo: str
                ) -> list[CheckResult]:
    up, lo = cs.upper, cs.lower
    h = min(up.d - 2 * up.tf, lo.d - 2 * lo.tf)
    if cs.joint == "cjp":
        return _cjp_checks(up, lo, 0.0, V, h, method, combo)[1:]
    if cs.web_throat <= 0:
        return []
    weld = welds.pjp_weld(cs.web_throat, h, cs.FEXX, V, method, tension_normal=False,
                          combo=combo)
    out = [_rename(weld, "web_pjp")]
    tw = min(up.tw, lo.tw)
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.1b, Table J2.3"
    need = c.step("E_{min}", "Table J2.3", min_pjp_throat(tw), Kind.THICKNESS, clause,
                  t=(tw, Kind.THICKNESS))
    out.append(c.result("splice.web_pjp_min_throat", clause, need, cs.web_throat,
                        Kind.THICKNESS))
    return out


def check_welded_column_splice(cs: WeldedColumnSplice, V: float, M: float, P: float,
                               method: Method, combo: str = "", V_weak: float = 0.0,
                               M_weak: float = 0.0) -> list[CheckResult]:
    """Limit states of a welded column splice (P compression positive).

    ``V_weak`` and ``M_weak`` are the weak-axis shear and moment, half on each flange.
    """
    up, lo = cs.upper, cs.lower
    V, M, V_weak, M_weak = abs(V), abs(M), abs(V_weak), abs(M_weak)
    deform = cs.deformation_considered
    c = Calc(method, combo)
    T, C = _flange_forces(c, M, P, up, net_tension_flanges=True)
    Vf, Mw = V_weak / 2, M_weak / 2
    out: list[CheckResult] = []
    if cs.joint in ("pjp", "cjp"):
        out += _groove_flanges(cs, T, C, Vf, M_weak, method, combo, tuple(c.steps))
        if cs.web is None:
            out += _groove_web(cs, V, method, combo)
    else:
        fl, weld = cs.flange, cs.weld
        assert fl is not None and weld is not None
        factor = filler_factor(cs.filler, cs.filler_developed) if cs.shallow is up else 1.0
        bolts = _flange_bolts("upper_flange_bolts", fl, up.tf, up.material.Fu, T, C, Vf,
                              cs.gap, method, combo, deform, factor,
                              compression=not cs.finished_ends, Mw=Mw)
        out.append(bolts.model_copy(update={"steps": tuple(c.steps) + bolts.steps}))
        cp = Calc(method, combo)
        Tp = plate_weak_force(fl.width, T, Mw, cp)
        out += _plate_tension(fl, Tp, method, combo, tuple(cp.steps))
        force = max(T, 0.0) if cs.finished_ends else max(T, C, 0.0)
        cw = Calc(method, combo)
        clause = f"{SPEC} §J2.4(b)"
        Fw = cw.step("F_w", r"\sqrt{(T + M_f/b_p)^2 + V_f^2}",
                     math.hypot(force + Mw / fl.width, Vf), Kind.FORCE, clause,
                     M_f=(Mw, Kind.MOMENT), V_f=(Vf, Kind.FORCE))
        out += _plate_welds("lower_flange", weld, fl.width, fl.thickness, fl.Fu, lo, Fw,
                            method, combo, tuple(c.steps) + tuple(cw.steps))
        if not cs.finished_ends:
            out.append(_flange_compression(
                "flange_plate_compression", fl.width * fl.thickness, fl.thickness, fl.Fy,
                cs.gap + fl.lev_member + weld.setback, C, method, combo, True))
        out.append(_member_flange_block_shear("upper_flange_block_shear", fl, up, T, method,
                                              combo))
        if cs.filler > to_internal(0.25, "in", Kind.LENGTH) and not cs.filler_developed:
            cf = Calc(method, combo)
            clause = f"{SPEC} §J5.2(b)"
            limit = cf.step("t_{max}", r"3/4\ in.", 0.75 * INCH, Kind.THICKNESS, clause)
            out.append(cf.result("splice.filler_thickness", clause, cs.filler, limit,
                                 Kind.THICKNESS))
        edges = [fl.lev_member, fl.lev_plate, (fl.width - fl.gage) / 2, (up.bf - fl.gage) / 2]
        out += _detailing("flange", fl.bolt, [fl.spacing] if fl.rows > 1 else [], edges,
                          min(fl.thickness, up.tf))
    cb = Calc(method, combo)
    Pw = cb.step("P_w", r"P\frac{A - 2A_f}{A}", P * (up.area - 2 * up.bf * up.tf) / up.area,
                 Kind.FORCE)
    if cs.finished_ends:
        out += _bearing(cs, C, Pw, method, combo)  # type: ignore[arg-type]
    if cs.web is not None:
        web = up if up.tw <= lo.tw else lo
        out += _web_checks(cs.web, web, cs.gap, V, 0.0 if cs.finished_ends else Pw, method,
                           combo, deform)
    return out


def check_welded_splice_envelope(splice: WeldedBeamSplice | WeldedColumnSplice,
                                 combinations: list[LoadCombination],
                                 case_forces: dict[str, Forces]) -> list[CheckResult]:
    """Every combination, with the forces named as in ``check_splice_envelope``."""
    results: list[CheckResult] = []
    for combo in combinations:
        f = combine(combo, case_forces)
        if isinstance(splice, WeldedBeamSplice):
            results += check_welded_beam_splice(splice, f.V2, f.M3, f.P, combo.method,
                                                combo.name)
        else:
            results += check_welded_column_splice(splice, f.V2, f.M3, f.P, combo.method,
                                                  combo.name, V_weak=f.V3, M_weak=f.M2)
    return results
