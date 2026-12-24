# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""I-shaped beam continuous over a W or HSS column (AISC 360-22, Design Guide 24 §6.1).

Configurations (see ``docs/tecnico/04-verificaciones.md``):

* VC-1: cap plate welded to the column and bolted to the beam bottom flange.
* VC-2: VC-1 with stiffeners on both sides of the beam web.
* VC-3: beam welded to the cap plate or directly to the column, no bolts.
* VC-4: any of them near the end of the beam (``BeamAtColumn.end_distance``).
* VC-5: any of them with a beam sloped along its axis (``BeamOnColumn.slope``): the cap
  plate follows the beam and the vertical column is cut on a bevel.
* VC-7 and VC-8: any of them with a beam of variable depth, tapered or haunched
  (``BeamAtColumn.profile``, see :mod:`.variable_depth`).

The beam is a rolled or built-up I-shape; ``shape`` is its section over the column.

Axes: x along the beam, y across it, z up. Forces (:class:`SupportForces`): the shear that
each side of the beam brings down to the column (positive pushes it down), the beam moment
on each side (positive puts the bottom flange in tension), and forces along and across the
beam. Equilibrium gives the forces at the top of the column (:func:`column_forces`). With a
sloped beam all of them are in beam axes (x along the slope, z perpendicular to it), at the
point where the axes of the beam and of the column cross; :func:`from_vertical` turns
vertical and horizontal forces into them.

Load path:

1. Lateral restraint. The top of the column and the bottom flange, compressed by the
   negative moment, need a lateral brace (DG24 §6.1). It is given either by a brace to the
   bottom flange or by full-depth stiffeners that extend the column to the braced top
   flange. Required strength and stiffness: Appendix 6, column point brace (§6.2.2) plus
   beam lateral point brace (§6.3.1b), added as §6.4(b) does for a beam-column. In the
   second case the force times the beam depth is a moment M_x in the joint, and the
   stiffness is that of the stiffeners in series with the column, pinned at its base. A
   support without either does not comply. §J10.4 does not apply to a restrained support.
2. Moment in the plane of the beam: the bolts turn about the face of the column in
   compression (DG24 Example 6.1, :func:`openconex.kernel.bolt_normal.pivot_tensions`);
   without tension in the bolts both faces share the force.
3. Beam web over each column face: bearing length t + 5 t_p (§J10.2, §J10.3), and the total
   compression over the whole column.
4. Column wall under the cap plate: only the strip 2 k_1 + 5 t_f + 5 t_p of the face under
   the beam web works (DG24 §6.1, §7.1), or the width of the stiffeners placed over it. A
   round HSS takes the same strip of its circumference. In a W column turned 90° the strip
   crosses its web, and its flanges work only when the strip reaches them.
5. Moment across the beam: tension in one column of bolts, bending of the stiffeners as a
   cantilever from the bottom flange (or of the bare web), and the column.
6. Sloped beam: the plate, the bolts, the beam and the welds are checked in beam axes, where
   a vertical reaction R leaves R sin(theta) along the plate; the column is checked in its
   own axes. Its footprint is longer by 1/cos(theta) and its fillet has the throat of the
   skewed T-joint. The stiffeners are perpendicular to the flanges.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from openconex.connections.beam_on_column.variable_depth import (
    VariableDepth,
    elastic_section,
    variable_depth_checks,
)
from openconex.connections.column_on_beam.support import (
    BasePlate,
    BearingStiffeners,
    ColumnSection,
    ColumnWeld,
)
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import BoltSpec, HSSShape, IShape
from openconex.kernel import bolts, elements, local, prying, welds
from openconex.kernel import w_member as km
from openconex.kernel.bolt_normal import BoltRow, pivot_tensions
from openconex.kernel.design import FLEXURE, SHEAR_YIELD, SPEC, Calc, Resistance
from openconex.units import Kind, from_internal

__all__ = [
    "BeamAtColumn",
    "BeamOnColumn",
    "CapBolts",
    "ColumnTopForces",
    "FlangeBrace",
    "SupportForces",
    "check_beam_on_column",
    "check_beam_on_column_envelope",
    "column_forces",
    "detailing_checks",
    "from_vertical",
]

PREFIX = "beam_on_column"
DG24 = "AISC Design Guide 24, 2nd ed."
DG13 = "AISC Design Guide 13"
APP6 = f"{SPEC} Appendix 6"
BEARING = Resistance(0.75, 2.00)
CRIPPLING = Resistance(0.75, 2.00)
BRACING = Resistance(0.75, 2.00)
MAX_SLOPE = 15.0
"""Largest slope of the beam [degrees]."""
D = Kind.DIMENSIONLESS


# ---------------------------------------------------------------- model

@dataclass(frozen=True)
class CapBolts:
    """Four bolts, one row on each side of the column."""

    bolt: BoltSpec
    spacing: float
    """Between the two rows, along the beam."""
    gage: float
    """Between the two columns, across the beam."""
    slip_critical: bool = False
    pretension: float = 0.0


@dataclass(frozen=True)
class FlangeBrace:
    """Lateral brace of the beam bottom flange at the column (kicker, joist bottom chord
    extension), designed elsewhere."""

    strength: float
    """Available strength for the method of the combinations [N]."""
    stiffness: float
    """[N/mm]"""


@dataclass(frozen=True)
class BeamAtColumn:
    shape: IShape
    """Section over the column (rolled or built-up)."""
    flange_brace_spacing: float
    """L_br of the bottom flange: distance to its next lateral brace (the longer side)."""
    top_flange_braced: bool = True
    """The roof or a purlin holds the top flange laterally at the column."""
    end_distance: float | None = None
    """Distance from the column axis to the end of the beam; None in the span."""
    k1: float | None = None
    """Half width of the web with its fillets; t_w/2 + (k_des - t_f) by default."""
    Cd: float = 1.0
    """C_d of §6.3.1a: 1.0, or 2.0 for the brace closest to the inflection point of a beam in
    double curvature."""
    profile: VariableDepth | None = None
    """How the depth falls next to the column; None for a prismatic beam."""

    @property
    def half_web(self) -> float:
        s = self.shape
        return self.k1 if self.k1 is not None else s.tw / 2 + max(s.k_des - s.tf, 0.0)


@dataclass(frozen=True)
class SupportForces:
    V_left: float = 0.0
    V_right: float = 0.0
    M_left: float = 0.0
    M_right: float = 0.0
    P_top: float = 0.0
    """Load on the top flange right over the column (positive down)."""
    Hx: float = 0.0
    """Along the beam, from the beam to the column, at mid-depth."""
    Hy: float = 0.0
    """Across the beam, at the top flange."""


@dataclass(frozen=True)
class ColumnTopForces:
    P: float
    """Perpendicular to the cap plate, compression positive."""
    Vx: float
    Vy: float
    Mx: float
    """About the beam axis, without the bracing force (absolute value)."""
    My: float
    """In the plane of the beam; positive compresses the +x side."""
    N: float
    """Compression along the column; P unless the beam is sloped."""
    V: float
    """Shear of the column in the plane of the beam; Vx unless the beam is sloped."""


@dataclass(frozen=True)
class BeamOnColumn:
    column: ColumnSection
    beam: BeamAtColumn
    weld: ColumnWeld
    column_length: float
    """Unbraced length of the column across the beam (L_br of §6.2.2), the actual one (§6.4(b))."""
    plate: BasePlate | None = None
    bolts: CapBolts | None = None
    plate_weld: float = 0.0
    """Fillet weld of the plate to both edges of the beam flange (VC-3 with plate)."""
    stiffeners: BearingStiffeners | None = None
    """``pairs`` = 2 over the column faces; 1 on its axis."""
    stiffener_flange_weld: float = 0.0
    """Fillet weld of the stiffeners to the bottom flange, on both faces."""
    brace: FlangeBrace | None = None
    eccentricity: float = 0.0
    """Offset of the column axis from the beam web, along y."""
    milled: bool = False
    deformation_considered: bool = True
    slope: float = 0.0
    """Angle of the beam with the horizontal [degrees], positive when it rises toward +x."""

    def __post_init__(self) -> None:
        if abs(self.slope) > MAX_SLOPE + 1e-9:
            raise ValueError("the slope of the beam is limited to 15 degrees")
        plate, col = self.plate, self.footprint
        if self.bolts is not None and plate is None:
            raise ValueError("the bolts need a cap plate")
        if plate is not None:
            if self.bolts is None and self.plate_weld <= 0:
                raise ValueError("the cap plate needs bolts or a weld to the beam")
            if (col.length > plate.length + 1e-9
                    or col.width + 2 * abs(self.eccentricity) > plate.width + 1e-9):
                raise ValueError("the column does not fit under the cap plate")
        if self.bolts is not None and self.bolts.spacing <= col.length:
            raise ValueError("the bolts must lie outside the column along the beam")
        if self.column_length <= 0 or self.beam.flange_brace_spacing <= 0:
            raise ValueError("the unbraced lengths must be positive")
        if self.beam.profile is not None:
            self.beam.profile.bottom(self.beam.shape)
            haunch, end = self.beam.profile.haunch, self.beam.end_distance
            if haunch is not None and (haunch.left == 0 or (haunch.right == 0 and (
                    end is None or end > self.beam.profile.flat / 2))):
                raise ValueError("a side without a haunch must end over the flat bottom flange")

    @property
    def configuration(self) -> str:
        end = self.beam.end_distance
        if end is not None and end < self.beam.shape.d:
            return "VC-4"
        if self.bolts is None:
            return "VC-3"
        return "VC-2" if self.stiffeners is not None else "VC-1"

    @property
    def cos(self) -> float:
        return math.cos(math.radians(self.slope))

    @property
    def footprint(self) -> ColumnSection:
        """Section of the column cut by the plane of the cap plate. A round HSS keeps its
        circle, which is smaller than the ellipse of the cut."""
        col = self.column
        if not self.slope or col.is_round:
            return col
        shape = col.shape
        size = {"d": shape.d, "bf" if isinstance(shape, IShape) else "width": shape.bf}
        key = "d" if col.web_along_beam else next(k for k in size if k != "d")
        size[key] /= self.cos
        scaled = shape.model_copy(update=size)
        return replace(col, shape=scaled)

    @property
    def weld_throat(self) -> float:
        """Throat of the column fillet: in the faces across a sloped beam the acute dihedral
        angle is psi = 90 - |slope|; w cos(psi/2) on that side and w sin(psi/2) on the obtuse
        one. The mean with fillets on both faces (W), the smaller one with one (HSS)."""
        half = math.radians(90.0 - abs(self.slope)) / 2
        a, b = math.cos(half), math.sin(half)
        return self.weld.size * ((a + b) / 2 if self.column.is_w else min(a, b))

    @property
    def tp(self) -> float:
        return self.plate.thickness if self.plate is not None else 0.0

    @property
    def turned(self) -> bool:
        """W column with its web across the beam."""
        return self.column.is_w and not self.column.web_along_beam

    @property
    def full_stiffeners(self) -> bool:
        return self.stiffeners is not None and self.stiffeners.full_depth

    @property
    def aligned(self) -> bool:
        """The stiffeners stand over the parts of the column that take the force."""
        return self.stiffeners is not None and (self.stiffeners.pairs == 2) != self.turned


# ---------------------------------------------------------------- helpers

def _tag(check: CheckResult, key: str) -> CheckResult:
    return check.model_copy(update={"id": f"{PREFIX}.{key}", "text_id": f"check.{PREFIX}.{key}"})


def _off(check: CheckResult) -> CheckResult:
    return check.model_copy(update={"applicable": False})


def _worst(results: list[CheckResult]) -> CheckResult:
    return max(results, key=lambda r: r.ratio)


def _near(conn: BeamOnColumn, distance: float) -> bool:
    end = conn.beam.end_distance
    return end is not None and end < distance


@dataclass(frozen=True)
class _Section:
    A: float
    Sx: float
    Sy: float
    Ix: float


def _section(col: ColumnSection) -> _Section:
    cells = col.cells()
    ix = sum(y * y * a for _, y, a in cells)
    iy = sum(x * x * a for x, _, a in cells)
    return _Section(sum(a for _, _, a in cells), ix / (col.width / 2), iy / (col.length / 2), ix)


@dataclass(frozen=True)
class _Face:
    """Part of the column under the beam web."""

    strip: float
    """Width across the beam that works."""
    full: bool
    """The strip covers the whole width of the column."""
    t: float
    """Thickness along the beam."""
    area: float
    pivot: float
    """Distance from the column axis to the line of compression."""
    arm: float
    """Between the two faces."""
    single: bool
    """One line of support on the axis (turned W with a narrow strip)."""


def _face(conn: BeamOnColumn) -> _Face:
    col, s = conn.footprint, conn.beam.shape
    strip = 2 * conn.beam.half_web + 5 * s.tf + 5 * conn.tp
    if conn.aligned and conn.stiffeners is not None:
        strip = max(strip, min(2 * conn.stiffeners.width + s.tw, s.bf) + 5 * conn.tp)
    # the strip is centred on the beam web, the column may be offset
    half = min(strip / 2, col.width / 2 - abs(conn.eccentricity))
    strip = max(2 * half, 1e-6)
    full = strip >= col.width - 1e-6
    t = col.face_thickness
    if conn.turned:
        shape = col.shape
        assert isinstance(shape, IShape)
        if not full:
            tw = shape.tw
            return _Face(strip, False, tw, tw * strip, tw / 2, 2 * tw / 3, True)
        length = min(max(5 * conn.tp, shape.tf), col.length / 2)
        return _Face(strip, True, length, 2 * shape.tf * length, col.length / 2,
                     2 * col.length / 3, False)
    along = min(strip, math.pi * col.length / 2) if col.is_round else strip
    return _Face(strip, full, t, along * t, col.length / 2, col.length - t, False)


def column_forces(conn: BeamOnColumn, f: SupportForces) -> ColumnTopForces:
    """Forces on the top of the cap plate, from the equilibrium of the joint."""
    d = conn.beam.shape.d
    P = f.V_left + f.V_right + f.P_top
    sin, tan = math.sin(math.radians(conn.slope)), math.tan(math.radians(conn.slope))
    # the column axis crosses the beam axis d/2 tan(slope) up the slope from the plate centre
    My = f.M_left - f.M_right + (f.Hx + P * tan) * d / 2
    Mx = abs(f.Hy) * d + abs(P * conn.eccentricity)
    return ColumnTopForces(P, f.Hx, abs(f.Hy), Mx, My, P * conn.cos - f.Hx * sin,
                           P * sin + f.Hx * conn.cos)


def from_vertical(f: SupportForces, slope: float) -> SupportForces:
    """Forces in the axes of a beam with that slope [degrees] from ``f``, whose shears and
    ``P_top`` are vertical and whose ``Hx`` is horizontal, all through the point where the
    axes of the beam and of the column cross. The part of ``Hx`` perpendicular to the beam is
    shared by both sides."""
    a = math.radians(slope)
    sin, cos = math.sin(a), math.cos(a)
    push = f.Hx * sin / 2
    return replace(f, V_left=f.V_left * cos + push, V_right=f.V_right * cos + push,
                   P_top=f.P_top * cos,
                   Hx=f.Hx * cos - (f.V_left + f.V_right + f.P_top) * sin)


# ---------------------------------------------------------------- restraint

def _bracing_demand(conn: BeamOnColumn, P: float, f: SupportForces, c: Calc
                    ) -> tuple[float, float, float]:
    """(P_br of the column, total P_br, total stiffness), Appendix 6 §6.2.2 and §6.3.1b."""
    b = conn.beam
    clause = f"{APP6} §6.2.2, §6.3.1b"
    pr = c.step("P_r", r"\max(P, 0)", max(P, 0.0), Kind.FORCE, clause)
    mr = c.step("M_r", r"\text{moment that compresses the bottom flange}",
                max(-f.M_left, -f.M_right, 0.0), Kind.MOMENT, clause)
    ho = b.shape.d - b.shape.tf
    p1 = c.step("P_{br,c}", "0.01 P_r", 0.01 * pr, Kind.FORCE, f"{APP6} §6.2.2")
    p2 = c.step("P_{br,b}", r"0.02 \frac{M_r C_d}{h_o}", 0.02 * mr * b.Cd / ho, Kind.FORCE,
                f"{APP6} §6.3.1b", C_d=(b.Cd, D), h_o=(ho, Kind.LENGTH))
    total = c.step("P_{br}", "P_{br,c} + P_{br,b}", p1 + p2, Kind.FORCE, clause)
    lrfd = c.method is Method.LRFD
    k = 1 / BRACING.phi if lrfd else BRACING.omega
    beta = c.step(r"\beta_{br}", (r"\frac{1}{\phi}" if lrfd else r"\Omega")
                  + r"\left(\frac{8 P_r}{L_{br,c}} + \frac{10 M_r C_d}{L_{br,b} h_o}\right)",
                  k * (8 * pr / conn.column_length
                       + 10 * mr * b.Cd / (b.flange_brace_spacing * ho)),
                  Kind.FORCE_PER_LENGTH, clause, L_br_c=(conn.column_length, Kind.LENGTH),
                  L_br_b=(b.flange_brace_spacing, Kind.LENGTH))
    return p1, total, beta


def _joint_stiffness(conn: BeamOnColumn, c: Calc) -> float:
    """Lateral stiffness of the column top held from the top flange."""
    st = conn.stiffeners
    assert st is not None
    s = conn.beam.shape
    clause = f"{DG24} §6.1; elastic beam theory"
    ist = c.step("I_{st}", r"n \frac{t_s (2 b_s + t_w)^3}{12}",
                 st.pairs * st.thickness * (2 * st.width + s.tw) ** 3 / 12,
                 Kind.MOMENT_OF_INERTIA, clause)
    ic = c.step("I_c", r"\text{column, about the beam axis}", _section(conn.column).Ix,
                Kind.MOMENT_OF_INERTIA, clause)
    d = s.d
    return c.step(r"\beta", r"\left[\frac{d^3}{3 E I_{st}} + \frac{d^2 L_c}{3 E I_c}\right]^{-1}",
                  1 / (d**3 / (3 * E_STEEL * ist)
                       + d**2 * conn.column_length / (3 * E_STEEL * ic)),
                  Kind.FORCE_PER_LENGTH, clause, d=(d, Kind.LENGTH),
                  L_c=(conn.column_length, Kind.LENGTH))


def _restraint(conn: BeamOnColumn, P: float, f: SupportForces, method: Method, combo: str
               ) -> tuple[list[CheckResult], float, float]:
    """Checks of the restraint, lateral force through the faying surface and moment M_x
    that the restraint puts in the joint."""
    c = Calc(method, combo)
    p1, total, beta = _bracing_demand(conn, P, f, c)
    clause = f"{APP6} §6.2.2, §6.3.1b; {DG24} §6.1"
    out: list[CheckResult] = []
    by_brace = False
    if conn.brace is not None:
        pair = [
            c.result(f"{PREFIX}.brace_strength", clause, total, conn.brace.strength, Kind.FORCE),
            c.result(f"{PREFIX}.brace_stiffness", clause, beta, conn.brace.stiffness,
                     Kind.FORCE_PER_LENGTH)]
        by_brace = all(r.ratio <= r.ratio_limit for r in pair) or not conn.full_stiffeners
        out += pair if by_brace else [_off(r) for r in pair]
    if conn.full_stiffeners:
        have = _joint_stiffness(conn, c)
        r = c.result(f"{PREFIX}.joint_stiffness", clause, beta, have, Kind.FORCE_PER_LENGTH)
        out.append(_off(r) if by_brace else r)
    c = Calc(method, combo)
    clause = f"{DG24} §6.1; {APP6}"
    missing = c.step("n", r"\text{missing restraints: top flange; brace or full-depth stiffeners}",
                     float(not conn.beam.top_flange_braced)
                     + float(conn.brace is None and not conn.full_stiffeners), clause=clause)
    out.insert(0, c.result(f"{PREFIX}.support_restraint", clause, missing,
                           0.0 if missing else 1.0, D))
    if by_brace or not conn.full_stiffeners:
        return out, p1, 0.0
    return out, total, total * conn.beam.shape.d


# ---------------------------------------------------------------- joint

@dataclass
class _Load:
    """Result of the moment in the plane of the beam."""

    face: float
    """Largest compression that the beam web brings to one column face."""
    wall: float
    """Part of it that stays in that face (the rest goes to the side walls or the web when
    the strip covers the whole column)."""
    total: float
    """Total compression on the beam web."""
    tension: float
    """Tension of one row of bolts, or of one face in a welded joint."""


def _bolt_tension(conn: BeamOnColumn, t: ColumnTopForces, Mx: float, face: _Face
                  ) -> tuple[_Load, float]:
    """Column faces and tension of the most loaded bolt."""
    lay = conn.bolts
    assert lay is not None
    My = abs(t.My)
    x = lay.spacing / 2
    free = 0.0
    if t.P < 0 and My <= -t.P * x:
        # both rows in tension: the plates separate
        row = -t.P / 2 + My / (2 * x)
        load = _Load(0.0, 0.0, 0.0, row)
    elif My > t.P * face.pivot:
        sol = pivot_tensions([BoltRow(-x, 2, 1.0), BoltRow(x, 2, 1.0)], -face.pivot, -t.P, My)
        load = _Load(sol.compression, sol.compression, sol.compression,
                     2 * max(sol.tensions))
    else:
        hi, wall, _ = _faces(conn, t.P, My, face)
        load = _Load(min(hi, t.P), min(wall, t.P), t.P, 0.0)
        # what is left of the compression keeps the joint closed across the beam
        free = t.P * (1 - My / (t.P * face.pivot)) if t.P > 0 else 0.0
    yc = min(face.strip, conn.beam.shape.bf) / 2
    across = max(0.0, (Mx - free * yc) / (2 * (lay.gage / 2 + yc)))
    return load, load.tension / 2 + across


def _faces(conn: BeamOnColumn, P: float, My: float, face: _Face
           ) -> tuple[float, float, float]:
    """Force on the most compressed face, the part of it that stays in the face, and force
    on the least compressed (or pulled) face."""
    if face.single:
        hi = P + My / face.arm
        return hi, hi, P - My / face.arm
    hi, lo = P / 2 + My / face.arm, P / 2 - My / face.arm
    wall = hi
    if face.full and hi > 0:
        s = _section(conn.footprint)
        wall = min(hi, (P / s.A + My / s.Sy) * face.area)
    return hi, wall, lo


def _web_checks(conn: BeamOnColumn, load: _Load, face: _Face, method: Method, combo: str
                ) -> list[CheckResult]:
    s, tp = conn.beam.shape, conn.tp
    pairs = [(load.face, face.t / conn.cos + 5 * tp), (load.total, 2 * face.pivot + 5 * tp)]
    out = [_worst([local.web_local_yielding(s, lb, F, method, _near(conn, s.d), combo)
                   for F, lb in pairs]),
           _worst([local.web_local_crippling(s, lb, F, method, _near(conn, s.d / 2), combo)
                   for F, lb in pairs])]
    out = [_tag(r, k) for r, k in zip(out, ("web_yielding", "web_crippling"), strict=True)]
    return [_off(r) for r in out] if conn.aligned else out


def _column_wall(conn: BeamOnColumn, load: _Load, face: _Face, method: Method, combo: str
                 ) -> list[CheckResult]:
    col = conn.column
    out: list[CheckResult] = []
    c = Calc(method, combo)
    clause = f"{SPEC} §J10.2, §K2.3; {DG24} §6.1"
    push = load.wall
    if conn.slope:
        # the wall takes the force along the column that has this component on the plate
        push = c.step("C", r"\frac{C_n}{\cos\theta}", load.wall / conn.cos, Kind.FORCE, clause,
                      C_n=(load.wall, Kind.FORCE), theta=(conn.slope, D))
    c.step("w", r"2k_1 + 5t_f + 5t_p \le B", face.strip, Kind.LENGTH, clause,
           k_1=(conn.beam.half_web, Kind.LENGTH), t_p=(conn.tp, Kind.THICKNESS))
    A = c.step("A_w", r"w\,t", face.area, Kind.AREA, clause, t=(face.t, Kind.THICKNESS))
    rn = c.step("R_n", "F_y A_w", col.Fy * A, Kind.FORCE, clause, F_y=(col.Fy, Kind.STRESS))
    out.append(c.result(f"{PREFIX}.column_wall_yielding", clause, push,
                        c.available(rn, SHEAR_YIELD, Kind.FORCE, clause), Kind.FORCE))
    if isinstance(col.shape, HSSShape) and not col.is_round:
        B, t = col.width, col.face_thickness
        tp = conn.tp or conn.beam.shape.tf
        lb = 2 * conn.beam.half_web
        if conn.aligned and conn.stiffeners is not None:
            lb = max(lb, 2 * conn.stiffeners.width + conn.beam.shape.tw)
        lb = min(lb, B)
        c = Calc(method, combo)
        clause = f"{SPEC} §J10.3, Eq. J10-4; {DG24} §6.1"
        rn = c.step("R_n", r"0.80 t^2\left[1 + 3\frac{l_b}{B/2}\left(\frac{t}{t_p}\right)^{1.5}"
                    r"\right]\sqrt{\frac{E F_y t_p}{t}}",
                    0.80 * t * t * (1 + 3 * lb / (B / 2) * (t / tp) ** 1.5)
                    * math.sqrt(E_STEEL * col.Fy * tp / t), Kind.FORCE, clause,
                    l_b=(lb, Kind.LENGTH), t=(t, Kind.THICKNESS), t_p=(tp, Kind.THICKNESS),
                    B=(B, Kind.LENGTH))
        out.append(c.result(f"{PREFIX}.column_wall_crippling", clause, push,
                            c.available(rn, CRIPPLING, Kind.FORCE, clause), Kind.FORCE))
    return out


def _tributary(b: float, spacing: float, edge: float | None) -> float:
    """Length of the T-stub per bolt (Manual Figure 9-4, as in DG24 Example 6.1)."""
    reach = 1.75 * b
    outer = reach if edge is None else min(edge, reach)
    return outer + min(spacing / 2, reach)


def _plate_arm(conn: BeamOnColumn, face: _Face) -> float:
    """Distance from the bolts to the support line of the plate."""
    lay = conn.bolts
    assert lay is not None
    x = lay.spacing / 2
    if conn.column.is_round:
        r = conn.column.length / 2
        return x - math.sqrt(max(r * r - (lay.gage / 2) ** 2, 0.0))
    return x - face.pivot


def _bolt_checks(conn: BeamOnColumn, T: float, v: float, row: float, face: _Face,
                 method: Method, combo: str) -> list[CheckResult]:
    lay, plate, s = conn.bolts, conn.plate, conn.beam.shape
    assert lay is not None and plate is not None
    bolt, db = lay.bolt, lay.bolt.diameter
    dh = bolt.hole_dimensions[0]
    out = [_tag(bolts.bolt_tension(bolt, T, method, combo), "bolt_tension"),
           _tag(bolts.bolt_shear(bolt, v, method, combo=combo), "bolt_shear"),
           _tag(bolts.bolt_tension_shear(bolt, T, v, method, combo=combo), "bolt_combined")]
    if lay.slip_critical:
        out.append(_tag(bolts.bolt_slip(bolt, v, method, lay.pretension, tension=T,
                                        bolts_in_tension=1, combo=combo), "bolt_slip"))
    B = bolts.bolt_tension(bolt, 0.0, method).capacity
    fu = s.material.Fu
    end = conn.beam.end_distance
    bf = (lay.gage - s.tw) / 2
    pf = _tributary(bf, lay.spacing, None if end is None else end - lay.spacing / 2)
    bp = _plate_arm(conn, face)
    pp = _tributary(bp, lay.gage, (plate.width - lay.gage) / 2)
    out.append(_tag(prying.prying_tension(B, s.tf, bf, (s.bf - lay.gage) / 2, pf, db, dh, fu, T,
                                          method, combo), "flange_prying"))
    out.append(_tag(prying.prying_tension(B, plate.thickness, bp,
                                          (plate.length - lay.spacing) / 2, pp, db, dh,
                                          plate.Fu, T, method, combo), "plate_prying"))
    lc_p = min(plate.length - lay.spacing, plate.width - lay.gage) / 2 - dh / 2
    lc_f = (s.bf - lay.gage) / 2 - dh / 2
    if end is not None:
        lc_f = min(lc_f, end - lay.spacing / 2 - dh / 2)
    for t, Fu, lc, key in ((plate.thickness, plate.Fu, lc_p, "plate"),
                           (s.tf, fu, lc_f, "flange")):
        out.append(_tag(bolts.bolt_bearing(bolt, t, Fu, v, method, conn.deformation_considered,
                                           combo=combo), f"{key}_bearing"))
        out.append(_tag(bolts.bolt_tearout(bolt, t, Fu, lc, v, method,
                                           conn.deformation_considered, combo=combo),
                        f"{key}_tearout"))
    return out + _pull_checks(conn, row, 0.0, lay.spacing / 2, method, combo)


def _pull_checks(conn: BeamOnColumn, T: float, lb: float, x: float, method: Method, combo: str
                 ) -> list[CheckResult]:
    """Beam flange and web under the tension of one row of bolts or one welded face."""
    s = conn.beam.shape
    return [_tag(local.flange_local_bending(s, T, method, _near(conn, x + 10 * s.tf), combo),
                 "flange_local_bending"),
            _tag(local.web_local_yielding(s, lb, T, method, _near(conn, x + s.d), combo),
                 "web_tension")]


def _column_weld(conn: BeamOnColumn, t: ColumnTopForces, Mx: float, Vy: float, load: _Load,
                 T: float, face: _Face, method: Method, combo: str) -> CheckResult | None:
    w = conn.weld
    if w.kind != "fillet":
        return None
    pts = conn.footprint.weld_points()
    length = sum(ds for _, _, ds in pts)
    ix = sum(y * y * ds for _, y, ds in pts)
    iy = sum(x * x * ds for x, _, ds in pts)
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-4; {DG24} §6.1"
    bend = max(Mx * abs(y) / ix + abs(t.My) * abs(x) / iy for x, y, _ in pts)
    pull = max(bend - t.P / length, 0.0)
    push = 0.0 if conn.milled else max(bend + t.P / length, 0.0)
    f1 = c.step("f_1", r"\left|\frac{P}{L_w}\right| + \frac{M_x y}{I_x} + \frac{M_y x}{I_y}",
                max(pull, push), Kind.FORCE_PER_LENGTH, clause, L_w=(length, Kind.LENGTH))
    f2 = 0.0
    if conn.bolts is not None:
        # tension of one bolt spread at 45 degrees (DG24 Example 6.1)
        lay, B = conn.bolts, conn.column.width
        le = max(min(lay.gage, lay.bolt.diameter + 2 * _plate_arm(conn, face)), 1e-6)
        le = min(le, B / 2)
        f2 = c.step("f_2", r"\frac{T}{\min(g,\ d_b + 2b,\ B/2)}", T / le,
                    Kind.FORCE_PER_LENGTH, clause, T=(T, Kind.FORCE))
    f3 = 0.0 if conn.milled else c.step("f_3", r"\frac{C}{w}", load.wall * face.t / face.area,
                                        Kind.FORCE_PER_LENGTH, clause,
                                        C=(load.wall, Kind.FORCE))
    fv = c.step("f_v", r"\frac{\sqrt{V_x^2 + V_y^2}}{L_w}", math.hypot(t.Vx, Vy) / length,
                Kind.FORCE_PER_LENGTH, clause)
    f = c.step("f", r"\sqrt{\max(f_1, f_2, f_3)^2 + f_v^2}", math.hypot(max(f1, f2, f3), fv),
               Kind.FORCE_PER_LENGTH, clause)
    size = w.size
    if conn.slope:
        te = c.step("t_e", r"w\,[\cos(\psi/2) + \sin(\psi/2)]/2" if conn.column.is_w
                    else r"w\,\sin(\psi/2)", conn.weld_throat, Kind.THICKNESS,
                    "AWS D1.1 (skewed T-joint)", w=(w.size, Kind.THICKNESS),
                    psi=(90.0 - abs(conn.slope), D))
        size = c.step("w_{eq}", r"\sqrt{2}\,t_e", te * math.sqrt(2), Kind.THICKNESS,
                      "AWS D1.1 (skewed T-joint)")
    r = welds.fillet_weld_per_length(size, w.FEXX, f, method, 0.0, combo)
    return _tag(r.model_copy(update={"steps": tuple(c.steps) + r.steps, "clause": clause}),
                "column_weld")


def _plate_weld(conn: BeamOnColumn, t: ColumnTopForces, Mx: float, Vy: float, method: Method,
                combo: str) -> CheckResult:
    plate = conn.plate
    assert plate is not None
    length = plate.length
    y = min(conn.beam.shape.bf, plate.width) / 2
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-4 (elastic method, Manual Part 8)"
    fn = c.step("f_n", r"\frac{-P}{2L_p} + \frac{3 M_y}{L_p^2} + \frac{M_x}{2 y L_p} \ge 0",
                max(-t.P / (2 * length) + 3 * abs(t.My) / length**2 + Mx / (2 * y * length), 0.0),
                Kind.FORCE_PER_LENGTH, clause, L_p=(length, Kind.LENGTH), y=(y, Kind.LENGTH))
    fv = c.step("f_v", r"\frac{\sqrt{V_x^2 + V_y^2}}{2 L_p}",
                math.hypot(t.Vx, Vy) / (2 * length), Kind.FORCE_PER_LENGTH, clause)
    r = welds.fillet_weld_per_length(conn.plate_weld, conn.weld.FEXX, math.hypot(fn, fv), method,
                                     0.0, combo)
    return _tag(r.model_copy(update={"steps": tuple(c.steps) + r.steps}), "plate_weld")


def _stiffener_checks(conn: BeamOnColumn, load: _Load, Mx: float, method: Method, combo: str
                      ) -> list[CheckResult]:
    st = conn.stiffeners
    assert st is not None
    s = conn.beam.shape
    tw, h = s.tw, s.d - 2 * max(s.k_des, s.tf)
    F = 0.0 if not conn.aligned else (load.face if st.pairs == 2 else load.total)
    M = Mx / st.pairs
    out: list[CheckResult] = []
    c = Calc(method, combo)
    clause = f"{SPEC} §J10.8, §J4.4"
    strip = (12 if _near(conn, s.d) else 25) * tw
    Ag = c.step("A_g", r"2 b_s t_s + l_w t_w", 2 * st.width * st.thickness + strip * tw,
                Kind.AREA, clause, b_s=(st.width, Kind.LENGTH),
                t_s=(st.thickness, Kind.THICKNESS), l_w=(strip, Kind.LENGTH))
    r = c.step("r", r"\sqrt{\frac{t_s (2 b_s + t_w)^3}{12 A_g}}",
               math.sqrt(st.thickness * (2 * st.width + tw) ** 3 / 12 / Ag), Kind.LENGTH, clause)
    slender = c.step("L_c/r", r"\frac{0.75 h}{r}", 0.75 * h / r, clause=clause,
                     h=(h, Kind.LENGTH))
    comp = elements.compression(Ag, min(st.Fy, s.material.Fy), slender, F, method, combo)
    out.append(_tag(comp.model_copy(update={"steps": tuple(c.steps) + comp.steps}),
                    "stiffener_compression"))
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.5, §H1.1"
    mn = c.step("M_n", r"F_y \frac{t_s (2 b_s + t_w)^2}{4}",
                st.Fy * st.thickness * (2 * st.width + tw) ** 2 / 4, Kind.MOMENT, clause)
    mc = c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n")
    p, m = comp.ratio, M / mc
    u = c.step("U", r"\frac{P_r}{P_c} + \frac{8}{9}\frac{M_r}{M_c}\ (P_r/P_c \ge 0.2),\ "
               r"\frac{P_r}{2P_c} + \frac{M_r}{M_c}\ (< 0.2)",
               p + 8 / 9 * m if p >= 0.2 else p / 2 + m, clause=clause, M_r=(M, Kind.MOMENT))
    out.append(c.result(f"{PREFIX}.stiffener_flexure", clause, u, 1.0, D))
    c = Calc(method, combo)
    clause = f"{SPEC} §J7(a), Eq. J7-1; §J10.8"
    A = c.step("A_{pb}", r"2(b_s - clip)\,t_s", 2 * (st.width - st.clip) * st.thickness,
               Kind.AREA, clause)
    rn = c.step("R_n", "1.8 F_y A_{pb}", 1.8 * min(st.Fy, s.material.Fy) * A, Kind.FORCE, clause)
    out.append(c.result(f"{PREFIX}.stiffener_bearing", clause, F,
                        c.available(rn, BEARING, Kind.FORCE, clause), Kind.FORCE))
    clear = s.d - 2 * s.tf
    length = (clear if st.full_depth else clear / 2) - 2 * st.clip
    if st.weld_size > 0:
        c = Calc(method, combo)
        clause = f"{SPEC} §J2.4; §J10.8"
        d = c.step("f", r"\frac{F}{4 (l_s - 2\,clip)}", F / (4 * length), Kind.FORCE_PER_LENGTH,
                   clause, F=(F, Kind.FORCE), l_s=(length, Kind.LENGTH))
        wr = welds.fillet_weld_per_length(st.weld_size, st.FEXX, d, method, 0.0, combo)
        out.append(_tag(wr.model_copy(update={"steps": tuple(c.steps) + wr.steps}),
                        "stiffener_weld"))
    if M > 0:
        y1, y2 = tw / 2 + st.clip, tw / 2 + st.width
        c = Calc(method, combo)
        clause = f"{SPEC} §J2.4 (elastic method, Manual Part 8)"
        i = c.step("I_w", r"\frac{4}{3}(y_2^3 - y_1^3)", 4 / 3 * (y2**3 - y1**3),
                   clause=clause, y_1=(y1, Kind.LENGTH), y_2=(y2, Kind.LENGTH))
        f = c.step("f", r"\frac{M_r y_2}{I_w}", M * y2 / i, Kind.FORCE_PER_LENGTH, clause,
                   M_r=(M, Kind.MOMENT))
        wr = welds.fillet_weld_per_length(conn.stiffener_flange_weld, st.FEXX, f, method, 0.0,
                                          combo)
        out.append(_tag(wr.model_copy(update={"steps": tuple(c.steps) + wr.steps}),
                        "stiffener_flange_weld"))
    return out


def _web_bending(conn: BeamOnColumn, Mx: float, face: _Face, method: Method, combo: str
                 ) -> CheckResult:
    """Bare web bent across the beam."""
    s = conn.beam.shape
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.5"
    b = c.step("b", r"L_c + 5t_p + 5k", 2 * face.pivot + 5 * conn.tp + 5 * s.k_des, Kind.LENGTH,
               clause)
    mn = c.step("M_n", r"F_y \frac{b t_w^2}{4}", s.material.Fy * b * s.tw**2 / 4, Kind.MOMENT,
                clause, t_w=(s.tw, Kind.THICKNESS))
    return c.result(f"{PREFIX}.web_bending", clause, Mx,
                    c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT)


def _column_section(conn: BeamOnColumn, t: ColumnTopForces, Mx: float, method: Method,
                    combo: str) -> CheckResult:
    s = _section(conn.column)
    c = Calc(method, combo)
    clause = f"{SPEC} §H2 (yielding of the section at the top)"
    if conn.slope:
        c.step("P", r"P_n\cos\theta - V_x\sin\theta", t.N, Kind.FORCE, clause,
               P_n=(t.P, Kind.FORCE), V_x=(t.Vx, Kind.FORCE), theta=(conn.slope, D))
    f = c.step("f", r"\frac{|P|}{A} + \frac{M_x}{S_x} + \frac{M_y}{S_y}",
               abs(t.N) / s.A + Mx / s.Sx + abs(t.My) / s.Sy, Kind.STRESS, clause,
               A=(s.A, Kind.AREA), S_x=(s.Sx, Kind.SECTION_MODULUS),
               S_y=(s.Sy, Kind.SECTION_MODULUS), M_x=(Mx, Kind.MOMENT))
    return c.result(f"{PREFIX}.column_section", clause, f,
                    c.available(conn.column.Fy, FLEXURE, Kind.STRESS, clause, "F_y"),
                    Kind.STRESS)


def _beam_section(conn: BeamOnColumn, f: SupportForces, load: _Load, face: _Face,
                  method: Method, combo: str) -> list[CheckResult]:
    """Section of the beam over the column; its lateral-torsional buckling belongs to the
    design of the member."""
    s = conn.beam.shape
    profile = conn.beam.profile
    if profile is None:
        out = [km.flexure(s, max(abs(f.M_left), abs(f.M_right)), 0.0, method,
                          f"{PREFIX}.beam_flexure", combo=combo),
               km.web_shear(s, max(abs(f.V_left), abs(f.V_right)), method,
                            f"{PREFIX}.beam_shear", combo)]
    else:
        # aligned stiffeners take the column faces straight into the web
        bearing = [] if conn.aligned else [
            (load.face, face.t / conn.cos + 5 * conn.tp),
            (load.total, 2 * face.pivot + 5 * conn.tp), (load.tension, 0.0)]
        out = variable_depth_checks(s, profile, (f.V_left, f.V_right), (f.M_left, f.M_right),
                                    bearing, conn.beam.end_distance, method, combo)
    if conn.bolts is not None:
        m = s.material
        c = Calc(method, combo)
        clause = f"{SPEC} §F13.1, Eq. F13-1"
        dn = conn.bolts.bolt.hole_dimensions[0] + 25.4 / 16
        afg = c.step("A_{fg}", "b_f t_f", s.bf * s.tf, Kind.AREA, clause)
        afn = c.step("A_{fn}", r"A_{fg} - 2 (d_h + 1/16\,in) t_f", afg - 2 * dn * s.tf, Kind.AREA,
                     clause)
        yt = c.step("Y_t", r"1.0\ (F_y/F_u \le 0.8),\ 1.1", 1.0 if m.Fy / m.Fu <= 0.8 else 1.1,
                    clause=clause)
        sx = (km.w_section(s).Sx if profile is None
              else elastic_section(s, profile.haunch).S_bottom)
        mn = c.step("M_n", r"\frac{F_u A_{fn}}{A_{fg}} S_x", m.Fu * afn / afg * sx, Kind.MOMENT,
                    clause, S_x=(sx, Kind.SECTION_MODULUS))
        out.append(c.result(f"{PREFIX}.beam_flange_rupture", clause,
                            max(f.M_left, f.M_right, 0.0),
                            c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT,
                            applicable=m.Fu * afn < yt * m.Fy * afg))
    return out


# ---------------------------------------------------------------- entry points

def check_beam_on_column(conn: BeamOnColumn, forces: SupportForces, method: Method,
                         combo: str = "") -> list[CheckResult]:
    """All load-dependent checks for one combination."""
    t = column_forces(conn, forces)
    face = _face(conn)
    out, lateral, Mbr = _restraint(conn, t.N, forces, method, combo)
    Mx, Vy = t.Mx + Mbr, t.Vy + lateral
    T = 0.0
    if conn.bolts is not None:
        load, T = _bolt_tension(conn, t, Mx, face)
        v = math.hypot(t.Vx, Vy) / 4
        out += _bolt_checks(conn, T, v, load.tension, face, method, combo)
    else:
        hi, wall, lo = _faces(conn, t.P, abs(t.My), face)
        load = _Load(max(hi, 0.0), max(wall, 0.0), max(t.P, 0.0), max(-lo, 0.0))
        out += _pull_checks(conn, load.tension, face.t + 5 * conn.tp, face.pivot, method, combo)
        if conn.plate is not None:
            out.append(_plate_weld(conn, t, Mx, Vy, method, combo))
    out += _web_checks(conn, load, face, method, combo)
    if forces.P_top > 0:
        r = _tag(local.web_compression_buckling(
            conn.beam.shape, min(forces.P_top, load.total), method,
            _near(conn, conn.beam.shape.d / 2), combo), "web_compression_buckling")
        out.append(_off(r) if conn.full_stiffeners else r)
    out += _column_wall(conn, load, face, method, combo)
    w = _column_weld(conn, t, Mx, Vy, load, T, face, method, combo)
    if w is not None:
        out.append(w)
    if conn.milled:
        c = Calc(method, combo)
        clause = f"{SPEC} §J1.4, §J7(a), Eq. J7-1"
        rn = c.step("R_n", "1.8 F_y A_w", 1.8 * conn.column.Fy * face.area, Kind.FORCE, clause)
        out.append(c.result(f"{PREFIX}.column_bearing", clause, load.wall,
                            c.available(rn, BEARING, Kind.FORCE, clause), Kind.FORCE))
    if conn.stiffeners is not None:
        out += _stiffener_checks(conn, load, Mx if conn.full_stiffeners else 0.0, method, combo)
    if not conn.full_stiffeners:
        out.append(_web_bending(conn, Mx, face, method, combo))
    out.append(_column_section(conn, t, Mx, method, combo))
    return out + _beam_section(conn, forces, load, face, method, combo)


def detailing_checks(conn: BeamOnColumn) -> list[CheckResult]:
    """Load-independent checks: bolts, holes clear of the web, footprint, stiffeners, weld."""
    s, lay, plate = conn.beam.shape, conn.bolts, conn.plate
    out: list[CheckResult] = []
    if lay is not None and plate is not None:
        spacing = min(lay.spacing, lay.gage)
        edge_p = min(plate.length - lay.spacing, plate.width - lay.gage) / 2
        edge_f = (s.bf - lay.gage) / 2
        if conn.beam.end_distance is not None:
            edge_f = min(edge_f, conn.beam.end_distance - lay.spacing / 2)
        for part, edge, t in (("plate", edge_p, plate.thickness), ("flange", edge_f, s.tf)):
            # the column separates the two rows: no maximum spacing
            out += [_tag(c, f"{part}_{c.id.split('.')[-1]}")
                    for c in bolts.bolt_spacing_checks(lay.bolt, spacing, edge, t)
                    if not c.id.endswith("max_spacing")]
        c = Calc(Method.LRFD)
        clause = "AISC Manual 16th ed., Part 1 (k_des); geometry"
        need = c.step(r"g_{min}", r"t_w + 2(k_{des} - t_f) + d_h",
                      s.tw + 2 * max(s.k_des - s.tf, 0.0) + lay.bolt.hole_dimensions[0],
                      Kind.LENGTH, clause)
        out.append(c.result(f"{PREFIX}.beam_flange_gage", clause, need, lay.gage, Kind.LENGTH))
    if conn.weld.kind == "fillet":
        other = plate.thickness if plate is not None else s.tf
        r = welds.fillet_size_checks(conn.weld.size, 1.0,
                                     min(conn.column.face_thickness, other))[0]
        out.append(_tag(r, "column_weld_min_size"))
    profile = conn.beam.profile
    if profile is not None:
        c = Calc(Method.LRFD)
        need = c.step(r"L_{flat}", r"\text{plate, or column without a plate}",
                      plate.length if plate is not None else conn.footprint.length, Kind.LENGTH,
                      "geometry")
        out.append(c.result(f"{PREFIX}.flat_length", "geometry", need, profile.flat, Kind.LENGTH))
        r = welds.fillet_size_checks(profile.web_weld, 1.0, min(s.tw, s.tf))[0]
        out.append(_tag(r, "web_weld_min_size"))
    st = conn.stiffeners
    if st is not None:
        b, t = (min(plate.width, s.bf), plate.thickness) if plate is not None else (
            min(conn.column.width, s.bf), conn.column.face_thickness)
        c = Calc(Method.LRFD)
        clause = f"{SPEC} §J10.8; {DG13}, Eq. 4.3-2"
        need = c.step("b_{s,min}", r"\frac{b}{3} - \frac{t_w}{2}", b / 3 - s.tw / 2, Kind.LENGTH,
                      clause, b=(b, Kind.LENGTH))
        out.append(c.result(f"{PREFIX}.stiffener_width", clause, need, st.width, Kind.LENGTH))
        c = Calc(Method.LRFD)
        clause = f"{SPEC} §J10.8; {DG13}, Eq. 4.3-3"
        ksi = from_internal(st.Fy, Kind.STRESS, "ksi")
        need = c.step("t_{s,min}", r"\max\left(\frac{t}{2},\ \frac{b_s\sqrt{F_y}}{95}\right)",
                      max(t / 2, st.width * math.sqrt(ksi) / 95), Kind.THICKNESS, clause,
                      t=(t, Kind.THICKNESS))
        out.append(c.result(f"{PREFIX}.stiffener_thickness", clause, need, st.thickness,
                            Kind.THICKNESS))
        c = Calc(Method.LRFD)
        clause = "geometry"
        need = c.step("b", r"2 b_s + t_w", 2 * st.width + s.tw, Kind.LENGTH, clause)
        out.append(c.result(f"{PREFIX}.stiffener_fit", clause, need, s.bf, Kind.LENGTH))
    return out


def check_beam_on_column_envelope(conn: BeamOnColumn, cases: list[tuple[str, SupportForces]],
                                  method: Method) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus detailing."""
    best: dict[str, CheckResult] = {}
    for name, forces in cases:
        for r in check_beam_on_column(conn, forces, method, name):
            old = best.get(r.id)
            if old is None or (r.applicable and (not old.applicable or r.ratio > old.ratio)):
                best[r.id] = r
    return list(best.values()) + detailing_checks(conn)
