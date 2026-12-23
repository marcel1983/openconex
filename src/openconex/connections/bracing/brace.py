# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""End of a diagonal brace and its gusset plate (AISC 360-22, Manual 16th ed.).

What does not depend on where the gusset is welded: the brace section, the joint of the
brace to the gusset (slotted and welded HSS, bolted angles, HSS with a plate welded in
its slot and bolted to the gusset, or a W shape, see :mod:`.wbrace`), the gusset around the
joint and its outline. The connections of the package add the interfaces.

Gusset coordinates. Each gusset is drawn in its own plane: ``u`` runs along the beam (or
the base plate) away from the column, from the column-side edge of the gusset, and ``w``
runs away from the beam flange (or up from the plate). The work point (WP) sits at
``(-ec, -eb)`` and the brace axis leaves it at the angle θ measured from the vertical, as
in AISC Manual Part 13.

Checks:

* brace end: tension yielding (§D2), rupture of the net section with the shear lag factor
  of Table D3.1 (slotted HSS, Case 5; bolted angles, Cases 2 and 8; welded angles, Cases
  2 and 4), the brace-to-gusset welds
  (§J2) or bolts (§J3.7, §J3.11) and block shear of the angles (§J4.3);
* plate of a bolted HSS: shear along its welds (§J4.2), yielding, rupture and block shear
  (§J4.1, §J4.3), bolts in single shear and, in compression, the bending of the plate and
  the gusset due to the eccentricity of the lap (§H1.1);
* gusset: Whitmore section in tension and compression (Manual Part 9; §J4.1, §J4.4 with
  the average of Thornton's three lengths), block shear (§J4.3), shear yielding and
  rupture along the welds of the brace (§J4.2);
* plates that reinforce the net section of the brace (AISC 341-22 §F2.5b(c));
* detailing: fillet sizes (§J2.2b), bolt spacing and edge distances (§J3.3, §J3.4), the
  joint inside the gusset and the brace clear of the parts next to it.

:func:`fillet_line` and :func:`interface_yield` check a gusset edge under N, V and M.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import ELECTRODES, STEELS, SteelGrade
from openconex.core.model import BoltSpec, required
from openconex.core.shapes import aisc_shapes
from openconex.kernel import bolts as kb
from openconex.kernel import elements as ke
from openconex.kernel import welds as kw
from openconex.kernel.design import (
    BOLT,
    FLEXURE,
    SHEAR_YIELD,
    SPEC,
    TENSION_RUPTURE,
    TENSION_YIELD,
    WELD,
    Calc,
    Resistance,
)
from openconex.units import Kind, to_internal

if TYPE_CHECKING:
    from openconex.connections.bracing.wbrace import WEnd

__all__ = [
    "AngleWelds", "Brace", "BraceBolts", "BraceKind", "BraceSection", "Frame", "Gusset", "Joint",
    "LapPlate", "Reinforcement", "ReinforcementLayout", "axis_length", "bolt_strength",
    "brace_outline",
    "check_brace_end",
    "end_corners", "fillet_line", "frame_of", "gusset_polygon", "interface_yield", "joint_of",
    "net_area", "reinforcement_checks", "reinforcement_layout", "section_of",
    "steel_grade", "titled", "welded_edges", "whitmore",
]

MANUAL = "AISC Manual 16th ed."
GEOMETRY = "OpenConex (geometry)"
TAN30 = math.tan(math.radians(30))
SIXTEENTH = to_internal(1 / 16, "in", Kind.LENGTH)
INTERFACE_YIELD = Resistance(0.90, 1.67)
MAX_GAP = 3 * SIXTEENTH
"""Largest gap under a fillet weld [mm] (AWS D1.1, fit-up of fillet welds)."""
CLEARANCE = 10.0
"""Clear gap between the brace and the parts next to it adopted by the program [mm]."""
Point = tuple[float, float]
Library = Mapping[str, SteelGrade] | None


class BraceKind(StrEnum):
    HSS = "hss"
    """Rectangular or round HSS (or pipe) slotted and welded, over the gusset or over a
    plate that is bolted to one side of the gusset (:class:`LapPlate`)."""
    ANGLE = "angle"
    """Single angle bolted or welded to one side of the gusset by its long leg."""
    DOUBLE_ANGLE = "double_angle"
    """Two angles back to back, the gusset between them, bolted or welded."""
    W = "w"
    """W shape with its web in the plane of the gusset, joined by tees or angles
    (:class:`.wbrace.WEnd`)."""


@dataclass(frozen=True)
class BraceSection:
    """Cross section of the brace from the AISC catalog (single angle for 2L)."""

    label: str
    kind: BraceKind
    area: float
    """Gross area of the whole brace (both angles of a 2L)."""
    t: float
    """Wall (HSS, design thickness), leg or flange (W) thickness."""
    height: float = 0.0
    """HSS: dimension in the plane of the gusset (H, or D for round); W: depth."""
    width: float = 0.0
    """HSS: dimension perpendicular to the gusset (B, or D for round); angle: the
    outstanding (short) leg; W: flange width."""
    round: bool = False
    leg: float = 0.0
    """Angle: connected (long) leg."""
    xbar: float = 0.0
    """Angle: distance from the back of the connected leg to the centroid."""
    ybar: float = 0.0
    """Angle: distance from the heel to the centroid, along the connected leg."""
    r: float = 0.0
    """Least radius of gyration: HSS and W, min(r_x, r_y); one angle, r_z."""
    i_long: float = 0.0
    """Angle: moment of inertia of one angle about the centroidal axis parallel to the
    connected (long) leg."""
    i_short: float = 0.0
    """Angle: the same about the axis parallel to the outstanding (short) leg."""
    tw: float = 0.0
    """W: web thickness."""
    kdes: float = 0.0
    """W: from the outer face of the flange to the toe of the fillet, for design."""

    def radius(self, gap: float = 0.0) -> float:
        """Least radius of gyration of the brace; a 2L with its angles ``gap`` apart
        (the gusset thickness), as one section (AISC 360-22 E6 not applied)."""
        if self.kind is not BraceKind.DOUBLE_ANGLE:
            return self.r
        a1 = self.area / 2
        normal = 2 * (self.i_long + a1 * (self.xbar + gap / 2) ** 2)
        return math.sqrt(min(normal, 2 * self.i_short) / self.area)


def section_of(label: str, kind: BraceKind | str) -> BraceSection:
    """Brace section from the AISC catalog; a 2L is given by the label of one angle."""
    kind = BraceKind(kind)
    s = aisc_shapes().get(label)
    p = {k: v for k, v in s.properties.items() if v is not None}
    if kind is BraceKind.HSS:
        if s.type not in ("HSS", "PIPE"):
            raise ValueError(f"{label} is not an HSS or a pipe")
        t = p["tdes"]
        r = min(p["rx"], p["ry"])
        if p.get("OD"):
            return BraceSection(s.label, kind, p["A"], t, p["OD"], p["OD"], round=True, r=r)
        return BraceSection(s.label, kind, p["A"], t, p["Ht"], p["B"], r=r)
    if kind is BraceKind.W:
        if s.type != "W":
            raise ValueError(f"{label} is not a W shape")
        return BraceSection(s.label, kind, p["A"], p["tf"], p["d"], p["bf"],
                            r=min(p["rx"], p["ry"]), tw=p["tw"], kdes=p["kdes"])
    if s.type != "L":
        raise ValueError(f"{label} is not an angle")
    long_leg = max(p["d"], p["b"])
    # The catalog gives x̄ from the back of the long leg and I_y about the axis parallel to it
    xbar, i_long, i_short = p["x"], p["Iy"], p["Ix"]
    n = 2 if kind is BraceKind.DOUBLE_ANGLE else 1
    return BraceSection(s.label, kind, n * p["A"], p["t"], width=min(p["d"], p["b"]),
                        leg=long_leg, xbar=xbar, ybar=p["y"], r=p["rz"], i_long=i_long,
                        i_short=i_short)


@dataclass(frozen=True)
class BraceBolts:
    """Bolts of an angle brace or of the plate of an HSS brace: ``rows`` bolts along each
    of ``lines`` gage lines."""

    bolt: BoltSpec
    rows: int
    lines: int = 1
    pitch: float = 75.0
    gage: float = 0.0
    """Between the two gage lines (``lines = 2``)."""
    gage_heel: float = 0.0
    """From the heel of the angle to the first gage line; 0: the lines are centred on the
    leg."""
    end: float = 40.0
    """From the bolt nearest the work point to the end of the angle or plate."""


@dataclass(frozen=True)
class AngleWelds:
    """Fillets of an angle brace to the gusset, the same on each angle: along the heel and
    along the toe of the connected leg, from the end of the angle, and across that end when
    ``end``. Their size is :attr:`Brace.weld`."""

    heel: float
    """Length of the fillet along the heel."""
    toe: float
    """Length of the fillet along the toe of the leg."""
    end: bool = False
    """A transverse fillet across the end of the leg too."""
    axis: float = 0.0
    """From the heel to the axis of the brace; 0: the centroid of the angle."""

    @property
    def mean(self) -> float:
        """l of Table D3.1, Case 4: the average of the two longitudinal fillets."""
        return (self.heel + self.toe) / 2


@dataclass(frozen=True)
class LapPlate:
    """Plate in the slot of an HSS brace, bolted to one side of the gusset.

    The plate is centred on the tube, so the plane of the gusset is ``(t_p + t_g)/2`` off
    the axis of the brace.
    """

    thickness: float
    width: float
    free: float
    """From the bolt farthest from the work point to the end of the tube."""
    grade: str = "ASTM A572 Gr. 50"


@dataclass(frozen=True)
class Gusset:
    """Gusset plate in its own plane (see the module docstring for ``u`` and ``w``).

    The outline is the convex hull of the corner (0, 0), the ends of the two edges,
    (``length``, 0) and (0, ``height``), and the tongue that carries the brace joint: it
    reaches ``edge`` beyond the far end of the joint and ``side`` beyond the joint on
    each side. The hull is cut at both edges.
    """

    thickness: float
    length: float
    """Minimum length of the edge ``w = 0`` (beam or base plate)."""
    height: float
    """Minimum length of the edge ``u = 0`` (column)."""
    grade: str = "ASTM A572 Gr. 50"
    edge: float = 25.0
    """Beyond the far end of the joint, along the brace (bolts: edge distance)."""
    side: float = 25.0
    """Beyond the joint on each side, across the brace."""
    clip: float = 20.0
    """Corner clip: the welds start at this distance from the corner."""
    k: float = 0.65
    """Effective length factor of the Whitmore strip in compression."""
    outline: tuple[Point, ...] | None = None
    """Outline in (u, w) that replaces the hull, e.g. of a gusset that carries two braces;
    ``length``, ``height`` and ``clip`` are then not used."""


@dataclass(frozen=True)
class Reinforcement:
    """Plates welded on the brace across its reduced section (AISC 341-22 F2.5b(c)).

    Rectangular HSS: one plate on each wall parallel to the gusset (the walls that are
    not slotted). Round HSS and pipe: one flat or square bar on each side, on the outside
    of the tube, 90° from the slot. Angles: one plate on the outer face of the outstanding
    leg of each angle. W: one plate on the outer face of each flange, under the claw angles
    and drilled with the flange; it starts at the end of the brace, whatever ``before`` says.
    Each plate is centred on its wall or leg, crosses the reduced
    section (the end of the slot, or the bolt farthest from the work point) and is welded
    to the brace with a fillet along each long edge: ``before`` on the gusset side of the
    reduced section and ``beyond`` past it.

    A slotted HSS is reduced from the end of its welds to the end of the slot, which has to
    clear the gusset: the plate is longer by that stretch
    (:attr:`ReinforcementLayout.overrun`), as the Seismic Design Manual does (Example 5.3.7).
    """

    thickness: float
    width: float
    before: float
    """Length of the plate (and of its welds) on the gusset side of the reduced section; not
    used in a W."""
    beyond: float
    """Length of the plate (and of its welds) past the reduced section."""
    grade: str = "ASTM A572 Gr. 50"
    weld: float = 8.0

    @property
    def length(self) -> float:
        """On both sides of the reduced section, without the overrun of the slot."""
        return self.before + self.beyond


@dataclass(frozen=True)
class Brace:
    """One brace with its gusset. ``face`` names it in the check identifiers."""

    face: str
    angle: float
    """Brace axis from the horizontal [deg]."""
    section: BraceSection
    gusset: Gusset
    tip: float
    """From the work point to the end of the brace, along its axis."""
    grade: str = "ASTM A500 Gr. C (rectangular)"
    weld: float = 8.0
    """HSS and welded angles: size of the fillets to the gusset."""
    weld_length: float = 200.0
    """HSS: length of each weld along the slot."""
    slot_gap: float = 3.0
    """HSS: slot width minus the gusset thickness."""
    bolts: BraceBolts | None = None
    eb: float = 0.0
    """Work point below the gusset edge ``w = 0``."""
    electrode: str = "E70XX"
    name: str = ""
    length: float = 0.0
    """Brace length between work points, for seismic design (0 = not given)."""
    k: float = 1.0
    """Effective length factor of the brace."""
    reinforcement: Reinforcement | None = None
    """Plates on the net section of the brace (AISC 341-22 §F2.5b(c))."""
    lap: LapPlate | None = None
    """HSS: plate in the slot, bolted to the gusset; ``tip`` is the end of the plate."""
    w_end: WEnd | None = None
    """W: the parts that join it to the gusset; ``tip`` is the end of those parts."""
    fillets: AngleWelds | None = None
    """Angles welded to the gusset instead of bolted."""

    def __post_init__(self) -> None:
        if (self.section.kind is BraceKind.W) != (self.w_end is not None):
            raise ValueError("a W-shape brace, and only it, needs the parts that join it to "
                             "the gusset")
        if self.section.kind is BraceKind.W:
            if self.lap is not None or self.bolts is not None:
                raise ValueError("the bolts of a W-shape brace are given with its parts")
            if self.reinforcement is not None:
                end = required(self.w_end, "w_end")
                if end.web is None or end.flanges is None or not isinstance(
                        end.flanges.brace, BraceBolts):
                    raise ValueError("a W-shape brace is reinforced on its flanges, under claw "
                                     "angles bolted to them, and with parts on its web too")
        elif self.section.kind is not BraceKind.HSS:
            if self.lap is not None:
                raise ValueError("only an HSS brace has a plate in its slot")
            if (self.bolts is None) == (self.fillets is None):
                raise ValueError("an angle brace needs its bolts or its welds, not both")
            if self.fillets is not None:
                if min(self.fillets.heel, self.fillets.toe, self.weld) <= 0:
                    raise ValueError("a welded angle needs a fillet along its heel and "
                                     "another along its toe")
                if self.reinforcement is not None:
                    raise ValueError("the reinforcing plates of angles go with bolts")
        elif (self.lap is None) != (self.bolts is None):
            raise ValueError("an HSS brace is bolted through the plate in its slot: give "
                             "both the plate and the bolts, or neither")
        if self.fillets is not None and self.section.kind not in (
                BraceKind.ANGLE, BraceKind.DOUBLE_ANGLE):
            raise ValueError("only angle braces have fillets along their heel and toe")
        self._check_angle()

    def _check_angle(self) -> None:
        if not 0.0 < self.angle < 90.0:
            raise ValueError("the brace angle must be between 0 and 90 degrees")

    @property
    def prefix(self) -> str:
        """Start of the identifiers of its checks."""
        return f"bracing.{self.face}"

    @property
    def bolt_group(self) -> BraceBolts:
        """The bolts of an angle brace or of the plate of an HSS brace."""
        return required(self.bolts, "bolts")

    @property
    def heel(self) -> float:
        """Angle: from the heel to the first gage line."""
        b = self.bolt_group
        return b.gage_heel or (self.section.leg - (b.lines - 1) * b.gage) / 2

    @property
    def axis_heel(self) -> float:
        """Angle: from the heel to the axis of the brace: the middle of the gage lines or,
        welded, the centroid unless another is given."""
        if self.fillets is not None:
            return self.fillets.axis or self.section.ybar
        b = self.bolt_group
        return self.heel + (b.lines - 1) * b.gage / 2

    @property
    def slotted(self) -> bool:
        """The brace is an HSS welded straight to the gusset."""
        return self.section.kind is BraceKind.HSS and self.lap is None

    @property
    def slot_plate(self) -> float:
        """HSS: thickness of the plate in the slot (the gusset or the bolted plate)."""
        return self.lap.thickness if self.lap is not None else self.gusset.thickness

    @property
    def section_end(self) -> float:
        """From the work point to the end of the tube, of the angles or of the W."""
        if self.w_end is not None:
            return joint_of(self).s_start + self.w_end.free
        if self.lap is None:
            return self.tip
        return joint_of(self).s_start + self.lap.free

    @property
    def reduced_section(self) -> float:
        """Reduced section, from the work point: end of the slot, farthest bolt or end of
        the longest fillet of welded angles."""
        if self.w_end is not None:
            from openconex.connections.bracing import wbrace

            return wbrace.reduced_section(self)
        if self.section.kind is BraceKind.HSS:
            return self.section_end + self.weld_length
        return joint_of(self).s_start

    @property
    def plates(self) -> Reinforcement:
        """The reinforcing plates of a brace that has them."""
        return required(self.reinforcement, "reinforcement")

    @property
    def theta(self) -> float:
        """Angle between the brace axis and the vertical [rad] (Manual Part 13)."""
        return math.radians(90.0 - self.angle)

    @property
    def label(self) -> str:
        return self.name or self.face


# --------------------------------------------------------------------------- geometry
def _hull(points: list[Point]) -> list[Point]:
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o: Point, a: Point, b: Point) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[Point] = []
    upper: list[Point] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _clip(poly: list[Point], axis: int) -> list[Point]:
    """Keep the part of a convex polygon with coordinate ``axis`` ≥ 0."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ina, inb = a[axis] >= -1e-9, b[axis] >= -1e-9
        if ina:
            out.append(a)
        if ina != inb:
            t = a[axis] / (a[axis] - b[axis])
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def gusset_polygon(brace: Brace, ec: float) -> list[tuple[float, float]]:
    """Outline of the gusset, counter-clockwise, in (u, w), or the one given in it."""
    g = brace.gusset
    if g.outline is not None:
        return list(g.outline)
    f = frame_of(brace, ec)
    j = joint_of(brace)
    half = j.half_width + g.side
    far = j.s_start + g.edge
    pts = [(0.0, 0.0), (g.length, 0.0), (0.0, g.height),
           f.at(far, half), f.at(far, -half), f.at(j.s_end, half), f.at(j.s_end, -half)]
    poly = _clip(_clip(_hull(pts), 0), 1)
    return [(round(u, 9) + 0.0, round(w, 9) + 0.0) for u, w in poly]


def welded_edges(poly: list[Point]) -> tuple[float, float]:
    """Lengths of the gusset edges on the plate (w = 0) and on the column side (u = 0)."""
    plate = max((u for u, w in poly if abs(w) < 1e-6), default=0.0)
    column = max((w for u, w in poly if abs(u) < 1e-6), default=0.0)
    return plate, column


def _inside(poly: list[Point], p: Point, tol: float = 1e-6) -> bool:
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        # on the edge counts as inside
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if abs(cross) <= tol * max(1.0, math.dist((x1, y1), (x2, y2))) and \
                min(x1, x2) - tol <= x <= max(x1, x2) + tol and \
                min(y1, y2) - tol <= y <= max(y1, y2) + tol:
            return True
        if (y1 > y) != (y2 > y):
            if x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def _exit(poly: list[Point], p: Point, d: Point) -> float:
    """Distance from ``p`` (inside) along the unit vector ``d`` to the outline."""
    best = math.inf
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        ex, ey = x2 - x1, y2 - y1
        den = d[0] * ey - d[1] * ex
        if abs(den) < 1e-12:
            continue
        qx, qy = x1 - p[0], y1 - p[1]
        t = (qx * ey - qy * ex) / den
        s = (qx * d[1] - qy * d[0]) / den
        if t >= -1e-9 and -1e-9 <= s <= 1 + 1e-9:
            best = min(best, max(t, 0.0))
    return 0.0 if best is math.inf else best


@dataclass(frozen=True)
class Frame:
    """Work point and directions of one brace in its gusset plane."""

    wp: tuple[float, float]
    e: tuple[float, float]
    """Unit vector along the brace, away from the work point."""
    n: tuple[float, float]
    """Unit vector across the brace, in the gusset plane."""

    def at(self, s: float, t: float = 0.0) -> tuple[float, float]:
        return (self.wp[0] + s * self.e[0] + t * self.n[0],
                self.wp[1] + s * self.e[1] + t * self.n[1])


def frame_of(brace: Brace, ec: float) -> Frame:
    th = brace.theta
    return Frame((-ec, -brace.eb), (math.sin(th), math.cos(th)), (math.cos(th), -math.sin(th)))


@dataclass(frozen=True)
class Joint:
    """Where the brace joint sits along the axis: force enters at ``s_start`` and
    is fully in the gusset at ``s_end`` (the Whitmore section)."""

    s_start: float
    s_end: float
    width0: float
    """Width of the joint at its start (across the brace)."""
    half_width: float
    """Half width of the region of the gusset covered by the joint."""
    strips: tuple[tuple[float, float], ...] = ()
    """Parts of the Whitmore section, across the brace, of a joint made of several groups of
    bolts or that is not centred on the axis; empty: one that spreads from ``width0``."""


def joint_of(brace: Brace) -> Joint:
    sec = brace.section
    if brace.w_end is not None:
        from openconex.connections.bracing import wbrace

        return wbrace.w_joint(brace)
    if brace.slotted:
        return Joint(brace.tip + brace.weld_length, brace.tip, sec.height, sec.height / 2)
    if brace.fillets is not None:
        w, heel = brace.fillets, brace.axis_heel
        toe = sec.leg - heel
        return Joint(brace.tip + max(w.heel, w.toe), brace.tip, sec.leg, max(heel, toe),
                     ((-heel - w.heel * TAN30, toe + w.toe * TAN30),))
    b = brace.bolt_group
    s1 = brace.tip + b.end
    spread = (b.lines - 1) * b.gage
    return Joint(s1 + (b.rows - 1) * b.pitch, s1, spread, spread / 2)


def _half_widths(brace: Brace) -> tuple[float, float]:
    """The section across the plane of the gusset, on each side of the axis."""
    sec = brace.section
    if sec.kind in (BraceKind.HSS, BraceKind.W):
        return sec.height / 2, sec.height / 2
    return sec.leg - brace.axis_heel, brace.axis_heel


def end_corners(brace: Brace, ec: float) -> list[Point]:
    """Corners of the end of the brace next to the work point, and of its plate."""
    f, (up, down) = frame_of(brace, ec), _half_widths(brace)
    out = [f.at(brace.section_end, up), f.at(brace.section_end, -down)]
    if brace.lap is not None:
        half = brace.lap.width / 2
        out += [f.at(brace.tip, half), f.at(brace.tip, -half)]
    if brace.w_end is not None:
        from openconex.connections.bracing import wbrace

        half = wbrace.part_half_width(brace)
        out += [f.at(brace.tip, half), f.at(brace.tip, -half)]
    return out


def brace_outline(brace: Brace, ec: float, beyond: float) -> list[Point]:
    """Convex outline of the brace in the plane of the gusset, to ``beyond`` past the
    bolts or welds."""
    f, (up, down) = frame_of(brace, ec), _half_widths(brace)
    far = max(joint_of(brace).s_start, brace.section_end) + beyond
    return _hull([*end_corners(brace, ec), f.at(far, -down), f.at(far, up)])


def whitmore(brace: Brace, ec: float) -> tuple[float, float, float, float]:
    """(full width, width inside the gusset, offset of its centre, Thornton length).

    The full width spreads 30° to each side from the start of the joint. The part
    inside the gusset is kept (it cannot spread past a free edge). Thornton's
    length is the average of the distances from the centre and the two ends of the
    section, back towards the work point, to the edge of the gusset.
    """
    f = frame_of(brace, ec)
    poly = gusset_polygon(brace, ec)
    j = joint_of(brace)
    lw = j.width0 + 2 * (j.s_start - j.s_end) * TAN30
    if j.strips:
        lw = sum(hi - lo for lo, hi in j.strips)
    reach_up = j.strips[-1][1] if j.strips else lw / 2
    reach_down = -j.strips[0][0] if j.strips else lw / 2
    c = f.at(j.s_end)
    if not _inside(poly, c):
        # the brace reaches the plate or the column: flagged by the detail checks
        return lw, 0.0, 0.0, 0.0
    up = min(_exit(poly, c, f.n), reach_up)
    down = min(_exit(poly, c, (-f.n[0], -f.n[1])), reach_down)
    back = (-f.e[0], -f.e[1])
    lengths = [_exit(poly, f.at(j.s_end, t), back) for t in (0.0, up, -down)]
    inside = up + down
    if j.strips:
        inside = sum(max(min(hi, up) - max(lo, -down), 0.0) for lo, hi in j.strips)
    return lw, inside, (up - down) / 2, sum(lengths) / 3


def axis_length(brace: Brace, ec: float) -> float:
    """From the end of the joint, back along the axis of the brace, to the edge of the
    gusset: the middle one of Thornton's three lengths."""
    f = frame_of(brace, ec)
    poly = gusset_polygon(brace, ec)
    c = f.at(joint_of(brace).s_end)
    return _exit(poly, c, (-f.e[0], -f.e[1])) if _inside(poly, c) else 0.0


# --------------------------------------------------------------------------- checks
def steel_grade(name: str, library: Library) -> SteelGrade:
    if library and name in library:
        return library[name]
    if name in STEELS:
        return STEELS[name]
    raise ValueError(f"unknown steel grade: {name}")


def _rename(result: CheckResult, check_id: str, clause: str | None = None) -> CheckResult:
    update = {"id": check_id, "text_id": f"check.{check_id}"}
    if clause:
        update["clause"] = clause
    return result.model_copy(update=update)


def titled(brace: Brace, results: list[CheckResult]) -> list[CheckResult]:
    """Results with the title ``check.bracing.<key>``, the same for every brace."""
    pre = f"{brace.prefix}."
    return [r.model_copy(update={"text_id": f"check.bracing.{r.id.removeprefix(pre)}"})
            for r in results]


def fillet_line(N: float, V: float, M: float, L: float, size: float, FEXX: float,
                method: Method, combo: str, check_id: str, elastic: bool = False) -> CheckResult:
    """Double fillet along a gusset edge of length ``L`` under N (normal), V (shear) and M
    in the plane of the gusset: the larger of the peak and 1.25 × the average.

    The bending force per length is 4M/L² and the average that of the two ends, as in AISC
    Design Guide 29 (Example 5.7, after Hewitt and Thornton, 2004). ``elastic`` takes
    6M/L² for the peak and leaves M out of the average.
    """
    clause = f"{SPEC} §J2.4; {MANUAL}, Part 13 (1.25 average)"
    c = Calc(method, combo)
    c.step("L", r"\text{weld length}", L, Kind.LENGTH, clause)
    fv = c.step("f_v", "|V|/L", abs(V) / L, Kind.FORCE_PER_LENGTH, clause, V=(V, Kind.FORCE))
    fa = c.step("f_a", "|N|/L", abs(N) / L, Kind.FORCE_PER_LENGTH, clause, N=(N, Kind.FORCE))
    k = 6 if elastic else 4
    fb = c.step("f_b", rf"{k}|M|/L^2", k * abs(M) / L**2, Kind.FORCE_PER_LENGTH, clause,
                M=(M, Kind.MOMENT))
    peak = c.step("f_{peak}", r"\sqrt{(f_a + f_b)^2 + f_v^2}", math.hypot(fa + fb, fv),
                  Kind.FORCE_PER_LENGTH, clause)
    if elastic:
        avg = c.step("f_{avg}", r"\sqrt{f_a^2 + f_v^2}", math.hypot(fa, fv),
                     Kind.FORCE_PER_LENGTH, clause)
    else:
        avg = c.step("f_{avg}", r"\frac{1}{2}\left[\sqrt{(f_a - f_b)^2 + f_v^2} + "
                     r"\sqrt{(f_a + f_b)^2 + f_v^2}\right]",
                     (math.hypot(fa - fb, fv) + peak) / 2, Kind.FORCE_PER_LENGTH, clause)
    r = c.step("r_r", r"\max(f_{peak},\ 1.25 f_{avg})", max(peak, 1.25 * avg),
               Kind.FORCE_PER_LENGTH, clause)
    fn = fa if elastic and peak < 1.25 * avg else fa + fb
    theta = c.step(r"\theta", r"\tan^{-1}(f_n/f_v)", math.degrees(math.atan2(fn, fv)),
                   clause=clause)
    kd = c.step("k_{ds}", r"1.0 + 0.50 \sin^{1.5}\theta", kw.directional_factor(theta),
                clause=f"{SPEC} Eq. J2-5")
    rn = c.step("r_n", r"2 \times 0.60 F_{EXX} k_{ds} (0.707 w)",
                2 * 0.6 * FEXX * kd * size / math.sqrt(2), Kind.FORCE_PER_LENGTH, clause,
                w=(size, Kind.THICKNESS))
    cap = c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n")
    return c.result(check_id, clause, r, cap, Kind.FORCE_PER_LENGTH)


def interface_yield(N: float, V: float, M: float, L: float, t: float, Fy: float,
                     method: Method, combo: str, check_id: str) -> CheckResult:
    """Gusset at a welded edge: Mr/Mc + (Pr/Pc)² + (Vr/Vc)⁴ ≤ 1 (Manual Eq. 9-1)."""
    clause = f"{MANUAL} Eq. 9-1; {SPEC} §J4.1, §J4.2, §J4.5"
    c = Calc(method, combo)
    pc = c.available(c.step("P_n", "F_y t L", Fy * t * L, Kind.FORCE, clause,
                            t=(t, Kind.THICKNESS), L=(L, Kind.LENGTH)),
                     INTERFACE_YIELD, Kind.FORCE, clause, "P_n")
    vc = c.available(c.step("V_n", "0.60 F_y t L", 0.6 * Fy * t * L, Kind.FORCE, clause),
                     SHEAR_YIELD, Kind.FORCE, clause, "V_n")
    mc = c.available(c.step("M_n", "F_y t L^2/4", Fy * t * L * L / 4, Kind.MOMENT, clause),
                     INTERFACE_YIELD, Kind.MOMENT, clause, "M_n")
    ratio = c.step(r"\eta", r"\frac{M_r}{M_c} + \left(\frac{P_r}{P_c}\right)^2 + "
                   r"\left(\frac{V_r}{V_c}\right)^4",
                   abs(M) / mc + (N / pc) ** 2 + (V / vc) ** 4, clause=clause,
                   M_r=(M, Kind.MOMENT), P_r=(N, Kind.FORCE), V_r=(V, Kind.FORCE))
    return c.result(check_id, clause, ratio, 1.0, Kind.DIMENSIONLESS)


def _hss_shear_lag(brace: Brace, tg: float) -> tuple[float, float]:
    """Shear lag factor of a slotted HSS (Table D3.1, Case 5) and x̄."""
    sec = brace.section
    t, lj = sec.t, brace.weld_length
    if sec.round:
        R = (sec.height - t) / 2
        th = math.pi / 2 - (tg + brace.slot_gap) / 2 / R
        xbar = R * math.sin(th) / th - tg / 2
        return (1 + (xbar / lj) ** 3.2) ** -10, xbar
    H, b = sec.height, sec.width / 2
    xbar = b - (2 * b * b + t * H - 2 * t * t) / (2 * H + 4 * b - 4 * t)
    return 1 - xbar / lj, xbar


def _angle_weld_lag(brace: Brace) -> float:
    """U of a welded angle: Table D3.1, Case 4 with longitudinal fillets only and Case 2
    with a transverse one too."""
    w, sec = required(brace.fillets, "fillets"), brace.section
    U = max(1 - sec.xbar / w.mean, 0.0)
    return U if w.end else 3 * w.mean**2 / (3 * w.mean**2 + sec.leg**2) * U


def _net_brace(brace: Brace) -> tuple[float, float, float, float]:
    """(A_n, U, x̄, l) of the brace alone at its reduced section (B4.3b, D3). A W shape has
    no plates that need x̄ and l: 0."""
    sec = brace.section
    if brace.w_end is not None:
        from openconex.connections.bracing import wbrace

        n = wbrace.net_section(brace)
        return n.An, n.U, 0.0, 0.0
    if sec.kind is BraceKind.HSS:
        an = sec.area - 2 * sec.t * (brace.slot_plate + brace.slot_gap)
        U, xbar = _hss_shear_lag(brace, brace.slot_plate)
        return an, U, xbar, brace.weld_length
    if brace.fillets is not None:
        lj = brace.fillets.mean
        return sec.area, _angle_weld_lag(brace), sec.xbar, lj
    b = brace.bolt_group
    n_ang = 2 if sec.kind is BraceKind.DOUBLE_ANGLE else 1
    an = sec.area - n_ang * b.lines * (b.bolt.hole_dimensions[0] + SIXTEENTH) * sec.t
    lj = (b.rows - 1) * b.pitch
    u = max(1 - sec.xbar / lj if lj > 0 else 0.0,
            0.8 if b.rows >= 4 else 0.6 if b.rows == 3 else 0.0)
    return an, u, sec.xbar, lj


def _plane_xbar(brace: Brace) -> float:
    """x̄ of the brace from the plane of the connection, from which the plates are measured
    too. Table D3.1 measures that of a round HSS from the face of the gusset."""
    xbar = _net_brace(brace)[2]
    return xbar + brace.slot_plate / 2 if brace.section.round else xbar


@dataclass(frozen=True)
class ReinforcementLayout:
    """Where the reinforcing plates of a brace sit (see :class:`Reinforcement`)."""

    count: int
    """Number of plates: two on an HSS, a double angle or a W, one on a single angle."""
    area: float
    """Area of all the plates across the reduced section, less their holes in a W."""
    distance: float
    """From the plane of the connection (the gusset centre for an HSS, the back of the
    connected leg for angles) to the centroid of a plate, the x̄ of the plate."""
    flat: float
    """Flat width of the wall (H − 3t), outstanding leg or flange that receives a plate;
    0 for a round tube, which has none."""
    wall: float
    """Thickness of the wall or leg under the plate."""
    room: float
    """Length of the brace on the gusset side of the reduced section, from its end."""
    s_reduced: float
    """Reduced section along the brace axis, from the work point."""
    before: float
    """Length of a plate and of its welds on the gusset side of the reduced section."""
    overrun: float = 0.0
    """Length of the slot past the welds: the edge of the gusset beyond them."""
    length: float = 0.0
    """Whole length of a plate: on both sides of the reduced section and the overrun."""
    gap: float = 0.0
    """Round tube: gap under the long edges of a bar, which touches the tube only at its
    middle."""
    tilt: float = 0.0
    """Round tube: angle that its surface falls away from a flat wall at the long edges of
    a bar [rad]."""

    def throat(self, weld: float) -> float:
        """Effective throat of a fillet of legs ``weld``. The gap under the bar, when it is
        more than 1/16 in., is taken off the legs (AWS D1.1) and the surface that falls
        away opens the angle between them."""
        leg = weld - self.gap if self.gap > SIXTEENTH else weld
        return max(leg, 0.0) * math.cos(math.pi / 4 + self.tilt / 2)


def reinforcement_layout(brace: Brace) -> ReinforcementLayout | None:
    """Layout of the reinforcing plates of ``brace``; None without reinforcement."""
    r = brace.reinforcement
    if r is None:
        return None
    sec = brace.section
    s_red = brace.reduced_section
    gap = tilt = 0.0
    room, before = s_red - brace.section_end, r.before
    area = r.thickness * r.width
    if sec.kind is BraceKind.W:
        n, before = 2, room
        distance, flat = (sec.height + r.thickness) / 2, sec.width
        b = required(required(brace.w_end, "w_end").flanges, "flanges").brace
        assert isinstance(b, BraceBolts)
        area -= 2 * (b.bolt.hole_dimensions[0] + SIXTEENTH) * r.thickness
    elif sec.kind is BraceKind.HSS:
        n = 2
        distance = sec.width / 2 + r.thickness / 2
        flat = 0.0 if sec.round else sec.height - 3 * sec.t
        if sec.round:
            R, half = sec.height / 2, r.width / 2
            if half >= R:
                raise ValueError("the reinforcing bars must be narrower than the round HSS")
            tilt = math.asin(half / R)
            gap = R - math.sqrt(R**2 - half**2)
    else:
        n = 2 if sec.kind is BraceKind.DOUBLE_ANGLE else 1
        distance = sec.width / 2
        flat = sec.width
    overrun = brace.gusset.edge if brace.slotted else 0.0
    return ReinforcementLayout(n, n * area, distance, flat, sec.t, room, s_red, before, overrun,
                               before + overrun + r.beyond, gap, tilt)


def net_area(brace: Brace) -> tuple[float, float]:
    """(A_n, A_e) of the brace at its connection (AISC 360-22 B4.3b, D3), with the
    reinforcing plates when there are some: ``A_e = U (A_n + A_r)``, ``U = 1 − x̄/l``
    with the x̄ of the brace and the plates together."""
    an, U, _, lj = _net_brace(brace)
    lay = reinforcement_layout(brace)
    if lay is None:
        return an, U * an
    total = an + lay.area
    if brace.w_end is not None:
        return total, U * total  # flanges and web connected: U does not depend on x̄
    xr = (an * _plane_xbar(brace) + lay.area * lay.distance) / total
    Ur = max(1 - xr / lj, 0.0) if lj > 0 else 0.0
    return total, Ur * total


REINFORCEMENT_CLAUSE = "AISC 341-22 F2.5b(c)"


def _reinforced_steps(c: Calc, brace: Brace, an: float, lj: float, ae: float,
                      Fu: float, library: Library) -> tuple[float, float]:
    """Steps of the effective net area with the reinforcing plates; (A_e, F_u) of the
    reinforced section (F_u: the lesser of the brace and the plates)."""
    lay = reinforcement_layout(brace)
    if lay is None:
        return ae, Fu
    r = brace.plates
    clause = f"{SPEC} §D3; {REINFORCEMENT_CLAUSE}"
    xbar = _plane_xbar(brace)
    ar = c.step("A_r", r"n_r t_r b_r", lay.area, Kind.AREA, clause,
                n_r=(lay.count, Kind.DIMENSIONLESS), t_r=(r.thickness, Kind.THICKNESS),
                b_r=(r.width, Kind.LENGTH))
    xr = c.step(r"\bar{x}_r", r"\frac{A_n \bar{x} + A_r d_r}{A_n + A_r}",
                (an * xbar + ar * lay.distance) / (an + ar), Kind.LENGTH, clause,
                x=(xbar, Kind.LENGTH), d_r=(lay.distance, Kind.LENGTH))
    U = c.step("U_r", r"1 - \bar{x}_r/l", max(1 - xr / lj, 0.0) if lj > 0 else 0.0,
               clause=clause, l=(lj, Kind.LENGTH))
    ae = c.step("A_e", "U_r (A_n + A_r)", U * (an + ar), Kind.AREA, clause)
    fu = c.step("F_u", r"\min(F_{u,brace},\ F_{u,plate})",
                min(Fu, steel_grade(r.grade, library).Fu), Kind.STRESS, clause)
    return ae, fu


def reinforcement_checks(brace: Brace, P: float, method: Method, combo: str, library: Library,
                         steel: SteelGrade | None = None,
                         force: float | None = None, label: str = "") -> list[CheckResult]:
    """Checks of the reinforcing plates of ``brace``: the fillets and the base metal on
    each side of the reduced section and the detailing of the plates.

    Each plate takes its share of ``P`` by area at the reduced section, or ``force``
    (per plate) when given: the expected strength of the plate in seismic design.
    """
    lay = reinforcement_layout(brace)
    if lay is None:
        return []
    r = brace.plates
    pre = f"{brace.prefix}."
    st = steel or steel_grade(brace.grade, library)
    rs = steel_grade(r.grade, library)
    an = _net_brace(brace)[0]
    out: list[CheckResult] = []
    FEXX = ELECTRODES[brace.electrode].FEXX
    a1 = lay.area / lay.count
    for side, length in (("near", lay.before), ("far", r.beyond)):
        clause = f"{SPEC} §J2.4; {REINFORCEMENT_CLAUSE}"
        c = Calc(method, combo)
        if force is None:
            demand = c.step("R_r", r"|P| \frac{t_r b_r}{A_n + A_r}",
                            abs(P) * a1 / (an + lay.area), Kind.FORCE, clause,
                            P=(P, Kind.FORCE), A_n=(an, Kind.AREA), A_r=(lay.area, Kind.AREA))
        else:
            demand = c.step("R_r", label, force, Kind.FORCE, clause)
        le = c.step("l_e", r"\beta l\ (l > 100 w)",
                    kw.fillet_effective_length(r.weld, length, True), Kind.LENGTH, clause,
                    l=(length, Kind.LENGTH))
        if brace.section.round:
            te = c.step("t_e", r"(w - g) \cos(45^\circ + \psi/2),\ g = 0\ (g \le 1/16\ in.)",
                        lay.throat(r.weld), Kind.THICKNESS, clause,
                        w=(r.weld, Kind.THICKNESS), g=(lay.gap, Kind.THICKNESS),
                        psi=(math.degrees(lay.tilt), Kind.DIMENSIONLESS))
            rn = c.step("R_n", r"2 \times 0.60 F_{EXX} t_e l_e", 2 * 0.6 * FEXX * te * le,
                        Kind.FORCE, clause)
        else:
            rn = c.step("R_n", r"2 \times 0.60 F_{EXX} (0.707 w) l_e",
                        2 * 0.6 * FEXX * r.weld / math.sqrt(2) * le, Kind.FORCE, clause,
                        w=(r.weld, Kind.THICKNESS))
        out.append(c.result(pre + f"reinforcement_weld_{side}", clause, demand,
                            c.available(rn, WELD, Kind.FORCE, clause), Kind.FORCE))
        # base metal along the two fillets: the thinner of the brace wall and the plate
        if lay.wall * st.Fu <= r.thickness * rs.Fu:
            t, Fu = lay.wall, st.Fu
        else:
            t, Fu = r.thickness, rs.Fu
        out.append(_rename(ke.shear_rupture(2 * length * t, Fu, demand, method, combo),
                           pre + f"reinforcement_base_metal_{side}",
                           f"{SPEC} §J4.2(b); {REINFORCEMENT_CLAUSE}"))
    out.extend(_rename(x, pre + "reinforcement_weld_" + x.id.split(".")[-1])
               for x in kw.fillet_size_checks(r.weld, min(lay.before, r.beyond),
                                              min(lay.wall, r.thickness), r.thickness))
    # detailing: the plate and its fillets on the flat of the wall or leg (on a round tube,
    # the gap under the edges of the bar within what a fillet admits), the welds
    # at least as long as the distance between them and the plate on the brace
    clause = GEOMETRY
    c = Calc(Method.LRFD)
    if brace.section.round:
        clause = f"{GEOMETRY}; AWS D1.1"
        need = c.step("g", r"D/2 - \sqrt{(D/2)^2 - (b_r/2)^2}", lay.gap, Kind.LENGTH, clause,
                      D=(brace.section.height, Kind.LENGTH), b_r=(r.width, Kind.LENGTH))
        flat = c.step("g_{max}", r"3/16\ in.", MAX_GAP, Kind.LENGTH, clause)
    else:
        need = c.step("b_r + 2w", r"b_r + 2 w", r.width + 2 * r.weld, Kind.LENGTH, clause,
                      b_r=(r.width, Kind.LENGTH), w=(r.weld, Kind.THICKNESS))
        expr = {BraceKind.HSS: "H - 3t", BraceKind.W: "b_f"}.get(
            brace.section.kind, r"\text{outstanding leg}")
        flat = c.step("b_{flat}", expr, lay.flat, Kind.LENGTH, clause)
    out.append(c.result(pre + "reinforcement_fit", clause, need, flat, Kind.LENGTH))
    clause = f"{SPEC} §J2.2b"
    c = Calc(Method.LRFD)
    lmin = c.step("l", r"\min(l_{before},\ l_{beyond})", min(lay.before, r.beyond),
                  Kind.LENGTH, clause)
    out.append(c.result(pre + "reinforcement_weld_vs_width", clause, r.width, lmin,
                        Kind.LENGTH))
    if brace.w_end is not None:
        return out  # it starts at the end of the brace
    c = Calc(Method.LRFD)
    room = c.step("l_{room}", r"\text{brace end to reduced section}",
                  lay.room, Kind.LENGTH, GEOMETRY)
    out.append(c.result(pre + "reinforcement_on_brace", GEOMETRY, r.before, room,
                        Kind.LENGTH))
    return out


def _member_checks(brace: Brace, P: float, method: Method, combo: str,
                   library: Library, ec: float,
                   steel: SteelGrade | None = None,
                   on_axis: bool = False) -> list[CheckResult]:
    sec, g = brace.section, brace.gusset
    pre = f"{brace.prefix}."
    st = steel or steel_grade(brace.grade, library)
    gs = steel_grade(g.grade, library)
    out: list[CheckResult] = []
    T = max(P, 0.0)
    out.append(_rename(ke.tension_yielding(sec.area, st.Fy, T, method, combo),
                       pre + "member_yield"))
    if sec.kind is BraceKind.HSS:
        clause = f"{SPEC} §D3, Table D3.1 Case 5"
        c = Calc(method, combo)
        # the plate in the slot: the gusset or the plate bolted to it
        tp = brace.slot_plate
        ps = gs if brace.lap is None else steel_grade(brace.lap.grade, library)
        part = "gusset" if brace.lap is None else "lap"
        w_slot = tp + brace.slot_gap
        an = c.step("A_n", r"A_g - 2 t (t_p + \text{slot gap})", sec.area - 2 * sec.t * w_slot,
                    Kind.AREA, f"{SPEC} §B4.3b", A_g=(sec.area, Kind.AREA))
        U, xbar = _hss_shear_lag(brace, tp)
        c.step(r"\bar{x}", r"\text{Table D3.1, Case 5}", xbar, Kind.LENGTH, clause)
        if sec.round:
            U = c.step("U", r"\left[1 + (\bar{x}/l)^{3.2}\right]^{-10}", U, clause=clause,
                       l=(brace.weld_length, Kind.LENGTH))
        else:
            U = c.step("U", r"1 - \bar{x}/l", U, clause=clause, l=(brace.weld_length, Kind.LENGTH))
        ae = c.step("A_e", "U A_n", U * an, Kind.AREA, clause)
        ae, Fu = _reinforced_steps(c, brace, an, brace.weld_length, ae, st.Fu, library)
        rn = c.step("R_n", "F_u A_e", Fu * ae, Kind.FORCE, f"{SPEC} Eq. D2-2")
        out.append(c.result(pre + "member_rupture", clause, T,
                            c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause), Kind.FORCE))
        out.extend(reinforcement_checks(brace, P, method, combo, library, st))
        # four longitudinal fillets along the slot
        FEXX = ELECTRODES[brace.electrode].FEXX
        clause = f"{SPEC} §J2.2b, §J2.4"
        c = Calc(method, combo)
        le = c.step("l_e", r"\beta l\ (l > 100 w)",
                    kw.fillet_effective_length(brace.weld, brace.weld_length, True),
                    Kind.LENGTH, clause, l=(brace.weld_length, Kind.LENGTH))
        rn = c.step("R_n", r"4 \times 0.60 F_{EXX} (0.707 w) l_e",
                    4 * 0.6 * FEXX * brace.weld / math.sqrt(2) * le, Kind.FORCE, clause,
                    w=(brace.weld, Kind.THICKNESS))
        out.append(c.result(pre + "brace_weld", clause, abs(P),
                            c.available(rn, WELD, Kind.FORCE, clause), Kind.FORCE))
        out.append(_rename(ke.shear_rupture(4 * sec.t * brace.weld_length, st.Fu, abs(P),
                                            method, combo), pre + "hss_wall_shear"))
        out.append(_rename(ke.shear_yielding(2 * tp * brace.weld_length, ps.Fy, abs(P), method,
                                             combo), f"{pre}{part}_shear_yield"))
        out.append(_rename(ke.shear_rupture(2 * tp * brace.weld_length, ps.Fu, abs(P), method,
                                            combo), f"{pre}{part}_shear_rupture"))
        out.extend(_rename(r, pre + "weld_" + r.id.split(".")[-1])
                   for r in kw.fillet_size_checks(brace.weld, brace.weld_length, min(sec.t, tp)))
        if brace.lap is not None:
            out += _lap_checks(brace, brace.lap, P, method, combo, library, ec, on_axis)
        return out
    if brace.fillets is not None:
        return out + _angle_weld_checks(brace, brace.fillets, P, method, combo, st, gs)
    # bolted angles
    b = brace.bolt_group
    n_ang = 2 if sec.kind is BraceKind.DOUBLE_ANGLE else 1
    dh = b.bolt.hole_dimensions[0]
    clause = f"{SPEC} §D3, Table D3.1 Cases 2 and 8"
    c = Calc(method, combo)
    an = c.step("A_n", r"A_g - n_a n_l (d_h + 1/16) t",
                sec.area - n_ang * b.lines * (dh + SIXTEENTH) * sec.t, Kind.AREA,
                f"{SPEC} §B4.3b", A_g=(sec.area, Kind.AREA))
    lj = (b.rows - 1) * b.pitch
    u2 = c.step("U_2", r"1 - \bar{x}/l", 1 - sec.xbar / lj if lj > 0 else 0.0, clause=clause,
                x=(sec.xbar, Kind.LENGTH), l=(lj, Kind.LENGTH))
    u8 = c.step("U_8", r"0.80\ (n \ge 4),\ 0.60\ (n = 3)",
                0.8 if b.rows >= 4 else 0.6 if b.rows == 3 else 0.0, clause=clause)
    U = c.step("U", r"\max(U_2, U_8)", max(u2, u8), clause=clause)
    ae = c.step("A_e", "U A_n", U * an, Kind.AREA, clause)
    ae, Fu = _reinforced_steps(c, brace, an, lj, ae, st.Fu, library)
    rn = c.step("R_n", "F_u A_e", Fu * ae, Kind.FORCE, f"{SPEC} Eq. D2-2")
    out.append(c.result(pre + "member_rupture", clause, T,
                        c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause), Kind.FORCE))
    out.extend(reinforcement_checks(brace, P, method, combo, library, st))
    planes = n_ang
    out.append(_bolt_group(brace, P, sec.t * n_ang, st.Fu, b.end, planes, method,
                           combo, pre + "bolts_angle"))
    edge_g = _gusset_bolt_edge(brace, ec)
    out.append(_bolt_group(brace, P, g.thickness, gs.Fu, edge_g, planes, method,
                           combo, pre + "bolts_gusset"))
    # block shear of the angle(s): shear along the line next to the heel, tension from it
    # to the toe of the leg through the other line (Design Guide 29, Example 5.1)
    g1 = brace.heel
    lgv = b.end + (b.rows - 1) * b.pitch
    hole = dh + SIXTEENTH
    agv = n_ang * lgv * sec.t
    anv = n_ang * (lgv - (b.rows - 0.5) * hole) * sec.t
    ant = n_ang * (sec.leg - g1 - (b.lines - 0.5) * hole) * sec.t
    out.append(_rename(ke.block_shear(agv, anv, ant, st.Fy, st.Fu, T, method, 1.0, combo),
                       pre + "angle_block_shear"))
    out.extend(_rename(r, pre + "bolt_" + r.id.split(".")[-1])
               for r in kb.bolt_spacing_checks(b.bolt, b.pitch, b.end, sec.t))
    # edge distances on the gusset: beyond the last bolt and to the sides of the tongue
    out.extend(_rename(r, pre + "gusset_bolt_" + r.id.split(".")[-1])
               for r in kb.bolt_spacing_checks(b.bolt, None, min(edge_g, g.side), g.thickness)
               if r.id == "bolt.min_edge")
    return out


def _angle_weld_checks(brace: Brace, w: AngleWelds, P: float, method: Method, combo: str,
                       st: SteelGrade, gs: SteelGrade) -> list[CheckResult]:
    """Angles welded to the gusset: rupture with shear lag, fillets and the base metal of
    the legs and of the gusset along the longitudinal fillets.

    The fillets are taken as concentric: §J1.7 does not ask to balance the end welds of
    single and double angles under static loads."""
    sec, pre = brace.section, f"{brace.prefix}."
    n_ang = 2 if sec.kind is BraceKind.DOUBLE_ANGLE else 1
    clause = f"{SPEC} §D3, Table D3.1 Case {2 if w.end else 4}"
    c = Calc(method, combo)
    c.step("l", r"\frac{l_1 + l_2}{2}", w.mean, Kind.LENGTH, clause,
           l_1=(w.heel, Kind.LENGTH), l_2=(w.toe, Kind.LENGTH))
    U = c.step("U", r"1 - \bar{x}/l" if w.end else
               r"\frac{3 l^2}{3 l^2 + b^2}\left(1 - \frac{\bar{x}}{l}\right)",
               _angle_weld_lag(brace), clause=clause, x=(sec.xbar, Kind.LENGTH),
               b=(sec.leg, Kind.LENGTH))
    ae = c.step("A_e", "U A_g", U * sec.area, Kind.AREA, clause, A_g=(sec.area, Kind.AREA))
    rn = c.step("R_n", "F_u A_e", st.Fu * ae, Kind.FORCE, f"{SPEC} Eq. D2-2")
    out = [c.result(pre + "member_rupture", clause, max(P, 0.0),
                    c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause), Kind.FORCE)]
    lengths = [kw.fillet_effective_length(brace.weld, x, True) for x in (w.heel, w.toe)]
    across = sec.leg if w.end else 0.0
    out.append(_rename(kw.fillet_weld_group_concentric(
        brace.weld, ELECTRODES[brace.electrode].FEXX, n_ang * sum(lengths), n_ang * across,
        abs(P), method, combo), pre + "brace_weld"))
    # base metal along the longitudinal fillets, with their part of the force by length; the
    # transverse fillet is stiffer and takes more, so this part is on the safe side
    along = w.heel + w.toe
    share = abs(P) * along / (along + across)
    out.append(_rename(ke.shear_rupture(n_ang * sec.t * along, st.Fu, share, method, combo),
                       pre + "angle_base_metal"))
    tg = brace.gusset.thickness
    out.append(_rename(ke.shear_yielding(tg * along, gs.Fy, share, method, combo),
                       pre + "gusset_shear_yield"))
    out.append(_rename(ke.shear_rupture(tg * along, gs.Fu, share, method, combo),
                       pre + "gusset_shear_rupture"))
    out.extend(_rename(r, pre + "weld_" + r.id.split(".")[-1])
               for r in kw.fillet_size_checks(brace.weld, min(w.heel, w.toe), min(sec.t, tg),
                                              sec.t))
    return out


K_LAP = 1.2
"""Effective length factor of a plate fixed at both ends whose ends can move sideways."""


def _lap_checks(brace: Brace, lap: LapPlate, P: float, method: Method, combo: str,
                library: Library, ec: float, on_axis: bool = False) -> list[CheckResult]:
    """Plate in the slot of an HSS and its bolts to one side of the gusset."""
    b, g, pre = brace.bolt_group, brace.gusset, f"{brace.prefix}."
    ps, gs = steel_grade(lap.grade, library), steel_grade(g.grade, library)
    t, T = lap.thickness, max(P, 0.0)
    hole = b.bolt.hole_dimensions[0] + SIXTEENTH
    spread = (b.lines - 1) * b.gage
    side = (lap.width - spread) / 2
    out = [_bolt_group(brace, P, t, ps.Fu, b.end, 1, method, combo, pre + "bolts_lap")]
    edge_g = _gusset_bolt_edge(brace, ec)
    out.append(_bolt_group(brace, P, g.thickness, gs.Fu, edge_g, 1, method, combo,
                           pre + "bolts_gusset"))
    # the plate, on the width that the bolts reach
    clause = f"{MANUAL} Part 9 (Whitmore); {SPEC} §J4.1"
    lw = min(lap.width, spread + 2 * (b.rows - 1) * b.pitch * TAN30)
    c = Calc(method, combo)
    we = c.step("l_{w,e}", r"\min(b_p,\ (n_l - 1) g + 2 l \tan 30^\circ)", lw, Kind.LENGTH, clause,
                b_p=(lap.width, Kind.LENGTH))
    rn = c.step("R_n", "F_y l_{w,e} t_p", ps.Fy * we * t, Kind.FORCE, clause,
                t_p=(t, Kind.THICKNESS))
    out.append(c.result(pre + "lap_yield", clause, T,
                        c.available(rn, TENSION_YIELD, Kind.FORCE, clause), Kind.FORCE))
    c = Calc(method, combo)
    an = c.step("A_e", r"\min\left[(l_{w,e} - n_l (d_h + 1/16)) t_p,\ 0.85 l_{w,e} t_p\right]",
                min(we - b.lines * hole, 0.85 * we) * t, Kind.AREA, clause)
    rn = c.step("R_n", "F_u A_e", ps.Fu * an, Kind.FORCE, clause)
    out.append(c.result(pre + "lap_rupture", clause, T,
                        c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause), Kind.FORCE))
    if b.lines >= 2:
        # shear along the outer lines, tension between them or from them to the sides
        lgv = b.end + (b.rows - 1) * b.pitch
        ant = min((b.lines - 1) * (b.gage - hole), 2 * side - hole)
        out.append(_rename(ke.block_shear(2 * lgv * t, 2 * (lgv - (b.rows - 0.5) * hole) * t,
                                          ant * t, ps.Fy, ps.Fu, T, method, 1.0, combo),
                           pre + "lap_block_shear"))
    if P < 0:
        out += _lap_compression(brace, lap, -P, method, combo, library, ec, on_axis)
    out.extend(_rename(r, pre + "bolt_" + r.id.split(".")[-1])
               for r in kb.bolt_spacing_checks(b.bolt, b.pitch, min(b.end, side),
                                               min(t, g.thickness)))
    if b.lines >= 2:
        out.extend(_rename(r, pre + "bolt_gage_" + r.id.split(".")[-1])
                   for r in kb.bolt_spacing_checks(b.bolt, b.gage, None, min(t, g.thickness)))
    out.extend(_rename(r, pre + "gusset_bolt_" + r.id.split(".")[-1])
               for r in kb.bolt_spacing_checks(b.bolt, None, min(edge_g, g.side), g.thickness)
               if r.id == "bolt.min_edge")
    return out


def _lap_compression(brace: Brace, lap: LapPlate, C: float, method: Method, combo: str,
                     library: Library, ec: float,
                     on_axis: bool = False) -> list[CheckResult]:
    """Plate and gusset under the compression ``C`` and the moment of the lap.

    The two plates act as one member from the supported edges of the gusset to the tube,
    fixed at both ends and free to sway: L_c = 1.2 L, with a moment C (t_p + t_g)/2 shared
    by their stiffness, not less than 10 % to either (Australian Steel Institute Tech Note
    TN003), magnified by the second-order effect. Each plate is a member of Specification
    H1.1.
    """
    clause = f"{SPEC} §H1.1, §J4.4; ASI TN003 (eccentric cleats)"
    g, j = brace.gusset, joint_of(brace)
    lw, lw_in, _, lavg = whitmore(brace, ec)
    free = max(lavg, axis_length(brace, ec)) if on_axis else lavg
    length = free + brace.section_end - j.s_end
    wp = min(lap.width, lw)
    parts = [("lap", wp, lap.thickness, steel_grade(lap.grade, library)),
             ("gusset", lw_in, g.thickness, steel_grade(g.grade, library))]
    stiff = [w * t**3 for _, w, t, _ in parts]
    e = (lap.thickness + g.thickness) / 2
    out = []
    for i, (key, w, t, st) in enumerate(parts):
        c = Calc(method, combo)
        L = c.step("L", (r"\max(L_{avg}, L_1)" if on_axis else "L_{avg}")
                   + r" + \text{first bolt to the tube}", length, Kind.LENGTH, clause)
        lc = c.step("L_c", "1.2 L", K_LAP * L, Kind.LENGTH, clause)
        slender = c.step("L_c/r", r"L_c \sqrt{12}/t", lc * math.sqrt(12) / t, clause=clause,
                         t=(t, Kind.THICKNESS))
        area = max(w, 0.0) * t
        share = c.step("k_M", r"\max\left(0.1,\ \frac{b t^3}{\Sigma b t^3}\right)",
                       max(0.1, stiff[i] / sum(stiff)) if sum(stiff) > 0 else 1.0, clause=clause,
                       b=(w, Kind.LENGTH))
        m1 = c.step("M_1", r"k_M C \frac{t_p + t_g}{2}", share * C * e, Kind.MOMENT, clause,
                    C=(C, Kind.FORCE), e=(e, Kind.LENGTH))
        a = 1.0 if method is Method.LRFD else 1.6
        pe = c.step("P_e", r"\frac{\pi^2 E b t^3}{12 L_c^2}",
                    math.pi**2 * st.E * area * t * t / 12 / lc**2, Kind.FORCE, clause)
        if a * C >= pe or area <= 0:
            out.append(c.result(f"{brace.prefix}.{key}_eccentric", clause, a * C, pe,
                                Kind.FORCE))
            continue
        mr = c.step("M_r", r"\frac{M_1}{1 - \alpha C/P_e}", m1 / (1 - a * C / pe), Kind.MOMENT,
                    clause, alpha=(a, Kind.DIMENSIONLESS))
        pc = c.step("P_c", r"\text{available strength, J4.4}",
                    ke.compression(area, st.Fy, slender, C, method, combo).capacity, Kind.FORCE,
                    clause)
        mc = c.available(c.step("M_n", r"F_y b t^2/4", st.Fy * area * t / 4, Kind.MOMENT, clause),
                         FLEXURE, Kind.MOMENT, clause, "M_n")
        p = C / pc
        ratio = c.step(r"\eta", r"\frac{C}{P_c} + \frac{8}{9}\frac{M_r}{M_c}" if p >= 0.2 else
                       r"\frac{C}{2 P_c} + \frac{M_r}{M_c}",
                       p + 8 / 9 * mr / mc if p >= 0.2 else p / 2 + mr / mc, clause=clause)
        out.append(c.result(f"{brace.prefix}.{key}_eccentric", clause, ratio, 1.0,
                            Kind.DIMENSIONLESS))
    return out


def _gusset_bolt_edge(brace: Brace, ec: float) -> float:
    """From the outermost bolt to the edge of the gusset along the brace axis."""
    f = frame_of(brace, ec)
    p = f.at(joint_of(brace).s_start)
    poly = gusset_polygon(brace, ec)
    return _exit(poly, p, f.e) if _inside(poly, p) else 0.0


def bolt_strength(b: BraceBolts, P: float, t: float, Fu: float, edge: float, planes: int,
                  method: Method, combo: str, check_id: str, groups: int = 1,
                  factor: float = 1.0) -> CheckResult:
    """Strength of ``groups`` equal bolt groups on one part: Σ min(shear, bearing, tearout)
    of each bolt (Manual Part 7). Tearout uses the edge only in tension. ``factor`` reduces
    the shear of the bolts for fillers (§J5.2)."""
    bolt, lines = b.bolt, groups * b.lines
    clause = f"{SPEC} §J3.7, §J3.11"
    c = Calc(method, combo)
    dh = bolt.hole_dimensions[0]
    shear = c.step("r_v", r"n_s F_{nv} A_b", planes * bolt.Fnv * bolt.area, Kind.FORCE, clause,
                   n_s=(planes, Kind.DIMENSIONLESS))
    if factor < 1.0:
        shear = c.step("r_v", r"k_{fill} r_v", factor * shear, Kind.FORCE, f"{SPEC} §J5.2(a)",
                       k_fill=(factor, Kind.DIMENSIONLESS))
    bearing = c.step("r_b", "2.4 d t F_u", 2.4 * bolt.diameter * t * Fu, Kind.FORCE, clause,
                     t=(t, Kind.THICKNESS), F_u=(Fu, Kind.STRESS))
    if P > 0:
        lc_end = c.step("l_{c,edge}", r"l_e - d_h/2", edge - dh / 2, Kind.LENGTH, clause,
                        l_e=(edge, Kind.LENGTH))
        lc_in = c.step("l_{c,inner}", "s - d_h", b.pitch - dh, Kind.LENGTH, clause)
        end = min(shear, bearing, 1.2 * max(lc_end, 0.0) * t * Fu)
        inner = min(shear, bearing, 1.2 * lc_in * t * Fu)
        rn = c.step("R_n", r"n_l\left[r_{edge} + (n-1) r_{inner}\right],\ "
                    r"r = \min(r_v, r_b, 1.2 l_c t F_u)",
                    lines * (end + (b.rows - 1) * inner), Kind.FORCE, clause)
    else:
        rn = c.step("R_n", r"n_l\,n\,\min(r_v, r_b)", lines * b.rows * min(shear, bearing),
                    Kind.FORCE, clause)
    cap = c.available(rn, BOLT, Kind.FORCE, clause)
    return c.result(check_id, clause, abs(P), cap, Kind.FORCE)


def _bolt_group(brace: Brace, P: float, t: float, Fu: float, edge: float,
                planes: int, method: Method, combo: str, check_id: str) -> CheckResult:
    """:func:`bolt_strength` of the bolts of an angle brace or of the plate of an HSS."""
    return bolt_strength(brace.bolt_group, P, t, Fu, edge, planes, method, combo, check_id)


def check_brace_end(brace: Brace, P: float, ec: float, column_face: float | None = 0.0,
                    method: Method = Method.LRFD, combo: str = "",
                    library: Library = None,
                    steel: SteelGrade | None = None,
                    on_axis: bool = False) -> list[CheckResult]:
    """Checks of the end of the brace, its joint and the gusset around the joint for the
    brace force ``P`` (tension positive). The interfaces of the gusset with the beam, the
    column or a base plate belong to the connection.

    ``ec`` is the distance from the work point to the edge ``u = 0``, ``column_face`` the
    position ``u`` of the column face (0 or negative; None: no column) and ``steel``
    replaces the steel of
    the brace, e.g. with its expected properties. ``on_axis``: the gusset buckles with the
    length on the axis of the brace when it is longer than Thornton's average, as in the
    published examples of special frames (:mod:`.seismic`).
    """
    g = brace.gusset
    pre = f"{brace.prefix}."
    gs = steel_grade(g.grade, library)
    if brace.w_end is not None:
        from openconex.connections.bracing import wbrace

        out = wbrace.check_w_end(brace, P, ec, method, combo, library, steel)
    else:
        out = _member_checks(brace, P, method, combo, library, ec, steel, on_axis)
    lw, lw_in, _, lavg = whitmore(brace, ec)
    # Whitmore in tension and compression
    clause = f"{MANUAL} Part 9 (Whitmore); {SPEC} §J4.1(a)"
    c = Calc(method, combo)
    c.step("l_w", r"b_0 + 2 l \tan 30^\circ", lw, Kind.LENGTH, clause)
    lwe = c.step("l_{w,e}", r"\text{inside the gusset}", lw_in, Kind.LENGTH, clause)
    rn = c.step("R_n", "F_y l_{w,e} t_g", gs.Fy * lwe * g.thickness, Kind.FORCE, clause,
                t_g=(g.thickness, Kind.THICKNESS))
    out.append(c.result(pre + "whitmore_yield", clause, max(P, 0.0),
                        c.available(rn, TENSION_YIELD, Kind.FORCE, clause), Kind.FORCE))
    if brace.bolts is not None:
        b = brace.bolt_group
        hole = b.bolt.hole_dimensions[0] + SIXTEENTH
        clause = f"{MANUAL} Part 9 (Whitmore); {SPEC} §J4.1(b)"
        c = Calc(method, combo)
        an = c.step("A_n", r"(l_{w,e} - n_l (d_h + 1/16)) t_g",
                    (lw_in - b.lines * hole) * g.thickness, Kind.AREA, clause)
        rn = c.step("R_n", "F_u A_n", gs.Fu * an, Kind.FORCE, clause)
        out.append(c.result(pre + "whitmore_rupture", clause, max(P, 0.0),
                            c.available(rn, TENSION_RUPTURE, Kind.FORCE, clause), Kind.FORCE))
    if P < 0:
        clause = f"{SPEC} §J4.4; {MANUAL} Part 9 (Whitmore); Thornton (1984)"
        c = Calc(method, combo)
        l1 = axis_length(brace, ec)
        if on_axis and l1 > lavg:
            lc = c.step("L_c", "K L_1", g.k * l1, Kind.LENGTH, clause,
                        K=(g.k, Kind.DIMENSIONLESS), L_1=(l1, Kind.LENGTH))
        else:
            lc = c.step("L_c", r"K \frac{L_1 + L_2 + L_3}{3}", g.k * lavg, Kind.LENGTH, clause,
                        K=(g.k, Kind.DIMENSIONLESS))
        slender = c.step("L_c/r", r"L_c \sqrt{12}/t_g", lc * math.sqrt(12) / g.thickness,
                         clause=clause)
        r = ke.compression(lw_in * g.thickness, gs.Fy, slender, -P, method, combo)
        r = r.model_copy(update={"steps": tuple(c.steps) + r.steps})
        out.append(_rename(r, pre + "whitmore_buckling"))
    # block shear of the gusset
    if brace.slotted:
        L = brace.weld_length
        agv = 2 * L * g.thickness
        out.append(_rename(ke.block_shear(agv, agv, brace.section.height * g.thickness, gs.Fy,
                                          gs.Fu, max(P, 0.0), method, 1.0, combo),
                           pre + "gusset_block_shear"))
    elif brace.fillets is not None:
        agv = (brace.fillets.heel + brace.fillets.toe) * g.thickness
        out.append(_rename(ke.block_shear(agv, agv, brace.section.leg * g.thickness, gs.Fy,
                                          gs.Fu, max(P, 0.0), method, 1.0, combo),
                           pre + "gusset_block_shear"))
    elif brace.w_end is None and brace.bolt_group.lines >= 2:
        b = brace.bolt_group
        hole = b.bolt.hole_dimensions[0] + SIXTEENTH
        lgv = _gusset_bolt_edge(brace, ec) + (b.rows - 1) * b.pitch
        agv = 2 * lgv * g.thickness
        anv = 2 * (lgv - (b.rows - 0.5) * hole) * g.thickness
        ant = ((b.lines - 1) * (b.gage - hole)) * g.thickness
        out.append(_rename(ke.block_shear(agv, anv, ant, gs.Fy, gs.Fu, max(P, 0.0), method,
                                          1.0, combo), pre + "gusset_block_shear"))
    out.extend(_detail_checks(brace, ec, column_face))
    return titled(brace, out)


def _detail_checks(brace: Brace, ec: float, column_face: float | None) -> list[CheckResult]:
    """The joint inside the gusset and the brace clear of both of its edges."""
    pre = f"{brace.prefix}."
    f = frame_of(brace, ec)
    poly = gusset_polygon(brace, ec)
    j = joint_of(brace)
    out = []
    # joint region (welds of the slot or bolt lines) inside the gusset
    outside = sum(not _inside(poly, f.at(s, t)) for s in (j.s_end, j.s_start)
                  for t in (-j.half_width, j.half_width))
    clause = GEOMETRY
    c = Calc(Method.LRFD)
    c.step(r"n_{out}", r"\text{corners of the joint outside the gusset}", outside,
           clause=clause)
    out.append(c.result(pre + "joint_inside", clause, float(outside > 0),
                        float(outside == 0), Kind.DIMENSIONLESS))
    # corners of the brace end: above the edge and away from the column
    sec = brace.section
    corners = end_corners(brace, ec)
    heel = _half_widths(brace)[1]
    lay = reinforcement_layout(brace)
    if lay is not None and sec.kind not in (BraceKind.HSS, BraceKind.W):
        # the plate on the outstanding leg stands out of the heel
        corners.append(f.at(lay.s_reduced - brace.plates.before,
                            -heel - brace.plates.thickness))
    c = Calc(Method.LRFD)
    gap = c.step("g_b", r"\text{brace end to the beam or plate}", min(p[1] for p in corners),
                 Kind.LENGTH, clause)
    if column_face is not None:
        gap = min(gap, c.step("g_c", r"\text{brace end to the column}",
                              min(p[0] for p in corners) - column_face, Kind.LENGTH, clause))
    out.append(c.result(pre + "clearance", clause, CLEARANCE, gap, Kind.LENGTH))
    if brace.lap is not None:
        # the tube stays off the gusset, and the plate shows on both sides for the welds
        reach = [(u - f.wp[0]) * f.e[0] + (w - f.wp[1]) * f.e[1] for u, w in poly
                 if abs((u - f.wp[0]) * f.n[0] + (w - f.wp[1]) * f.n[1]) <= sec.height / 2]
        reach += [j.s_start + _exit(poly, f.at(j.s_start, t), f.e)
                  for t in (-sec.height / 2, 0.0, sec.height / 2)
                  if _inside(poly, f.at(j.s_start, t))]
        c = Calc(Method.LRFD)
        gt = c.step("g_t", r"\text{end of the tube to the gusset}",
                    brace.section_end - max(reach, default=0.0), Kind.LENGTH, clause)
        out.append(c.result(pre + "tube_clearance", clause, CLEARANCE, gt, Kind.LENGTH))
        c = Calc(Method.LRFD)
        need = c.step("b_{min}", "H + 2w", sec.height + 2 * brace.weld, Kind.LENGTH, clause,
                      H=(sec.height, Kind.LENGTH), w=(brace.weld, Kind.THICKNESS))
        out.append(c.result(pre + "lap_width", clause, need, brace.lap.width, Kind.LENGTH))
    return out


