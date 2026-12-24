# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Support joint of a truss against a W column, with a gusset plate and without a seat.

The chord and the end diagonal reach a gusset whose vertical edge is joined to the flange or
to the web of the column. The gusset and its members are those of :mod:`.gusset_joint` with
the column in the place of the chord: ``u`` goes up along the column and ``w`` away from its
face, so the chord is the ``middle`` member (90° from the column), a diagonal that leaves
the joint upwards is the ``right`` one and downwards the ``left`` one, each with its angle
from the column.

The node is on the axis of the column (on its web, in a joint to the web) or at
``work_point`` from its face. Forces of the edge, at its middle, by equilibrium of the
members: N (tension pulls the gusset from the column), V along the column and M. With the node
on the axis of the column the connection takes the moment that brings V to that axis; with
the node on the face, ``work_point`` = 0, the connection is a hinge and the column takes it.

Connection to the column:

* :class:`~openconex.connections.bracing.corner.GussetWeld`: fillets on both faces;
* :class:`~openconex.connections.bracing.corner.GussetShear`: single plate or double angles,
  bolted to the gusset. M goes to the bolts in proportion to their distance to the middle of
  the line, so the connection is checked for N ± n |M| y_max/Σy²;
* :class:`GussetEndPlate`: plate welded to the edge of the gusset and bolted to the column.

The connection has to be centred on the edge that it joins.

Checks: the members and the gusset as in :mod:`.gusset_joint`, the gusset along the column,
the connection and the flange or the web of the column (§J10; yield lines of the web), without
the column as a member, whose design has to include :func:`column_moment`.

Units: N, mm, MPa.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from openconex.connections.bracing.brace import (
    CLEARANCE,
    GEOMETRY,
    MANUAL,
    BraceKind,
    Point,
    fillet_line,
    interface_yield,
    steel_grade,
)
from openconex.connections.bracing.chevron import _mirror
from openconex.connections.bracing.corner import (
    SIXTEENTH,
    BeamColumnBrace,
    GussetShear,
    GussetWeld,
    Support,
    _adapted,
    _bolt_line,
    _check_shear_type,
    _connected_web,
    _length_of,
    _outline,
    _polygon_gap,
    _support_checks,
    _worst,
    column_web_yield_line,
)
from openconex.connections.shear.check import check_shear_connection
from openconex.connections.shear.double_angle import DoubleAngle
from openconex.connections.truss import gusset_joint as gj
from openconex.connections.truss.gusset_joint import (
    EdgeForces,
    GussetJoint,
    GussetJointForces,
    HSSChord,
    JointMember,
    check_gusset_members,
    edge_forces,
    gusset_member_detailing,
    placed_members,
)
from openconex.core.checks import CheckResult
from openconex.core.loads import Forces, Method
from openconex.core.materials import ELECTRODES, SteelGrade
from openconex.core.model import BoltSpec, HSSShape, IShape
from openconex.kernel import bolts as kb
from openconex.kernel import elements as ke
from openconex.kernel import local as kl
from openconex.kernel import welds as kw
from openconex.kernel.bolt_normal import BoltRow, elastic_tensions
from openconex.kernel.design import SPEC, Calc
from openconex.kernel.prying import prying_tension
from openconex.units import Kind

__all__ = [
    "GussetEndPlate", "TrussColumnGusset", "check_truss_column_gusset",
    "check_truss_column_gusset_envelope", "column_moment", "truss_column_detailing",
]

PREFIX = "truss_column"
STATICS = "Statics"
D = Kind.DIMENSIONLESS


@dataclass(frozen=True)
class GussetEndPlate:
    """Plate across the edge of the gusset, with two lines of bolts to the column."""

    bolt: BoltSpec
    rows: int
    spacing: float
    gage: float
    thickness: float
    width: float
    length: float
    """Along the column."""
    weld: float
    """Fillets on both faces of the gusset."""
    grade: str = "ASTM A36"

    def __post_init__(self) -> None:
        if self.rows < 2 or self.spacing <= 0 or self.gage <= 0:
            raise ValueError("the end plate needs at least two rows of bolts")
        if self.length <= (self.rows - 1) * self.spacing or self.width <= self.gage:
            raise ValueError("the bolts do not fit on the end plate")

    @property
    def edge(self) -> float:
        return (self.length - (self.rows - 1) * self.spacing) / 2

    def heights(self) -> list[float]:
        first = -(self.rows - 1) * self.spacing / 2
        return [first + i * self.spacing for i in range(self.rows)]


@dataclass(frozen=True)
class TrussColumnGusset:
    column: IShape
    chord: JointMember
    """At 90° from the column."""
    connection: GussetWeld | GussetShear | GussetEndPlate
    upper: JointMember | None = None
    """Diagonal that leaves the joint upwards, with its angle from the column."""
    lower: JointMember | None = None
    top_edge: float = 0.0
    """From the line of the node to the upper end of the edge of the gusset."""
    bottom_edge: float = 0.0
    support: str = "flange"
    """``flange`` or ``web`` of the column."""
    setback: float = 0.0
    """From the face of the column to the edge of the gusset."""
    work_point: float | None = None
    """From the face of the column to the node, into the column; None: its axis."""
    column_near_end: bool = False
    """The column ends at the joint (Eq. J10-3 and J10-5)."""
    web_backed: bool = False
    """Joint to the web: another truss on the other side gives the same force."""
    outline: tuple[Point, ...] | None = None
    electrode: str = "E70XX"
    library: Mapping[str, SteelGrade] | None = None

    def __post_init__(self) -> None:
        Support(self.support)
        c = self.connection
        if isinstance(c, GussetShear):
            _check_shear_type(c.connection)
            if self.setback <= 0:
                raise ValueError("a gusset with a plate or angles needs a setback")
            el: Any = c.connection.element
            if el.rows < 2:
                raise ValueError("the connection to the column needs at least two rows")
        elif isinstance(c, GussetWeld) and self.setback:
            raise ValueError("a gusset welded to the column has no setback")
        elif isinstance(c, GussetEndPlate) and abs(self.setback - c.thickness) > 1e-6:
            raise ValueError("the setback of an end plate is its thickness")
        if self.chord.section.kind is BraceKind.W:
            raise ValueError("a W chord is not covered in joints with a gusset")
        _ = self.joint

    @property
    def on_web(self) -> bool:
        return self.support == "web"

    @property
    def axis(self) -> float:
        """From the face of the column to its axis."""
        return self.column.tw / 2 if self.on_web else self.column.d / 2

    @property
    def node(self) -> float:
        """From the edge of the gusset to the node."""
        return self.setback + (self.axis if self.work_point is None else self.work_point)

    @property
    def joint(self) -> GussetJoint:
        """The joint of :mod:`.gusset_joint`; its chord only gives the place of the node."""
        stand_in = HSSChord(HSSShape(name="column", d=200.0, width=200.0, t=10.0), 5.0)
        return GussetJoint(stand_in, self.top_edge, self.bottom_edge, self.lower, self.chord,
                           self.upper, self.node, self.outline, self.electrode, self.library)

    @property
    def side(self) -> BeamColumnBrace:
        """The column for the functions of :mod:`~openconex.connections.bracing.corner`,
        which only read these attributes."""
        shell: Any = _ColumnSide(self.column, self.on_web, self.web_backed, self.support,
                                 self.column_near_end)
        return shell


@dataclass(frozen=True)
class _ColumnSide:
    column: IShape
    on_web: bool
    web_backed: bool
    support: str
    column_near_end: bool


def _own(r: CheckResult, key: str) -> CheckResult:
    return r.model_copy(update={"id": f"{PREFIX}.{key}", "text_id": f"check.{PREFIX}.{key}"})


def _retitle(r: CheckResult) -> CheckResult:
    """A check of :mod:`~openconex.connections.bracing.corner`, under this joint."""
    return _own(r, r.id.split(".")[-1])


def column_moment(joint: TrussColumnGusset, f: GussetJointForces) -> float:
    """Moment of the members about the axis of the column at the level of the node."""
    return gj._sum(joint.joint, f, joint.joint.members, (0.0, -joint.setback - joint.axis))[2]


# ---------------------------------------------------------------- connection

def _edge_steps(e: EdgeForces, method: Method, combo: str) -> Calc:
    c = Calc(method, combo)
    c.step("N", r"\text{normal to the column}", e.N, Kind.FORCE, STATICS)
    c.step("V", r"\text{along the column}", e.V, Kind.FORCE, STATICS)
    c.step("M", r"\text{about the middle of the edge}", e.M, Kind.MOMENT, STATICS)
    return c


def _column_web_or_flange(joint: TrussColumnGusset, N: float, M: float, L: float, width: float,
                          method: Method, combo: str) -> list[CheckResult]:
    """Column under a force spread along ``L`` (welded gusset or end plate)."""
    col = joint.column
    pull = max(abs(N) + 4 * abs(M) / L, 0.0)
    if joint.on_web:
        if joint.web_backed or pull == 0:
            return []
        return [_own(column_web_yield_line(col, L, width, pull, method, combo),
                     "column_web_yield_line")]
    out = [_own(kl.web_local_yielding(col, L, pull, method, joint.column_near_end, combo),
                "column_web_yielding")]
    push = max(-N, 0.0) + 4 * abs(M) / L
    if push > 0:
        out.append(_own(kl.web_local_crippling(col, L, push, method, joint.column_near_end,
                                               combo), "column_web_crippling"))
    return out


def _weld_checks(joint: TrussColumnGusset, size: float, e: EdgeForces, steel: SteelGrade,
                 method: Method, combo: str) -> list[CheckResult]:
    j = joint.joint
    FEXX = ELECTRODES[joint.electrode].FEXX
    return [_own(fillet_line(e.N, e.V, e.M, j.length, size, FEXX, method, combo, "x"),
                 "column_weld"),
            _own(interface_yield(e.N, e.V, e.M, j.length, j.thickness, steel.Fy, method, combo,
                                 "x"), "gusset_column_edge")]


def _shear_checks(joint: TrussColumnGusset, side: GussetShear, e: EdgeForces, steel: SteelGrade,
                  method: Method, combo: str) -> list[CheckResult]:
    """Single plate or double angles."""
    j, t = joint.joint, joint.joint.thickness
    conn = _adapted(joint.side, side.connection, t, steel.Fu, None, joint.setback)
    el: Any = conn.element
    a, lines, gage = _bolt_line(conn)
    n, y = el.rows, (el.rows - 1) * el.spacing / 2
    inertia = sum((y - i * el.spacing) ** 2 for i in range(n))
    clause = f"{SPEC} §J3; {MANUAL}, Part 7 (elastic bolt line)"
    # moment on the face of the column, about the middle of the connection
    shift = side.bottom + el.length / 2 - j.length / 2
    M = e.moment_at(-joint.setback) - shift * e.N
    cases: list[tuple[float, tuple[Any, ...]]] = []
    for sign, name in ((1.0, "+"), (-1.0, "-")):
        c = Calc(method, combo)
        ne = c.step("N_e", rf"N {name} n |M| \frac{{y_{{max}}}}{{\Sigma y^2}}",
                    e.N + sign * n * abs(M) * y / inertia, Kind.FORCE, clause,
                    N=(e.N, Kind.FORCE), M=(M, Kind.MOMENT), y_max=(y, Kind.LENGTH), n=(n, D))
        if not any(abs(ne - other) < 1e-6 for other, _ in cases):
            cases.append((ne, tuple(c.steps)))
    ends = (side.bottom + el.lev, j.length - side.bottom - el.length + el.lev)
    out: list[CheckResult] = []
    for ne, steps in cases:
        part = [r.model_copy(update={"id": f"{PREFIX}.connection.{r.id}"})
                for r in check_shear_connection(conn, Forces(P=-ne, V2=e.V), method, combo)]
        part += [_retitle(r) for r in _connected_web(
            PREFIX, "gusset_column", conn, e.V, ne, steel, t, a - joint.setback, min(ends),
            method, combo)]
        part += [_retitle(r) for r in _support_checks(joint.side, conn, e.V, ne, method, combo,
                                                      PREFIX)]
        out += [r.model_copy(update={"steps": steps + r.steps}) for r in part]
    far = a + (lines - 1) * gage - joint.setback
    out.append(_own(interface_yield(e.N, e.V, max(abs(e.M), abs(e.moment_at(far))), j.length, t,
                                    steel.Fy, method, combo, "x"), "gusset_column_edge"))
    hole = el.bolt.hole_dimensions[0] + SIXTEENTH
    out.append(_own(ke.shear_rupture((j.length - n * hole) * t, steel.Fu, abs(e.V), method,
                                     combo), "gusset_column_rupture"))
    return _worst(out)


def _end_plate_checks(joint: TrussColumnGusset, p: GussetEndPlate, e: EdgeForces,
                      steel: SteelGrade, method: Method, combo: str) -> list[CheckResult]:
    """End plate: bolts with the elastic neutral axis, prying of the plate and of the flange
    of the column, and shear."""
    j, col = joint.joint, joint.column
    out = _weld_checks(joint, p.weld, e, steel, method, combo)
    bolt, n = p.bolt, 2 * p.rows
    rows = [BoltRow(z, 2, bolt.area) for z in p.heights()]
    M = e.moment_at(-joint.setback)
    sol = elastic_tensions(rows, -p.length / 2, p.length / 2, p.width, e.N, M)
    clause = f"{MANUAL}, Part 7 (eccentricity normal to the faying surface)"
    c = Calc(method, combo)
    T = c.step("T", r"\text{most pulled bolt}", max(sol.tensions), Kind.FORCE, clause,
               N=(e.N, Kind.FORCE), M=(M, Kind.MOMENT))
    v = c.step("v", r"\frac{|V|}{n}", abs(e.V) / n, Kind.FORCE, clause, n=(n, D))
    steps = tuple(c.steps)

    def add(r: CheckResult, key: str) -> None:
        out.append(_own(r.model_copy(update={"steps": steps + r.steps}), key))

    add(kb.bolt_shear(bolt, v, method, combo=combo), "plate_bolt_shear")
    both = kb.bolt_tension_shear(bolt, T, v, method, combo=combo)
    add(both, "plate_bolt_tension")
    ps = steel_grade(p.grade, joint.library)
    dh = bolt.hole_dimensions[0]
    ts = col.tf
    if joint.on_web:
        ts = col.tw / 2 if joint.web_backed else col.tw
    for t, Fu, key in ((p.thickness, ps.Fu, "plate"), (ts, col.material.Fu, "column")):
        add(kb.bolt_bearing(bolt, t, Fu, v, method, combo=combo), f"{key}_bolt_bearing")
        lc = p.spacing - dh if key == "column" else min(p.edge - dh / 2, p.spacing - dh)
        add(kb.bolt_tearout(bolt, t, Fu, lc, v, method, combo=combo), f"{key}_bolt_tearout")
    hole = dh + SIXTEENTH
    half = abs(e.V) / 2
    add(ke.shear_yielding(p.length * p.thickness, ps.Fy, half, method, combo),
        "plate_shear_yield")
    add(ke.shear_rupture((p.length - p.rows * hole) * p.thickness, ps.Fu, half, method, combo),
        "plate_shear_rupture")
    gross = (p.length - p.edge) * p.thickness
    add(ke.block_shear(gross, gross - (p.rows - 0.5) * hole * p.thickness,
                       ((p.width - p.gage) / 2 - hole / 2) * p.thickness, ps.Fy, ps.Fu, half,
                       method, 1.0, combo), "plate_block_shear")
    if T > 0:
        arm = (p.gage - j.thickness) / 2
        trib = min(p.spacing, p.edge + p.spacing / 2, 3.5 * arm)
        add(prying_tension(both.capacity, p.thickness, arm, (p.width - p.gage) / 2, trib,
                           bolt.diameter, dh, ps.Fu, T, method, combo), "plate_prying")
        if not joint.on_web:
            arm = (p.gage - col.tw) / 2
            add(prying_tension(both.capacity, col.tf, arm,
                               min((col.bf - p.gage) / 2, (p.width - p.gage) / 2),
                               min(p.spacing, 3.5 * arm), bolt.diameter, dh, col.material.Fu, T,
                               method, combo), "column_flange_prying")
    return out


# ---------------------------------------------------------------- checks

def check_truss_column_gusset(joint: TrussColumnGusset, forces: GussetJointForces,
                              method: Method = Method.LRFD, combo: str = "") -> list[CheckResult]:
    """Checks of the joint under one combination, without the detailing. ``left``, ``middle``
    and ``right`` of the forces are the lower diagonal, the chord and the upper diagonal;
    the rest are not used."""
    j = joint.joint
    f = GussetJointForces(forces.left, forces.middle, forces.right)
    steel = steel_grade(j.grade, joint.library)
    # the edge is checked below, with the connection
    out = [r for r in check_gusset_members(j, f, method, combo)
           if not r.id.endswith(".gusset_chord_edge")]
    e = edge_forces(j, f)
    side = joint.connection
    if isinstance(side, GussetWeld):
        part = _weld_checks(joint, side.size, e, steel, method, combo)
        part += _column_web_or_flange(joint, e.N, e.M, j.length,
                                      j.thickness + 2 * side.size, method, combo)
    elif isinstance(side, GussetEndPlate):
        part = _end_plate_checks(joint, side, e, steel, method, combo)
        run = (side.rows - 1) * side.spacing
        part += _column_web_or_flange(joint, e.N, e.M, run if joint.on_web else side.length,
                                      side.gage, method, combo)
    else:
        part = _shear_checks(joint, side, e, steel, method, combo)
    steps = tuple(_edge_steps(e, method, combo).steps)
    return out + [r.model_copy(update={"steps": steps + r.steps}) for r in part]


def truss_column_detailing(joint: TrussColumnGusset) -> list[CheckResult]:
    """Checks that do not depend on the loads."""
    j, col, side = joint.joint, joint.column, joint.connection
    out = gusset_member_detailing(j)
    outlines = [_mirror(_outline(m, -m.offset)) if s == "left" else _outline(m, -m.offset)
                for s, m in placed_members(j).items()]
    part = col.tw if joint.on_web else col.tf
    t, L = j.thickness, j.length

    def flag(key: str, need: float, have: float, symbols: tuple[str, str]) -> None:
        out.append(_own(gj._flag(key, need, have, symbols, GEOMETRY), key))

    def fits(width: float) -> None:
        # flat width of the flange, or of the web between its fillets
        flat = col.d - 2 * col.k_des if joint.on_web else col.bf
        flag("connection_width", width, flat, ("b", "b_c"))

    if isinstance(side, GussetWeld):
        out += [_own(r, f"column_weld_{r.id.split('.')[-1]}")
                for r in kw.fillet_size_checks(side.size, L, min(t, part))]
        fits(t + 2 * side.size)
        return out
    if isinstance(side, GussetEndPlate):
        out += [_own(r, f"column_weld_{r.id.split('.')[-1]}")
                for r in kw.fillet_size_checks(side.weld, L, min(t, side.thickness))]
        edge = min(side.edge, (side.width - side.gage) / 2)
        if not joint.on_web:
            edge = min(edge, (col.bf - side.gage) / 2)
        out += [_own(r, f"plate_bolt_{r.id.split('.')[-1]}") for r in kb.bolt_spacing_checks(
            side.bolt, side.spacing, edge, min(side.thickness, part))]
        flag("plate_bolt_clearance", t / 2 + side.weld + 1.25 * side.bolt.diameter,
             side.gage / 2, ("g_{min}", "g/2"))
        if not joint.on_web:
            flag("column_bolt_clearance",
                 col.tw / 2 + max(col.k_des - col.tf, 0.0) + side.bolt.diameter,
                 side.gage / 2, ("g_{min}", "g/2"))
        fits(side.width if joint.on_web else side.gage)
        flag("plate_covers_edge", L, side.length, ("L_g", "L_p"))
        return out
    el: Any = side.connection.element
    a, lines, gage = _bolt_line(side.connection)
    first, length = a - joint.setback, _length_of(side.connection)
    ends = min(side.bottom + el.lev, L - side.bottom - length + el.lev)
    out += [_own(r, f"gusset_column_bolt_{r.id.split('.')[-1]}") for r in kb.bolt_spacing_checks(
        el.bolt, el.spacing, min(first, ends), t)]
    flag("connection_on_edge", side.bottom + length, L, ("L_p", "L_g"))
    tip = first + (lines - 1) * gage + (el.leh_beam if isinstance(el, DoubleAngle) else el.leh)
    b0 = side.bottom - joint.bottom_edge
    zone = [(b0, -joint.setback), (b0 + length, -joint.setback), (b0 + length, tip), (b0, tip)]
    flag("clearance_connection", CLEARANCE, min(_polygon_gap(p, zone) for p in outlines),
         ("g_{min}", "g"))
    if isinstance(el, DoubleAngle):
        fits(2 * side.connection.outstanding_leg + t)
        if not joint.on_web:
            conn = side.connection
            edge = min((col.bf - conn.gage) / 2,
                       (2 * conn.outstanding_leg + t - conn.gage) / 2)
            out += [_own(r, f"column_bolt_{r.id.split('.')[-1]}") for r in
                    kb.bolt_spacing_checks(el.bolt, el.spacing, edge, col.tf)]
    else:
        fits(el.thickness + 2 * el.weld)
    return out


def check_truss_column_gusset_envelope(joint: TrussColumnGusset,
                                       cases: Iterable[tuple[str, GussetJointForces]],
                                       method: Method = Method.LRFD) -> list[CheckResult]:
    """Governing result of each check over the combinations, with the detailing."""
    results = [r for name, f in cases
               for r in check_truss_column_gusset(joint, f, method, name)]
    return [*_worst(results), *truss_column_detailing(joint)]
