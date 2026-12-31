# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Vertical braces with gussets at a beam-column joint (AISC Manual Part 13, Design Guide 29).

One or two braces reach the joint on one side of the column: ``upper`` above the beam and
``lower`` below it. Each gusset is fillet-welded to the beam flange and reaches the column
with a shear connection (single plates or double angles, :class:`GussetShear`), with
fillet welds (:class:`GussetWeld`) or not at all (Special Case 3). The beam reaches the
column with a shear connection or, welded, with a moment connection. The column takes the
joint on its flange or on its web.

Forces. The brace force P is tension positive. The Uniform Force Method (:mod:`.ufm`)
shares it between the edges of the gusset; its distances start at the column face, or at
the column axis for a column web (``ec = 0``). ``N_beam`` is the axial force of the beam
beyond the gussets, tension positive, and ``R_beam`` its end reaction, upward on the beam.
From the equilibrium of the beam end, the beam-to-column connection carries

    V = R − V_b,upper + V_b,lower      T = N_beam + Σ H_b   (tension positive)

The normal forces H_c are not reduced by the distortion of the frame (Design Guide 29
§4.2.6), which is on the safe side.

Checks of each brace: those of :mod:`.brace`, the weld of the gusset to the beam and the
gusset at both edges, the beam web (§J10.2, §J10.3) with N + 4M/L for the moment, the
connection to the column with the gusset as the connected web, and the column web. Checks
of the joint: the beam-to-column connection with V and T, the beam web between two
gussets that push (§J10.5), the column web in shear and, when the joint is on the column
web, its yield-line strength (Design Guide 29, Example 5.5).

Rectangular HSS column (``support="hss"``). The gusset is fillet-welded to the face of the
tube or goes through it, welded to its two faces, and the beam is joined with a single
plate, on the face or through. ``ec`` is half the depth of the tube. The wall takes the
place of the column web: see :mod:`.hss_corner`. A double angle welded to the tube has no
published procedure for the axial force that this joint always gives the beam, so it is not
available.

The couples that an eccentric work point leaves in the beam and the column are in
:class:`JointForces`: they belong to the design of the members and are not checked here.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any

from openconex.connections.bracing.wbrace import side_width
from openconex.connections.moment.fr_moment import (
    ColumnFace,
    FlangeDetail,
    MomentConnection,
    check_moment_connection,
)
from openconex.connections.moment.fr_moment import detailing_checks as moment_detailing
from openconex.connections.shear.check import ShearConnection, ShearType, check_shear_connection
from openconex.connections.shear.double_angle import DoubleAngle
from openconex.connections.shear.double_angle_axial import AxialBeam
from openconex.connections.shear.extended_single_plate import ExtendedSinglePlate
from openconex.connections.shear.hss_seat import HSSWall
from openconex.connections.shear.single_plate import SinglePlate
from openconex.core.checks import CheckResult
from openconex.core.loads import Forces, Method
from openconex.core.materials import ELECTRODES, SteelGrade
from openconex.core.model import BoltSpec, HSSKind, HSSShape, IShape
from openconex.kernel import bolts as kb
from openconex.kernel import elements as ke
from openconex.kernel import local as kl
from openconex.kernel import welds as kw
from openconex.kernel.design import FLEXURE, SPEC, Calc
from openconex.kernel.prying import prying_min_thickness, prying_tension
from openconex.units import Kind, to_internal

from .brace import (
    CLEARANCE,
    GEOMETRY,
    MANUAL,
    SIXTEENTH,
    Brace,
    BraceKind,
    Point,
    _inside,
    brace_outline,
    check_brace_end,
    fillet_line,
    gusset_polygon,
    interface_yield,
    steel_grade,
    welded_edges,
)
from .hss_corner import (
    axial_group_check,
    hss_detailing,
    hss_gusset_checks,
    hss_panel_shear,
    hss_wall,
)
from .ufm import GussetForces, uniform_forces

__all__ = [
    "BeamColumnBrace",
    "BracingForces",
    "GussetAngles",
    "GussetShear",
    "GussetSide",
    "GussetWeld",
    "JointForces",
    "beam_axial_from_transfer",
    "check_bracing",
    "check_bracing_envelope",
    "column_web_yield_line",
    "detailing_checks",
    "interface_forces",
    "joint_forces",
    "placed_brace",
]

DG29 = "AISC Design Guide 29"
UNDERRUN = to_internal(0.25, "in", Kind.LENGTH)
ROLES = ("upper", "lower")
SHEAR_TYPES = (ShearType.SINGLE_PLATE, ShearType.EXTENDED_SINGLE_PLATE, ShearType.DOUBLE_ANGLE)
STIFF_WEB = 10.0
"""Strength of the column web over the force from which prying is counted (DG29 Ex. 5.5)."""


class Support(StrEnum):
    FLANGE = "flange"
    WEB = "web"
    HSS = "hss"
    """Face of a rectangular HSS column."""


@dataclass(frozen=True)
class GussetShear:
    """Gusset joined to the column with a shear connection.

    The thickness and the steel of the gusset and of the column replace those of the
    connected web and of the support in ``connection``.
    """

    connection: ShearConnection
    bottom: float
    """From the beam flange to the near end of the plate or angles."""


@dataclass(frozen=True)
class GussetWeld:
    """Gusset fillet-welded to the column on both faces."""

    size: float
    through: bool = False
    """HSS column: the gusset crosses the slotted tube and is welded to its two faces."""


@dataclass(frozen=True)
class GussetAngles:
    """Gusset bolted to the beam flange with two angles.

    ``connection`` is a double angle bolted on both legs: the gusset takes the place of the
    beam web and the beam flange that of the support, so ``beam_bolt_line`` goes from the
    flange to the bolts of the gusset and ``gage`` is across the outstanding legs. The
    thickness and the steel of the gusset and of the flange replace those given there.
    """

    connection: ShearConnection
    start: float
    """From the column face to the near end of the angles."""
    gap: float
    """From the beam flange to the edge of the gusset."""


@dataclass(frozen=True)
class GussetSide:
    """One brace with its gusset and the interfaces of the gusset."""

    brace: Brace
    """``brace.eb`` and ``brace.face`` are set by the joint (:func:`placed_brace`)."""
    beam_weld: float
    """Size of the fillets of the gusset to the beam flange, on both faces."""
    column: GussetShear | GussetWeld | None
    """None: gusset welded only to the beam (Special Case 3)."""
    setback: float = 0.0
    """From the column face to the gusset."""
    transfer: float = 0.0
    """Fraction of V_b carried by the column edge instead (Special Case 2)."""
    work_point: tuple[float, float] | None = None
    """(x, y) of the work point from the corner of the column face and the beam flange,
    towards the column axis and the beam axis (Special Case 1); None: on both axes."""
    beam_angles: GussetAngles | None = None
    """Gusset bolted to the beam flange; ``beam_weld`` is not used."""

    @property
    def gap(self) -> float:
        """From the beam flange to the edge of the gusset."""
        return self.beam_angles.gap if self.beam_angles is not None else 0.0


@dataclass(frozen=True)
class BeamColumnBrace:
    beam: IShape
    column: IShape | HSSShape
    """``bf`` of an HSS is the face that takes the joint, ``d`` its depth along the beam
    and ``t`` its design wall thickness."""
    beam_column: ShearConnection | MomentConnection
    upper: GussetSide | None = None
    lower: GussetSide | None = None
    support: str = "flange"
    """``flange`` or ``web`` of the column, or ``hss``."""
    beam_setback: float = 0.0
    """From the column face to the end of the beam."""
    column_near_end: bool = False
    """The column ends at the joint (Eq. J10-3 and J10-5)."""
    column_end: float | None = None
    """HSS column: from the top flange of the beam to the end of the column (Eq. K1-7); None:
    far away."""
    web_backed: bool = False
    """Column web: a matching connection on the other side carries the same force, so the
    web does not bend."""
    eta: float | None = None
    """Special Case 1: fraction of P e in the beam; None: Z_b/(Z_b + 2 Z_c) on a column
    flange and 1 on a column web (Design Guide 29 §4.2.2)."""
    library: Mapping[str, SteelGrade] | None = None
    """Project steels, for the braces and gussets."""

    def __post_init__(self) -> None:
        Support(self.support)
        if self.upper is None and self.lower is None:
            raise ValueError("a bracing connection needs at least one brace")
        bc = self.beam_column
        self._check_column()
        if isinstance(bc, MomentConnection):
            if bc.support is not ColumnFace(self.support):
                raise ValueError("the moment connection is on the other face of the column")
            if bc.detail is FlangeDetail.END_PLATE:
                raise ValueError("end plates are not available in bracing connections")
            if bc.web is None:
                raise ValueError("the moment connection needs its web plate")
        else:
            _check_shear_type(bc)
        for role, side in self.sides():
            if isinstance(side.column, GussetShear):
                _check_shear_type(side.column.connection)
                if side.column.bottom < 0:
                    raise ValueError(f"{role} gusset: the connection to the column starts "
                                     "beyond the beam flange")
            elif isinstance(side.column, GussetWeld):
                if side.setback:
                    raise ValueError(f"{role} gusset: a gusset welded to the column has no "
                                     "setback")
                if side.column.through and not self.on_hss:
                    raise ValueError(f"{role} gusset: only a gusset at an HSS column goes "
                                     "through it")
            elif self.support == "flange" and not isinstance(bc, MomentConnection):
                raise ValueError(f"{role} gusset: a gusset welded only to the beam at a column "
                                 "flange needs a moment connection of the beam (AISC Manual "
                                 "Part 13, Special Case 3)")
            if side.beam_angles is not None:
                conn = side.beam_angles.connection
                _check_shear_type(conn)
                if conn.type is not ShearType.DOUBLE_ANGLE:
                    raise ValueError(f"{role} gusset: it is bolted to the beam with double "
                                     "angles")
                if conn.element.rows < 2:  # type: ignore[union-attr]
                    raise ValueError(f"{role} gusset: the angles on the beam need at least "
                                     "two bolts in each line")
                if side.beam_angles.gap <= 0:
                    raise ValueError(f"{role} gusset: bolted to the beam, it needs a gap to "
                                     "the flange")
                if side.beam_angles.start < self.beam_setback:
                    raise ValueError(f"{role} gusset: the angles start before the end of the "
                                     "beam")
            if not 0.0 <= side.transfer <= 1.0:
                raise ValueError(f"{role} gusset: the transfer must be between 0 and 1")

    def _check_column(self) -> None:
        col, bc = self.column, self.beam_column
        if isinstance(col, HSSShape) is not self.on_hss:
            raise ValueError("an HSS column needs support='hss'")
        if not isinstance(col, HSSShape):
            if self.column_end is not None:
                raise ValueError("column_end is for HSS columns; use column_near_end")
            return
        if col.kind is HSSKind.ROUND:
            raise ValueError("the HSS column of a bracing connection is square or rectangular")
        if self.column_near_end:
            raise ValueError("the end of an HSS column is given by column_end")
        if isinstance(bc, MomentConnection) or bc.type is not ShearType.SINGLE_PLATE:
            raise ValueError("at an HSS column the beam is joined with a single plate, on the "
                             "face or through it")
        for role, side in self.sides():
            if not isinstance(side.column, GussetWeld):
                raise ValueError(f"{role} gusset: at an HSS column it is welded to the column")

    def sides(self) -> list[tuple[str, GussetSide]]:
        return [(role, s) for role, s in zip(ROLES, (self.upper, self.lower), strict=True)
                if s is not None]

    @property
    def on_web(self) -> bool:
        return self.support == "web"

    @property
    def on_hss(self) -> bool:
        return self.support == "hss"

    @property
    def w_column(self) -> IShape:
        """The column, when it is not an HSS."""
        assert isinstance(self.column, IShape)
        return self.column

    @property
    def ec(self) -> float:
        """From the column axis to the face that takes the joint."""
        return self.column.tw / 2 if self.on_web else self.column.d / 2

    @property
    def eb(self) -> float:
        return self.beam.d / 2

    @property
    def beam_share(self) -> float:
        """η of Design Guide 29 Eq. 4-8."""
        if self.eta is not None:
            return self.eta
        if self.on_web:
            return 1.0
        zb, zc = _plastic_modulus(self.beam), _plastic_modulus(self.column)
        return zb / (zb + 2 * zc)


@dataclass(frozen=True)
class BracingForces:
    """Forces of one combination at the joint."""

    upper: float = 0.0
    """Axial force of the upper brace, tension positive."""
    lower: float = 0.0
    R_beam: float = 0.0
    """End reaction of the beam, upward on the beam."""
    N_beam: float = 0.0
    """Axial force of the beam beyond the gussets, tension positive."""
    M_beam: float = 0.0
    """End moment of the beam (moment connections)."""
    column_shear: float = 0.0
    column_axial: float = 0.0
    """Axial force of the column at the joint, compression positive."""
    column_moment: float = 0.0
    """HSS column: moment at the joint that compresses the loaded face."""


@dataclass(frozen=True)
class JointForces:
    """Forces on the beam-to-column connection and couples left in the members."""

    V: float
    """Shear, upward on the beam."""
    T: float
    """Normal force, tension positive."""
    M: float
    """Moment, for a moment connection."""
    interfaces: Mapping[str, dict[str, float]] = field(default_factory=dict)
    """Interface forces of each gusset, by ``upper`` and ``lower``."""
    member_beam: float = 0.0
    """Sum of |η P e| of the braces: couple for the design of the beam."""
    member_column: float = 0.0
    """Sum of |(1 − η) P e|, shared by the column above and below the joint."""


def _check_shear_type(conn: ShearConnection) -> None:
    if conn.type not in SHEAR_TYPES:
        raise ValueError(f"{conn.type.value} is not available in bracing connections")
    if conn.cope is not None:
        raise ValueError("copes are not available in bracing connections")
    if conn.welded_double_angle:
        raise ValueError("the double angles of a bracing connection are bolted on both legs")
    if conn.type is ShearType.DOUBLE_ANGLE and not (
            conn.gage > 0 and conn.outstanding_leg > 0 and conn.beam_bolt_line > 0):
        raise ValueError("double angles of a bracing connection need gage, outstanding_leg "
                         "and beam_bolt_line")


def _plastic_modulus(s: IShape | HSSShape) -> float:
    if isinstance(s, HSSShape):
        return (s.bf * s.d**2 - (s.bf - 2 * s.t) * (s.d - 2 * s.t) ** 2) / 4
    return s.bf * s.tf * (s.d - s.tf) + s.tw * (s.d - 2 * s.tf) ** 2 / 4


# --------------------------------------------------------------------------- geometry
def _work_point(conn: BeamColumnBrace, side: GussetSide) -> tuple[float, float]:
    return side.work_point if side.work_point is not None else (conn.ec, conn.eb)


def placed_brace(conn: BeamColumnBrace, role: str) -> tuple[Brace, float]:
    """The brace of ``role`` with its work point set, from the edge of the gusset next to
    the beam, and the distance from the work point to the edge next to the column (``ec``
    of :mod:`.brace`)."""
    side = dict(conn.sides())[role]
    x, y = _work_point(conn, side)
    return replace(side.brace, face=role, eb=y + side.gap), x + side.setback


def _length_of(conn: ShearConnection) -> float:
    el: Any = conn.element
    return el.length


def _length(side: GussetSide) -> float:
    assert isinstance(side.column, GussetShear)
    return _length_of(side.column.connection)


def interface_forces(conn: BeamColumnBrace, role: str) -> GussetForces:
    """Interface forces of the gusset of ``role`` for a unit brace tension."""
    side = dict(conn.sides())[role]
    brace, ec_gusset = placed_brace(conn, role)
    g, th = brace.gusset, brace.theta
    lb, lc = welded_edges(gusset_polygon(brace, ec_gusset))
    # column web: the distances start at the column axis, where the web is, and ec = 0
    ec, origin = (0.0, conn.ec) if conn.on_web else (conn.ec, 0.0)
    if side.beam_angles is None:
        a_bar = origin + side.setback + (g.clip + lb) / 2
    else:
        el: Any = side.beam_angles.connection.element
        a_bar = origin + side.beam_angles.start + el.length / 2
    b_bar: float | None = None
    if isinstance(side.column, GussetShear):
        b_bar = side.column.bottom + _length(side) / 2
    elif isinstance(side.column, GussetWeld):
        b_bar = side.gap + (g.clip + lc) / 2
    x, y = _work_point(conn, side)
    e = (conn.eb - y) * math.sin(th) - (conn.ec - x) * math.cos(th)
    return uniform_forces(th, ec, conn.eb, a_bar, b_bar, isinstance(side.column, GussetWeld),
                          side.transfer, 0.0 if abs(e) < 1e-9 else e, conn.beam_share)


def beam_axial_from_transfer(conn: BeamColumnBrace, transfer: float, upper: float = 0.0,
                             lower: float = 0.0) -> float:
    """``N_beam`` from the horizontal force that passes through the column.

    ``transfer`` is the force that this side of the joint exerts on the column, tension
    positive: with the braces in tension, the transfer force A_ub of Design Guide 29
    (compression) is negative.
    """
    forces = {"upper": upper, "lower": lower}
    return transfer - sum(forces[role] * math.sin(side.brace.theta)
                          for role, side in conn.sides())


def joint_forces(conn: BeamColumnBrace, f: BracingForces) -> JointForces:
    """Forces on the beam-to-column connection from the equilibrium of the beam end."""
    P = {"upper": f.upper, "lower": f.lower}
    interfaces = {role: interface_forces(conn, role).scaled(P[role]) for role, _ in conn.sides()}
    V, T, M = f.R_beam, f.N_beam, abs(f.M_beam)
    unbalanced = 0.0
    for role, side in conn.sides():
        u = interfaces[role]
        sign = 1.0 if role == "upper" else -1.0
        V -= sign * u["Vb"]
        T += u["Hb"]
        if side.column is None and not conn.on_web:
            # Special Case 3 at a column flange: V_b e_c goes through the connection
            unbalanced += sign * u["Vb"] * conn.ec
    return JointForces(V, T, M + abs(unbalanced), interfaces,
                       sum(abs(u["M_beam"]) for u in interfaces.values()),
                       sum(abs(u["M_column"]) for u in interfaces.values()))


# --------------------------------------------------------------------------- connections
def _bolt_line(conn: ShearConnection) -> tuple[float, int, float]:
    """(support to first bolt line, bolt lines, gage) on the connected web."""
    el = conn.element
    if isinstance(el, DoubleAngle):
        return conn.beam_bolt_line, 1, 0.0
    assert isinstance(el, SinglePlate | ExtendedSinglePlate)
    if isinstance(el, ExtendedSinglePlate):
        return el.a, el.lines, el.gage
    return el.a, 1, 0.0


def _adapted(joint: BeamColumnBrace, conn: ShearConnection, t: float, Fu: float,
             beam: IShape | None, setback: float, wall: HSSWall | None = None
             ) -> ShearConnection:
    """``conn`` on this column, with a web of thickness ``t`` as the connected part."""
    col = joint.column
    ts = col.tf
    if joint.on_web:
        ts = col.tw / 2 if joint.web_backed else col.tw
    leh = _bolt_line(conn)[0] - setback
    change: dict[str, Any] = {"beam_tw": t, "beam_Fu": Fu, "support_t": ts,
                              "support_Fu": col.material.Fu}
    if not isinstance(conn.element, DoubleAngle):
        change["beam_leh"] = leh
    if wall is not None:
        change["hss"] = wall
    axial = None
    if beam is not None and isinstance(conn.element, DoubleAngle):
        axial = AxialBeam(beam.d, beam.tf, beam.area, beam.material.Fy)
    return replace(conn, element=replace(conn.element, **change), beam=beam, support=col,
                   support_element="web" if joint.on_web else "flange", axial_beam=axial,
                   offset=0.0,
                   beam_leh=leh if isinstance(conn.element, DoubleAngle) else None)


def _prefixed(results: Iterable[CheckResult], prefix: str) -> list[CheckResult]:
    """Results of another module under ``prefix``, with their own titles."""
    return [r.model_copy(update={"id": f"{prefix}.{r.id}"}) for r in results]


def _named(r: CheckResult, prefix: str, key: str) -> CheckResult:
    return r.model_copy(update={"id": f"{prefix}.{key}", "text_id": f"check.bracing.{key}"})


def _connected_web(prefix: str, part: str, conn: ShearConnection, V: float, T: float,
                   steel: SteelGrade, t: float, leh: float, free_end: float | None,
                   method: Method, combo: str) -> list[CheckResult]:
    """Block shear of the web bolted to the connection: of the gusset (``free_end``: from
    the farthest bolt to the end of its edge) or of the beam (None: uncoped)."""
    el: Any = conn.element
    _, lines, gage = _bolt_line(conn)
    hole = el.bolt.hole_dimensions[0] + SIXTEENTH
    width = leh - UNDERRUN + (lines - 1) * gage
    out: list[CheckResult] = []
    shear = axial = None
    if free_end is not None:
        lgv = free_end + (el.rows - 1) * el.spacing
        shear = _named(ke.block_shear(
            lgv * t, (lgv - (el.rows - 0.5) * hole) * t, (width - (lines - 0.5) * hole) * t,
            steel.Fy, steel.Fu, abs(V), method, 1.0 if lines == 1 else 0.5, combo),
            prefix, f"{part}_block_shear")
        out.append(shear)
    if T > 0:
        axial = _named(ke.block_shear(
            2 * width * t, 2 * (width - (lines - 0.5) * hole) * t,
            (el.rows - 1) * (el.spacing - hole) * t, steel.Fy, steel.Fu, T, method, 1.0, combo),
            prefix, f"{part}_block_shear_axial")
        out.append(axial)
    if shear is not None and axial is not None:
        clause = f"{MANUAL}, Part 12, Eq. 12-1"
        c = Calc(method, combo)
        u = c.step("U", r"\left(\frac{V}{R_{v}}\right)^2 + \left(\frac{N}{R_{t}}\right)^2",
                   shear.ratio**2 + axial.ratio**2, clause=clause)
        out.append(_named(c.result(f"{prefix}.{part}", clause, u, 1.0, Kind.DIMENSIONLESS),
                          prefix, f"{part}_block_shear_interaction"))
    return out


def column_web_yield_line(column: IShape, depth: float, gage: float, demand: float,
                          method: Method, combo: str = "") -> CheckResult:
    """Yield lines of a column web pulled or pushed by a connection on one side only.

    R_n = 8 m_p [√(2h/(h − g)) + l/(2(h − g))], m_p = F_y t_w²/4, with ``h`` the clear
    distance between flange fillets, ``g`` the bolt gage (or the plate and its fillets)
    and ``l`` the depth of the bolt pattern (Tamboli, 2010; Design Guide 29, Example 5.5).
    """
    clause = f"{DG29}, Example 5.5 (yield lines; Tamboli, 2010)"
    c = Calc(method, combo)
    Fy, tw = column.material.Fy, column.tw
    mp = c.step("m_p", r"\frac{F_y t_w^2}{4}", Fy * tw * tw / 4, Kind.FORCE, clause,
                F_y=(Fy, Kind.STRESS), t_w=(tw, Kind.THICKNESS))
    h = c.step("h", r"d_c - 2k_{des}", column.d - 2 * column.k_des, Kind.LENGTH, clause)
    free = h - gage
    if free <= 0:
        rn = c.step("R_n", r"g \ge h", 0.0, Kind.FORCE, clause)
    else:
        rn = c.step("R_n", r"8 m_p\left[\sqrt{\frac{2h}{h - g}} + \frac{l}{2(h - g)}\right]",
                    8 * mp * (math.sqrt(2 * h / free) + depth / (2 * free)), Kind.FORCE, clause,
                    g=(gage, Kind.LENGTH), l=(depth, Kind.LENGTH))
    return c.result("bracing.column_web_yield_line", clause, abs(demand),
                    c.available(rn, FLEXURE, Kind.FORCE, clause), Kind.FORCE)


def _flange_prying(col: IShape, conn: ShearConnection, V: float, T: float, method: Method,
                   combo: str, prefix: str, key: str) -> CheckResult:
    """Flange of ``col`` (column or beam) as a tee under the tension of the outstanding
    legs (Manual Part 9)."""
    el = conn.element
    assert isinstance(el, DoubleAngle)
    n, bolt = 2 * el.rows, el.bolt
    B = kb.bolt_tension_shear(bolt, T / n, abs(V), method, planes=n, combo=combo)
    legs = (2 * conn.outstanding_leg + el.beam_tw - conn.gage) / 2
    r = prying_tension(B.capacity, col.tf, (conn.gage - col.tw) / 2,
                       min((col.bf - conn.gage) / 2, legs), el.spacing, bolt.diameter,
                       bolt.hole_dimensions[0], col.material.Fu, T / n, method, combo)
    return _named(r.model_copy(update={"steps": B.steps + r.steps}), prefix, key)


def _support_checks(joint: BeamColumnBrace, conn: ShearConnection, V: float, T: float,
                    method: Method, combo: str, prefix: str) -> list[CheckResult]:
    """Column under the normal force ``T`` (tension positive) of a shear connection."""
    col = joint.column
    if isinstance(col, HSSShape):  # the checks of the wall go with those of the plate
        return []
    el: Any = conn.element
    angles = isinstance(el, DoubleAngle)
    depth = (el.rows - 1) * el.spacing if angles else el.length
    out: list[CheckResult] = []
    if joint.on_web:
        if joint.web_backed or T == 0:
            return out
        gage = conn.gage if angles else el.thickness + 2 * el.weld
        yl = column_web_yield_line(col, depth, gage, T, method, combo)
        out.append(_named(yl, prefix, "column_web_yield_line"))
        if angles and T > 0 and yl.capacity < STIFF_WEB * T:
            r = prying_min_thickness(T / (2 * el.rows),
                                     (conn.gage - el.beam_tw - el.thickness) / 2,
                                     el.length / el.rows, el.bolt.diameter, el.angle_Fu,
                                     el.thickness, method, combo)
            out.append(_named(r.model_copy(update={"clause": f"{r.clause}; {DG29}, Example "
                                                             "5.5 (flexible column web)"}),
                              prefix, "angles_without_prying"))
        return out
    out.append(_named(kl.web_local_yielding(col, depth, abs(T), method, joint.column_near_end,
                                            combo), prefix, "column_web_yielding"))
    if T < 0:
        out.append(_named(kl.web_local_crippling(col, depth, -T, method, joint.column_near_end,
                                                 combo), prefix, "column_web_crippling"))
    elif T > 0 and angles:
        out.append(_flange_prying(col, conn, V, T, method, combo, prefix,
                                  "column_flange_prying"))
    return out


# --------------------------------------------------------------------------- gusset
def _worst(results: Iterable[CheckResult]) -> list[CheckResult]:
    """The governing result of each identifier."""
    best: dict[str, CheckResult] = {}
    for r in results:
        if r.id not in best or (r.applicable and r.ratio > best[r.id].ratio):
            best[r.id] = r
    return list(best.values())


def _beam_angle_checks(beam: IShape, prefix: str, angles: GussetAngles, t: float, lb: float,
                       free_end: float, forces: tuple[float, float, float],
                       edge_moment: float, steel: SteelGrade, method: Method,
                       combo: str) -> list[CheckResult]:
    """Double angles between a gusset of thickness ``t`` and the beam flange, with the
    ``forces`` (N, V, M) of the edge. ``edge_moment`` is the moment in the gusset at its
    bolts, ``lb`` the length of its edge and ``free_end`` from the last bolt to its end.

    The moment of the edge goes to the bolts in proportion to their distance to the
    middle of the line, y: the outermost takes N/n + |M| y_max/Σy². The connection is
    checked for the normal forces n times that value at each end, N_e = N ± n |M| y_max/Σy²,
    exact for the outermost bolt and on the safe side for the angles.
    """
    N, V, M = forces
    given: Any = angles.connection.element
    el = replace(given, beam_tw=t, beam_Fu=steel.Fu, support_t=beam.tf,
                 support_Fu=beam.material.Fu)
    leh = angles.connection.beam_bolt_line - angles.gap
    conn = replace(angles.connection, element=el, beam=None, support=beam,
                   support_element="flange", axial_beam=None, offset=0.0, beam_leh=leh)
    n, y = el.rows, (el.rows - 1) * el.spacing / 2
    inertia = sum((y - i * el.spacing) ** 2 for i in range(n))
    clause = f"{SPEC} §J3; {MANUAL}, Part 7 (elastic bolt line)"
    cases: list[tuple[float, tuple[Any, ...]]] = []
    for sign, name in ((1.0, "+"), (-1.0, "-")):
        c = Calc(method, combo)
        ne = c.step("N_e", rf"N {name} n |M| \frac{{y_{{max}}}}{{\Sigma y^2}}",
                    N + sign * n * abs(M) * y / inertia, Kind.FORCE, clause, N=(N, Kind.FORCE),
                    M=(M, Kind.MOMENT), y_max=(y, Kind.LENGTH), n=(n, Kind.DIMENSIONLESS))
        if (ne, V) != (0.0, 0.0) and not any(ne == other for other, _ in cases):
            cases.append((ne, tuple(c.steps)))
    out: list[CheckResult] = []
    for ne, steps in cases or [(0.0, ())]:
        part = _prefixed(check_shear_connection(conn, Forces(P=-ne, V2=V), method, combo),
                         f"{prefix}.beam")
        part += _connected_web(prefix, "gusset_beam", conn, V, ne, steel, t, leh,
                               free_end, method, combo)
        if ne > 0:
            part.append(_flange_prying(beam, conn, V, ne, method, combo, prefix,
                                       "beam_flange_prying"))
        out += [r.model_copy(update={"steps": steps + r.steps}) for r in part]
    out.append(_named(interface_yield(N, V, edge_moment, lb, t, steel.Fy, method, combo,
                                      "x"), prefix, "gusset_beam_edge"))
    hole = el.bolt.hole_dimensions[0] + SIXTEENTH
    out.append(_named(ke.shear_rupture((lb - n * hole) * t, steel.Fu, abs(V), method, combo),
                      prefix, "gusset_beam_rupture"))
    return _worst(out)


def _free_ends(angles: GussetAngles, setback: float, lb: float) -> tuple[float, float]:
    """From the first and last bolts on the gusset to the ends of its edge at the beam.
    ``setback`` is where the edge starts, measured as ``angles.start``."""
    el: Any = angles.connection.element
    first = angles.start + el.lev - setback
    return first, lb - first - (el.rows - 1) * el.spacing


def _beam_flange_checks(joint: BeamColumnBrace, side: GussetSide, brace: Brace, lb: float,
                        uf: GussetForces, u: Mapping[str, float], steel: SteelGrade,
                        method: Method, combo: str) -> list[CheckResult]:
    """Weld or angles of the gusset on the beam, the gusset along them and the beam web."""
    g, beam, prefix = brace.gusset, joint.beam, brace.prefix
    N, V, M = u["Vb"], u["Hb"], u["Mb"]
    if side.beam_angles is not None:
        angles = side.beam_angles
        L = _length_of(angles.connection)
        out = _beam_angle_checks(beam, prefix, angles, g.thickness, lb,
                                 min(_free_ends(angles, side.setback, lb)), (N, V, M),
                                 abs(M) + abs(V) * angles.connection.beam_bolt_line, steel,
                                 method, combo)
    else:
        L = lb - g.clip
        FEXX = ELECTRODES[brace.electrode].FEXX
        out = [
            _named(fillet_line(N, V, M, L, side.beam_weld, FEXX, method, combo, "x"),
                   prefix, "beam_weld"),
            _named(interface_yield(N, V, M, L, g.thickness, steel.Fy, method, combo, "x"),
                   prefix, "gusset_beam_edge"),
        ]
    end = uf.alpha_bar - (joint.ec if joint.on_web else 0.0) - joint.beam_setback
    clause = f"{SPEC} §J10.2; {DG29}, Example 5.1 (equivalent force)"
    c = Calc(method, combo)
    ne = c.step("N_e", r"|V_b| + \frac{4 |M_b|}{L}", abs(N) + 4 * abs(M) / L, Kind.FORCE, clause,
                V_b=(N, Kind.FORCE), M_b=(M, Kind.MOMENT), L=(L, Kind.LENGTH))
    r = kl.web_local_yielding(beam, L, ne, method, end <= beam.d, combo)
    out.append(_named(r.model_copy(update={"steps": tuple(c.steps) + r.steps}), prefix,
                      "beam_web_yielding"))
    nc = max(-N, 0.0) + 4 * abs(M) / L
    if nc > 0:
        c = Calc(method, combo)
        c.step("N_{e,c}", r"\max(-V_b, 0) + \frac{4 |M_b|}{L}", nc, Kind.FORCE, clause)
        r = kl.web_local_crippling(beam, L, nc, method, end < beam.d / 2, combo)
        out.append(_named(r.model_copy(update={"steps": tuple(c.steps) + r.steps}), prefix,
                          "beam_web_crippling"))
    return out


def _gusset_column_checks(joint: BeamColumnBrace, side: GussetSide, brace: Brace, lc: float,
                          u: Mapping[str, float], steel: SteelGrade, method: Method,
                          combo: str, f: BracingForces | None = None) -> list[CheckResult]:
    """Connection of the gusset to the column, the gusset along it and the column."""
    g, col, prefix = brace.gusset, joint.column, brace.prefix
    V, N, M = u["Vc"], u["Hc"], u["Mc"]
    if isinstance(col, HSSShape):
        assert isinstance(side.column, GussetWeld)
        f = f or BracingForces()
        wall = hss_wall(col, f.column_axial, f.column_moment)
        found = hss_gusset_checks(wall, col.material, N, V, M, lc - g.clip, g.thickness, steel,
                                  side.column.size, side.column.through,
                                  ELECTRODES[brace.electrode].FEXX, method, combo)
        return [_named(r, prefix, key) for key, r in found.items()]
    if isinstance(side.column, GussetWeld):
        L = lc - g.clip
        FEXX = ELECTRODES[brace.electrode].FEXX
        out = [
            _named(fillet_line(N, V, M, L, side.column.size, FEXX, method, combo, "x"),
                   prefix, "column_weld"),
            _named(interface_yield(N, V, M, L, g.thickness, steel.Fy, method, combo, "x"),
                   prefix, "gusset_column_edge"),
        ]
        ne = abs(N) + 4 * abs(M) / L
        if joint.on_web:
            if N and not joint.web_backed:
                out.append(_named(column_web_yield_line(
                    col, L, g.thickness + 2 * side.column.size, N, method, combo), prefix,
                    "column_web_yield_line"))
            return out
        out.append(_named(kl.web_local_yielding(col, L, ne, method, joint.column_near_end,
                                                combo), prefix, "column_web_yielding"))
        nc = max(-N, 0.0) + 4 * abs(M) / L
        if nc > 0:
            out.append(_named(kl.web_local_crippling(col, L, nc, method, joint.column_near_end,
                                                     combo), prefix, "column_web_crippling"))
        return out
    if side.column is None:
        return []
    conn = _adapted(joint, side.column.connection, g.thickness, steel.Fu, None, side.setback)
    el: Any = conn.element
    a, lines, gage = _bolt_line(conn)
    out = _prefixed(check_shear_connection(conn, Forces(P=-N, V2=V), method, combo),
                    f"{prefix}.column")
    # the reaction acts on the column face, so the gusset takes V times the distance to
    # the far bolt line
    out.append(_named(interface_yield(N, V, abs(V) * (a + (lines - 1) * gage), lc, g.thickness,
                                      steel.Fy, method, combo, "x"),
                      prefix, "gusset_column_edge"))
    hole = el.bolt.hole_dimensions[0] + SIXTEENTH
    out.append(_named(ke.shear_rupture((lc - el.rows * hole) * g.thickness, steel.Fu, abs(V),
                                       method, combo), prefix, "gusset_column_rupture"))
    top = lc + side.gap - (side.column.bottom + el.length - el.lev)
    out += _connected_web(prefix, "gusset_column", conn, V, N, steel, g.thickness,
                          a - side.setback, top, method, combo)
    return out + _support_checks(joint, conn, V, N, method, combo, prefix)


# --------------------------------------------------------------------------- joint
def _beam_column_checks(joint: BeamColumnBrace, f: BracingForces, jf: JointForces,
                        method: Method, combo: str) -> list[CheckResult]:
    beam, bc = joint.beam, joint.beam_column
    prefix = "bracing.beam_column"
    if isinstance(bc, MomentConnection):
        mc = replace(bc, beam=beam, column=joint.w_column, column_near_end=joint.column_near_end)
        return _prefixed(check_moment_connection(
            mc, jf.V, jf.M, method, combo,
            column_shear=f.column_shear if mc.panel_zone else None,
            column_axial=abs(f.column_axial), P=-jf.T), prefix)
    wall = (hss_wall(joint.column, f.column_axial, f.column_moment)
            if isinstance(joint.column, HSSShape) else None)
    conn = _adapted(joint, bc, beam.tw, beam.material.Fu, beam, joint.beam_setback, wall)
    out = _prefixed(check_shear_connection(conn, Forces(P=-jf.T, V2=jf.V), method, combo),
                    prefix)
    if conn.type is not ShearType.DOUBLE_ANGLE:
        out += _connected_web(prefix, "beam_web", conn, jf.V, jf.T, beam.material, beam.tw,
                              _bolt_line(conn)[0] - joint.beam_setback, None, method, combo)
    return out + _support_checks(joint, conn, jf.V, jf.T, method, combo, prefix)


def _joint_checks(joint: BeamColumnBrace, f: BracingForces, jf: JointForces,
                  lengths: Mapping[str, float], method: Method,
                  combo: str) -> list[CheckResult]:
    """Beam web between two gussets that push and column web in shear."""
    out: list[CheckResult] = []
    beam, col = joint.beam, joint.column
    if len(jf.interfaces) == 2:
        push = [max(-u["Vb"], 0.0) + 4 * abs(u["Mb"]) / lengths[role]
                for role, u in jf.interfaces.items()]
        if min(push) > 0:
            end = min(interface_forces(joint, role).alpha_bar for role in jf.interfaces) \
                - (joint.ec if joint.on_web else 0.0) - joint.beam_setback
            out.append(_named(kl.web_compression_buckling(beam, min(push), method,
                                                          end < beam.d / 2, combo),
                              "bracing", "beam_web_buckling"))
    if not joint.on_web:
        hc = max(abs(u["Hc"]) for u in jf.interfaces.values())
        c = Calc(method, combo)
        clause = f"{SPEC} §J10.6; {DG29} §4.2 (column shear H_c)"
        V = c.step("V_r", r"|V_{col}| + \max |H_c|", abs(f.column_shear) + hc, Kind.FORCE, clause,
                   V_col=(f.column_shear, Kind.FORCE), H_c=(hc, Kind.FORCE))
        if isinstance(col, HSSShape):
            r = hss_panel_shear(col, abs(f.column_axial), V, method, combo)
            out += _hss_group(joint, f, jf, method, combo)
        else:
            r = kl.panel_zone_shear(col, abs(f.column_axial), V, method, combo=combo)
        out.append(_named(r.model_copy(update={"steps": tuple(c.steps) + r.steps}), "bracing",
                          "column_web_shear"))
    return out


def _hss_group(joint: BeamColumnBrace, f: BracingForces, jf: JointForces, method: Method,
               combo: str) -> list[CheckResult]:
    """Yield lines of the face around all the plates that push it or pull it together."""
    col, bc = joint.column, joint.beam_column
    assert isinstance(col, HSSShape) and isinstance(bc, ShearConnection)
    el: Any = bc.element
    parts = [(-el.length / 2, el.length / 2, el.thickness, jf.T / (2 if el.through else 1))]
    for role, side in joint.sides():
        brace, ec = placed_brace(joint, role)
        assert isinstance(side.column, GussetWeld)
        lc = welded_edges(gusset_polygon(brace, ec))[1]
        ends = (joint.eb + side.gap + brace.gusset.clip, joint.eb + side.gap + lc)
        low, high = ends if role == "upper" else (-ends[1], -ends[0])
        parts.append((low, high, brace.gusset.thickness,
                      jf.interfaces[role]["Hc"] / (2 if side.column.through else 1)))
    r = axial_group_check(hss_wall(col, f.column_axial, f.column_moment), parts, method, combo)
    return [] if r is None else [_named(r, "bracing", "column_wall_group")]


def check_bracing(joint: BeamColumnBrace, f: BracingForces, method: Method = Method.LRFD,
                  combo: str = "", steels: Mapping[str, SteelGrade] | None = None,
                  on_axis: bool = False) -> list[CheckResult]:
    """All the checks of the joint for one combination, without :func:`detailing_checks`.

    ``steels`` replaces the steel of the braces, by ``upper`` and ``lower``, e.g. with
    their expected properties, and ``on_axis`` is the buckling length of the gussets of a
    special frame (:func:`.brace.check_brace_end`); both are for :mod:`.seismic`.
    """
    jf = joint_forces(joint, f)
    P = {"upper": f.upper, "lower": f.lower}
    out: list[CheckResult] = []
    lengths: dict[str, float] = {}
    for role, side in joint.sides():
        brace, ec = placed_brace(joint, role)
        steel = steel_grade(brace.gusset.grade, joint.library)
        lb, lc = welded_edges(gusset_polygon(brace, ec))
        lengths[role] = (lb - brace.gusset.clip if side.beam_angles is None
                         else _length_of(side.beam_angles.connection))
        out += check_brace_end(brace, P[role], ec, _column_limit(joint, side), method, combo,
                               joint.library, (steels or {}).get(role), on_axis)
        uf, u = interface_forces(joint, role), jf.interfaces[role]
        out += _beam_flange_checks(joint, side, brace, lb, uf, u, steel, method, combo)
        out += _gusset_column_checks(joint, side, brace, lc, u, steel, method, combo, f)
    out += _beam_column_checks(joint, f, jf, method, combo)
    return out + _joint_checks(joint, f, jf, lengths, method, combo)


# --------------------------------------------------------------------------- detailing
def _brace_width(brace: Brace) -> float:
    """Width of the brace across the plane of the gusset."""
    sec = brace.section
    if sec.kind is BraceKind.HSS:
        # the gusset may be off the axis of the brace, next to its plate
        return sec.width if brace.lap is None else sec.width + 2 * brace.gusset.thickness
    if sec.kind is BraceKind.W:
        return side_width(brace)
    legs = 2 if sec.kind is BraceKind.DOUBLE_ANGLE else 1
    return legs * sec.width + brace.gusset.thickness


def _column_limit(joint: BeamColumnBrace, side: GussetSide) -> float:
    """Position ``u`` (from the gusset edge) that the brace must not cross: the column
    face, or the flange tips when the brace does not fit between the column flanges."""
    if joint.on_web and _brace_width(side.brace) + 2 * CLEARANCE \
            > joint.column.d - 2 * joint.column.tf:
        return (joint.column.bf - joint.column.tw) / 2 - side.setback
    return -side.setback


def _segment_gap(a: Point, b: Point, c: Point, d: Point) -> float:
    def point(p: Point, q: Point, r: Point) -> float:
        dx, dy = r[0] - q[0], r[1] - q[1]
        n = dx * dx + dy * dy
        t = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - q[0]) * dx + (p[1] - q[1]) * dy) / n))
        return math.dist(p, (q[0] + t * dx, q[1] + t * dy))

    def side(p: Point, q: Point, r: Point) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
        return 0.0
    return min(point(a, c, d), point(b, c, d), point(c, a, b), point(d, a, b))


def _polygon_gap(p: list[Point], q: list[Point]) -> float:
    """Distance between two polygons, 0 when they overlap."""
    if _inside(p, q[0]) or _inside(q, p[0]):
        return 0.0
    return min(_segment_gap(p[i - 1], p[i], q[j - 1], q[j])
               for i in range(len(p)) for j in range(len(q)))


def _outline(brace: Brace, ec: float) -> list[Point]:
    """Brace in elevation, well past its joint."""
    sec = brace.section
    return brace_outline(brace, ec, 5 * (sec.height or sec.leg))


def _shear_detailing(prefix: str, part: str, bolt: BoltSpec, spacing: float, edge: float,
                     t: float) -> list[CheckResult]:
    return [_named(r, prefix, f"{part}_bolt_{r.id.split('.')[-1]}")
            for r in kb.bolt_spacing_checks(bolt, spacing, edge, t)]


def _angle_zone(angles: GussetAngles, setback: float) -> list[Point]:
    """Legs of the angles of the beam on the gusset, in its coordinates."""
    el: Any = angles.connection.element
    u0, w0 = angles.start - setback, -angles.gap
    top = angles.connection.beam_bolt_line + el.leh_beam - angles.gap
    return [(u0, w0), (u0 + el.length, w0), (u0 + el.length, top), (u0, top)]


def _beam_angle_detailing(beam: IShape, prefix: str, angles: GussetAngles, setback: float,
                          beam_end: float, t: float, braces: list[list[Point]],
                          poly: list[Point]) -> list[CheckResult]:
    """Bolts of the angles on the gusset (thickness ``t``, outline ``poly``) and on the
    beam flange, and their clearances. ``setback`` is where the gusset starts, ``beam_end``
    from the end of the beam to the first bolt and ``braces`` the outlines of the braces."""
    conn = angles.connection
    el: Any = conn.element
    first = _free_ends(angles, setback, 0.0)[0]
    w = conn.beam_bolt_line - angles.gap
    bolts = [(first + i * el.spacing, w) for i in range(el.rows)]
    outside = sum(not _inside(poly, p) for p in bolts)
    edge = 0.0 if outside else min(
        _segment_gap(p, p, poly[i - 1], poly[i]) for p in bolts for i in range(len(poly)))
    out = _shear_detailing(prefix, "gusset_beam", el.bolt, el.spacing, edge, t)
    flange = min((beam.bf - conn.gage) / 2, beam_end)
    out += _shear_detailing(prefix, "beam_flange", el.bolt, el.spacing, flange, beam.tf)
    c = Calc(Method.LRFD)
    c.step(r"n_{out}", r"\text{bolts outside the gusset}", outside, clause=GEOMETRY)
    out.append(_named(c.result("x", GEOMETRY, float(outside > 0), float(outside == 0),
                               Kind.DIMENSIONLESS), prefix, "beam_bolts_inside"))
    c = Calc(Method.LRFD)
    gap = c.step("g_c", r"\text{brace to the angles on the beam}",
                 min(_polygon_gap(b, _angle_zone(angles, setback)) for b in braces),
                 Kind.LENGTH, GEOMETRY)
    out.append(_named(c.result("x", GEOMETRY, CLEARANCE, gap, Kind.LENGTH), prefix,
                      "clearance_beam_connection"))
    # room for the nut next to the fillet of the beam, about one diameter from the bolt
    c = Calc(Method.LRFD)
    need = c.step("g_{min}", "t_w + 2 (k_{des} - t_f + d)",
                  beam.tw + 2 * (beam.k_des - beam.tf + el.bolt.diameter), Kind.LENGTH, GEOMETRY,
                  d=(el.bolt.diameter, Kind.LENGTH))
    out.append(_named(c.result("x", GEOMETRY, need, conn.gage, Kind.LENGTH), prefix,
                      "beam_flange_gage"))
    return out


def _gusset_detailing(joint: BeamColumnBrace, role: str, side: GussetSide) -> list[CheckResult]:
    brace, ec = placed_brace(joint, role)
    g, prefix = brace.gusset, brace.prefix
    poly = gusset_polygon(brace, ec)
    lb, lc = welded_edges(poly)
    out: list[CheckResult] = []
    if side.beam_angles is None:
        out += [_named(r, prefix, f"beam_weld_{r.id.split('.')[-1]}")
                for r in kw.fillet_size_checks(side.beam_weld, lb - g.clip,
                                               min(g.thickness, joint.beam.tf))]
    else:
        angles = side.beam_angles
        given: Any = angles.connection.element
        out += _beam_angle_detailing(joint.beam, prefix, angles, side.setback,
                                     angles.start + given.lev - joint.beam_setback, g.thickness,
                                     [_outline(brace, ec)], poly)
    if isinstance(side.column, GussetWeld):
        part = joint.column.tw if joint.on_web else joint.column.tf
        out += [_named(r, prefix, f"column_weld_{r.id.split('.')[-1]}")
                for r in kw.fillet_size_checks(side.column.size, lc - g.clip,
                                               min(g.thickness, part))]
        if isinstance(joint.column, HSSShape):
            end = None if joint.column_end is None else (
                joint.column_end - (lc if role == "upper" else 0.0))
            out += [_named(r, prefix, key) for key, r in hss_detailing(
                joint.column, g.thickness, side.column.size, end).items()]
    elif side.column is not None:
        el: Any = side.column.connection.element
        a, lines, gage = _bolt_line(side.column.connection)
        first = a - side.setback
        bottom = side.column.bottom - side.gap  # from the edge of the gusset
        w0 = bottom + el.lev
        out += _shear_detailing(prefix, "gusset_column", el.bolt, el.spacing,
                                min(first, lc - w0 - (el.rows - 1) * el.spacing), g.thickness)
        last = first + (lines - 1) * gage
        rows = (w0, w0 + (el.rows - 1) * el.spacing)
        outside = sum(not _inside(poly, (x, y)) for x in (first, last) for y in rows)
        c = Calc(Method.LRFD)
        c.step(r"n_{out}", r"\text{bolts outside the gusset}", outside, clause=GEOMETRY)
        out.append(_named(c.result("x", GEOMETRY, float(outside > 0), float(outside == 0),
                                   Kind.DIMENSIONLESS), prefix, "column_bolts_inside"))
        tip = last + (el.leh_beam if isinstance(el, DoubleAngle) else el.leh)
        b0 = bottom
        zone = [(-side.setback, b0), (tip, b0), (tip, b0 + el.length),
                (-side.setback, b0 + el.length)]
        c = Calc(Method.LRFD)
        gap = c.step("g_c", r"\text{brace to the plate or angles}",
                     _polygon_gap(_outline(brace, ec), zone), Kind.LENGTH, GEOMETRY)
        out.append(_named(c.result("x", GEOMETRY, CLEARANCE, gap, Kind.LENGTH), prefix,
                          "clearance_connection"))
        if side.beam_angles is not None:
            c = Calc(Method.LRFD)
            gap = c.step("g_c", r"\text{angles on the beam to the column connection}",
                         _polygon_gap(_angle_zone(side.beam_angles, side.setback), zone),
                         Kind.LENGTH, GEOMETRY)
            out.append(_named(c.result("x", GEOMETRY, CLEARANCE, gap, Kind.LENGTH), prefix,
                              "clearance_angles"))
    return out


def detailing_checks(joint: BeamColumnBrace) -> list[CheckResult]:
    """Checks that do not depend on the loads: fillet sizes (§J2.2b), bolt spacing and
    edges on the gusset and the beam web (§J3.4 to §J3.6) and geometry."""
    out: list[CheckResult] = []
    for role, side in joint.sides():
        out += _gusset_detailing(joint, role, side)
    bc, beam, col = joint.beam_column, joint.beam, joint.column
    prefix = "bracing.beam_column"
    if isinstance(bc, MomentConnection):
        return out + _prefixed(moment_detailing(replace(
            bc, beam=beam, column=joint.w_column)), prefix)
    el: Any = bc.element
    out += _shear_detailing(prefix, "beam_web", el.bolt, el.spacing,
                            _bolt_line(bc)[0] - joint.beam_setback, beam.tw)
    clause = GEOMETRY
    c = Calc(Method.LRFD)
    need = c.step("l", r"\text{plate or angles}", el.length, Kind.LENGTH, clause)
    have = c.step("T", r"d_b - 2k_{des}", beam.d - 2 * beam.k_des, Kind.LENGTH, clause)
    out.append(_named(c.result("x", clause, need, have, Kind.LENGTH), prefix, "fits_beam_web"))
    if joint.on_web and joint.beam_setback < (col.bf - col.tw) / 2:
        col = joint.w_column
        c = Calc(Method.LRFD)
        need = c.step("b_f", "", beam.bf, Kind.LENGTH, clause)
        have = c.step("h", r"d_c - 2k_{des}", col.d - 2 * col.k_des, Kind.LENGTH, clause)
        out.append(_named(c.result("x", clause, need, have, Kind.LENGTH), prefix,
                          "beam_fits_column"))
    return out


def check_bracing_envelope(joint: BeamColumnBrace, cases: Iterable[tuple[str, BracingForces]],
                           method: Method = Method.LRFD) -> list[CheckResult]:
    """Governing result of each check over the combinations, plus the detailing."""
    best: dict[str, CheckResult] = {}
    for name, forces in cases:
        for r in check_bracing(joint, forces, method, name):
            if r.id not in best or (r.applicable and r.ratio > best[r.id].ratio):
                best[r.id] = r
    return list(best.values()) + detailing_checks(joint)
