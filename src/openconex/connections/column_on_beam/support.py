# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Column supported on the top flange of a W beam (AISC 360-22, Manual 16th ed.).

Configurations (see ``docs/tecnico/04-verificaciones.md``):

* A-1: the column is welded to a base plate bolted through the beam top flange.
* A-2: A-1 with bearing stiffeners on both sides of the beam web.
* A-3: the column is welded directly to the beam flange (no plate, no bolts).
* A-4: the beam runs between a column above and a column below (same detail on
  both flanges); usually with full-depth stiffeners.

The column is a W shape or a rectangular, square or round HSS. Axes: x along the
beam, y across it, z up; the origin is on the top face of the beam flange, on the
web plane. The column axis may be offset by ``eccentricity`` along y.

Forces (:class:`ColumnBaseForces`) are the column end forces at the top of the base
plate (or at the flange in A-3), in these axes: N along the column (tension
positive), V_x, V_y, M_x (about the beam axis), M_y (bending in the plane of the
beam) and T (torsion about z). The inclined column (forces in column axes) is a
later phase.

Load path:

1. Column to plate (or to flange): fillet weld group on the outline of the column
   (elastic method, k_ds = 1). With a milled end (§J1.4, §M2.6) the compression goes
   by contact (bearing on the column area, §J7) and the weld takes only tension.
2. Plate to beam: bolt tensions with the elastic neutral axis along the beam
   (Manual Part 7, :mod:`openconex.kernel.bolt_normal`), contact width equal to the
   overlap of plate and flange; M_x shared elastically by the bolt columns. Prying
   on the plate (T-stub from the column face) and on the beam flange (T-stub from
   the web face); shear, interaction, slip, bearing and tearout on both plies.
3. Plate overhang: the part of the column outside the flange width loads the plate
   as a cantilever from the flange edge (§J4.5).
4. Beam: flange local bending and web local yielding under the bolt tension
   (§J10.1, §J10.2); under the compression, web local yielding, crippling and
   sidesway buckling (§J10.2 to §J10.4), and compression buckling with a column
   below (§J10.5). With bearing stiffeners these become not applicable and the
   stiffeners take the full compression as a column with 25 t_w (12 t_w at an end) of
   web, L_c = 0.75 h (§J10.8, §J4.4), bear on the flange (§J7) and are welded to the
   web; proportions per §J10.8 and Design Guide 13.
5. Beam torsion (informative): the torque M_x + e N - (d/2) V_y about the shear centre
   (M_x at the faying surface) and the lateral
   force V_y bend the flanges laterally between torsional restraints (flange-bending
   analogy, AISC Design Guide 9). Torque without declared restraints is an error.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, HSSKind, HSSShape, IShape
from openconex.kernel import bolts, elements, local, prying, welds
from openconex.kernel.bolt_normal import BoltRow, elastic_tensions
from openconex.kernel.design import SPEC, Calc, Resistance
from openconex.units import Kind, from_internal

__all__ = [
    "BasePlate",
    "BeamForces",
    "BeamSide",
    "BearingStiffeners",
    "BoltGrid",
    "ColumnBaseForces",
    "ColumnOnBeam",
    "ColumnSection",
    "ColumnWeld",
    "check_column_on_beam",
    "check_column_on_beam_envelope",
    "detailing_checks",
]

PREFIX = "column_on_beam"
MANUAL7 = "AISC Manual 16th ed., Part 7 (eccentricity normal to the faying surface)"
DG9 = "AISC Design Guide 9 (flange-bending analogy)"
DG13 = "AISC Design Guide 13"
BEARING = Resistance(0.75, 2.00)
FLEXURE = Resistance(0.90, 1.67)
_CELL = 5.0
"""Size of the cells used to integrate the column section and the weld outline [mm]."""


# ---------------------------------------------------------------- geometry

@dataclass(frozen=True)
class ColumnSection:
    """W or HSS column. ``web_along_beam``: the depth d (web of a W) runs along the
    beam, so the flanges (or the walls of width b) cross it; False turns it 90°."""

    shape: IShape | HSSShape
    web_along_beam: bool = True

    @property
    def is_w(self) -> bool:
        return isinstance(self.shape, IShape)

    @property
    def is_round(self) -> bool:
        return isinstance(self.shape, HSSShape) and self.shape.kind is HSSKind.ROUND

    @property
    def Fy(self) -> float:
        return self.shape.material.Fy

    @property
    def face_thickness(self) -> float:
        """Thickness of the flange or wall that crosses the beam."""
        s = self.shape
        return s.tf if isinstance(s, IShape) else s.t

    def _swap(self, x: float, y: float) -> tuple[float, float]:
        return (x, y) if self.web_along_beam else (y, x)

    @property
    def length(self) -> float:
        """Footprint along the beam (L_c)."""
        s = self.shape
        return s.d if (self.web_along_beam or self.is_round) else s.bf

    @property
    def width(self) -> float:
        """Footprint across the beam."""
        s = self.shape
        return s.bf if (self.web_along_beam or self.is_round) else s.d

    def _rects(self) -> list[tuple[float, float, float, float]]:
        """Rectangles (x0, x1, y0, y1) in section axes (x along d)."""
        s = self.shape
        if isinstance(s, IShape):
            h = s.d / 2 - s.tf
            return [(h, s.d / 2, -s.bf / 2, s.bf / 2), (-s.d / 2, -h, -s.bf / 2, s.bf / 2),
                    (-h, h, -s.tw / 2, s.tw / 2)]
        b, t = s.bf, s.t
        h = s.d / 2 - t
        return [(h, s.d / 2, -b / 2, b / 2), (-s.d / 2, -h, -b / 2, b / 2),
                (-h, h, b / 2 - t, b / 2), (-h, h, -b / 2, -b / 2 + t)]

    def cells(self) -> list[tuple[float, float, float]]:
        """(x, y, dA) in beam axes, relative to the column axis."""
        s = self.shape
        out: list[tuple[float, float, float]] = []
        if isinstance(s, HSSShape) and s.kind is HSSKind.ROUND:
            rm = (s.d - s.t) / 2
            n = max(72, int(2 * math.pi * rm / _CELL))
            dA = 2 * math.pi * rm * s.t / n
            return [(rm * math.cos(2 * math.pi * (i + 0.5) / n),
                     rm * math.sin(2 * math.pi * (i + 0.5) / n), dA) for i in range(n)]
        for x0, x1, y0, y1 in self._rects():
            nx = max(1, math.ceil((x1 - x0) / _CELL))
            ny = max(1, math.ceil((y1 - y0) / _CELL))
            dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
            for i in range(nx):
                for j in range(ny):
                    out.append((*self._swap(x0 + (i + 0.5) * dx, y0 + (j + 0.5) * dy),
                                dx * dy))
        return out

    def weld_points(self) -> list[tuple[float, float, float]]:
        """(x, y, ds) along the weld outline in beam axes: all around a W (flange outer
        and inner faces, both web faces) or the outside of an HSS."""
        s = self.shape
        if isinstance(s, HSSShape) and s.kind is HSSKind.ROUND:
            r = s.d / 2
            n = max(72, int(2 * math.pi * r / _CELL))
            ds = 2 * math.pi * r / n
            return [(r * math.cos(2 * math.pi * (i + 0.5) / n),
                     r * math.sin(2 * math.pi * (i + 0.5) / n), ds) for i in range(n)]
        if isinstance(s, IShape):
            h, b, w = s.d / 2 - s.tf, s.bf / 2, s.tw / 2
            segs = [((s.d / 2, -b), (s.d / 2, b)), ((-s.d / 2, -b), (-s.d / 2, b)),
                    ((h, w), (h, b)), ((h, -b), (h, -w)), ((-h, w), (-h, b)),
                    ((-h, -b), (-h, -w)), ((-h, w), (h, w)), ((-h, -w), (h, -w))]
        else:
            a, b = s.d / 2, s.bf / 2
            segs = [((a, -b), (a, b)), ((-a, -b), (-a, b)), ((-a, b), (a, b)),
                    ((-a, -b), (a, -b))]
        out: list[tuple[float, float, float]] = []
        for (x0, y0), (x1, y1) in segs:
            L = math.hypot(x1 - x0, y1 - y0)
            n = max(1, math.ceil(L / _CELL))
            for i in range(n):
                f = (i + 0.5) / n
                out.append((*self._swap(x0 + f * (x1 - x0), y0 + f * (y1 - y0)), L / n))
        return out


@dataclass(frozen=True)
class _Props:
    A: float
    Ix: float
    """About the beam axis x (Σ y² dA)."""
    Iy: float
    """About y (Σ x² dA)."""
    xmax: float
    ymax: float


def _props(col: ColumnSection) -> _Props:
    cells = col.cells()
    return _Props(sum(a for _, _, a in cells), sum(y * y * a for _, y, a in cells),
                  sum(x * x * a for x, _, a in cells), col.length / 2, col.width / 2)


@dataclass(frozen=True)
class BasePlate:
    length: float
    """Along the beam."""
    width: float
    """Across the beam."""
    thickness: float
    Fy: float
    Fu: float


@dataclass(frozen=True)
class BoltGrid:
    """Bolts through the plate and the beam flange: ``rows`` along the beam at
    ``pitch``, ``columns`` across it at ``gage``, centred on the column axis."""

    bolt: BoltSpec
    rows: int = 2
    columns: int = 2
    pitch: float = 0.0
    gage: float = 0.0
    slip_critical: bool = False
    pretension: float = 0.0
    """T_b (Table J3.1) when slip-critical."""

    @property
    def count(self) -> int:
        return self.rows * self.columns

    def xs(self) -> list[float]:
        x0 = (self.rows - 1) * self.pitch / 2
        return [i * self.pitch - x0 for i in range(self.rows)]

    def ys(self) -> list[float]:
        y0 = (self.columns - 1) * self.gage / 2
        return [j * self.gage - y0 for j in range(self.columns)]


@dataclass(frozen=True)
class ColumnWeld:
    """Weld of the column to the plate (or to the flange in A-3). A CJP weld matches
    the base metal and is not checked."""

    kind: Literal["fillet", "cjp"] = "fillet"
    size: float = 0.0
    FEXX: float = 482.6


@dataclass(frozen=True)
class BearingStiffeners:
    """Pairs of stiffeners on both sides of the beam web, fitted to the loaded flange:
    one pair under each face of the column that crosses the beam (``pairs`` = 2) or one
    under its axis (``pairs`` = 1)."""

    thickness: float
    width: float
    """Width of each stiffener from the web face, b_s."""
    Fy: float
    pairs: Literal[1, 2] = 2
    clip: float = 0.0
    weld_size: float = 0.0
    """Fillet weld to the web on both faces of each stiffener (0: not checked)."""
    FEXX: float = 482.6
    full_depth: bool = True


@dataclass(frozen=True)
class BeamSide:
    shape: IShape
    end_distance: float | None = None
    """Distance from the column axis to the end of the beam; None in the span."""
    flanges_braced_at_load: bool = False
    """Relative lateral movement of the flanges restrained at the column (§J10.4 does
    not apply)."""
    unbraced_length: float | None = None
    """l of §J10.4: largest laterally unbraced length along either flange at the column."""
    loaded_flange_restrained: bool = True
    """The loaded flange is restrained against rotation (Eq. J10-6, else J10-7)."""
    torsion_span: float | None = None
    """Distance between the torsional restraints of the beam on both sides of the column
    (transverse beams or kickers); None when none is declared."""
    torsion_position: float | None = None
    """Distance from one torsional restraint to the column; None at mid-span."""

    @property
    def section_modulus(self) -> float:
        """Elastic section modulus S_x of the beam (fillets neglected)."""
        s = self.shape
        inertia = (s.bf * s.d**3 - (s.bf - s.tw) * (s.d - 2 * s.tf) ** 3) / 12
        return 2 * inertia / s.d


@dataclass(frozen=True)
class ColumnBaseForces:
    """Column end forces at the top of the plate (tension positive), beam axes."""

    N: float = 0.0
    Vx: float = 0.0
    Vy: float = 0.0
    Mx: float = 0.0
    My: float = 0.0
    T: float = 0.0


@dataclass(frozen=True)
class BeamForces:
    """Strong-axis moment of the beam at the column (C_r of §J10.4) and, for an HSS
    beam, its axial force (tension positive; Q_f of §K1.3)."""

    M: float = 0.0
    N: float = 0.0


@dataclass(frozen=True)
class ColumnOnBeam:
    column: ColumnSection
    beam: BeamSide
    weld: ColumnWeld
    plate: BasePlate | None = None
    bolts: BoltGrid | None = None
    stiffeners: BearingStiffeners | None = None
    through: bool = False
    """A-4: a column below the beam, with the same plate, bolts and weld."""
    lower_column: ColumnSection | None = None
    """Column below (A-4); the upper one by default."""
    eccentricity: float = 0.0
    """Offset of the column axis from the beam web, along y."""
    milled: bool = False
    """Column end finished to bear (§J1.4, §M2.6)."""
    deformation_considered: bool = True

    def __post_init__(self) -> None:
        if (self.plate is None) != (self.bolts is None):
            raise ValueError("a bolted support needs both the plate and the bolts")
        col = self.column
        if self.plate is not None and self.bolts is not None:
            if col.length > self.plate.length + 1e-9 or col.width > self.plate.width + 1e-9:
                raise ValueError("the column does not fit on the base plate")
            if self.bolts.columns < 2:
                raise ValueError("at least two bolt columns across the beam are needed")
            if min(abs(x) for x in self.bolts.xs()) <= col.length / 2:
                raise ValueError("the bolts must lie outside the column footprint along "
                                 "the beam")
        if self.through and self.lower_column is not None:
            low = self.lower_column
            if self.plate is not None and (low.length > self.plate.length + 1e-9
                                           or low.width > self.plate.width + 1e-9):
                raise ValueError("the lower column does not fit on the base plate")
            if self.bolts is not None and min(abs(x) for x in self.bolts.xs()) \
                    <= low.length / 2:
                raise ValueError("the bolts must lie outside the lower column footprint")

    @property
    def configuration(self) -> str:
        if self.through:
            return "A-4"
        if self.plate is None:
            return "A-3"
        return "A-2" if self.stiffeners is not None else "A-1"

    @property
    def plate_thickness(self) -> float:
        return self.plate.thickness if self.plate is not None else 0.0


# ---------------------------------------------------------------- helpers

def _tag(check: CheckResult, key: str, side: str = "") -> CheckResult:
    cid = f"{PREFIX}.{side}.{key}" if side else f"{PREFIX}.{key}"
    return check.model_copy(update={"id": cid, "text_id": f"check.{PREFIX}.{key}"})


def _off(check: CheckResult) -> CheckResult:
    return check.model_copy(update={"applicable": False})


def _hole(bolt: BoltSpec) -> float:
    return bolt.hole_dimensions[0]


def _faying(conn: ColumnOnBeam, f: ColumnBaseForces) -> ColumnBaseForces:
    """Forces moved from the top of the plate down to the faying surface."""
    tp = conn.plate_thickness
    return ColumnBaseForces(f.N, f.Vx, f.Vy, f.Mx - tp * f.Vy, f.My + tp * f.Vx, f.T)


@dataclass(frozen=True)
class _Line:
    """Compression and tension of a line load along the footprint."""

    C: float
    lb: float
    zc: float
    T: float
    lb_t: float


def _line_load(length: float, N: float, My: float) -> _Line:
    """Linear pressure along a footprint of ``length``: q(x) = -N/L + 12 M_y x / L³
    (compression positive; M_y compresses +x)."""
    n = 400
    dx = length / n
    C = T = zc = 0.0
    nc = nt = 0
    for i in range(n):
        x = -length / 2 + (i + 0.5) * dx
        q = -N / length + 12 * My * x / length**3
        if q > 0:
            C += q * dx
            zc += q * x * dx
            nc += 1
        elif q < 0:
            T -= q * dx
            nt += 1
    return _Line(C, nc * dx, zc / C if C > 0 else 0.0, T, nt * dx)


@dataclass
class _Side:
    checks: list[CheckResult]
    C: float
    """Compression delivered to the beam flange."""
    lb: float
    zc: float


# ---------------------------------------------------------------- checks

def _weld_check(conn: ColumnOnBeam, col: ColumnSection, f: ColumnBaseForces, method: Method,
                combo: str) -> CheckResult | None:
    w = conn.weld
    if w.kind != "fillet":
        return None
    pts = col.weld_points()
    L = sum(ds for _, _, ds in pts)
    Ix = sum(y * y * ds for _, y, ds in pts)
    Iy = sum(x * x * ds for x, _, ds in pts)
    J = Ix + Iy
    worst = 0.0
    for x, y, _ in pts:
        fn = f.N / L + f.Mx * y / Ix - f.My * x / Iy
        fn = max(fn, 0.0) if conn.milled else abs(fn)
        fx = f.Vx / L - f.T * y / J
        fy = f.Vy / L + f.T * x / J
        worst = max(worst, math.sqrt(fn * fn + fx * fx + fy * fy))
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-4 (elastic method, Manual Part 8)"
    expr = (r"\max\sqrt{\left(\frac{N}{L_w} + \frac{M_x y}{I_x} - \frac{M_y x}{I_y}\right)^2"
            r" + f_x^2 + f_y^2}")
    if conn.milled:
        expr += r"\ (\text{milled: tension only})"
    d = c.step("f", expr, worst, Kind.FORCE_PER_LENGTH, clause, L_w=(L, Kind.LENGTH),
               N=(f.N, Kind.FORCE), M_x=(f.Mx, Kind.MOMENT), M_y=(f.My, Kind.MOMENT))
    r = welds.fillet_weld_per_length(w.size, w.FEXX, d, method, 0.0, combo)
    return r.model_copy(update={"steps": tuple(c.steps) + r.steps})


def _bearing_check(conn: ColumnOnBeam, col: ColumnSection, f: ColumnBaseForces,
                   method: Method, combo: str) -> CheckResult:
    """Milled column end bearing on the plate or flange (§J7(a))."""
    p = _props(col)
    Fy = min(col.Fy, conn.plate.Fy if conn.plate else conn.beam.shape.material.Fy)
    clause = f"{SPEC} §J1.4, §J7(a), Eq. J7-1"
    c = Calc(method, combo)
    A = c.step("A_{pb}", "A_{column}", p.A, Kind.AREA, clause)
    rn = c.step("R_n", "1.8 F_y A_{pb}", 1.8 * Fy * A, Kind.FORCE, clause,
                F_y=(Fy, Kind.STRESS))
    return c.result(f"{PREFIX}.column_bearing", clause, max(-f.N, 0.0),
                    c.available(rn, BEARING, Kind.FORCE, clause), Kind.FORCE)


def _overhang_check(conn: ColumnOnBeam, col: ColumnSection, f: ColumnBaseForces,
                    method: Method, combo: str) -> CheckResult:
    """The part of the column outside the beam flange width loads the plate as a
    cantilever from the flange edge (§J4.5)."""
    plate = conn.plate
    assert plate is not None
    p = _props(col)
    half = conn.beam.shape.bf / 2
    e = conn.eccentricity
    sigma = max(-f.N, 0.0) / p.A + abs(f.Mx) * p.ymax / p.Ix + abs(f.My) * p.xmax / p.Iy
    worst = 0.0
    for sign in (1, -1):
        out = [(sign * (e + y) - half, a) for _, y, a in col.cells() if sign * (e + y) > half]
        Ao = sum(a for _, a in out)
        if Ao > 0:
            worst = max(worst, sigma * sum(d * a for d, a in out))
    c = Calc(method, combo)
    clause = f"{SPEC} §J4.5"
    c.step(r"\sigma_c", r"\frac{N_c}{A} + \frac{|M_x| y}{I_x} + \frac{|M_y| x}{I_y}", sigma,
           Kind.STRESS, clause)
    Mu = c.step("M_o", r"\sigma_c \sum A_o\,e_o", worst, Kind.MOMENT, clause,
                b_f=(conn.beam.shape.bf, Kind.LENGTH))
    b = min(plate.length, col.length)
    Z = c.step("Z", r"\frac{b\,t_p^2}{4}", b * plate.thickness**2 / 4, Kind.SECTION_MODULUS,
               clause, b=(b, Kind.LENGTH), t_p=(plate.thickness, Kind.THICKNESS))
    rn = c.step("M_n", "F_y Z", plate.Fy * Z, Kind.MOMENT, clause)
    return c.result(f"{PREFIX}.plate_overhang", clause, Mu,
                    c.available(rn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT)


def _near(conn: ColumnOnBeam, distance: float) -> bool:
    e = conn.beam.end_distance
    return e is not None and e < distance


def _bolted(conn: ColumnOnBeam, col: ColumnSection, f: ColumnBaseForces, side: str,
            method: Method, combo: str) -> _Side:
    lay, plate, beam = conn.bolts, conn.plate, conn.beam.shape
    assert lay is not None and plate is not None
    xs, ys = lay.xs(), lay.ys()
    e = conn.eccentricity
    db = lay.bolt.diameter
    dh = _hole(lay.bolt)
    w = min(e + plate.width / 2, beam.bf / 2) - max(e - plate.width / 2, -beam.bf / 2)
    rows = [BoltRow(x, lay.columns, lay.bolt.area) for x in xs]
    sol = elastic_tensions(rows, -plate.length / 2, plate.length / 2, w, f.N, -f.My)
    ymax = max(abs(y) for y in ys)
    sum_y2 = lay.rows * sum(y * y for y in ys)
    extra = abs(f.Mx) * ymax / sum_y2
    T = max(sol.tensions) + extra
    total = sum(t * lay.columns for t in sol.tensions)
    n = lay.count
    J = sum(x * x + y * y for x in xs for y in ys)
    xmax = max(abs(x) for x in xs)
    vx = abs(f.Vx) / n + abs(f.T) * ymax / J
    vy = abs(f.Vy) / n + abs(f.T) * xmax / J
    v = math.hypot(vx, vy)
    out: list[CheckResult] = []
    tension = bolts.bolt_tension(lay.bolt, T, method, combo)
    out.append(_tag(tension.model_copy(update={"clause": f"{tension.clause}; {MANUAL7}"}),
                    "bolt_tension", side))
    out.append(_tag(bolts.bolt_shear(lay.bolt, v, method, combo=combo), "bolt_shear", side))
    out.append(_tag(bolts.bolt_tension_shear(lay.bolt, T, v, method, combo=combo),
                    "bolt_combined", side))
    if lay.slip_critical:
        out.append(_tag(bolts.bolt_slip(lay.bolt, v, method, lay.pretension, tension=T,
                                        bolts_in_tension=1, combo=combo), "bolt_slip", side))
    B = bolts.bolt_tension(lay.bolt, 0.0, method).capacity
    # plate: T-stub from the column face to the bolts, width per bolt across the beam
    b = xmax - col.length / 2
    a = plate.length / 2 - xmax
    out.append(_tag(prying.prying_tension(B, plate.thickness, b, a, plate.width / lay.columns,
                                          db, dh, plate.Fu, T, method, combo),
                    "plate_prying", side))
    # beam flange: T-stub from the web face, width per bolt along the beam
    yb = max(abs(e + y) for y in ys)
    pf = min(lay.pitch, plate.length / lay.rows) if lay.rows > 1 else plate.length
    m = beam.material
    out.append(_tag(prying.prying_tension(B, beam.tf, yb - beam.tw / 2, beam.bf / 2 - yb, pf,
                                          db, dh, m.Fu, T, method, combo),
                    "flange_prying", side))
    # bearing and tearout on both plies
    lc_p = min(plate.length / 2 - xmax, plate.width / 2 - ymax) - dh / 2
    lc_f = beam.bf / 2 - yb - dh / 2
    if lay.rows > 1:
        lc_p = min(lc_p, lay.pitch - dh)
        lc_f = min(lc_f, lay.pitch - dh)
    for t, Fu, lc, key in ((plate.thickness, plate.Fu, lc_p, "plate"),
                           (beam.tf, m.Fu, lc_f, "flange")):
        out.append(_tag(bolts.bolt_bearing(lay.bolt, t, Fu, v, method,
                                           conn.deformation_considered, combo=combo),
                        f"{key}_bearing", side))
        out.append(_tag(bolts.bolt_tearout(lay.bolt, t, Fu, lc, v, method,
                                           conn.deformation_considered, combo=combo),
                        f"{key}_tearout", side))
    # beam flange and web under the bolt tension
    near_f = _near(conn, plate.length / 2 + 10 * beam.tf)
    out.append(_tag(local.flange_local_bending(beam, total, method, near_f, combo),
                    "flange_local_bending", side))
    tension_rows = [x for x, t in zip(xs, sol.tensions, strict=True) if t > 0]
    lb_t = max(tension_rows) - min(tension_rows) if tension_rows else 0.0
    out.append(_tag(local.web_local_yielding(beam, lb_t, total, method, _near(conn, beam.d),
                                             combo), "web_tension", side))
    c0, c1 = sol.contact
    lb = min(c1 - c0, col.length + 2 * plate.thickness)
    out.append(_overhang_check(conn, col, f, method, combo))
    out[-1] = _tag(out[-1], "plate_overhang", side)
    return _Side(out, sol.compression, max(lb, 0.0), sol.compression_z)


def _welded(conn: ColumnOnBeam, col: ColumnSection, f: ColumnBaseForces, side: str,
            method: Method, combo: str) -> _Side:
    beam = conn.beam.shape
    line = _line_load(col.length, f.N, f.My)
    out = [_tag(local.flange_local_bending(beam, line.T, method,
                                           _near(conn, col.length / 2 + 10 * beam.tf), combo),
                "flange_local_bending", side),
           _tag(local.web_local_yielding(beam, line.lb_t, line.T, method,
                                         _near(conn, beam.d), combo), "web_tension", side)]
    return _Side(out, line.C, line.lb, line.zc)


def _side_checks(conn: ColumnOnBeam, col: ColumnSection, forces: ColumnBaseForces, side: str,
                 method: Method, combo: str) -> _Side:
    f = _faying(conn, forces)
    s = (_bolted(conn, col, f, side, method, combo) if conn.bolts is not None
         else _welded(conn, col, f, side, method, combo))
    w = _weld_check(conn, col, forces, method, combo)
    if w is not None:
        s.checks.append(_tag(w, "column_weld", side))
    if conn.milled:
        s.checks.append(_tag(_bearing_check(conn, col, forces, method, combo),
                             "column_bearing", side))
    beam = conn.beam.shape
    stiff = conn.stiffeners is not None
    web = [_tag(local.web_local_yielding(beam, s.lb, s.C, method, _near(conn, beam.d), combo),
                "web_yielding", side),
           _tag(local.web_local_crippling(beam, s.lb, s.C, method, _near(conn, beam.d / 2),
                                          combo), "web_crippling", side)]
    s.checks += [_off(r) for r in web] if stiff else web
    return s


def _sidesway(conn: ColumnOnBeam, C: float, bf: BeamForces, method: Method,
              combo: str) -> CheckResult | None:
    b = conn.beam
    if b.flanges_braced_at_load or conn.through:
        return None
    if b.unbraced_length is None:
        raise ValueError("give the unbraced length of the beam flanges at the column "
                         "(§J10.4) or declare them braced")
    yielded = abs(bf.M) >= b.shape.material.Fy * b.section_modulus
    r = local.web_sidesway_buckling(b.shape, b.unbraced_length, C, method,
                                    b.loaded_flange_restrained, yielded, combo)
    r = _tag(r, "web_sidesway_buckling")
    return _off(r) if conn.stiffeners is not None else r


def _stiffener_checks(conn: ColumnOnBeam, sides: list[tuple[str, _Side, ColumnSection]],
                      method: Method, combo: str) -> list[CheckResult]:
    st = conn.stiffeners
    assert st is not None
    beam = conn.beam.shape
    tw = beam.tw
    h = beam.d - 2 * beam.k_des
    end = _near(conn, beam.d)
    out: list[CheckResult] = []

    def share(s: _Side, col: ColumnSection) -> float:
        if st.pairs == 1:
            return s.C
        xs = max(col.length / 2 - col.face_thickness / 2, 1e-9)
        return s.C * min(max((xs + abs(s.zc)) / (2 * xs), 0.5), 1.0)

    F = max(share(s, col) for _, s, col in sides)
    # column made of the pair and a strip of web (§J10.8, §J4.4)
    c = Calc(method, combo)
    clause = f"{SPEC} §J10.8, §J4.4"
    strip = 12 * tw if end else 25 * tw
    Ag = c.step("A_g", r"2 b_s t_s + l_w t_w", 2 * st.width * st.thickness + strip * tw,
                Kind.AREA, clause, b_s=(st.width, Kind.LENGTH),
                t_s=(st.thickness, Kind.THICKNESS), l_w=(strip, Kind.LENGTH))
    inertia = st.thickness * (2 * st.width + tw) ** 3 / 12
    r = c.step("r", r"\sqrt{\frac{t_s (2 b_s + t_w)^3}{12 A_g}}", math.sqrt(inertia / Ag),
               Kind.LENGTH, clause)
    slender = c.step("L_c/r", r"\frac{0.75 h}{r}", 0.75 * h / r, clause=clause,
                     h=(h, Kind.LENGTH))
    comp = elements.compression(Ag, st.Fy, slender, F, method, combo)
    out.append(_tag(comp.model_copy(update={"steps": tuple(c.steps) + comp.steps}),
                    "stiffener_compression"))
    # bearing of the fitted ends on each loaded flange (§J7(a))
    for side, s, col in sides:
        c = Calc(method, combo)
        clause = f"{SPEC} §J7(a), Eq. J7-1; §J10.8"
        A = c.step("A_{pb}", r"2(b_s - clip)\,t_s", 2 * (st.width - st.clip) * st.thickness,
                   Kind.AREA, clause)
        rn = c.step("R_n", "1.8 F_y A_{pb}", 1.8 * st.Fy * A, Kind.FORCE, clause)
        out.append(_tag(c.result("bearing", clause, share(s, col),
                                 c.available(rn, BEARING, Kind.FORCE, clause), Kind.FORCE),
                        "stiffener_bearing", side))
    if st.weld_size > 0:
        clear = beam.d - 2 * beam.tf
        length = (clear if st.full_depth else clear / 2) - 2 * st.clip
        c = Calc(method, combo)
        clause = f"{SPEC} §J2.4; §J10.8"
        d = c.step("f", r"\frac{F}{4 (l_s - 2\,clip)}", F / (4 * length), Kind.FORCE_PER_LENGTH,
                   clause, F=(F, Kind.FORCE), l_s=(length, Kind.LENGTH))
        wr = welds.fillet_weld_per_length(st.weld_size, st.FEXX, d, method, 0.0, combo)
        out.append(_tag(wr.model_copy(update={"steps": tuple(c.steps) + wr.steps}),
                        "stiffener_weld"))
    return out


def _stiffener_proportions(conn: ColumnOnBeam) -> list[CheckResult]:
    """Minimum width and thickness of bearing stiffeners (§J10.8; DG13 Eq. 4.3-2, 4.3-3)."""
    st = conn.stiffeners
    assert st is not None
    beam = conn.beam.shape
    col = conn.column
    if conn.plate is not None:
        b, t = min(conn.plate.width, beam.bf), conn.plate.thickness
    else:
        b, t = min(col.width, beam.bf), col.face_thickness
    out = []
    c = Calc(Method.LRFD)
    clause = f"{SPEC} §J10.8; {DG13}, Eq. 4.3-2"
    need = c.step("b_{s,min}", r"\frac{b}{3} - \frac{t_w}{2}", b / 3 - beam.tw / 2, Kind.LENGTH,
                  clause, b=(b, Kind.LENGTH))
    out.append(_tag(c.result("width", clause, need, st.width, Kind.LENGTH), "stiffener_width"))
    c = Calc(Method.LRFD)
    clause = f"{SPEC} §J10.8; {DG13}, Eq. 4.3-3"
    ksi = from_internal(st.Fy, Kind.STRESS, "ksi")
    need = c.step("t_{s,min}", r"\max\left(\frac{t}{2},\ \frac{b_s\sqrt{F_y}}{95}\right)",
                  max(t / 2, st.width * math.sqrt(ksi) / 95), Kind.THICKNESS, clause,
                  t=(t, Kind.THICKNESS))
    out.append(_tag(c.result("thickness", clause, need, st.thickness, Kind.THICKNESS),
                    "stiffener_thickness"))
    return out


def _torsion_check(conn: ColumnOnBeam, f: ColumnBaseForces, method: Method,
                   combo: str) -> CheckResult:
    """Informative: lateral bending of the beam flanges between torsional restraints."""
    b = conn.beam
    s = b.shape
    c = Calc(method, combo)
    clause = f"{SPEC} §H1, §F6 (informative); {DG9}"
    Tb = c.step("T_b", r"M_{x,f} + e N - \frac{d}{2} V_y",
                f.Mx + conn.eccentricity * f.N - s.d / 2 * f.Vy, Kind.MOMENT, clause,
                e=(conn.eccentricity, Kind.LENGTH), V_y=(f.Vy, Kind.FORCE))
    loaded = abs(Tb) > 1e-6 or abs(f.Vy) > 1e-6
    cap = c.available(s.material.Fy, FLEXURE, Kind.STRESS, clause, "F_y")
    if b.torsion_span is None:
        if not loaded:
            return c.result(f"{PREFIX}.beam_torsion", clause, 0.0, cap, Kind.STRESS)
        c.step(r"L_t", r"\text{no torsional restraint declared}", 0.0, Kind.LENGTH, clause)
        return c.result(f"{PREFIX}.beam_torsion", clause, 1.0, 0.0, Kind.STRESS)
    L = b.torsion_span
    a = b.torsion_position if b.torsion_position is not None else L / 2
    k = c.step(r"\frac{a(L_t - a)}{L_t}", "", a * (L - a) / L, Kind.LENGTH, clause,
               L_t=(L, Kind.LENGTH), a=(a, Kind.LENGTH))
    ho = s.d - s.tf
    Sf = s.tf * s.bf**2 / 6
    Sy = 2 * Sf
    sigma = c.step(r"f_{bw}", r"\frac{|T_b|/h_o \cdot k}{S_f} + \frac{|V_y| k}{S_y}",
                   abs(Tb) / ho * k / Sf + abs(f.Vy) * k / Sy, Kind.STRESS, clause,
                   h_o=(ho, Kind.LENGTH))
    return c.result(f"{PREFIX}.beam_torsion", clause, sigma, cap, Kind.STRESS)


def check_column_on_beam(conn: ColumnOnBeam, forces: ColumnBaseForces, method: Method,
                         combo: str = "", beam: BeamForces | None = None,
                         lower: ColumnBaseForces | None = None) -> list[CheckResult]:
    """All load-dependent checks for one combination. ``lower`` are the end forces of the
    column below (A-4, its top end, tension positive); the upper ones by default."""
    beam = beam or BeamForces()
    col = conn.column
    top = _side_checks(conn, col, forces, "", method, combo)
    out = list(top.checks)
    sides = [("", top, col)]
    if conn.through:
        low_col = conn.lower_column or col
        low = _side_checks(conn, low_col, lower or forces, "lower", method, combo)
        out += low.checks
        sides.append(("lower", low, low_col))
        buckling = _tag(local.web_compression_buckling(
            conn.beam.shape, min(top.C, low.C), method, _near(conn, conn.beam.shape.d / 2),
            combo), "web_compression_buckling")
        full = conn.stiffeners is not None and conn.stiffeners.full_depth
        out.append(_off(buckling) if full else buckling)
    else:
        sway = _sidesway(conn, top.C, beam, method, combo)
        if sway is not None:
            out.append(sway)
    if conn.stiffeners is not None:
        out += _stiffener_checks(conn, sides, method, combo)
    out.append(_torsion_check(conn, _faying(conn, forces), method, combo))
    return out


def detailing_checks(conn: ColumnOnBeam) -> list[CheckResult]:
    """Load-independent checks: bolt spacing and edges on the plate and the beam flange,
    holes clear of the web fillet, column on the flange (A-3), stiffener proportions."""
    out: list[CheckResult] = []
    beam = conn.beam.shape
    e = conn.eccentricity
    lay, plate = conn.bolts, conn.plate
    if lay is not None and plate is not None:
        xs, ys = lay.xs(), lay.ys()
        pitches = [lay.pitch] * (lay.rows > 1) + [lay.gage] * (lay.columns > 1)
        spacing = min(pitches) if pitches else None
        edge = min(plate.length / 2 - max(abs(x) for x in xs),
                   plate.width / 2 - max(abs(y) for y in ys))
        out += [_tag(c, f"plate_{c.id.split('.')[-1]}")
                for c in bolts.bolt_spacing_checks(lay.bolt, spacing, edge, plate.thickness)]
        yb = [abs(e + y) for y in ys]
        out += [_tag(c, f"flange_{c.id.split('.')[-1]}")
                for c in bolts.bolt_spacing_checks(lay.bolt, spacing, beam.bf / 2 - max(yb),
                                                   beam.tf)]
        c = Calc(Method.LRFD)
        clause = "AISC Manual 16th ed., Part 1 (k_des); geometry"
        r = beam.k_des - beam.tf
        need = c.step(r"y_{min}", r"\frac{t_w}{2} + (k_{des} - t_f) + \frac{d_h}{2}",
                      beam.tw / 2 + max(r, 0.0) + _hole(lay.bolt) / 2, Kind.LENGTH, clause)
        out.append(c.result(f"{PREFIX}.beam_flange_gage", clause, need, min(yb), Kind.LENGTH))
    else:
        c = Calc(Method.LRFD)
        clause = "geometry"
        need = c.step(r"2\max|e \pm b_c/2|", "", 2 * (abs(e) + conn.column.width / 2),
                      Kind.LENGTH, clause)
        out.append(c.result(f"{PREFIX}.footprint_on_flange", clause, need, beam.bf,
                            Kind.LENGTH))
    if conn.stiffeners is not None:
        out += _stiffener_proportions(conn)
    return out


def check_column_on_beam_envelope(
    conn: ColumnOnBeam,
    cases: list[tuple[str, ColumnBaseForces, BeamForces | None, ColumnBaseForces | None]],
    method: Method,
) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus detailing."""
    best: dict[str, CheckResult] = {}
    for name, forces, beam, lower in cases:
        for r in check_column_on_beam(conn, forces, method, name, beam, lower):
            if r.id not in best or (r.applicable and r.ratio > best[r.id].ratio):
                best[r.id] = r
    return list(best.values()) + detailing_checks(conn)
