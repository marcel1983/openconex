# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Truss support on a column through two bolted plates (AISC 360-22, Manual 16th ed.).

The truss members (chords, diagonal, vertical) are welded to a *truss plate*
that is bolted to a *column plate* welded to the face of a rectangular HSS
column. Stiffeners between the bolt rows tie the column plate overhang to the
HSS sidewalls (AISC Manual Part 13, "Support Connections"). On a W column
(:class:`WColumnSide`) the truss plate is bolted to the column flange instead,
which takes the place of the column plate.

Axes: x normal to the plates, from the column into the truss; z along the
column, upward; y = z × x, across the plates. The bolt-group centroid is the
origin. Each member end is given by its angle θ in the x-z plane (its axis
points from the plate into the truss along (cos θ, 0, sin θ)), its work point
(x, z) and the forces it applies to the joint, in member axes: N along the
axis (positive in tension), V_z in the truss plane, V_y out of plane, M_x
torsion, M_y in-plane bending and M_z out-of-plane bending.

Load path and checks (see ``docs/tecnico/14-apoyo-armadura.md``):

1. Resultant at the bolt plane: N (tension positive), V (vertical), H (out of
   plane), M (in-plane, positive with tension on top), M_out and T (torsion).
2. Bolts: elastic tensions with the neutral axis from equilibrium (Manual Part
   7, Case II, :mod:`openconex.kernel.bolt_normal`), plus M_out shared by the
   bolt columns; shear V and H shared equally plus torsion (elastic). Tension,
   shear, interaction (§J3.7, §J3.8), slip (§J3.9) if slip-critical, bearing
   and tearout on both plates (§J3.11) and detailing (§J3.3 to §J3.5).
3. Plates: the panel of each bolt between its stiffeners works as a yield-line
   mechanism (:mod:`openconex.kernel.yield_line`); prying is checked with the
   Part 9 T-stub of the same strength. Without stiffeners, a Part 9 T-stub of
   width equal to the bolt pitch.
4. HSS column: compression from the contact zone and tension from the bolts reach
   both sidewalls over the bearing length plus 5 t_p (§K2.3, §J10.2, §J10.3,
   Q_f from §K1.3). Each stiffener carries the tension of one bolt to a
   sidewall: welds to the plate and to the wall, local yielding of the
   stiffener (Eq. K1-1) and plastification of the wall under the tension
   half of the weld (rational analysis, §J3.13). The column plate is welded to
   the HSS corners with flare-bevel groove welds (Table J2.2) that carry V and H.
   W column: the flange is the column plate (T-stub of Part 9 with b to the face of
   the web, bearing and tearout of the bolts on it); the compression of the contact
   zone and the tension of the bolts reach the web (§J10.2 web local yielding, §J10.3
   web crippling).
5. Members: end welds (elastic, on the weld footprint) and tensile yielding and
   rupture at the end (§J4.1, U given, 1.0 for end welds on all elements).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.model import BoltSpec, IShape
from openconex.kernel import bolts, elements, hss, local, prying, welds, yield_line
from openconex.kernel.bolt_normal import BoltRow, NormalSolution, elastic_tensions
from openconex.kernel.design import SPEC, WELD, Calc
from openconex.units import Kind

__all__ = [
    "BoltLayout",
    "ColumnForces",
    "ColumnSide",
    "EndForces",
    "MemberEnd",
    "Panel",
    "Plate",
    "Resultant",
    "Stiffener",
    "TrussSupport",
    "WColumnSide",
    "check_truss_support",
    "check_truss_support_envelope",
    "detailing_checks",
    "resultant",
]

MANUAL7 = "AISC Manual 16th ed., Part 7 (eccentricity normal to the faying surface)"


@dataclass(frozen=True)
class EndForces:
    """Forces a member end applies to the joint, in member axes (N tension +)."""

    N: float = 0.0
    Vy: float = 0.0
    Vz: float = 0.0
    Mx: float = 0.0
    My: float = 0.0
    Mz: float = 0.0


@dataclass(frozen=True)
class MemberEnd:
    """A truss member welded to the truss plate."""

    name: str
    role: Literal["top_chord", "bottom_chord", "diagonal", "vertical"]
    angle: float
    """θ in degrees from the horizontal, positive upward, pointing into the truss."""
    z: float
    """Height of the work point above the bolt-group centroid."""
    area: float
    Fy: float
    Fu: float
    weld_size: float
    weld_length: float
    """Total length of the end welds."""
    weld_modulus: float
    """Section modulus of the weld lines (per unit throat) for M_y [mm²]."""
    FEXX: float = 482.6
    x: float = 0.0
    """Distance of the work point from the bolt plane."""
    U: float = 1.0
    """Shear lag factor at the end (Table D3.1); 1.0 with all elements welded."""


@dataclass(frozen=True)
class Plate:
    width: float
    """Across the plates (y)."""
    thickness: float
    Fy: float
    Fu: float
    top: float
    """Distance from the bolt-group centroid up to the top edge."""
    bottom: float
    """Distance from the bolt-group centroid down to the bottom edge."""


@dataclass(frozen=True)
class Panel:
    """Plate panel around a bolt (yield lines or T-stub)."""

    c: float
    """Bolt centreline to the support line (HSS wall, member leg weld)."""
    stiffener_spacing: float | None = None
    """Clear distance between the stiffeners above and below the bolt; None = no stiffeners."""


@dataclass(frozen=True)
class BoltLayout:
    bolt: BoltSpec
    rows: int
    columns: int
    pitch: float
    gage: float
    slip_critical: bool = False
    pretension: float = 0.0
    """Tb (Table J3.1) when slip-critical."""

    def row_z(self) -> list[float]:
        z0 = (self.rows - 1) * self.pitch / 2
        return [i * self.pitch - z0 for i in range(self.rows)]

    def column_y(self) -> list[float]:
        y0 = (self.columns - 1) * self.gage / 2
        return [j * self.gage - y0 for j in range(self.columns)]


@dataclass(frozen=True)
class Stiffener:
    thickness: float
    plate_leg: float
    """Weld length on the column plate (along y)."""
    wall_leg: float
    """Weld length on the HSS sidewall (along x)."""
    weld_size: float
    Fy: float
    FEXX: float = 482.6


@dataclass(frozen=True)
class ColumnSide:
    """Rectangular HSS column: B across the plates, H along x (sidewall depth)."""

    B: float
    H: float
    t: float
    Fy: float
    stiffener: Stiffener | None
    corner_weld_length: float
    """Length of each flare-bevel weld of the column plate to the HSS corners."""
    FEXX: float = 482.6
    process: str = "SMAW"


@dataclass(frozen=True)
class WColumnSide:
    """W column: the truss plate is bolted to its flange (no column plate)."""

    shape: IShape
    near_end: bool = False
    """The column ends at the joint, within d of the bolts (Eq. J10-3 and J10-5)."""

    def face(self, length: float) -> Plate:
        """The flange as the plate the bolts go through (continuous along the column:
        ``length`` above and below the bolt-group centroid)."""
        s, m = self.shape, self.shape.material
        return Plate(s.bf, s.tf, m.Fy, m.Fu, top=length, bottom=length)


@dataclass(frozen=True)
class ColumnForces:
    """Column axial force (tension +) and moment at the joint, for Q_f (§K1.3)."""

    P: float = 0.0
    M: float = 0.0


@dataclass(frozen=True)
class TrussSupport:
    members: tuple[MemberEnd, ...]
    bolts: BoltLayout
    column_plate: Plate
    truss_plate: Plate
    column_panel: Panel
    truss_panel: Panel
    column: ColumnSide | WColumnSide
    deformation_considered: bool = True

    def member(self, name: str) -> MemberEnd:
        return next(m for m in self.members if m.name == name)

    @property
    def is_w(self) -> bool:
        return isinstance(self.column, WColumnSide)

    @property
    def column_face(self) -> Plate:
        """What the bolts go through on the column side: the column plate, or the
        flange of a W column (as long as the truss plate)."""
        if isinstance(self.column, WColumnSide):
            return self.column.face(max(self.truss_plate.top, self.truss_plate.bottom))
        return self.column_plate

    @property
    def column_key(self) -> str:
        return "column_flange" if self.is_w else "column_plate"


@dataclass(frozen=True)
class Resultant:
    N: float
    V: float
    H: float
    M: float
    M_out: float
    T: float


def resultant(conn: TrussSupport, forces: dict[str, EndForces]) -> Resultant:
    """Sum of the member end forces at the bolt-group centroid."""
    F = [0.0, 0.0, 0.0]
    Mo = [0.0, 0.0, 0.0]
    for m in conn.members:
        f = forces.get(m.name)
        if f is None:
            continue
        th = math.radians(m.angle)
        u = (math.cos(th), 0.0, math.sin(th))
        w = (-math.sin(th), 0.0, math.cos(th))
        y = (0.0, 1.0, 0.0)
        fv = [f.N * u[i] + f.Vy * y[i] + f.Vz * w[i] for i in range(3)]
        mv = [f.Mx * u[i] + f.My * y[i] + f.Mz * w[i] for i in range(3)]
        r = (m.x, 0.0, m.z)
        cross = (r[1] * fv[2] - r[2] * fv[1], r[2] * fv[0] - r[0] * fv[2],
                 r[0] * fv[1] - r[1] * fv[0])
        for i in range(3):
            F[i] += fv[i]
            Mo[i] += mv[i] + cross[i]
    return Resultant(N=F[0], V=F[2], H=F[1], M=Mo[1], M_out=-Mo[2], T=Mo[0])


def _rename(check: CheckResult, key: str) -> CheckResult:
    return check.model_copy(update={"id": f"truss.{key}", "text_id": f"check.truss.{key}"})


def _hole(bolt: BoltSpec) -> float:
    return bolt.hole_dimensions[0]


@dataclass(frozen=True)
class _BoltForces:
    solution: NormalSolution
    tension: float
    """Largest tension per bolt (with the out-of-plane moment)."""
    shear: float
    """Largest shear per bolt."""
    total_tension: float


def _bolt_forces(conn: TrussSupport, R: Resultant) -> _BoltForces:
    lay = conn.bolts
    zs, ys = lay.row_z(), lay.column_y()
    rows = [BoltRow(z, lay.columns, lay.bolt.area) for z in zs]
    cp, tp = conn.column_face, conn.truss_plate
    z0 = -min(cp.bottom, tp.bottom)
    z1 = min(cp.top, tp.top)
    width = min(cp.width, tp.width)
    sol = elastic_tensions(rows, z0, z1, width, R.N, R.M)
    sum_y2 = lay.rows * sum(y * y for y in ys)
    extra = abs(R.M_out) * max(abs(y) for y in ys) / sum_y2 if sum_y2 > 0 else 0.0
    t_max = max(sol.tensions) + extra
    n = lay.rows * lay.columns
    J = sum(y * y + z * z for y in ys for z in zs)
    vz = R.V / n + (R.T * max(abs(y) for y in ys) / J if J > 0 else 0.0)
    vy = R.H / n + (R.T * max(abs(z) for z in zs) / J if J > 0 else 0.0)
    total = sum(t * lay.columns for t in sol.tensions)
    return _BoltForces(sol, t_max, math.hypot(vz, vy), total)


def _panel_checks(conn: TrussSupport, plate: Plate, panel: Panel, T: float, key: str,
                  method: Method, combo: str) -> list[CheckResult]:
    """Yield-line strength of the bolt panel and bolt tension with prying."""
    lay = conn.bolts
    db = lay.bolt.diameter
    ys = lay.column_y()
    edge = plate.width / 2 - max(abs(y) for y in ys)
    B = bolts.bolt_tension(lay.bolt, 0.0, method).capacity
    out: list[CheckResult] = []
    if panel.stiffener_spacing is not None:
        h = panel.stiffener_spacing / 2
        a = panel.c + edge
        yl = yield_line.panel_strength(panel.c, h, h, a, plate.thickness, plate.Fy, T, method,
                                       combo)
        out.append(_rename(yl, f"{key}_panel"))
        rn = yield_line.stiffened_panel(panel.c, h, h, a, plate.thickness, plate.Fy)
        p = yield_line.equivalent_tstub_width(rn, panel.c - db / 2, plate.thickness, plate.Fy)
    else:
        p = lay.pitch
    pr = prying.prying_tension(B, plate.thickness, panel.c, edge, p, db, _hole(lay.bolt),
                               plate.Fu, T, method, combo)
    out.append(_rename(pr, f"{key}_prying"))
    return out


def _bearing_checks(conn: TrussSupport, plate: Plate, v: float, key: str, method: Method,
                    combo: str) -> list[CheckResult]:
    lay = conn.bolts
    dh = _hole(lay.bolt)
    zs = lay.row_z()
    lc = min(plate.top - max(zs), plate.bottom + min(zs)) - dh / 2
    if lay.rows > 1:
        lc = min(lc, lay.pitch - dh)
    br = bolts.bolt_bearing(lay.bolt, plate.thickness, plate.Fu, v, method,
                            conn.deformation_considered, combo=combo)
    to = bolts.bolt_tearout(lay.bolt, plate.thickness, plate.Fu, lc, v, method,
                            conn.deformation_considered, combo=combo)
    return [_rename(br, f"{key}_bearing"), _rename(to, f"{key}_tearout")]


def _detailing(conn: TrussSupport, plate: Plate, key: str) -> list[CheckResult]:
    lay = conn.bolts
    zs, ys = lay.row_z(), lay.column_y()
    pitches = [lay.pitch] * (lay.rows > 1) + [lay.gage] * (lay.columns > 1)
    spacing = min(pitches) if pitches else None
    edge = min(plate.top - max(zs), plate.bottom + min(zs),
               plate.width / 2 - max(abs(y) for y in ys))
    return [_rename(c, f"{key}_{c.id.split('.')[-1]}")
            for c in bolts.bolt_spacing_checks(lay.bolt, spacing, edge, plate.thickness)]


def _hss_props(col: ColumnSide) -> tuple[float, float]:
    """Area and elastic modulus about the axis normal to the truss plane (corners neglected)."""
    A = 2 * col.t * (col.B + col.H) - 4 * col.t ** 2
    S = (col.B * col.H ** 3 - (col.B - 2 * col.t) * (col.H - 2 * col.t) ** 3) / (6 * col.H)
    return A, S


def _w_column_checks(conn: TrussSupport, bf: _BoltForces, method: Method,
                     combo: str) -> list[CheckResult]:
    """Web of a W column under the compression of the contact zone and the tension of
    the bolts (§J10.2, §J10.3); the flange in bending is the T-stub of the column face."""
    col = conn.column
    assert isinstance(col, WColumnSide)
    shape = col.shape
    sol = bf.solution
    c0, c1 = sol.contact
    lb_c = c1 - c0
    out = [_rename(local.web_local_yielding(shape, lb_c, sol.compression, method, col.near_end,
                                            combo), "column_web_compression"),
           _rename(local.web_local_crippling(shape, lb_c, sol.compression, method,
                                             col.near_end, combo), "column_web_crippling")]
    zs = conn.bolts.row_z()
    tension_rows = [z for z, t in zip(zs, sol.tensions, strict=True) if t > 0]
    lb_t = max(tension_rows) - min(tension_rows) if tension_rows else 0.0
    out.append(_rename(local.web_local_yielding(shape, lb_t, bf.total_tension, method,
                                                col.near_end, combo), "column_web_tension"))
    return out


def _column_checks(conn: TrussSupport, bf: _BoltForces, R: Resultant, cf: ColumnForces,
                   method: Method, combo: str) -> list[CheckResult]:
    if isinstance(conn.column, WColumnSide):
        return _w_column_checks(conn, bf, method, combo)
    col = conn.column
    assert isinstance(col, ColumnSide)
    tp = conn.column_plate.thickness
    A, S = _hss_props(col)
    U = hss.chord_utilization(cf.P, cf.M, A, S, col.Fy, method)
    qf = hss.qf_transverse(U, 1.0, compression=cf.P < 0 or cf.M != 0)
    out: list[CheckResult] = []
    sol = bf.solution
    c0, c1 = sol.contact
    lb_c = min(c1 - c0 + 5 * tp, conn.column_plate.top + conn.column_plate.bottom)
    out.append(_rename(hss.sidewall_local_yielding(col.t, col.Fy, lb_c, sol.compression, method,
                                                   combo=combo), "column_sidewall_compression"))
    out.append(_rename(hss.sidewall_crippling(col.t, col.H, col.Fy, lb_c, qf, sol.compression,
                                              method, combo), "column_sidewall_crippling"))
    zs = conn.bolts.row_z()
    tension_rows = [z for z, t in zip(zs, sol.tensions, strict=True) if t > 0]
    lb_t = (max(tension_rows) - min(tension_rows) if tension_rows else 0.0) + 5 * tp
    out.append(_rename(hss.sidewall_local_yielding(col.t, col.Fy, lb_t, bf.total_tension, method,
                                                   combo=combo), "column_sidewall_tension"))
    # flare-bevel groove welds of the column plate to the two HSS corners
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.1, Table J2.2; §J2.4, Eq. J2-3"
    te = c.step("t_e", r"\frac{5}{16} R,\ R = 2t", hss.flare_bevel_throat(col.t, col.process),
                Kind.THICKNESS, f"{SPEC} Table J2.2", t=(col.t, Kind.THICKNESS))
    rn = c.step("R_n", "0.60 F_{EXX} t_e", 0.60 * col.FEXX * te, Kind.FORCE_PER_LENGTH, clause,
                F_EXX=(col.FEXX, Kind.STRESS))
    cap = c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause)
    f = c.step("f", r"\frac{\sqrt{V^2 + H^2}}{2 L_w}",
               math.hypot(R.V, R.H) / (2 * col.corner_weld_length), Kind.FORCE_PER_LENGTH, clause,
               V=(R.V, Kind.FORCE), H=(R.H, Kind.FORCE), L_w=(col.corner_weld_length, Kind.LENGTH))
    out.append(c.result("truss.column_plate_weld", clause, f, cap, Kind.FORCE_PER_LENGTH))
    st = col.stiffener
    if st is not None and bf.tension > 0:
        out += _stiffener_checks(conn, st, bf.tension, U, cf.P < 0 or cf.M != 0, method, combo)
    return out


def _stiffener_checks(conn: TrussSupport, st: Stiffener, F: float, U: float, compression: bool,
                      method: Method, combo: str) -> list[CheckResult]:
    """One stiffener takes the tension F of one bolt to the HSS sidewall."""
    col = conn.column
    assert isinstance(col, ColumnSide)
    e = max(abs(y) for y in conn.bolts.column_y()) - col.B / 2
    out: list[CheckResult] = []
    # welds on the sidewall: shear F along them plus the moment F e (two lines, elastic)
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-4 (elastic method, Manual Part 8)"
    L = st.wall_leg
    fv = F / (2 * L)
    fm = 6 * F * e / (2 * L * L)
    f = c.step("f", r"\sqrt{\left(\frac{F}{2L}\right)^2 + \left(\frac{6 F e}{2 L^2}\right)^2}",
               math.hypot(fv, fm), Kind.FORCE_PER_LENGTH, clause, F=(F, Kind.FORCE),
               e=(e, Kind.LENGTH), L=(L, Kind.LENGTH))
    w = welds.fillet_weld_per_length(st.weld_size, st.FEXX, f, method, 0.0, combo)
    out.append(_rename(w.model_copy(update={"steps": tuple(c.steps) + w.steps}),
                       "stiffener_wall_weld"))
    # welds on the column plate: F normal to their axis (θ = 90°)
    w = welds.fillet_weld_per_length(st.weld_size, st.FEXX, F / (2 * st.plate_leg), method,
                                     90.0, combo)
    out.append(_rename(w, "stiffener_plate_weld"))
    # local yielding of the stiffener as a transverse element on the sidewall (Eq. K1-1)
    out.append(_rename(hss.transverse_element_yielding(col.H, col.t, col.Fy, L, st.thickness,
                                                       st.Fy, F, method, combo),
                       "stiffener_yielding"))
    # plastification of the sidewall under the tension half of the weld
    Fn = 1.5 * F * e / L
    hb = st.thickness + 2 * st.weld_size
    qf = hss.qf_transverse(U, (L / 2) / col.H, compression)
    out.append(_rename(hss.wall_plastification(col.H, col.t, col.Fy, L / 2, hb, qf, Fn, method,
                                               combo), "column_wall_plastification"))
    return out


def _member_checks(m: MemberEnd, f: EndForces, method: Method, combo: str) -> list[CheckResult]:
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4, Eq. J2-4 (elastic method, Manual Part 8)"
    fn = abs(f.N) / m.weld_length + abs(f.My) / m.weld_modulus
    fv = math.hypot(f.Vy, f.Vz) / m.weld_length
    d = c.step("f", r"\sqrt{\left(\frac{N}{L_w} + \frac{M_y}{S_w}\right)^2 + "
               r"\left(\frac{V}{L_w}\right)^2}", math.hypot(fn, fv), Kind.FORCE_PER_LENGTH,
               clause, N=(f.N, Kind.FORCE), M_y=(f.My, Kind.MOMENT),
               L_w=(m.weld_length, Kind.LENGTH))
    w = welds.fillet_weld_per_length(m.weld_size, m.FEXX, d, method, 0.0, combo)
    out = [w.model_copy(update={"id": f"truss.member_weld.{m.name}",
                                "text_id": "check.truss.member_weld",
                                "steps": tuple(c.steps) + w.steps})]
    if f.N > 0:
        y = elements.tension_yielding(m.area, m.Fy, f.N, method, combo=combo)
        r = elements.tension_rupture(m.U * m.area, m.Fu, f.N, method, combo=combo)
        out += [y.model_copy(update={"id": f"truss.member_yielding.{m.name}",
                                     "text_id": "check.truss.member_yielding"}),
                r.model_copy(update={"id": f"truss.member_rupture.{m.name}",
                                     "text_id": "check.truss.member_rupture"})]
    return out


def check_truss_support(conn: TrussSupport, forces: dict[str, EndForces],
                        column: ColumnForces, method: Method, combo: str = "",
                        ) -> list[CheckResult]:
    """All checks for one load combination."""
    R = resultant(conn, forces)
    bf = _bolt_forces(conn, R)
    lay = conn.bolts
    out: list[CheckResult] = []
    tension = bolts.bolt_tension(lay.bolt, bf.tension, method, combo)
    out.append(_rename(tension.model_copy(update={"clause": f"{tension.clause}; {MANUAL7}"}),
                       "bolt_tension"))
    out.append(_rename(bolts.bolt_shear(lay.bolt, bf.shear, method, combo=combo), "bolt_shear"))
    out.append(_rename(bolts.bolt_tension_shear(lay.bolt, bf.tension, bf.shear, method,
                                                combo=combo), "bolt_combined"))
    if lay.slip_critical:
        n_t = sum(1 for t in bf.solution.tensions if t > 0) * lay.columns
        out.append(_rename(bolts.bolt_slip(lay.bolt, bf.shear, method, lay.pretension,
                                           tension=bf.tension, bolts_in_tension=1, combo=combo)
                           .model_copy(update={"clause": f"{SPEC} §J3.9, §J3.10 "
                                                         f"({n_t} bolts in tension)"}),
                           "bolt_slip"))
    for plate, panel, key in ((conn.column_face, conn.column_panel, conn.column_key),
                              (conn.truss_plate, conn.truss_panel, "truss_plate")):
        if bf.tension > 0:
            out += _panel_checks(conn, plate, panel, bf.tension, key, method, combo)
        out += _bearing_checks(conn, plate, bf.shear, key, method, combo)
    out += _column_checks(conn, bf, R, column, method, combo)
    for m in conn.members:
        if m.name in forces:
            out += _member_checks(m, forces[m.name], method, combo)
    return out


def detailing_checks(conn: TrussSupport) -> list[CheckResult]:
    """Bolt spacing and edge distances on both plates, or on the truss plate and the
    flange of a W column (independent of the loads)."""
    return _detailing(conn, conn.column_face, conn.column_key) + \
        _detailing(conn, conn.truss_plate, "truss_plate")


def check_truss_support_envelope(
    conn: TrussSupport,
    cases: list[tuple[str, dict[str, EndForces], ColumnForces]],
    method: Method,
) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus detailing."""
    best: dict[str, CheckResult] = {}
    for name, forces, column in cases:
        for r in check_truss_support(conn, forces, column, method, name):
            if r.id not in best or (r.applicable and r.ratio > best[r.id].ratio):
                best[r.id] = r
    return list(best.values()) + detailing_checks(conn)

