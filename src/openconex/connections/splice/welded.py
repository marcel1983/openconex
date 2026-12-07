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
* ``joint="butt_plate"``: a butt plate between columns of different depth, each
  fillet-welded to it all around (``ButtPlate``). The flange force of the shallower
  column, max(T, C) plus the weak-axis peak 3 M_weak/b_f, crosses the plate as a
  cantilever strip over the offset e between the flange centre lines (§J4.5, plate
  flexure, and §J4.2 shear); the fillets of each column take the flange tension (the
  compression too without finished ends) and the shears (§J2.4, k_ds). Optional
  stiffeners on the shallower column (``ButtStiffeners``), welded to its flange and to
  the plate over the offset, make the plate work between them (yield lines, program
  interpretation, never below the plain cantilever) and are detailed as the
  end-plate stiffeners of Design Guide 39 with the flange as the member.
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
    BEARING,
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

__all__ = ["AccessHole", "ButtPlate", "ButtRib", "ButtStiffeners", "PlateWeld",
           "WeldedBeamSplice", "WeldedColumnSplice", "WeldedPlate", "butt_plate_detailing",
           "butt_ribs", "check_welded_beam_splice", "check_welded_column_splice",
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
class ButtStiffeners:
    """Stiffeners on the shallower column, welded to the outer face of each of its
    flanges and to the butt plate, in planes parallel to the web: ``count`` per flange
    (at least 2, equally spaced, the outer ones at the flange tips). ``height`` h_st
    from the flange face (0: to the outer face of the deeper flange); ``length`` L_st
    along the column (0: h_st/tan 30°). Fillets on each side (0: CJP)."""

    thickness: float
    Fy: float
    FEXX: float
    plate_weld: float = 0.0
    member_weld: float = 0.0
    height: float = 0.0
    length: float = 0.0
    count: int = 2


@dataclass(frozen=True)
class ButtPlate:
    """Butt plate between the columns: ``width`` across the flanges, ``depth`` along the
    web; each column fillet-welded all around (``weld_upper``, ``weld_lower``)."""

    thickness: float
    width: float
    depth: float
    Fy: float
    Fu: float
    FEXX: float
    weld_upper: float
    weld_lower: float
    stiffeners: ButtStiffeners | None = None


@dataclass(frozen=True)
class ButtRib:
    """One stiffener of a butt plate: on the ``upper`` or lower column, root at
    (y across the flange, z = ±d/2 on the flange face), ``sign`` the side of the flange
    (+1 at z = +d/2), ``height`` h_st outward and ``length`` L_st along the column."""

    upper: bool
    y: float
    z: float
    sign: float
    height: float
    length: float


@dataclass(frozen=True)
class WeldedColumnSplice:
    upper: IShape
    lower: IShape
    joint: Literal["pjp", "cjp", "shop_welded", "butt_plate"]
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
    butt: ButtPlate | None = None
    """``butt_plate``: the plate, its welds and stiffeners."""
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
        if self.joint == "butt_plate" and self.butt is None:
            raise ValueError("butt-plate column splice needs butt")
        if self.butt is not None and self.butt.stiffeners is not None \
                and self.butt.stiffeners.count < 2:
            raise ValueError("butt-plate stiffeners: at least 2 per flange")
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


# -- butt plate ---------------------------------------------------------------------------
def _butt_offset(cs: WeldedColumnSplice) -> tuple[float, IShape, IShape]:
    """Offset e between the flange centre lines, the shallower and the deeper column."""
    up, lo = cs.upper, cs.lower
    small, large = (up, lo) if up.d <= lo.d else (lo, up)
    return ((large.d - large.tf) - (small.d - small.tf)) / 2, small, large


def butt_ribs(cs: WeldedColumnSplice) -> list[ButtRib]:
    """The stiffeners of a butt-plate splice (empty without them)."""
    bp = cs.butt
    if bp is None or bp.stiffeners is None:
        return []
    st = bp.stiffeners
    _, small, large = _butt_offset(cs)
    h = st.height or (large.d - small.d) / 2
    if h <= 0:
        return []
    length = st.length or h / math.tan(math.radians(30))
    n = max(st.count, 2)
    span = small.bf - st.thickness
    ys = [-span / 2 + span * i / (n - 1) for i in range(n)]
    upper = small is cs.upper
    return [ButtRib(upper, y, sign * small.d / 2, sign, h, length)
            for sign in (1.0, -1.0) for y in ys]


def _butt_weld(key: str, shape: IShape, size: float, FEXX: float, Ff: float, Vf: float,
               V: float, Pt: float, tp: float, method: Method, combo: str,
               extra: tuple) -> list[CheckResult]:
    """Fillets of one column all around its section on the butt plate: on each flange
    (2 b_f - t_w) the flange force Ff normal to the weld and Vf along it; on the web
    (2 (d - 2 t_f)) the shear V and the web tension Pt."""
    out = []
    for part, length, normal, shear in (
            ("flange", 2 * shape.bf - shape.tw, Ff, Vf),
            ("web", 2 * (shape.d - 2 * shape.tf), Pt, V)):
        c = Calc(method, combo)
        clause = f"{SPEC} §J2.4"
        L = c.step("L_w", "2b_f - t_w" if part == "flange" else "2(d - 2t_f)", length,
                   Kind.LENGTH, clause)
        fn = c.step("f_n", "F/L_w", max(normal, 0.0) / L, Kind.FORCE_PER_LENGTH, clause)
        fv = c.step("f_v", "V/L_w", abs(shear) / L, Kind.FORCE_PER_LENGTH, clause)
        theta = math.degrees(math.atan2(fn, fv)) if fn or fv else 0.0
        c.step(r"\theta", r"\arctan(f_n/f_v)", theta, clause=clause)
        r = welds.fillet_weld_per_length(size, FEXX, math.hypot(fn, fv), method, theta, combo)
        out.append(_rename(r, f"butt_weld_{key}_{part}",
                           steps=tuple(extra) + tuple(c.steps) + r.steps))
    tf = min(shape.tf, tp)
    for r in welds.fillet_size_checks(size, shape.bf, tf):
        if r.id == "weld.min_size":
            out.append(_rename(r, f"butt_weld_{key}_min", combo=combo))
    return out


def _butt_plate_checks(cs: WeldedColumnSplice, T: float, C: float, Vf: float, M_weak: float,
                       V: float, P: float, method: Method, combo: str, extra: tuple
                       ) -> list[CheckResult]:
    from openconex.connections.splice.hss import PLATE_FLEXURE, PLATE_SHEAR, _ribbed_strip
    from openconex.kernel import stiffener

    bp = cs.butt
    assert bp is not None
    e, small, large = _butt_offset(cs)
    aligned = e <= (small.tf + large.tf) / 2
    tp, Fy = bp.thickness, bp.Fy
    out: list[CheckResult] = []
    # the flange force that crosses the plate (bearing or welds) and its weak-axis peak
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.5 (plate strip as a cantilever over the offset)"
    F = c.step("F_f", r"\max(T, C)", max(T, C, 0.0), Kind.FORCE, clause)
    Feq = c.step("F_{eq}", r"F_f + \frac{3 M_{weak}}{b_f}", F + 3 * M_weak / small.bf,
                 Kind.FORCE, clause, M_weak=(M_weak, Kind.MOMENT),
                 b_f=(small.bf, Kind.LENGTH))
    q = c.step("q", "F_{eq}/b_f", Feq / small.bf, Kind.FORCE_PER_LENGTH, clause)
    c.step("e", r"\frac{(d_l - t_{f,l}) - (d_s - t_{f,s})}{2}", e, Kind.LENGTH, clause)
    mn = c.step("m_n", r"F_y t_p^2/4", Fy * tp * tp / 4, Kind.FORCE, clause,
                t_p=(tp, Kind.THICKNESS), F_y=(Fy, Kind.STRESS))
    ribs = butt_ribs(cs)
    st = bp.stiffeners
    if ribs and st is not None and not aligned:
        n = max(st.count, 2)
        clear = (small.bf - n * st.thickness) / (n - 1)
        k, x = _ribbed_strip(e, clear)
        clause = (f"{SPEC} §J4.5 (plate between stiffeners, yield lines; program "
                  "interpretation)")
        c.step("s", r"\frac{b_f - n t_s}{n - 1}", clear, Kind.LENGTH, clause)
        c.step("x", "", x, Kind.LENGTH, clause)
        mn = c.step(r"m_n \psi", r"m_n e\,\frac{(s + 2x)/e + 4e/x}{s - x}", mn * k,
                    Kind.FORCE, clause)
    cap = c.available(mn, PLATE_FLEXURE, Kind.FORCE, clause, "m_n")
    r = c.result("splice.butt_plate_flexure", clause, q * e, cap, Kind.FORCE,
                 applicable=not aligned)
    out.append(r.model_copy(update={"steps": tuple(extra) + r.steps}))
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.2(a)"
    c.step("q", "", q, Kind.FORCE_PER_LENGTH, clause)
    vn = c.step("v_n", "0.60 F_y t_p", 0.6 * Fy * tp, Kind.FORCE_PER_LENGTH, clause)
    cap = c.available(vn, PLATE_SHEAR, Kind.FORCE_PER_LENGTH, clause, "v_n")
    out.append(c.result("splice.butt_plate_shear", clause, q, cap, Kind.FORCE_PER_LENGTH,
                        applicable=not aligned))
    # welds of each column: the tension (and the compression without finished ends)
    force = max(T, 0.0) if cs.finished_ends else max(T, C, 0.0)
    cw = Calc(method, combo)
    Ff = cw.step("F_w", r"F + \frac{3 M_{weak}}{b_f}", force + 3 * M_weak / small.bf,
                 Kind.FORCE, f"{SPEC} §J2.4")
    up, lo = cs.upper, cs.lower
    Pt = 0.0
    if P < 0 or not cs.finished_ends:
        Pt = abs(P) * (up.area - 2 * up.bf * up.tf) / up.area
    for key, shape, size in (("upper", up, bp.weld_upper), ("lower", lo, bp.weld_lower)):
        out += _butt_weld(key, shape, size, bp.FEXX, Ff, Vf, V, Pt, tp, method, combo,
                          tuple(cw.steps))
    # bearing of the flange of the shallower column on the plate (finished ends)
    if cs.finished_ends:
        cb = Calc(method, combo)
        clause = f"{SPEC} §J7(a), Eq. J7-1"
        A = cb.step("A_{pb}", r"b_{f,s} t_{f,s}", small.bf * small.tf, Kind.AREA, clause)
        Fb = min(Fy, small.material.Fy)
        rn = cb.step("R_n", "1.8 F_y A_{pb}", 1.8 * Fb * A, Kind.FORCE, clause,
                     F_y=(Fb, Kind.STRESS))
        out.append(cb.result("splice.butt_plate_bearing", clause, max(C, 0.0),
                             cb.available(rn, BEARING, Kind.FORCE, clause), Kind.FORCE))
    if ribs and st is not None and not aligned:
        hst, Lst, ts = ribs[0].height, ribs[0].length, st.thickness
        tf, Ff_y = small.tf, small.material.Fy
        for check, key in (
                (stiffener.stiffener_thickness(ts, st.Fy, tf, Ff_y, method, combo, "t_f"),
                 "thickness"),
                (stiffener.stiffener_slenderness(hst, ts, st.Fy, method, combo),
                 "slenderness"),
                (stiffener.stiffener_length(hst, Lst, method, combo), "length"),
                (stiffener.wall_shear(ts, st.Fy, tf, Ff_y, method, combo), "flange_shear")):
            out.append(_rename(check, f"butt_stiffener_{key}"))
        if st.plate_weld > 0:
            out.append(_rename(stiffener.stiffener_weld_to_plate(
                ts, st.Fy, st.plate_weld, st.FEXX, method, combo), "butt_stiffener_weld_plate"))
        if st.member_weld > 0:
            out.append(_rename(stiffener.stiffener_weld_to_member(
                ts, st.Fy, st.member_weld, st.FEXX, method, combo),
                "butt_stiffener_weld_member"))
        cr = Calc(method, combo)
        clause = "Design Guide 39 §4.2.5 (stiffener over the deeper flange)"
        # e - t_f,s/2 + t_f,l/2, written as (d_l - d_s)/2 so that the default height
        # (the same expression) matches it exactly
        need = cr.step("h_{req}", r"e - t_{f,s}/2 + t_{f,l}/2 = (d_l - d_s)/2",
                       (large.d - small.d) / 2, Kind.LENGTH, clause)
        out.append(cr.result("splice.butt_stiffener_reach", clause, need, hst, Kind.LENGTH))
    return out


def butt_plate_detailing(cs: WeldedColumnSplice) -> list[CheckResult]:
    """Plate size: room for both columns, their fillets and the stiffeners."""
    bp = cs.butt
    if bp is None:
        return []
    _, small, large = _butt_offset(cs)
    w = max(bp.weld_upper, bp.weld_lower)
    ribs = butt_ribs(cs)
    out = []
    c = Calc(Method.LRFD)
    clause = f"{SPEC} §J2.2b (room for the fillets)"
    need = c.step("b_{req}", r"\max(b_f) + 2w", max(cs.upper.bf, cs.lower.bf) + 2 * w,
                  Kind.LENGTH, clause)
    out.append(c.result("splice.butt_plate_width", clause, need, bp.width, Kind.LENGTH))
    c = Calc(Method.LRFD)
    reach = max([small.d + 2 * r.height for r in ribs], default=0.0)
    need = c.step("d_{req}", r"\max(d_l + 2w,\ d_s + 2h_{st})",
                  max(large.d + 2 * w, reach), Kind.LENGTH, clause)
    out.append(c.result("splice.butt_plate_depth", clause, need, bp.depth, Kind.LENGTH))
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
    if cs.joint == "butt_plate":
        out += _butt_plate_checks(cs, T, C, Vf, M_weak, V, P, method, combo,
                                  tuple(c.steps))
        if cs.web is not None:
            web = up if up.tw <= lo.tw else lo
            out += _web_checks(cs.web, web, cs.gap, V, 0.0, method, combo, deform)
        return out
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
