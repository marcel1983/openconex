# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Splices of round, rectangular and square HSS for beams and columns.

AISC 360-22 Chapters D, E, F, G, H, J and K; AISC Design Guide 24, 2nd ed. (DG24).

Two HSS (``tube_a``, the lower or left one, and ``tube_b``), which may differ in
size and thickness, are joined end to end. Every configuration takes the axial
force N in tension and in compression, the shears V_y and V_z, the torsion T and
the moments M_y and M_z (:class:`HSSForces`). Configurations
(:class:`HSSSpliceKind`):

* ``round_flange`` (R-1): circular end plates welded to the tubes and bolted
  together, bolts equally spaced on a circle (DG24 §7.3.1).
* ``flange_two_sides`` (C-1) and ``flange_four_sides`` (C-2): rectangular end
  plates with bolts on two or on four sides (DG24 §7.3.3 and §7.3.2).
* ``groove`` (W-1): tubes welded directly with a CJP or PJP groove weld.
* ``butt_plate`` (P-1): one plate between the tubes, each tube fillet-welded to it
  (typical at a change of section in a column).
* ``through_plate`` (K-1): one plate (or two in a cross) slotted into both tubes
  and fillet-welded to their walls; the plate crosses the gap between the ends.

Force transfer. End plates: the bolt tensions come from the elastic method with
the plates in contact where they are pressed together (Manual Part 7, extended to
two axes, :func:`openconex.kernel.hss_flange.bolt_tensions`); compression goes by
contact. Prying follows DG24 (developed for axial tension: with moment it is
applied to the most loaded bolt, beyond the validated range). Shear and torsion go
to the bolts by the elastic method. The tube-to-plate welds take the elastic line
stress N/L + M c/I with the shear V/L and T r/J; with ``finished_ends`` the tube
bears on the plate and the welds take only the tension. Groove welds: CJP develops
the base metal (the tube checks govern); PJP takes the wall force per length on
the effective throat. Butt plate: when the walls do not line up, the plate carries
the wall force of the smaller tube as a cantilever over the offset. Through plate:
the plates take N, the moments (plus V g/2 at the end of the gap), V and T, and
their welds take them as a group of weld lines; the tube is checked in rupture
with the shear lag of Table D3.1 (cases 5 and 6, as in DG24 Ex. 7.2).

The cross-section of both tubes at the joint is checked with §H1.1/§H3.2 using
cross-section strengths (local buckling, no member buckling).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSKind, HSSShape
from openconex.kernel import bolts, elements, welds
from openconex.kernel.bolts import SlipClass, clear_distance
from openconex.kernel.design import Calc, Resistance
from openconex.kernel.hss_flange import (
    DG24,
    bolt_tensions,
    round_flange,
    round_flange_plate,
    tee_stub_prying,
)
from openconex.kernel.hss_section import TubeSection, section_interaction, tube_section
from openconex.units import Kind, to_internal

from .welded import min_pjp_throat

__all__ = ["ButtPlateJoint", "FlangeJoint", "GrooveJoint", "HSSForces", "HSSSplice",
           "HSSSpliceKind", "SplicePlate", "ThroughPlateJoint", "TubeWeld",
           "bolt_positions", "check_hss_splice", "check_hss_splice_envelope",
           "detailing_checks"]

SPEC = "AISC 360-22"
MANUAL = "AISC Manual 16th ed."
AWS = "AWS D1.1/D1.1M"
INCH = to_internal(1.0, "in", Kind.LENGTH)
PREFIX = "hss_splice"
PLATE_FLEXURE = Resistance(0.90, 1.67)
PLATE_SHEAR = Resistance(1.00, 1.50)
RUPTURE = Resistance(0.75, 2.00)
PJP_TENSION = Resistance(0.80, 1.88)
WELD = Resistance(0.75, 2.00)


class HSSSpliceKind(StrEnum):
    ROUND_FLANGE = "round_flange"
    FLANGE_TWO_SIDES = "flange_two_sides"
    FLANGE_FOUR_SIDES = "flange_four_sides"
    GROOVE = "groove"
    BUTT_PLATE = "butt_plate"
    THROUGH_PLATE = "through_plate"

    @property
    def flange(self) -> bool:
        return self in (HSSSpliceKind.ROUND_FLANGE, HSSSpliceKind.FLANGE_TWO_SIDES,
                        HSSSpliceKind.FLANGE_FOUR_SIDES)


@dataclass(frozen=True)
class SplicePlate:
    """Thickness and steel of a plate."""

    thickness: float
    Fy: float
    Fu: float


@dataclass(frozen=True)
class TubeWeld:
    """Fillet weld all around a tube."""

    size: float
    FEXX: float


@dataclass(frozen=True)
class FlangeJoint:
    """Bolted end plates (R-1, C-1, C-2).

    ``b`` runs from the outer face of ``tube_a`` to the bolt line (for ``tube_b`` it
    follows from the bolt positions). Round: ``count`` bolts on the circle of
    radius D_a/2 + b, plate diameter ``width``. Rectangular (``width`` along y,
    ``depth`` along z): ``rows_y`` bolts on each of the two lines z = ±(H_a/2 + b)
    at ``pitch_y``, and ``rows_z`` on each of the lines y = ±(B_a/2 + b) at
    ``pitch_z``; two sides use only one pair of lines.
    """

    bolt: BoltSpec
    b: float
    width: float
    plate_a: SplicePlate
    plate_b: SplicePlate
    weld_a: TubeWeld
    weld_b: TubeWeld
    depth: float = 0.0
    count: int = 0
    rows_y: int = 0
    rows_z: int = 0
    pitch_y: float = 0.0
    pitch_z: float = 0.0
    slip_critical: bool = False
    slip_class: SlipClass = SlipClass.A


@dataclass(frozen=True)
class GrooveJoint:
    """Direct groove weld (W-1). ``throat`` and ``FEXX`` for PJP; ``transition``
    tells that a thickness difference over 1/8 in. is tapered (AWS D1.1)."""

    weld: Literal["cjp", "pjp"] = "cjp"
    throat: float = 0.0
    FEXX: float = 0.0
    transition: bool = True


@dataclass(frozen=True)
class ButtPlateJoint:
    """One plate between the tubes (P-1), ``width`` along y (diameter if round) and
    ``depth`` along z, with a fillet weld around each tube."""

    plate: SplicePlate
    width: float
    weld_a: TubeWeld
    weld_b: TubeWeld
    depth: float = 0.0


@dataclass(frozen=True)
class ThroughPlateJoint:
    """Plate slotted into both tubes (K-1). Plate 1 lies along y (``width``); with
    ``cross_width`` > 0 a second plate along z makes a cross. Each plate is welded to
    each tube with four fillet lines of ``weld_length``; ``gap`` is the free length
    between the tube ends."""

    plate: SplicePlate
    width: float
    weld_size: float
    FEXX: float
    weld_length: float
    gap: float
    cross_width: float = 0.0
    slot_clearance: float = INCH / 16


@dataclass(frozen=True)
class HSSSplice:
    kind: HSSSpliceKind
    tube_a: HSSShape
    tube_b: HSSShape
    flange: FlangeJoint | None = None
    groove: GrooveJoint | None = None
    butt: ButtPlateJoint | None = None
    through: ThroughPlateJoint | None = None
    finished_ends: bool = True
    """Compression by bearing (tube on plate, or tube on tube in a PJP column splice)."""
    deformation_considered: bool = True

    def __post_init__(self) -> None:
        round_a = self.tube_a.kind is HSSKind.ROUND
        if round_a != (self.tube_b.kind is HSSKind.ROUND):
            raise ValueError("HSS splice: both tubes must be round or both rectangular")
        k = self.kind
        if k.flange:
            f = self.flange
            if f is None:
                raise ValueError("flange splice needs flange")
            if (k is HSSSpliceKind.ROUND_FLANGE) != round_a:
                raise ValueError("round_flange is for round HSS; use flange_two_sides or "
                                 "flange_four_sides for rectangular HSS")
            if k is HSSSpliceKind.ROUND_FLANGE and f.count < 3:
                raise ValueError("round flange needs at least 3 bolts")
            if k is HSSSpliceKind.FLANGE_FOUR_SIDES and (f.rows_y < 1 or f.rows_z < 1):
                raise ValueError("four-sided flange needs rows_y and rows_z")
            if k is HSSSpliceKind.FLANGE_TWO_SIDES and (f.rows_y > 0) == (f.rows_z > 0):
                raise ValueError("two-sided flange needs either rows_y or rows_z")
            if not round_a and f.depth <= 0:
                raise ValueError("rectangular flange needs depth")
        if k is HSSSpliceKind.GROOVE:
            g = self.groove
            if g is None:
                raise ValueError("groove splice needs groove")
            if g.weld == "pjp" and (g.throat <= 0 or g.FEXX <= 0):
                raise ValueError("PJP splice needs throat and FEXX")
        if k is HSSSpliceKind.BUTT_PLATE:
            if self.butt is None:
                raise ValueError("butt plate splice needs butt")
            if not round_a and self.butt.depth <= 0:
                raise ValueError("rectangular butt plate needs depth")
        if k is HSSSpliceKind.THROUGH_PLATE and self.through is None:
            raise ValueError("through plate splice needs through")


@dataclass(frozen=True)
class HSSForces:
    """Forces at the joint: N (tension positive), shears V_y and V_z, torsion T and
    moments M_y = ∫σ z dA (tension on +z) and M_z = ∫σ y dA (tension on +y). Axes:
    x along the member, y along the width B, z along the depth H."""

    N: float = 0.0
    Vy: float = 0.0
    Vz: float = 0.0
    T: float = 0.0
    My: float = 0.0
    Mz: float = 0.0


def _named(check: CheckResult, key: str, **update: object) -> CheckResult:
    return check.model_copy(update={"id": f"{PREFIX}.{key}",
                                    "text_id": f"check.{PREFIX}.{key}", **update})


def _sections(s: HSSSplice) -> dict[str, TubeSection]:
    return {"a": tube_section(s.tube_a), "b": tube_section(s.tube_b)}


# -- tubes ----------------------------------------------------------------------------------
def _tube_checks(sec: dict[str, TubeSection], f: HSSForces, method: Method, combo: str
                 ) -> list[CheckResult]:
    return [_named(section_interaction(sec[k], f.N, f.Vy, f.Vz, f.T, f.My, f.Mz, method,
                                       combo), f"tube_{k}_section") for k in ("a", "b")]


# -- welds around a tube --------------------------------------------------------------------
def _weld_line(key: str, sec: TubeSection, weld: TubeWeld, f: HSSForces, bearing: bool,
               method: Method, combo: str) -> CheckResult:
    """Elastic stress per unit length on a fillet weld all around the tube."""
    pts = sec.outer_perimeter()
    L = sum(p[2] for p in pts)
    Iy = sum(p[1] ** 2 * p[2] for p in pts)
    Iz = sum(p[0] ** 2 * p[2] for p in pts)
    J = Iy + Iz
    worst = (-1.0, 0.0, 0.0)
    for y, z, _, ty, tz in pts:
        fa = f.N / L + f.My * z / Iy + f.Mz * y / Iz
        fa = max(fa, 0.0) if bearing else abs(fa)
        vy = f.Vy / L - f.T * z / J
        vz = f.Vz / L + f.T * y / J
        res = math.sqrt(fa * fa + vy * vy + vz * vz)
        along = abs(vy * ty + vz * tz)
        theta = math.degrees(math.acos(min(1.0, along / res))) if res > 0 else 90.0
        # k_ds only on round HSS (DG24 Ex. 7.3); 1.0 on rectangular HSS (Ex. 7.4)
        kds = welds.directional_factor(theta) if sec.round else 1.0
        if res / kds > worst[0]:
            worst = (res / kds, res, theta if sec.round else 0.0)
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4; {MANUAL} Part 8 (elastic method)"
    c.step("L_w", r"\oint ds", L, Kind.LENGTH, clause)
    c.step("f_r", r"\sqrt{\left(\frac{N}{L_w} + \frac{M_y z}{I_{w,y}} + \frac{M_z y}{I_{w,z}}"
           r"\right)^2 + \left(\frac{V}{L_w} + \frac{T r}{J_w}\right)^2}", worst[1],
           Kind.FORCE_PER_LENGTH, clause)
    check = welds.fillet_weld_per_length(weld.size, weld.FEXX, worst[1], method, worst[2],
                                         combo)
    return _named(check, key, steps=tuple(c.steps) + check.steps, clause=clause)


def _weld_details(key: str, weld: TubeWeld, sec: TubeSection, plate_t: float
                  ) -> list[CheckResult]:
    out = []
    length = sum(p[2] for p in sec.outer_perimeter())
    for r in welds.fillet_size_checks(weld.size, length, min(sec.t, plate_t)):
        if r.id == "weld.min_size":
            out.append(_named(r, f"{key}_min_size"))
    return out


def _develops_wall(key: str, sec: TubeSection, weld: TubeWeld, method: Method, combo: str
                   ) -> CheckResult:
    """DG24 §7.3.1: the weld of a round end plate develops the yield strength of the
    HSS wall (k_ds = 1.5)."""
    c = Calc(method, combo)
    clause = f"{DG24} §7.3.1; {SPEC} §J2.4"
    py = c.available(c.step("P_y", "F_y A_g", sec.Fy * sec.A, Kind.FORCE, clause),
                     Resistance(0.90, 1.67), Kind.FORCE, clause, "P_y")
    q = c.step("q", r"\frac{\phi P_y}{\pi D}", py / (math.pi * sec.B), Kind.FORCE_PER_LENGTH,
               clause)
    check = welds.fillet_weld_per_length(weld.size, weld.FEXX, q, method, 90.0, combo)
    return _named(check, key, steps=tuple(c.steps) + check.steps, clause=clause)


# -- flanges --------------------------------------------------------------------------------
def _bolt_lines(s: HSSSplice) -> list[tuple[float, float, str]]:
    """(y, z, line) of the bolts of a flange splice; line is "y" for the lines along y
    (z = ±(H_a/2 + b)), "z" for the lines along z and "r" for a round flange."""
    f = s.flange
    assert f is not None
    a = s.tube_a
    if s.kind is HSSSpliceKind.ROUND_FLANGE:
        r = a.d / 2 + f.b
        return [(r * math.cos(2 * math.pi * i / f.count + math.pi / f.count),
                 r * math.sin(2 * math.pi * i / f.count + math.pi / f.count), "r")
                for i in range(f.count)]
    pts: list[tuple[float, float, str]] = []
    zb, yb = a.d / 2 + f.b, a.bf / 2 + f.b
    for sign in (1, -1):
        for i in range(f.rows_y):
            pts.append(((i - (f.rows_y - 1) / 2) * f.pitch_y, sign * zb, "y"))
        for j in range(f.rows_z):
            pts.append((sign * yb, (j - (f.rows_z - 1) / 2) * f.pitch_z, "z"))
    return pts


def bolt_positions(s: HSSSplice) -> list[tuple[float, float]]:
    """(y, z) of the bolts of a flange splice."""
    return [(y, z) for y, z, _ in _bolt_lines(s)]


def _contact_cells(s: HSSSplice, n: int = 48) -> list[tuple[float, float, float]]:
    f = s.flange
    assert f is not None
    W = f.width
    Hd = W if s.kind is HSSSpliceKind.ROUND_FLANGE else f.depth
    cells = []
    for i in range(n):
        for j in range(n):
            y = -W / 2 + (i + 0.5) * W / n
            z = -Hd / 2 + (j + 0.5) * Hd / n
            if s.kind is HSSSpliceKind.ROUND_FLANGE and y * y + z * z > (W / 2) ** 2:
                continue
            cells.append((y, z, W * Hd / n / n))
    return cells


@dataclass(frozen=True)
class _BoltDemand:
    tensions: tuple[float, ...]
    shears: tuple[float, ...]
    steps: tuple

    @property
    def t_max(self) -> float:
        return max(self.tensions)

    @property
    def v_max(self) -> float:
        return max(self.shears)


def _bolt_demand(s: HSSSplice, f: HSSForces, method: Method, combo: str) -> _BoltDemand:
    fl = s.flange
    assert fl is not None
    pts = bolt_positions(s)
    n = len(pts)
    bt = bolt_tensions(pts, fl.bolt.area, _contact_cells(s), f.N, f.My, f.Mz)
    J = sum(y * y + z * z for y, z in pts)
    shears = tuple(math.hypot(f.Vy / n - f.T * z / J, f.Vz / n + f.T * y / J)
                   for y, z in pts)
    c = Calc(method, combo)
    clause = f"{MANUAL} Part 7 (elastic method, two axes)"
    c.step("n", "", n, clause=clause)
    c.step("T_{max}", r"A_b \varepsilon_{max}", max(bt.tensions), Kind.FORCE, clause,
           N=(f.N, Kind.FORCE), M_y=(f.My, Kind.MOMENT), M_z=(f.Mz, Kind.MOMENT))
    c.step("v_{max}", r"\left|\frac{\vec V}{n} + \frac{T \times \vec r}{\sum r^2}\right|",
           max(shears), Kind.FORCE, clause, T=(f.T, Kind.MOMENT))
    return _BoltDemand(bt.tensions, shears, tuple(c.steps))


def _side_geometry(s: HSSSplice, side: str) -> tuple[HSSShape, SplicePlate, TubeWeld, float]:
    """(tube, plate, weld, b) of one side; b is the distance from that tube's face."""
    fl = s.flange
    assert fl is not None
    tube = s.tube_a if side == "a" else s.tube_b
    plate = fl.plate_a if side == "a" else fl.plate_b
    weld = fl.weld_a if side == "a" else fl.weld_b
    if s.kind is HSSSpliceKind.ROUND_FLANGE:
        b = s.tube_a.d / 2 + fl.b - tube.d / 2
    else:
        # the smaller offset of the two directions governs the fit, the prying uses the
        # line that carries the most tension (see _rect_prying)
        b = fl.b + min(s.tube_a.d - tube.d, s.tube_a.bf - tube.bf) / 2
    return tube, plate, weld, b


def _round_flange(s: HSSSplice, sec: dict[str, TubeSection], f: HSSForces, d: _BoltDemand,
                  method: Method, combo: str) -> list[CheckResult]:
    fl = s.flange
    assert fl is not None
    n = len(d.tensions)
    out: list[CheckResult] = []
    k_max: float = 1.0
    k_steps: tuple = ()
    for side in ("a", "b"):
        tube, plate, _, b = _side_geometry(s, side)
        a_edge = fl.width / 2 - (s.tube_a.d / 2 + fl.b)
        c = Calc(method, combo)
        c.steps.extend(d.steps)
        P = c.step("P_{eq}", r"n T_{max}", n * d.t_max, Kind.FORCE,
                   f"{DG24} §7.3 (moment: equivalent tension, beyond DG24)")
        check = round_flange_plate(tube.d, tube.t, b, a_edge, plate.thickness, plate.Fu, P,
                                   method, combo, tuple(c.steps))
        out.append(_named(check, f"round_plate_{side}"))
        cr = Calc(method, combo)
        rf = round_flange(cr, tube.d, tube.t, b, a_edge)
        k = cr.step("k_p", r"1 - \frac{1}{f_3} + \frac{1}{f_3 \ln(r_1/r_2)}", rf.prying_factor,
                    clause=f"{DG24} Eq. 7-10")
        if k >= k_max:
            k_max, k_steps = k, tuple(cr.steps)
    c = Calc(method, combo)
    c.steps.extend(d.steps)
    c.steps.extend(k_steps)
    Tb = c.step("T_b", r"k_p T_{max}", k_max * d.t_max, Kind.FORCE, f"{DG24} Eq. 7-10")
    comb = bolts.bolt_tension_shear(fl.bolt, Tb, d.v_max, method, combo=combo)
    out.append(_named(comb, "bolts_tension", steps=tuple(c.steps) + comb.steps,
                      clause=f"{DG24} §7.3.1, Eq. 7-10; {SPEC} §J3.7, §J3.8"))
    return out


def _rect_prying(s: HSSSplice, d: _BoltDemand, method: Method, combo: str
                 ) -> list[CheckResult]:
    fl = s.flange
    assert fl is not None
    n_bolts = len(d.tensions)
    two = s.kind is HSSSpliceKind.FLANGE_TWO_SIDES
    hole = fl.bolt.hole_dimensions[0]
    db = fl.bolt.diameter
    Tc = bolts.bolt_tension_shear(fl.bolt, 0.0, d.v_max, method, combo=combo).capacity
    out: list[CheckResult] = []
    for side in ("a", "b"):
        tube, plate, _, _ = _side_geometry(s, side)
        best: tuple[float, CheckResult, float] | None = None
        lines = [ln for *_, ln in _bolt_lines(s)]
        for line in ("y", "z"):
            idx = [i for i, ln in enumerate(lines) if ln == line]
            if not idx:
                continue
            Tr = max(d.tensions[i] for i in idx)
            if line == "y":
                b = s.tube_a.d / 2 + fl.b - tube.d / 2
                a = fl.depth / 2 - (s.tube_a.d / 2 + fl.b)
                n_line, along = fl.rows_y, fl.width
            else:
                b = s.tube_a.bf / 2 + fl.b - tube.bf / 2
                a = fl.width / 2 - (s.tube_a.bf / 2 + fl.b)
                n_line, along = fl.rows_z, fl.depth
            if two:
                p = along / n_line
                bp = b - db / 2 + tube.t
                F = plate.Fy
            else:
                p = 2 * (tube.bf + tube.d + math.pi * b) / n_bolts
                bp = b - db / 2
                F = plate.Fu
            check, alpha = tee_stub_prying(Tc, Tr, plate.thickness, bp, a, b, db, p, hole, F,
                                           method, combo, two_sides=two)
            ratio = check.ratio
            if best is None or ratio > best[0]:
                best = (ratio, check.model_copy(update={"steps": d.steps + check.steps}),
                        alpha)
            if not two:
                cp = Calc(method, combo)
                clause = f"{DG24} Eq. 7-18"
                pmax = cp.step("p_{max}", r"4\sqrt{b'(a + b)}",
                               4 * math.sqrt(max(bp, 0.0) * (min(a, 1.25 * b) + b)),
                               Kind.LENGTH, clause)
                out.append(cp.result(f"{PREFIX}.tributary_{side}_{line}", clause, p, pmax,
                                     Kind.LENGTH))
        assert best is not None
        out.append(_named(best[1], f"prying_{side}"))
        cl = Calc(method, combo)
        clause = f"{DG24} §7.3.2 (α' ≤ 1.5)"
        cl.step(r"\alpha'", "", best[2], clause=clause)
        out.append(cl.result(f"{PREFIX}.prying_limit_{side}", clause, best[2], 1.5,
                             Kind.DIMENSIONLESS))
    # keep only the governing tributary-length check of each side
    trib: dict[str, CheckResult] = {}
    rest = []
    for r in out:
        if ".tributary_" in r.id:
            key = r.id.rsplit("_", 1)[0]
            if key not in trib or r.ratio > trib[key].ratio:
                trib[key] = r
        else:
            rest.append(r)
    return rest + [r.model_copy(update={"id": k, "text_id": f"check.{k}"})
                   for k, r in trib.items()]


def _flange_checks(s: HSSSplice, sec: dict[str, TubeSection], f: HSSForces, method: Method,
                   combo: str) -> list[CheckResult]:
    fl = s.flange
    assert fl is not None
    d = _bolt_demand(s, f, method, combo)
    out: list[CheckResult] = []
    shear = bolts.bolt_shear(fl.bolt, d.v_max, method, combo=combo)
    out.append(_named(shear, "bolts_shear", steps=d.steps + shear.steps))
    if s.kind is HSSSpliceKind.ROUND_FLANGE:
        out += _round_flange(s, sec, f, d, method, combo)
    else:
        out += _rect_prying(s, d, method, combo)
    if fl.slip_critical:
        from .angle import _pretension
        slip = bolts.bolt_slip(fl.bolt, d.v_max, method, _pretension(fl.bolt), fl.slip_class, 1, 0,
                               tension=d.t_max, bolts_in_tension=1, combo=combo)
        out.append(_named(slip, "slip", steps=d.steps + slip.steps))
    edge = _edge(s)
    for side in ("a", "b"):
        _, plate, weld, _ = _side_geometry(s, side)
        lc = clear_distance(fl.bolt, min(edge, _spacing(s)), to_edge=edge <= _spacing(s))
        bear = bolts.bolt_bearing(fl.bolt, plate.thickness, plate.Fu, d.v_max, method,
                                  s.deformation_considered, combo=combo)
        tear = bolts.bolt_tearout(fl.bolt, plate.thickness, plate.Fu, lc, d.v_max, method,
                                  s.deformation_considered, combo=combo)
        out.append(_named(min(bear, tear, key=lambda r: r.capacity), f"bolts_bearing_{side}"))
        out.append(_weld_line(f"weld_{side}", sec[side], weld, f, s.finished_ends, method,
                              combo))
        if s.kind is HSSSpliceKind.ROUND_FLANGE:
            out.append(_develops_wall(f"weld_{side}_develops_wall", sec[side], weld, method,
                                      combo))
    return out


def _spacing(s: HSSSplice) -> float:
    fl = s.flange
    assert fl is not None
    pts = bolt_positions(s)
    return min(math.dist(p, q) for i, p in enumerate(pts) for q in pts[i + 1:])


def _edge(s: HSSSplice) -> float:
    """Smallest distance from a bolt to the plate edge."""
    fl = s.flange
    assert fl is not None
    pts = bolt_positions(s)
    if s.kind is HSSSpliceKind.ROUND_FLANGE:
        return fl.width / 2 - math.hypot(*pts[0])
    return min(min(fl.width / 2 - abs(y), fl.depth / 2 - abs(z)) for y, z in pts)


def _flange_details(s: HSSSplice) -> list[CheckResult]:
    fl = s.flange
    assert fl is not None
    out: list[CheckResult] = []
    t = min(fl.plate_a.thickness, fl.plate_b.thickness)
    lo = bolts.bolt_spacing_checks(fl.bolt, _spacing(s), _edge(s), t)
    for r in lo:
        if r.id in ("bolt.min_spacing", "bolt.min_edge"):
            out.append(_named(r, f"bolts_{r.id.removeprefix('bolt.')}"))
    pts = bolt_positions(s)
    if len(pts) > 1 and s.kind is HSSSpliceKind.ROUND_FLANGE:
        hi = bolts.bolt_spacing_checks(fl.bolt, _spacing(s), None, t)
        out += [_named(r, "bolts_max_spacing") for r in hi if r.id == "bolt.max_spacing"]
    # nut clear of the fillet weld on the plate: b ≥ w + half the nut across corners
    nut = (1.5 * fl.bolt.diameter + INCH / 8) * 2 / math.sqrt(3)
    for side in ("a", "b"):
        tube, _, weld, b = _side_geometry(s, side)
        c = Calc(Method.LRFD)
        clause = f"{MANUAL} Table 7-15; ASME B18.2.6 (heavy hex nut)"
        need = c.step("b_{min}", r"w + \frac{W_{nut}}{\sqrt{3}}", weld.size + nut / 2,
                      Kind.LENGTH, clause, w=(weld.size, Kind.THICKNESS),
                      W_nut=(nut * math.sqrt(3) / 2, Kind.LENGTH))
        out.append(c.result(f"{PREFIX}.nut_clearance_{side}", clause, need, b, Kind.LENGTH))
        out += _weld_details(f"weld_{side}", weld, tube_section(tube),
                             (fl.plate_a if side == "a" else fl.plate_b).thickness)
    if s.kind is not HSSSpliceKind.ROUND_FLANGE:
        # DG24 §7.3.2 / §7.3.3: no bolt beyond the corners of the HSS
        small_b = min(s.tube_a.bf, s.tube_b.bf)
        small_h = min(s.tube_a.d, s.tube_b.d)
        far = max(((abs(y), small_b / 2) if ln == "y" else (abs(z), small_h / 2)
                   for y, z, ln in _bolt_lines(s)), key=lambda p: p[0] - p[1])
        c = Calc(Method.LRFD)
        clause = f"{DG24} §7.3.2, §7.3.3"
        c.step("c_{max}", r"B/2\ o\ H/2", far[1], Kind.LENGTH, clause)
        out.append(c.result(f"{PREFIX}.bolts_within_corners", clause, far[0], far[1],
                            Kind.LENGTH))
    return out


# -- groove welds ---------------------------------------------------------------------------
def _groove_checks(s: HSSSplice, sec: dict[str, TubeSection], f: HSSForces, method: Method,
                   combo: str) -> list[CheckResult]:
    g = s.groove
    assert g is not None
    if g.weld == "cjp":
        return []  # CJP develops the base metal: the tube section checks govern
    thin = sec["a"] if sec["a"].t <= sec["b"].t else sec["b"]
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Table J2.5 (PJP)"
    smax, smin = thin.peak_stress(f.N, f.My, f.Mz)
    sigma = max(smax, 0.0) if s.finished_ends else max(smax, -smin, 0.0)
    qn = c.step("q_n", r"\sigma_{max} t", sigma * thin.t, Kind.FORCE_PER_LENGTH, clause,
                t=(thin.t, Kind.THICKNESS))
    if thin.round:
        Rm = (thin.B - thin.t) / 2
        A0 = math.pi * Rm * Rm
        qv = math.hypot(f.Vy, f.Vz) / (math.pi * Rm)
    else:
        A0 = (thin.B - thin.t) * (thin.H - thin.t)
        qv = max(abs(f.Vy) / (2 * (thin.B - thin.t)), abs(f.Vz) / (2 * (thin.H - thin.t)))
    qv = c.step("q_v", r"\frac{V}{L_{web}} + \frac{T}{2 A_0}", qv + abs(f.T) / (2 * A0),
                Kind.FORCE_PER_LENGTH, clause)
    q = c.step("q", r"\sqrt{q_n^2 + q_v^2}", math.hypot(qn, qv), Kind.FORCE_PER_LENGTH,
               clause)
    rn = c.step("r_n", "0.60 F_{EXX} E", 0.60 * g.FEXX * g.throat, Kind.FORCE_PER_LENGTH,
                clause, E=(g.throat, Kind.THICKNESS), F_EXX=(g.FEXX, Kind.STRESS))
    cap = c.available(rn, PJP_TENSION if qv == 0 else WELD, Kind.FORCE_PER_LENGTH, clause,
                      "r_n")
    return [c.result(f"{PREFIX}.pjp_weld", clause, q, cap, Kind.FORCE_PER_LENGTH)]


def _groove_details(s: HSSSplice) -> list[CheckResult]:
    g = s.groove
    assert g is not None
    a, b = s.tube_a, s.tube_b
    out = []
    t_min = min(a.t, b.t)
    c = Calc(Method.LRFD)
    clause = f"{AWS} (butt joint alignment)"
    offset = c.step("e", r"\max(|B_a - B_b|, |H_a - H_b|)/2",
                    max(abs(a.bf - b.bf), abs(a.d - b.d)) / 2, Kind.LENGTH, clause)
    limit = c.step("e_{max}", r"\min(0.1 t, 1/8\ in.)", min(0.1 * t_min, INCH / 8),
                   Kind.LENGTH, clause)
    out.append(c.result(f"{PREFIX}.groove_alignment", clause, offset, limit, Kind.LENGTH))
    c = Calc(Method.LRFD)
    clause = f"{AWS} (thickness transition 1:2.5)"
    dt = abs(a.t - b.t)
    c.step(r"\Delta t", "|t_a - t_b|", dt, Kind.THICKNESS, clause)
    out.append(c.result(f"{PREFIX}.groove_transition", clause, 0.0 if g.transition else dt,
                        INCH / 8, Kind.THICKNESS))
    if g.weld == "pjp":
        c = Calc(Method.LRFD)
        clause = f"{SPEC} §J2.1b, Table J2.3"
        need = c.step("E_{min}", "Table J2.3", min_pjp_throat(t_min), Kind.THICKNESS, clause,
                      t=(t_min, Kind.THICKNESS))
        out.append(c.result(f"{PREFIX}.pjp_min_throat", clause, need, g.throat,
                            Kind.THICKNESS))
    return out


# -- butt plate -----------------------------------------------------------------------------
def _offset(s: HSSSplice) -> tuple[float, TubeSection, TubeSection]:
    """Distance between the wall centerlines of the two tubes and (small, large)."""
    sa, sb = tube_section(s.tube_a), tube_section(s.tube_b)
    small, large = (sa, sb) if sa.B * sa.H <= sb.B * sb.H else (sb, sa)
    e = max(abs((large.B - large.t) - (small.B - small.t)),
            abs((large.H - large.t) - (small.H - small.t))) / 2
    return e, small, large


def _butt_checks(s: HSSSplice, sec: dict[str, TubeSection], f: HSSForces, method: Method,
                 combo: str) -> list[CheckResult]:
    bp = s.butt
    assert bp is not None
    out = [_weld_line(f"weld_{k}", sec[k], bp.weld_a if k == "a" else bp.weld_b, f,
                      s.finished_ends, method, combo) for k in ("a", "b")]
    e, small, large = _offset(s)
    smax, smin = small.peak_stress(f.N, f.My, f.Mz)
    aligned = e <= (small.t + large.t) / 2
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.5 (plate strip as a cantilever over the offset)"
    q = c.step("q", r"\max|\sigma| t_s", max(abs(smax), abs(smin)) * small.t,
               Kind.FORCE_PER_LENGTH, clause, t_s=(small.t, Kind.THICKNESS))
    c.step("e", "", e, Kind.LENGTH, clause)
    tp, Fy = bp.plate.thickness, bp.plate.Fy
    mn = c.step("m_n", r"F_y t_p^2/4", Fy * tp * tp / 4, Kind.FORCE, clause,
                t_p=(tp, Kind.THICKNESS))
    cap = c.available(mn, PLATE_FLEXURE, Kind.FORCE, clause, "m_n")
    out.append(c.result(f"{PREFIX}.butt_plate_flexure", clause, q * e, cap, Kind.FORCE,
                        applicable=not aligned))
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.2(a)"
    c.step("q", "", q, Kind.FORCE_PER_LENGTH, clause)
    vn = c.step("v_n", "0.60 F_y t_p", 0.6 * Fy * tp, Kind.FORCE_PER_LENGTH, clause)
    cap = c.available(vn, PLATE_SHEAR, Kind.FORCE_PER_LENGTH, clause, "v_n")
    out.append(c.result(f"{PREFIX}.butt_plate_shear", clause, q, cap, Kind.FORCE_PER_LENGTH,
                        applicable=not aligned))
    return out


def _butt_details(s: HSSSplice) -> list[CheckResult]:
    bp = s.butt
    assert bp is not None
    out = []
    for k, tube, weld in (("a", s.tube_a, bp.weld_a), ("b", s.tube_b, bp.weld_b)):
        out += _weld_details(f"weld_{k}", weld, tube_section(tube), bp.plate.thickness)
    clause = "geometry (room for the fillet welds)"
    dirs = [("B", bp.width, [t.d if t.kind is HSSKind.ROUND else t.bf for t in
                             (s.tube_a, s.tube_b)])]
    if s.tube_a.kind is not HSSKind.ROUND:
        dirs.append(("H", bp.depth, [s.tube_a.d, s.tube_b.d]))
    worst: CheckResult | None = None
    for name, have, dims in dirs:
        c = Calc(Method.LRFD)
        need = c.step(f"{name}_{{p,min}}", f"{name} + 2w", max(
            dims[0] + 2 * bp.weld_a.size, dims[1] + 2 * bp.weld_b.size), Kind.LENGTH, clause)
        r = c.result(f"{PREFIX}.butt_plate_size", clause, need, have, Kind.LENGTH)
        if worst is None or r.ratio > worst.ratio:
            worst = r
    assert worst is not None
    out.append(worst)
    return out


# -- through plate --------------------------------------------------------------------------
@dataclass(frozen=True)
class _PlateGroup:
    A: float
    Iy: float
    Iz: float
    Zy: float
    Zz: float
    J: float
    t_max: float


def _rect_props(rects: list[tuple[float, float, float, float]]) -> _PlateGroup:
    """Rectangles (y_c, z_c, width_y, height_z) symmetric about both axes."""
    A = sum(w * h for _, _, w, h in rects)
    Iy = sum(w * h ** 3 / 12 + w * h * z * z for _, z, w, h in rects)
    Iz = sum(h * w ** 3 / 12 + w * h * y * y for y, _, w, h in rects)

    def plastic(c: float, d: float, other: float) -> float:
        lo, hi = c - d / 2, c + d / 2
        if lo >= 0 or hi <= 0:
            return other * d * abs(c)
        return other * (lo * lo + hi * hi) / 2

    Zy = sum(plastic(z, h, w) for _, z, w, h in rects)
    Zz = sum(plastic(y, w, h) for y, _, w, h in rects)
    J = sum(max(w, h) * min(w, h) ** 3 / 3 for _, _, w, h in rects)
    return _PlateGroup(A, Iy, Iz, Zy, Zz, J, max(min(w, h) for *_, w, h in rects))


def _plates(tp: ThroughPlateJoint) -> _PlateGroup:
    t = tp.plate.thickness
    rects = [(0.0, 0.0, tp.width, t)]
    if tp.cross_width > 0:
        half = (tp.cross_width - t) / 2
        rects += [(0.0, (t + half) / 2, t, half), (0.0, -(t + half) / 2, t, half)]
    return _rect_props(rects)


def _weld_lines(s: HSSSplice, tube: HSSShape) -> list[tuple[float, float]]:
    """(y, z) of the fillet lines of the plates on one tube (outer face of the wall)."""
    tp = s.through
    assert tp is not None
    t = tp.plate.thickness
    Yw = tube.bf / 2
    Zw = tube.d / 2
    lines = [(sy * Yw, sz * t / 2) for sy in (1, -1) for sz in (1, -1)]
    if tp.cross_width > 0:
        lines += [(sy * t / 2, sz * Zw) for sy in (1, -1) for sz in (1, -1)]
    return lines


def _shear_lag(s: HSSSplice, sec: TubeSection, c: Calc) -> float:
    tp = s.through
    assert tp is not None
    lw = tp.weld_length
    t = tp.plate.thickness
    if tp.cross_width > 0:
        return c.step("U", "1.0", 1.0, clause=f"{SPEC} Table D3.1 (all walls connected)")
    if sec.round:
        R = sec.B / 2
        th = math.acos(min(1.0, t / (2 * R)))
        th = c.step(r"\theta", r"\arccos\frac{t_p}{2R}", th, clause=f"{SPEC} Table D3.1, case 5")
        xbar = c.step(r"\bar{x}", r"\frac{R\sin\theta}{\theta} - \frac{t_p}{2}",
                      R * math.sin(th) / th - t / 2, Kind.LENGTH, f"{SPEC} Table D3.1, case 5")
        return c.step("U", r"\left[1 + (\bar{x}/l)^{3.2}\right]^{-10}",
                      (1 + (xbar / lw) ** 3.2) ** -10, clause=f"{SPEC} Table D3.1, case 5",
                      l=(lw, Kind.LENGTH))
    # rectangular: centroid of the half section beside the plate (plate along y)
    half = [(z, ds) for _, z, ds in sec.points if z > 0]
    xbar = sum(z * ds for z, ds in half) / sum(ds for _, ds in half) - t / 2
    xbar = c.step(r"\bar{x}", r"\bar{z}_{1/2} - \frac{t_p}{2}", xbar, Kind.LENGTH,
                  f"{SPEC} Table D3.1, case 6")
    return c.step("U", r"1 - \bar{x}/l", max(0.0, 1 - xbar / lw), clause=f"{SPEC} Table D3.1,"
                  " case 6", l=(lw, Kind.LENGTH))


def _through_checks(s: HSSSplice, sec: dict[str, TubeSection], f: HSSForces,
                    method: Method, combo: str) -> list[CheckResult]:
    tp = s.through
    assert tp is not None
    pg = _plates(tp)
    g = tp.gap
    Fy, Fu, t = tp.plate.Fy, tp.plate.Fu, tp.plate.thickness
    out: list[CheckResult] = []
    # plates across the gap
    c = Calc(method, combo)
    clause = f"{SPEC} §J4, §H1.1"
    My = c.step("M_{y,g}", r"|M_y| + |V_z| g/2", abs(f.My) + abs(f.Vz) * g / 2, Kind.MOMENT,
                clause, g=(g, Kind.LENGTH))
    Mz = c.step("M_{z,g}", r"|M_z| + |V_y| g/2", abs(f.Mz) + abs(f.Vy) * g / 2, Kind.MOMENT,
                clause)
    if f.N >= 0:
        Pc = c.available(c.step("P_n", "F_y A_p", Fy * pg.A, Kind.FORCE, f"{SPEC} §J4.1(a)"),
                         Resistance(0.90, 1.67), Kind.FORCE, f"{SPEC} §J4.1", "P_n")
    else:
        r = math.sqrt(min(pg.Iy, pg.Iz) / pg.A)
        kl = c.step(r"\frac{L_c}{r}", r"\frac{0.65 g}{r}", 0.65 * g / r,
                    clause=f"{SPEC} §J4.4; Commentary Table C-A-7.1 (K = 0.65)")
        Pc = elements.compression(pg.A, Fy, kl, 0.0, method, combo).capacity
        c.step(r"\phi P_n", "§J4.4", Pc, Kind.FORCE, f"{SPEC} §J4.4")
    Mcy = c.available(c.step("M_{n,y}", "F_y Z_y", Fy * pg.Zy, Kind.MOMENT, f"{SPEC} §J4.5"),
                      PLATE_FLEXURE, Kind.MOMENT, f"{SPEC} §J4.5", "M_{n,y}")
    Mcz = c.available(c.step("M_{n,z}", "F_y Z_z", Fy * pg.Zz, Kind.MOMENT, f"{SPEC} §J4.5"),
                      PLATE_FLEXURE, Kind.MOMENT, f"{SPEC} §J4.5", "M_{n,z}")
    pr = abs(f.N) / Pc
    mr = My / Mcy + Mz / Mcz
    value = pr + 8 / 9 * mr if pr >= 0.2 else pr / 2 + mr
    value = c.step(r"\eta", r"Eq. H1-1", value, clause=f"{SPEC} Eq. H1-1a/H1-1b")
    out.append(c.result(f"{PREFIX}.through_plate_interaction", clause, value, 1.0,
                        Kind.DIMENSIONLESS))
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.2(a); torsion of open plates (St. Venant)"
    vc = c.available(c.step("V_n", "0.60 F_y A_p", 0.6 * Fy * pg.A, Kind.FORCE, clause),
                     PLATE_SHEAR, Kind.FORCE, clause, "V_n")
    tc = c.available(c.step("T_n", r"0.60 F_y \frac{J}{t_p}", 0.6 * Fy * pg.J / pg.t_max,
                            Kind.MOMENT, clause, J=(pg.J, Kind.MOMENT_OF_INERTIA)),
                     PLATE_SHEAR, Kind.MOMENT, clause, "T_n")
    ratio = c.step(r"\eta", r"\frac{\sqrt{V_y^2 + V_z^2}}{V_c} + \frac{T}{T_c}",
                   math.hypot(f.Vy, f.Vz) / vc + abs(f.T) / tc, clause=clause)
    out.append(c.result(f"{PREFIX}.through_plate_shear", clause, ratio, 1.0,
                        Kind.DIMENSIONLESS))
    # welds, base metals and tube rupture on each side
    for side in ("a", "b"):
        tube = s.tube_a if side == "a" else s.tube_b
        ts = sec[side]
        lines = _weld_lines(s, tube)
        lw = tp.weld_length
        L = lw * len(lines)
        Iyw = sum(lw * z * z for _, z in lines)
        Izw = sum(lw * y * y for y, _ in lines)
        Jw = Iyw + Izw
        arm = g / 2 + lw / 2
        Myw = abs(f.My) + abs(f.Vz) * arm
        Mzw = abs(f.Mz) + abs(f.Vy) * arm
        fl_max = max(abs(f.N) / L + Myw * abs(z) / Iyw + Mzw * abs(y) / Izw for y, z in lines)
        ft_max = max(math.hypot(abs(f.Vy) / L + abs(f.T) * abs(z) / Jw,
                                abs(f.Vz) / L + abs(f.T) * abs(y) / Jw) for y, z in lines)
        c = Calc(method, combo)
        clause = f"{SPEC} §J2.4; {MANUAL} Part 8 (elastic method)"
        c.step("L_w", "n_l l_w", L, Kind.LENGTH, clause, n_l=(len(lines), Kind.DIMENSIONLESS),
               l_w=(lw, Kind.LENGTH))
        fL = c.step("f_L", r"\frac{N}{L_w} + \frac{M_{y,w} z}{I_{w,y}} + \frac{M_{z,w} y}"
                    r"{I_{w,z}}", fl_max, Kind.FORCE_PER_LENGTH, clause,
                    e=(arm, Kind.LENGTH))
        fT = c.step("f_T", r"\frac{V}{L_w} + \frac{T r}{J_w}", ft_max, Kind.FORCE_PER_LENGTH,
                    clause)
        fr = c.step("f_r", r"\sqrt{f_L^2 + f_T^2}", math.hypot(fL, fT), Kind.FORCE_PER_LENGTH,
                    clause)
        w = welds.fillet_weld_per_length(tp.weld_size, tp.FEXX, fr, method, 0.0, combo)
        out.append(_named(w, f"through_plate_weld_{side}", steps=tuple(c.steps) + w.steps,
                          clause=clause))
        # base metal in shear along the weld lines: one line per wall face of the tube,
        # two lines (both faces) per plate edge
        cb = Calc(method, combo)
        clause = f"{SPEC} §J4.2(b); {DG24} §7.2"
        rn = cb.step("r_n", "0.60 F_u t", 0.6 * ts.Fu * ts.t, Kind.FORCE_PER_LENGTH, clause)
        cap = cb.available(rn, RUPTURE, Kind.FORCE_PER_LENGTH, clause, "r_n")
        out.append(cb.result(f"{PREFIX}.tube_{side}_base_metal", clause, fL, cap,
                             Kind.FORCE_PER_LENGTH))
        cb = Calc(method, combo)
        rn = cb.step("r_n", r"0.60 F_u t_p / 2", 0.6 * Fu * t / 2, Kind.FORCE_PER_LENGTH,
                     clause)
        cap = cb.available(rn, RUPTURE, Kind.FORCE_PER_LENGTH, clause, "r_n")
        out.append(cb.result(f"{PREFIX}.through_plate_{side}_base_metal", clause, fL, cap,
                             Kind.FORCE_PER_LENGTH))
        # tube rupture at the end of the slot
        cr = Calc(method, combo)
        clause = f"{SPEC} §D2(b), §D3"
        slots = 4 if tp.cross_width > 0 else 2
        An = cr.step("A_n", r"A_g - n_s (t_p + c) t", ts.A - slots * (t + tp.slot_clearance)
                     * ts.t, Kind.AREA, clause, n_s=(slots, Kind.DIMENSIONLESS))
        U = _shear_lag(s, ts, cr)
        smax, _ = ts.peak_stress(f.N, f.My, f.Mz)
        Peq = cr.step("P_{eq}", r"\sigma_{max} A_g", max(smax, 0.0) * ts.A, Kind.FORCE, clause)
        pn = cr.step("P_n", "F_u U A_n", ts.Fu * U * An, Kind.FORCE, clause)
        cap = cr.available(pn, RUPTURE, Kind.FORCE, clause, "P_n")
        out.append(cr.result(f"{PREFIX}.tube_{side}_net_rupture", clause, Peq, cap, Kind.FORCE,
                             applicable=Peq > 0))
    return out


def _through_details(s: HSSSplice) -> list[CheckResult]:
    tp = s.through
    assert tp is not None
    out = []
    for side, tube in (("a", s.tube_a), ("b", s.tube_b)):
        for r in welds.fillet_size_checks(tp.weld_size, tp.weld_length,
                                          min(tube.t, tp.plate.thickness)):
            if r.id in ("weld.min_size", "weld.min_length"):
                out.append(_named(r, f"through_plate_weld_{side}_{r.id.removeprefix('weld.')}"))
        if tp.cross_width == 0:
            c = Calc(Method.LRFD)
            clause = f"{SPEC} Table D3.1, cases 5 and 6 (l ≥ D or l ≥ H)"
            need = c.step("l_{min}", "D" if tube.kind is HSSKind.ROUND else "H", tube.d,
                          Kind.LENGTH, clause)
            out.append(c.result(f"{PREFIX}.through_plate_weld_length_{side}", clause, need,
                                tp.weld_length, Kind.LENGTH))
    c = Calc(Method.LRFD)
    clause = "geometry (plate across the tube)"
    need = c.step("b_{min}", r"\max(B_a, B_b)", max(s.tube_a.bf, s.tube_b.bf), Kind.LENGTH,
                  clause)
    out.append(c.result(f"{PREFIX}.through_plate_width", clause, need, tp.width, Kind.LENGTH))
    if tp.cross_width > 0:
        c = Calc(Method.LRFD)
        need = c.step("h_{min}", r"\max(H_a, H_b)", max(s.tube_a.d, s.tube_b.d), Kind.LENGTH,
                      clause)
        out.append(c.result(f"{PREFIX}.through_plate_cross_width", clause, need,
                            tp.cross_width, Kind.LENGTH))
    return out


# -- entry points ---------------------------------------------------------------------------
def detailing_checks(s: HSSSplice) -> list[CheckResult]:
    """Load-independent checks: bolt spacing and edges, nut clearance, weld sizes and
    fit."""
    if s.kind.flange:
        return _flange_details(s)
    if s.kind is HSSSpliceKind.GROOVE:
        return _groove_details(s)
    if s.kind is HSSSpliceKind.BUTT_PLATE:
        return _butt_details(s)
    return _through_details(s)


def check_hss_splice(s: HSSSplice, f: HSSForces, method: Method, combo: str = ""
                     ) -> list[CheckResult]:
    """Load-dependent limit states of the splice for one set of forces."""
    sec = _sections(s)
    out = _tube_checks(sec, f, method, combo)
    if s.kind.flange:
        out += _flange_checks(s, sec, f, method, combo)
    elif s.kind is HSSSpliceKind.GROOVE:
        out += _groove_checks(s, sec, f, method, combo)
    elif s.kind is HSSSpliceKind.BUTT_PLATE:
        out += _butt_checks(s, sec, f, method, combo)
    else:
        out += _through_checks(s, sec, f, method, combo)
    return out


def check_hss_splice_envelope(s: HSSSplice, cases: Iterable[tuple[str, HSSForces]],
                              method: Method) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus detailing."""
    best: dict[str, CheckResult] = {}
    for name, f in cases:
        for r in check_hss_splice(s, f, method, name):
            if r.id not in best or (r.applicable and r.ratio > best[r.id].ratio) or (
                    not best[r.id].applicable and r.applicable):
                best[r.id] = r
    return list(best.values()) + detailing_checks(s)
