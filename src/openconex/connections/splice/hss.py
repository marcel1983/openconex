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
* ``side_plates`` (S-1, rectangular): splice plates on the faces ±z and/or ±y lapping
  both tubes, bolted to the walls with through bolts (§J3, one shear plane per face)
  or blind bolts (manufacturer's strength); N, M_y and M_z are shared elastically by
  the plates, V_y goes to the ±z plates, V_z to the ±y plates and T as a Bredt shear
  flow; fillers (§J5.2) make up a change of section.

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

import itertools
import math
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSKind, HSSShape
from openconex.kernel import bolts, elements, stiffener, welds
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
from openconex.kernel.stiffener import DG39, PanelSide, panel_yield_parameter
from openconex.units import Kind, to_internal

from .splice import filler_factor, group_demand
from .welded import min_pjp_throat

__all__ = [
    "BlindBolt",
    "ButtPlateJoint",
    "FlangeJoint",
    "GrooveJoint",
    "HSSForces",
    "HSSSplice",
    "HSSSpliceKind",
    "Rib",
    "SidePlateForce",
    "SidePlateJoint",
    "SidePlates",
    "SplicePlate",
    "SpliceStiffeners",
    "ThroughPlateJoint",
    "TubeWeld",
    "bolt_positions",
    "check_hss_splice",
    "check_hss_splice_envelope",
    "detailing_checks",
    "side_bolt_positions",
    "side_filler",
    "side_plate_forces",
    "stiffener_layout",
]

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
    SIDE_PLATES = "side_plates"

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
class SpliceStiffeners:
    """Stiffeners (ribs) welded to each tube and to its plate, in the plane of the tube
    axis (detailed as the end-plate stiffeners of Design Guide 39).

    Flanges: ``between`` puts one between consecutive bolts of a line (round: between
    consecutive bolts, one every ``every`` gaps); ``walls`` (rectangular) puts them in
    line with the side walls of the tube, at the ends of each bolted face. Butt plate:
    ``count`` per face (rectangular) or in all (round), equally spaced, on the smaller
    tube over the offset. ``height`` is h_st from the tube face (0: the plate outstand,
    up to its edge); ``length`` is L_st along the tube (0: h_st/tan 30°). Welds: fillet
    on each side to the plate and to the tube (0: CJP groove weld)."""

    thickness: float
    Fy: float
    FEXX: float
    plate_weld: float = 0.0
    member_weld: float = 0.0
    height: float = 0.0
    length: float = 0.0
    between: bool = True
    walls: bool = False
    every: int = 1
    count: int = 0


@dataclass(frozen=True)
class Rib:
    """One stiffener: ``side`` "a" or "b"; root (y, z) on the outer face of its tube;
    (uy, uz) the unit direction away from the tube in the cross-section plane (the
    stiffener lies in the plane of the tube axis and that direction); ``height`` h_st
    and ``length`` L_st."""

    side: str
    y: float
    z: float
    uy: float
    uz: float
    height: float
    length: float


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
    stiffeners: SpliceStiffeners | None = None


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
    stiffeners: SpliceStiffeners | None = None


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
class SidePlates:
    """Splice plates on one pair of opposite faces (S-1), one plate per face lapping
    both tubes. ``width`` runs across the face; on each tube there are ``rows`` bolt
    rows along the member at ``spacing`` and ``lines`` bolt lines across the face at
    ``gage``; ``lev_member`` is the tube end to the first row and ``lev_plate`` the last
    row to the plate end."""

    plate: SplicePlate
    width: float
    rows: int
    spacing: float
    lev_member: float
    lev_plate: float
    lines: int = 2
    gage: float = 0.0

    @property
    def length(self) -> float:
        """Plate length without the gap."""
        return 2 * (self.lev_member + (self.rows - 1) * self.spacing + self.lev_plate)


@dataclass(frozen=True)
class BlindBolt:
    """One-sided (blind) bolt with the manufacturer's data: nominal shear strength per
    bolt and shear plane ``shear`` with its φ and Ω, the hole diameter in the plate and
    the tube wall, and the minimum spacing and edge distance (0: those of §J3.3 and
    §J3.4 for the bolt diameter)."""

    shear: float
    hole: float
    name: str = ""
    phi: float = 0.75
    omega: float = 2.00
    min_spacing: float = 0.0
    min_edge: float = 0.0


@dataclass(frozen=True)
class SidePlateJoint:
    """Side splice plates (S-1) on the faces ±z (``plates_z``, across the width B) and/or
    ±y (``plates_y``, across the depth H) of rectangular HSS. Each bolt goes through a
    plate and one tube wall: through bolts (``blind`` None) cross the tube and join the
    plates of opposite faces, each face with its own shear plane, snug-tight; blind
    bolts take the manufacturer's strength. ``gap`` is the clear distance between the
    tube ends; with ``finished_ends`` and no gap, compression goes by bearing. When the
    tubes differ, fillers on the smaller tube make up half the difference (§J5.2)."""

    bolt: BoltSpec
    gap: float = 0.0
    plates_z: SidePlates | None = None
    plates_y: SidePlates | None = None
    blind: BlindBolt | None = None


@dataclass(frozen=True)
class HSSSplice:
    kind: HSSSpliceKind
    tube_a: HSSShape
    tube_b: HSSShape
    flange: FlangeJoint | None = None
    groove: GrooveJoint | None = None
    butt: ButtPlateJoint | None = None
    through: ThroughPlateJoint | None = None
    side: SidePlateJoint | None = None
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
        if k is HSSSpliceKind.SIDE_PLATES:
            sp = self.side
            if sp is None:
                raise ValueError("side plate splice needs side")
            if round_a:
                raise ValueError("side plates are for rectangular HSS")
            pairs = [p for p in (sp.plates_z, sp.plates_y) if p is not None]
            if not pairs:
                raise ValueError("side plate splice needs plates_z and/or plates_y")
            for p in pairs:
                if p.rows < 2 or p.lines < 1:
                    raise ValueError("side plates need at least 2 bolt rows on each tube")
                if p.lines > 1 and p.gage <= 0:
                    raise ValueError("side plates with several bolt lines need gage")
            if sp.gap < 0:
                raise ValueError("gap cannot be negative")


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


# -- stiffeners -----------------------------------------------------------------------------
TAN30 = math.tan(math.radians(30))


def _stiffener_spec(s: HSSSplice) -> SpliceStiffeners | None:
    if s.kind.flange and s.flange is not None:
        return s.flange.stiffeners
    if s.kind is HSSSpliceKind.BUTT_PLATE and s.butt is not None:
        return s.butt.stiffeners
    return None


def _rib(side: str, y: float, z: float, uy: float, uz: float, outstand: float,
         st: SpliceStiffeners) -> Rib:
    h = st.height or outstand
    return Rib(side, y, z, uy, uz, h, st.length or h / TAN30)


def _flange_ribs(s: HSSSplice, side: str) -> list[Rib]:
    fl = s.flange
    assert fl is not None and fl.stiffeners is not None
    st = fl.stiffeners
    tube = s.tube_a if side == "a" else s.tube_b
    out: list[Rib] = []
    if s.kind is HSSSpliceKind.ROUND_FLANGE:
        R, n = tube.d / 2, fl.count
        if st.between:
            for i in range(0, n, max(st.every, 1)):
                th = 2 * math.pi * i / n  # midway between bolts i - 1 and i
                out.append(_rib(side, R * math.cos(th), R * math.sin(th), math.cos(th),
                                math.sin(th), fl.width / 2 - R, st))
        return out
    B, H, t = tube.bf, tube.d, tube.t
    if fl.rows_y:  # bolted faces z = ±H/2, bolts along y
        ys = [(i - (fl.rows_y - 1) / 2) * fl.pitch_y for i in range(fl.rows_y)]
        pos = [(a + b) / 2 for a, b in itertools.pairwise(ys)] if st.between else []
        pos += [-(B - t) / 2, (B - t) / 2] if st.walls else []
        for sign in (1, -1):
            out += [_rib(side, y, sign * H / 2, 0.0, sign, fl.depth / 2 - H / 2, st)
                    for y in pos]
    if fl.rows_z:  # bolted faces y = ±B/2, bolts along z
        zs = [(j - (fl.rows_z - 1) / 2) * fl.pitch_z for j in range(fl.rows_z)]
        pos = [(a + b) / 2 for a, b in itertools.pairwise(zs)] if st.between else []
        pos += [-(H - t) / 2, (H - t) / 2] if st.walls else []
        for sign in (1, -1):
            out += [_rib(side, sign * B / 2, z, sign, 0.0, fl.width / 2 - B / 2, st)
                    for z in pos]
    return out


def _butt_ribs(s: HSSSplice) -> list[Rib]:
    bp = s.butt
    assert bp is not None and bp.stiffeners is not None
    st = bp.stiffeners
    sa, sb = tube_section(s.tube_a), tube_section(s.tube_b)
    side = "a" if sa.B * sa.H <= sb.B * sb.H else "b"  # the smaller tube, as in _offset
    tube = s.tube_a if side == "a" else s.tube_b
    other = s.tube_b if side == "a" else s.tube_a
    k = max(st.count, 1)
    out: list[Rib] = []
    if tube.kind is HSSKind.ROUND:
        R = tube.d / 2
        for i in range(k):
            th = 2 * math.pi * i / k
            out.append(_rib(side, R * math.cos(th), R * math.sin(th), math.cos(th),
                            math.sin(th), (other.d - tube.d) / 2, st))
        return out
    B, H = tube.bf, tube.d
    for sign in (1, -1):
        out += [_rib(side, -B / 2 + (j + 0.5) * B / k, sign * H / 2, 0.0, sign,
                     (other.d - tube.d) / 2, st) for j in range(k)]
        out += [_rib(side, sign * B / 2, -H / 2 + (j + 0.5) * H / k, sign, 0.0,
                     (other.bf - tube.bf) / 2, st) for j in range(k)]
    return out


def stiffener_layout(s: HSSSplice) -> list[Rib]:
    """The stiffeners of the splice (empty without them): on both tubes of a flange
    splice, on the smaller tube of a butt plate."""
    if _stiffener_spec(s) is None:
        return []
    if s.kind.flange:
        return _flange_ribs(s, "a") + _flange_ribs(s, "b")
    return _butt_ribs(s)


@dataclass(frozen=True)
class _Panel:
    b: float
    h: float
    left: PanelSide
    right: PanelSide


def _panels(s: HSSSplice, side: str) -> list[_Panel]:
    """The plate around each bolt of one flange, in the order of bolt_positions."""
    fl = s.flange
    assert fl is not None and fl.stiffeners is not None
    tube = s.tube_a if side == "a" else s.tube_b
    ts, db = fl.stiffeners.thickness, fl.bolt.diameter
    ribs = [r for r in _flange_ribs(s, side)]
    lines = _bolt_lines(s)
    n = len(lines)
    out: list[_Panel] = []
    if s.kind is HSSSpliceKind.ROUND_FLANGE:
        rb = s.tube_a.d / 2 + fl.b
        b = rb - tube.d / 2
        h = fl.width / 2 - tube.d / 2
        angles = [math.atan2(r.z, r.y) for r in ribs if r.height >= b + db / 2]
        half = math.pi * rb / n
        for y, z, _ in lines:
            phi = math.atan2(z, y)
            ccw = [(a - phi) % (2 * math.pi) for a in angles]
            cw = [(phi - a) % (2 * math.pi) for a in angles]
            sides = []
            for gaps in (cw, ccw):
                g = min(gaps, default=math.inf) * rb
                sides.append(PanelSide(g - ts / 2, True) if g <= 2 * half + 1e-6
                             else PanelSide(half, False))
            out.append(_Panel(b, h, sides[0], sides[1]))
        return out
    two = s.kind is HSSSpliceKind.FLANGE_TWO_SIDES
    p_trib = 2 * (tube.bf + tube.d + math.pi * fl.b) / n
    for y, z, line in lines:
        if line == "y":
            along, across, face = y, z, [r.y for r in ribs if r.uz * z > 0]
            b = abs(z) - tube.d / 2
            h = fl.depth / 2 - tube.d / 2
            pitch, edge = fl.pitch_y, fl.width / 2
            others = [yy for yy, zz, ln in lines if ln == "y" and zz * z > 0 and yy != y]
        else:
            along, across, face = z, y, [r.z for r in ribs if r.uy * y > 0]
            b = abs(y) - tube.bf / 2
            h = fl.width / 2 - tube.bf / 2
            pitch, edge = fl.pitch_z, fl.depth / 2
            others = [zz for yy, zz, ln in lines if ln == "z" and yy * y > 0 and zz != z]
        del across, pitch
        sides = []
        for sgn in (-1, 1):
            rib = [abs(p - along) for p in face if (p - along) * sgn > 0]
            nxt = [abs(o - along) for o in others if (o - along) * sgn > 0]
            if rib and (not nxt or min(rib) < min(nxt)):
                sides.append(PanelSide(min(rib) - ts / 2, True))
            elif nxt:
                sides.append(PanelSide(min(nxt) / 2, False))
            else:
                sides.append(PanelSide(edge - abs(along) if two else p_trib / 2, False))
        out.append(_Panel(b, h, sides[0], sides[1]))
    return out


def _stiffened_flange(s: HSSSplice, d: _BoltDemand, method: Method, combo: str
                      ) -> list[CheckResult]:
    """Bolt tension and plate yielding of a stiffened flange: the tee stub of Manual
    Part 9 with the effective p/b' replaced by the yield-line parameter Y of the panel
    of each bolt (program interpretation): t_c = √(4 T_c/(φ F_u Y)), Q = min(1, (t/t_c)²)
    (α' = 0: no benefit of the prying lever), available tension Q T_c."""
    fl = s.flange
    assert fl is not None
    Tc = bolts.bolt_tension_shear(fl.bolt, 0.0, d.v_max, method, combo=combo).capacity
    db = fl.bolt.diameter
    clause = (f"{MANUAL} Part 9, Eq. 9-30 with the yield-line parameter Y of the stiffened "
              f"panel (program interpretation); {DG39} §3.4")
    out: list[CheckResult] = []
    for side in ("a", "b"):
        plate = fl.plate_a if side == "a" else fl.plate_b
        t, F = plate.thickness, plate.Fu
        best: tuple[float, CheckResult] | None = None
        for Ti, pn in zip(d.tensions, _panels(s, side), strict=True):
            c = Calc(method, combo)
            c.steps.extend(d.steps)
            bp = c.step("b'", r"b - \frac{d_b}{2}", pn.b - db / 2, Kind.LENGTH,
                        f"{MANUAL} Part 9, Eq. 9-24", b=(pn.b, Kind.LENGTH),
                        d_b=(db, Kind.LENGTH))
            c.step("h", "", pn.h, Kind.LENGTH, clause)
            c.step("c_1", "rib" if pn.left.rib else "-", pn.left.distance, Kind.LENGTH, clause)
            c.step("c_2", "rib" if pn.right.rib else "-", pn.right.distance, Kind.LENGTH,
                   clause)
            Y, mech = panel_yield_parameter(bp, pn.h, pn.left, pn.right)
            Y = c.step("Y", mech, Y, clause=clause)
            c.step("T_c", r"\phi F'_{nt} A_b", Tc, Kind.FORCE, f"{SPEC} §J3.7, §J3.8")
            if method is Method.LRFD:
                tc = c.step("t_c", r"\sqrt{\frac{4 T_c}{\phi_b F_u Y}}",
                            math.sqrt(4 * Tc / (PLATE_FLEXURE.phi * F * Y)), Kind.THICKNESS, clause,
                            F_u=(F, Kind.STRESS))
            else:
                tc = c.step("t_c", r"\sqrt{\frac{\Omega_b 4 T_c}{F_u Y}}",
                            math.sqrt(PLATE_FLEXURE.omega * 4 * Tc / (F * Y)),
                            Kind.THICKNESS, clause, F_u=(F, Kind.STRESS))
            q = c.step("Q", r"\min\left[1, (t/t_c)^2\right]", min(1.0, (t / tc) ** 2),
                       clause=clause, t=(t, Kind.THICKNESS))
            cap = c.step("T_{avail}", "Q T_c", q * Tc, Kind.FORCE, clause)
            r = c.result(f"{PREFIX}.stiffened_panel_{side}", clause, max(Ti, 0.0), cap,
                         Kind.FORCE)
            if best is None or r.ratio > best[0]:
                best = (r.ratio, r)
        assert best is not None
        out.append(best[1])
    return out


def _rib_checks(s: HSSSplice, sec: dict[str, TubeSection], method: Method, combo: str
                ) -> list[CheckResult]:
    """Thickness, slenderness, length and welds of the stiffeners of each tube and the
    shear of the tube wall beside them (they develop the stiffener: no force needed)."""
    st = _stiffener_spec(s)
    if st is None:
        return []
    out: list[CheckResult] = []
    for side in ("a", "b"):
        ribs = [r for r in stiffener_layout(s) if r.side == side]
        if not ribs:
            continue
        tube = sec[side]
        hst = max(r.height for r in ribs)
        Lst = min(r.length for r in ribs)
        ts = st.thickness
        for check, key in (
                (stiffener.stiffener_thickness(ts, st.Fy, tube.t, tube.Fy, method, combo, "t"),
                 "thickness"),
                (stiffener.stiffener_slenderness(hst, ts, st.Fy, method, combo), "slenderness"),
                (stiffener.stiffener_length(hst, Lst, method, combo), "length"),
                (stiffener.wall_shear(ts, st.Fy, tube.t, tube.Fy, method, combo),
                 "wall_shear")):
            out.append(_named(check, f"stiffener_{key}_{side}"))
        if st.plate_weld > 0:
            out.append(_named(stiffener.stiffener_weld_to_plate(
                ts, st.Fy, st.plate_weld, st.FEXX, method, combo), f"stiffener_weld_plate_{side}"))
        if st.member_weld > 0:
            out.append(_named(stiffener.stiffener_weld_to_member(
                ts, st.Fy, st.member_weld, st.FEXX, method, combo),
                f"stiffener_weld_member_{side}"))
    return out


def _rib_details(s: HSSSplice) -> list[CheckResult]:
    """Room for the nut between a stiffener and the bolt beside it (flanges)."""
    fl = s.flange
    if fl is None or fl.stiffeners is None:
        return []
    st = fl.stiffeners
    nut = (1.5 * fl.bolt.diameter + INCH / 8) * 2 / math.sqrt(3)
    out: list[CheckResult] = []
    for side in ("a", "b"):
        gaps = [p.distance for pn in _panels(s, side) for p in (pn.left, pn.right) if p.rib]
        if not gaps:
            continue
        c = Calc(Method.LRFD)
        clause = f"{MANUAL} Table 7-15; ASME B18.2.6 (heavy hex nut)"
        need = c.step("c_{min}", r"w + \frac{W_{nut}}{\sqrt{3}}", st.member_weld + nut / 2,
                      Kind.LENGTH, clause, w=(st.plate_weld, Kind.THICKNESS))
        out.append(c.result(f"{PREFIX}.stiffener_nut_clearance_{side}", clause, need,
                            min(gaps), Kind.LENGTH))
    return out


def _ribbed_strip(e: float, s: float) -> tuple[float, float]:
    """Butt plate between stiffeners at clear spacing ``s``, loaded along the smaller
    tube wall at ``e`` from the larger one and fixed along the larger wall and the
    stiffeners: q_n = m_n [(s + 2x)/e + 4e/x]/(s - x), lowest over 0 < x ≤ s/2 (yield
    lines from the corners at the larger wall to the wall line). Returns (e q_n/m_n, x)."""
    best = (math.inf, 0.0)
    for i in range(1, 201):
        x = s / 2 * i / 200
        best = min(best, (e * ((s + 2 * x) / e + 4 * e / x) / (s - x), x))
    # never below the plain cantilever (the mechanism without stiffeners)
    return max(best[0], 1.0), best[1]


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
    if fl.stiffeners is not None:
        out += _stiffened_flange(s, d, method, combo)
        out += _rib_checks(s, sec, method, combo)
    elif s.kind is HSSSpliceKind.ROUND_FLANGE:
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
    if bp.stiffeners is not None and not aligned:
        clear = _rib_spacing(s)
        k, x = _ribbed_strip(e, clear)
        clause = (f"{SPEC} §J4.5 (plate between stiffeners, yield lines; program "
                  "interpretation)")
        c.step("s", "", clear, Kind.LENGTH, clause)
        c.step("x", "", x, Kind.LENGTH, clause)
        mn = c.step(r"m_n \psi", r"m_n e\,\frac{(s + 2x)/e + 4e/x}{s - x}", mn * k,
                    Kind.FORCE, clause)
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
    if not aligned:
        out += _rib_checks(s, sec, method, combo)
    return out


def _rib_spacing(s: HSSSplice) -> float:
    """Clear distance between neighbouring stiffeners of a butt plate along the wall."""
    ribs = _butt_ribs(s)
    bp = s.butt
    assert bp is not None and bp.stiffeners is not None
    ts, k = bp.stiffeners.thickness, max(bp.stiffeners.count, 1)
    tube = s.tube_a if ribs[0].side == "a" else s.tube_b
    if tube.kind is HSSKind.ROUND:
        return math.pi * tube.d / k - ts
    return min(tube.bf, tube.d) / k - ts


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


# -- side plates (S-1) ----------------------------------------------------------------------
_PAIRS = ("z", "y")


def _side_pairs(s: HSSSplice) -> list[tuple[str, SidePlates]]:
    sp = s.side
    assert sp is not None
    return [(p, pl) for p, pl in (("z", sp.plates_z), ("y", sp.plates_y)) if pl is not None]


def _outer(s: HSSSplice) -> tuple[float, float]:
    """Outside width (y) and depth (z) of the larger tube: the plates sit on it."""
    return max(s.tube_a.bf, s.tube_b.bf), max(s.tube_a.d, s.tube_b.d)


def _face(tube: HSSShape, pair: str) -> float:
    """Outside width of the faces of ``pair`` (z faces span B, y faces span H)."""
    return tube.bf if pair == "z" else tube.d


def side_filler(s: HSSSplice, pair: str, side: str) -> float:
    """Filler thickness between the plates of ``pair`` and the faces of tube ``side``."""
    B, H = _outer(s)
    tube = s.tube_a if side == "a" else s.tube_b
    return (H - tube.d) / 2 if pair == "z" else (B - tube.bf) / 2


def _side_hole(s: HSSSplice) -> float:
    """Hole diameter: the blind bolt's (manufacturer) or Table J3.3."""
    sp = s.side
    assert sp is not None
    if sp.blind is not None:
        return sp.blind.hole
    return sp.bolt.hole_dimensions[0]


def _side_lc(s: HSSSplice, distance: float, to_edge: bool) -> float:
    h = _side_hole(s)
    return distance - (h / 2 if to_edge else h)


def side_bolt_positions(s: HSSSplice, pair: str) -> list[tuple[float, float]]:
    """Bolts of one plate of ``pair`` on tube b (x > 0 from the joint centerline; tube a
    is the mirror image), (x, u) with u across the face (y for the z faces, z for the y
    faces)."""
    sp = s.side
    assert sp is not None
    pl = sp.plates_z if pair == "z" else sp.plates_y
    assert pl is not None
    u0 = -(pl.lines - 1) * pl.gage / 2
    return [(sp.gap / 2 + pl.lev_member + j * pl.spacing, u0 + i * pl.gage)
            for j in range(pl.rows) for i in range(pl.lines)]


def _side_group(s: HSSSplice) -> tuple[_PlateGroup, dict[str, float]]:
    """Section of the plates and the distance of each pair's plate centroid to the axis."""
    B, H = _outer(s)
    rects: list[tuple[float, float, float, float]] = []
    arm: dict[str, float] = {}
    for p, pl in _side_pairs(s):
        t = pl.plate.thickness
        if p == "z":
            arm[p] = H / 2 + t / 2
            rects += [(0.0, sg * arm[p], pl.width, t) for sg in (1, -1)]
        else:
            arm[p] = B / 2 + t / 2
            rects += [(sg * arm[p], 0.0, t, pl.width) for sg in (1, -1)]
    return _rect_props(rects), arm


@dataclass(frozen=True)
class SidePlateForce:
    """Forces on one splice plate at the joint centerline: ``P`` along the member
    (tension positive), ``V`` in its plane across the member and ``M`` the in-plane
    moment (about the face normal)."""

    pair: str
    sign: int
    P: float
    V: float
    M: float


def side_plate_forces(s: HSSSplice, f: HSSForces) -> list[SidePlateForce]:
    """Elastic share of N, M_y, M_z over the plates, V_y to the z plates, V_z to the y
    plates and the torsion as a Bredt shear flow (or a couple of one pair)."""
    sp = s.side
    assert sp is not None
    pg, arm = _side_group(s)
    bearing = s.finished_ends and sp.gap == 0
    N = max(f.N, 0.0) if bearing else f.N
    both = len(arm) == 2
    out = []
    for p, pl in _side_pairs(s):
        t, w = pl.plate.thickness, pl.width
        Ai = w * t
        own = t * w ** 3 / 12
        if p == "z":
            hm = 2 * arm["z"]
            VT = f.T / (2 * hm) if both else f.T / hm
            for sg in (1, -1):
                P = N * Ai / pg.A + f.My * sg * arm[p] * Ai / pg.Iy
                out.append(SidePlateForce(p, sg, max(P, 0.0) if bearing else P,
                                          f.Vy / 2 - sg * VT, f.Mz * own / pg.Iz))
        else:
            bm = 2 * arm["y"]
            VT = f.T / (2 * bm) if both else f.T / bm
            for sg in (1, -1):
                P = N * Ai / pg.A + f.Mz * sg * arm[p] * Ai / pg.Iz
                out.append(SidePlateForce(p, sg, max(P, 0.0) if bearing else P,
                                          f.Vz / 2 + sg * VT, f.My * own / pg.Iy))
    return out


def _side_bolt_shear(s: HSSSplice, method: Method, c: Calc) -> float:
    sp = s.side
    assert sp is not None
    if sp.blind is not None:
        bb = sp.blind
        clause = f"manufacturer data ({bb.name})" if bb.name else "manufacturer data"
        rn = c.step("r_{n,v}", r"R_{n,v}\ \text{(blind bolt)}", bb.shear, Kind.FORCE, clause)
        return c.available(rn, Resistance(bb.phi, bb.omega), Kind.FORCE, clause, "r_{n,v}")
    return c.step("r_{n,v}", "F_{nv} A_b", bolts.bolt_shear(sp.bolt, 0.0, method, 1).capacity,
                  Kind.FORCE, f"{SPEC} §J3.7, Eq. J3-1 (one shear plane per face)")


def _bear_lc(bolt: BoltSpec, t: float, Fu: float, lcs: list[float], method: Method,
             deform: bool) -> float:
    rn = bolts.bolt_bearing(bolt, t, Fu, 0.0, method, deform).capacity
    for lc in lcs:
        rn = min(rn, bolts.bolt_tearout(bolt, t, Fu, max(lc, 0.0), 0.0, method,
                                        deform).capacity)
    return rn


def _side_bolts(s: HSSSplice, sec: dict[str, TubeSection], forces: list[SidePlateForce],
                method: Method, combo: str) -> list[CheckResult]:
    sp = s.side
    assert sp is not None
    out = []
    deform = s.deformation_considered
    for p, pl in _side_pairs(s):
        pts = side_bolt_positions(s, p)
        n = len(pts)
        xc = sum(x for x, _ in pts) / n
        inner = _side_lc(s, pl.spacing, False)
        plate_edge = _side_lc(s, pl.lev_plate, True)
        member_edge = _side_lc(s, pl.lev_member, True)
        across = _side_lc(s, sp.gap + 2 * pl.lev_member, False)
        for side in ("a", "b"):
            ts = sec[side]
            tf = side_filler(s, p, side)
            factor = filler_factor(tf, False)
            best: CheckResult | None = None
            for pf in (x for x in forces if x.pair == p):
                c = Calc(method, combo)
                clause = f"{SPEC} §J3.7, §J3.11; {MANUAL} Part 7 (elastic method)"
                shear = _side_bolt_shear(s, method, c) * factor
                if factor < 1:
                    c.step(r"\text{filler}", r"1 - 0.4(t_f - 0.25) \ge 0.85", factor,
                           clause=f"{SPEC} §J5.2", t_f=(tf, Kind.THICKNESS))
                tension = pf.P >= 0
                more = [inner] if pl.rows > 1 else []
                plate_rn = c.step(
                    "r_{n,p}", r"\min(2.4 d t_p F_u, 1.2 l_c t_p F_u)",
                    _bear_lc(sp.bolt, pl.plate.thickness, pl.plate.Fu,
                             ([plate_edge] if tension else [across]) + more, method, deform),
                    Kind.FORCE, f"{SPEC} §J3.11", t_p=(pl.plate.thickness, Kind.THICKNESS))
                wall_rn = c.step(
                    "r_{n,w}", r"\min(2.4 d t F_u, 1.2 l_c t F_u)",
                    _bear_lc(sp.bolt, ts.t, ts.Fu, ([member_edge] if tension else []) + more,
                             method, deform),
                    Kind.FORCE, f"{SPEC} §J3.11 (tube wall)", t=(ts.t, Kind.THICKNESS))
                rn = c.step("r_n", r"\min(r_{n,v}, r_{n,p}, r_{n,w})",
                            min(shear, plate_rn, wall_rn), Kind.FORCE, clause)
                c.step("P_p", "", pf.P, Kind.FORCE, clause)
                c.step("V_p", "", pf.V, Kind.FORCE, clause)
                Mg = c.step("M_g", r"M_p + V_p \bar{x}", pf.M + pf.V * xc, Kind.MOMENT, clause,
                            x=(xc, Kind.LENGTH))
                fmax = c.step("f_{max}", r"\max_i |f_i|", group_demand(pts, pf.P, pf.V, Mg) / n,
                              Kind.FORCE, clause, n=(n, Kind.DIMENSIONLESS))
                r = c.result(f"{PREFIX}.side_bolts_{p}_{side}", clause, fmax, rn, Kind.FORCE)
                if best is None or r.ratio > best.ratio:
                    best = r
            assert best is not None
            out.append(best)
    return out


def _side_block(L: int, g: float, leh: float, length: float, rows: int, h: float, t: float,
                plate: bool) -> list[tuple[float, float, float, float]]:
    """(Agv, Anv, Ant, Ubs) of the block shear patterns along the force."""
    agv1 = length * t
    anv1 = agv1 - (rows - 0.5) * h * t
    pats = []
    if L > 1:
        pats.append((2 * agv1, 2 * anv1, (L - 1) * (g - h) * t, 1.0))
    if plate:
        pats.append((2 * agv1, 2 * anv1, 2 * (leh - 0.5 * h) * t, 1.0))
        pats.append((agv1, anv1, ((L - 1) * g + leh - (L - 0.5) * h) * t, 1.0))
    return pats


def _side_plate_checks(s: HSSSplice, forces: list[SidePlateForce], method: Method,
                       combo: str) -> list[CheckResult]:
    sp = s.side
    assert sp is not None
    bearing = s.finished_ends and sp.gap == 0
    out: list[CheckResult] = []
    h = _side_hole(s)
    hn = h + elements.HOLE_ALLOWANCE
    for p, pl in _side_pairs(s):
        t, w, Fy, Fu = pl.plate.thickness, pl.width, pl.plate.Fy, pl.plate.Fu
        e = sp.gap / 2 + pl.lev_member
        Ag = w * t
        An = (w - pl.lines * hn) * t
        Ae = elements.effective_net_area(An, Ag=Ag, bolted_splice_plate=True)
        mine = [x for x in forces if x.pair == p]
        worst_t = worst_c = None
        for pf in mine:
            Mr = abs(pf.M) + abs(pf.V) * e
            peak = 6 * Mr / w
            if worst_t is None or pf.P + peak > worst_t[0]:
                worst_t = (pf.P + peak, pf, Mr)
            if worst_c is None or -pf.P + peak > worst_c[0]:
                worst_c = (-pf.P + peak, pf, Mr)
        assert worst_t is not None and worst_c is not None
        c = Calc(method, combo)
        clause = f"{SPEC} §J4.1"
        T = c.step("T_{eq}", r"P + \frac{6 (|M_p| + |V_p| e)}{b_p}", worst_t[0], Kind.FORCE,
                   clause, P=(worst_t[1].P, Kind.FORCE), M_p=(worst_t[1].M, Kind.MOMENT),
                   V_p=(worst_t[1].V, Kind.FORCE), e=(e, Kind.LENGTH), b_p=(w, Kind.LENGTH))
        ty = elements.tension_yielding(Ag, Fy, max(T, 0.0), method, combo)
        tr = elements.tension_rupture(Ae, Fu, max(T, 0.0), method, combo)
        out.append(_named(ty, f"side_plate_{p}_tension_yielding", applicable=T > 0,
                          steps=tuple(c.steps) + ty.steps))
        out.append(_named(tr, f"side_plate_{p}_tension_rupture", applicable=T > 0,
                          steps=tuple(c.steps) + tr.steps))
        # compression across the gap
        c = Calc(method, combo)
        clause = f"{SPEC} §J4.4; Commentary Table C-A-7.1 (K = 0.65)"
        C = c.step("C_{eq}", r"|P| + \frac{6 (|M_p| + |V_p| e)}{b_p}", worst_c[0], Kind.FORCE,
                   clause)
        L = c.step("L", "g_{ap} + 2 l_{e,m}", sp.gap + 2 * pl.lev_member, Kind.LENGTH, clause)
        r = c.step("r", r"t_p/\sqrt{12}", t / math.sqrt(12), Kind.LENGTH, clause)
        kl = c.step(r"\frac{L_c}{r}", r"\frac{0.65 L}{r}", 0.65 * L / r, clause=clause)
        cc = elements.compression(Ag, Fy, kl, max(C, 0.0), method, combo)
        out.append(_named(cc, f"side_plate_{p}_compression", clause=clause,
                          steps=tuple(c.steps) + cc.steps,
                          applicable=C > 0 and not bearing and worst_c[1].P < 0))
        # in-plane shear
        V = max(abs(x.V) for x in mine)
        out.append(_named(elements.shear_yielding(Ag, Fy, V, method, combo),
                          f"side_plate_{p}_shear_yielding", applicable=V > 0))
        out.append(_named(elements.shear_rupture(An, Fu, V, method, combo),
                          f"side_plate_{p}_shear_rupture", applicable=V > 0))
        # block shear of the plate, force along the member
        Pt = max(max(x.P for x in mine), 0.0)
        leh = (w - (pl.lines - 1) * pl.gage) / 2
        length = (pl.rows - 1) * pl.spacing + pl.lev_plate
        pats = [elements.block_shear(agv, anv, ant, Fy, Fu, Pt, method, ubs, combo)
                for agv, anv, ant, ubs in _side_block(pl.lines, pl.gage, leh, length, pl.rows,
                                                      hn, t, True)]
        out.append(_named(min(pats, key=lambda r: r.capacity), f"side_plate_{p}_block_shear",
                          applicable=Pt > 0))
    return out


def _side_tube_checks(s: HSSSplice, sec: dict[str, TubeSection], f: HSSForces,
                      forces: list[SidePlateForce], method: Method, combo: str
                      ) -> list[CheckResult]:
    sp = s.side
    assert sp is not None
    out: list[CheckResult] = []
    hn = _side_hole(s) + elements.HOLE_ALLOWANCE
    pairs = _side_pairs(s)
    for side in ("a", "b"):
        ts = sec[side]
        tube = s.tube_a if side == "a" else s.tube_b
        # block shear of the wall between the outer bolt lines
        for p, pl in pairs:
            Pt = max(max(x.P for x in forces if x.pair == p), 0.0)
            length = (pl.rows - 1) * pl.spacing + pl.lev_member
            pats = _side_block(pl.lines, pl.gage, 0.0, length, pl.rows, hn, ts.t, False)
            if pats:
                agv, anv, ant, ubs = pats[0]
                r = elements.block_shear(agv, anv, ant, ts.Fy, ts.Fu, Pt, method, ubs, combo)
                out.append(_named(r, f"side_wall_{p}_{side}_block_shear", applicable=Pt > 0))
        # net section of the tube at the first row of holes
        c = Calc(method, combo)
        clause = f"{SPEC} §D2(b), §D3"
        rows = [(p, pl, {round(x, 3) for x, _ in side_bolt_positions(s, p)}) for p, pl in pairs]
        holes = 0
        for p, pl, xs in rows:
            n_here = 2 * pl.lines
            for q, ql, ys in rows:
                if q != p and any(abs(a - b) < hn for a in xs for b in ys):
                    n_here += 2 * ql.lines
            holes = max(holes, n_here)
        An = c.step("A_n", r"A_g - n_h (d_h + 1/16) t", ts.A - holes * hn * ts.t, Kind.AREA,
                    clause, n_h=(holes, Kind.DIMENSIONLESS))
        if len(pairs) == 2:
            U = c.step("U", "1.0", 1.0, clause=f"{SPEC} Table D3.1 (all walls connected)")
        else:
            p, pl = pairs[0]
            if p == "z":
                half = [(z, ds) for _, z, ds in ts.points if z > 0]
                edge = tube.d / 2
            else:
                half = [(y, ds) for y, _, ds in ts.points if y > 0]
                edge = tube.bf / 2
            xbar = c.step(r"\bar{x}", r"c_{face} - \bar{c}_{1/2}",
                          edge - sum(a * ds for a, ds in half) / sum(ds for _, ds in half),
                          Kind.LENGTH, f"{SPEC} Table D3.1, case 2")
            lconn = (pl.rows - 1) * pl.spacing
            U = c.step("U", r"1 - \bar{x}/l", max(0.0, 1 - xbar / lconn) if lconn > 0 else 0.0,
                       clause=f"{SPEC} Table D3.1, case 2", l=(lconn, Kind.LENGTH))
        smax, _ = ts.peak_stress(f.N, f.My, f.Mz)
        Peq = c.step("P_{eq}", r"\sigma_{max} A_g", max(smax, 0.0) * ts.A, Kind.FORCE, clause)
        pn = c.step("P_n", "F_u U A_n", ts.Fu * U * An, Kind.FORCE, clause)
        cap = c.available(pn, RUPTURE, Kind.FORCE, clause, "P_n")
        out.append(c.result(f"{PREFIX}.side_tube_{side}_net_rupture", clause, Peq, cap,
                            Kind.FORCE, applicable=Peq > 0))
    # shear without a load path
    have = {p for p, _ in pairs}
    c = Calc(method, combo)
    clause = "load path (V_y needs the z plates, V_z the y plates)"
    missing = (abs(f.Vy) if "z" not in have else 0.0) + (abs(f.Vz) if "y" not in have else 0.0)
    c.step("V_{np}", r"|V|\ \text{without plates in its plane}", missing, Kind.FORCE, clause)
    out.append(c.result(f"{PREFIX}.side_shear_path", clause, missing, 0.0, Kind.FORCE,
                        applicable=missing > 0))
    return out


def _side_checks(s: HSSSplice, sec: dict[str, TubeSection], f: HSSForces, method: Method,
                 combo: str) -> list[CheckResult]:
    forces = side_plate_forces(s, f)
    return (_side_bolts(s, sec, forces, method, combo)
            + _side_plate_checks(s, forces, method, combo)
            + _side_tube_checks(s, sec, f, forces, method, combo))


def _side_details(s: HSSSplice) -> list[CheckResult]:
    sp = s.side
    assert sp is not None
    out: list[CheckResult] = []
    b = sp.bolt
    bb = sp.blind
    h = _side_hole(s)
    pairs = _side_pairs(s)
    for p, pl in pairs:
        t = pl.plate.thickness
        t_min = min(t, s.tube_a.t, s.tube_b.t)
        spacings = ([pl.spacing] if pl.rows > 1 else []) + ([pl.gage] if pl.lines > 1 else [])
        leh = (pl.width - (pl.lines - 1) * pl.gage) / 2
        edges = [pl.lev_plate, pl.lev_member, leh]
        if bb is not None and (bb.min_spacing > 0 or bb.min_edge > 0):
            clause = f"manufacturer data ({bb.name})" if bb.name else "manufacturer data"
            if spacings and bb.min_spacing > 0:
                c = Calc(Method.LRFD)
                need = c.step("s_{min}", r"\text{manufacturer}", bb.min_spacing, Kind.LENGTH,
                              clause)
                out.append(c.result(f"{PREFIX}.side_bolts_{p}_min_spacing", clause, need,
                                    min(spacings), Kind.LENGTH))
            if bb.min_edge > 0:
                c = Calc(Method.LRFD)
                need = c.step("l_{e,min}", r"\text{manufacturer}", bb.min_edge, Kind.LENGTH,
                              clause)
                out.append(c.result(f"{PREFIX}.side_bolts_{p}_min_edge", clause, need,
                                    min(edges), Kind.LENGTH))
            hi = bolts.bolt_spacing_checks(b, max(spacings) if spacings else None, max(edges),
                                           t_min)
            keep = ("bolt.max_spacing", "bolt.max_edge")
        else:
            lo = bolts.bolt_spacing_checks(b, min(spacings) if spacings else None, min(edges),
                                           t_min)
            out += [_named(r, f"side_bolts_{p}_{r.id.removeprefix('bolt.')}") for r in lo
                    if r.id in ("bolt.min_spacing", "bolt.min_edge")]
            hi = bolts.bolt_spacing_checks(b, max(spacings) if spacings else None, max(edges),
                                           t_min)
            keep = ("bolt.max_spacing", "bolt.max_edge")
        out += [_named(r, f"side_bolts_{p}_{r.id.removeprefix('bolt.')}") for r in hi
                if r.id in keep]
        # bolt lines on the flat of the faces of the smaller tube
        c = Calc(Method.LRFD)
        clause = f"{SPEC} §B4.1b(d) (flat width B - 3t)"
        need = c.step("b_{b}", r"(n_l - 1) g + d_h", (pl.lines - 1) * pl.gage + h, Kind.LENGTH,
                      clause)
        flat = c.step("b_{flat}", r"\min(B - 3t)",
                      min(_face(tb, p) - 3 * tb.t for tb in (s.tube_a, s.tube_b)), Kind.LENGTH,
                      clause)
        out.append(c.result(f"{PREFIX}.side_bolts_{p}_on_flat", clause, need, flat,
                            Kind.LENGTH))
        # fillers
        for side in ("a", "b"):
            tf = side_filler(s, p, side)
            c = Calc(Method.LRFD)
            clause = f"{SPEC} §J5.2 (undeveloped fillers)"
            limit = c.step("t_{f,max}", "3/4 in.", 0.75 * INCH, Kind.LENGTH, clause)
            out.append(c.result(f"{PREFIX}.side_filler_{p}_{side}", clause, tf, limit,
                                Kind.LENGTH, applicable=tf > 0.25 * INCH))
    if len(pairs) == 2:
        B, H = _outer(s)
        for p, pl in pairs:
            c = Calc(Method.LRFD)
            clause = "geometry (plates of both pairs do not overlap at the corners)"
            room = c.step("b_{max}", "B" if p == "z" else "H", B if p == "z" else H,
                          Kind.LENGTH, clause)
            out.append(c.result(f"{PREFIX}.side_plate_{p}_width", clause, pl.width, room,
                                Kind.LENGTH))
        if bb is None:
            # through bolts of the two pairs cross the tube at different sections
            c = Calc(Method.LRFD)
            clause = "geometry (through bolts of both pairs must not cross)"
            xz = [x for x, _ in side_bolt_positions(s, "z")]
            xy = [x for x, _ in side_bolt_positions(s, "y")]
            dx = c.step(r"\Delta x_{min}", r"\min |x_z - x_y|",
                        min(abs(a - b_) for a in xz for b_ in xy), Kind.LENGTH, clause)
            need = c.step(r"\Delta x_{req}", "d_h", h, Kind.LENGTH, clause)
            out.append(c.result(f"{PREFIX}.side_bolts_crossing", clause, need, dx,
                                Kind.LENGTH))
    return out


# -- entry points ---------------------------------------------------------------------------
def detailing_checks(s: HSSSplice) -> list[CheckResult]:
    """Load-independent checks: bolt spacing and edges, nut clearance, weld sizes and
    fit."""
    if s.kind.flange:
        return _flange_details(s) + _rib_details(s)
    if s.kind is HSSSpliceKind.GROOVE:
        return _groove_details(s)
    if s.kind is HSSSpliceKind.BUTT_PLATE:
        return _butt_details(s)
    if s.kind is HSSSpliceKind.SIDE_PLATES:
        return _side_details(s)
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
    elif s.kind is HSSSpliceKind.SIDE_PLATES:
        out += _side_checks(s, sec, f, method, combo)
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
