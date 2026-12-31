# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Seismic design of the braces at a beam-column joint (AISC 341-22 Chapters F1 and F2).

Ordinary (OCBF, F1) and special (SCBF, F2) concentrically braced frames.

Forces (:func:`capacity_forces`). The joint is designed for the forces that the braces can
deliver, divided by α_s (1.0 LRFD, 1.5 ASD; A3.2):

* SCBF (F2.3, F2.6c): tension R_y F_y A_g; compression min(R_y F_y A_g, F_ne A_g/0.877),
  with F_ne of Specification Chapter E for R_y F_y; post-buckling, 0.3 times the latter.
  Two analyses: (a) every brace at its expected strength, (b) the braces in compression at
  their post-buckling strength.
* OCBF (F1.6a): the force of the overstrength combination, not more than R_y F_y A_g in
  tension and min(R_y F_y A_g, F_ne A_g) in compression.

The horizontal force that the joint passes to the column, N_beam + Σ P sin θ, is the one of
the combination, which carries the collector forces with overstrength (F2.6b); the beam
balances the change of the brace forces. That is an interpretation of the program.

In those combinations (:func:`check_seismic_bracing`) the yielding of the gross section and
the rupture of the net section of the brace are left out (F2.6c.1, exception to
Specification J4.1; F2.5b(c) covers the net section) and its other limit states use
R_y F_y and R_t F_u (A3.2). In an SCBF the gusset buckles with its length on the axis of the
brace when it is longer than the average of Thornton's three lengths: the room for the
rotation lengthens the middle and not the ends of a wide Whitmore section, which are next
to the edges and lower the average. The Seismic Design Manual (Examples 5.3.9 and 5.3.10)
and Design Guide 29 (Example 6.1a) take that length.

Requirements that do not depend on the loads (:func:`seismic_detailing`):

* width-to-thickness of the brace, Table D1.1a: moderately ductile in OCBF (F1.5a), highly
  ductile in SCBF (F2.5a); in a W, of its flanges and of its web;
* SCBF: L_c/r ≤ 200 (F2.5b(a)), effective net area not less than the gross area
  (F2.5b(c)) and its reinforcement, room for the out-of-plane rotation of the brace end
  (F2.6c.3(b)), welds of the gusset for 0.6 R_y F_y t_g/α_s (F2.6c.4) and the
  beam-to-column connection (F2.6b).

Rotation of the brace end (Commentary F2.6c.3). ``linear``: the brace ends 2 t before the
line across its axis through the farthest restrained point of the gusset. ``elliptical``:
the brace stays out of a band 8 t wide next to the quarter of ellipse that joins the ends
of the restrained edges, with its centre at the opposite corner (Lehman et al., 2008;
Roeder et al., 2011). With plates or angles on the column, the gusset is taken as
restrained up to their far edge; the same with angles on the beam. An HSS bolted through
a plate ends, for this purpose, where its plate ends, and a W where the parts that join it
to the gusset end.

A W-shape brace has its web in the plane of the gusset, so it buckles about its weak axis,
out of that plane. Its parts are all bolted or all welded to it, because bolts and welds do
not share the force of a brace (D2.2(b)).

Beam-to-column connection of an SCBF (F2.6b). Without a moment connection the assembly has
to turn 0.025 rad as a simple connection (option (a)): this module checks that the gap at
the column does not close, turning about the middle height of the assembly; the ductility
of plates, angles and bolts needs the Manual Part 10 rules, checked with the connections,
or a nonlinear model. A moment connection to the column flange with CJP flanges follows
Specification E1.6b(c) (option (c)): its web plate takes the shear of the beam with
2(1.1 R_y M_p)/L_cf. On the column web it is designed for the lesser of 1.1 R_y M_p of the
beam and 1.1 Σ R_y F_y Z of the column (option (b)).

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from openconex.connections.moment.fr_moment import (
    MomentConnection,
    check_moment_connection,
)
from openconex.connections.moment.seismic import PLATES, SHAPES
from openconex.connections.shear.double_angle import DoubleAngle
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import ELECTRODES, SteelGrade
from openconex.kernel.design import WELD, Calc
from openconex.units import Kind

from .brace import (
    Brace,
    BraceKind,
    Library,
    end_corners,
    frame_of,
    gusset_polygon,
    net_area,
    reinforcement_checks,
    reinforcement_layout,
    steel_grade,
    titled,
    welded_edges,
)
from .corner import (
    BeamColumnBrace,
    BracingForces,
    GussetShear,
    GussetSide,
    GussetWeld,
    _bolt_line,
    _named,
    _plastic_modulus,
    beam_axial_from_transfer,
    check_bracing,
    joint_forces,
    placed_brace,
)
from .wbrace import PartWeld

__all__ = ["HSS", "BracedFrame", "Capacity", "Clearance", "SeismicFrame", "alpha_s",
           "beam_moment", "capacity", "capacity_forces", "check_seismic_bracing",
           "elliptical_clearance", "expected_ratios", "expected_steel", "linear_clearance",
           "restraint", "seismic_detailing"]

SPEC = "AISC 341-22"
SLENDERNESS = 200.0
POST_BUCKLING = 0.3
ROTATION = 0.025
"""Required rotation of a simple beam-to-column connection of an SCBF [rad] (F2.6b(a))."""
LINEAR, ELLIPTICAL = 2.0, 8.0
"""Clearances, in thicknesses of the gusset (Commentary F2.6c.3)."""
D = Kind.DIMENSIONLESS


class BracedFrame(StrEnum):
    OCBF = "OCBF"
    SCBF = "SCBF"


class Clearance(StrEnum):
    LINEAR = "linear"
    ELLIPTICAL = "elliptical"


@dataclass(frozen=True)
class SeismicFrame:
    """Seismic data of the joint."""

    system: BracedFrame = BracedFrame.SCBF
    clearance: Clearance = Clearance.LINEAR
    clear_length: float = 0.0
    """Clear length of the beam L_cf, for the shear of a moment connection to the column
    flange (Eq. E1-1)."""

    def __post_init__(self) -> None:
        BracedFrame(self.system)
        Clearance(self.clearance)


HSS: dict[str, tuple[float, float]] = {
    # grade: (R_y, R_t) of hollow structural sections and pipe
    "ASTM A500 Gr. B (rectangular)": (1.4, 1.3),
    "ASTM A500 Gr. B (round)": (1.4, 1.3),
    "ASTM A500 Gr. C (rectangular)": (1.3, 1.2),
    "ASTM A500 Gr. C (round)": (1.3, 1.2),
    "ASTM A53 Gr. B": (1.6, 1.2),
    "ASTM A1085": (1.25, 1.15),
}
"""R_y and R_t of HSS and pipe (AISC 341-22 Table A3.2)."""


def expected_ratios(grade: str, kind: str = "shape") -> tuple[float, float]:
    """(R_y, R_t) of ``grade`` for ``kind`` ``hss``, ``shape`` or ``plate``."""
    table = {"hss": HSS, "shape": SHAPES, "plate": PLATES}[kind]
    if grade not in table:
        raise ValueError(f"{SPEC} Table A3.2 has no R_y, R_t for {grade} ({kind})")
    return table[grade]


def alpha_s(method: Method) -> float:
    """LRFD-ASD force level adjustment factor (A3.2)."""
    return 1.0 if method is Method.LRFD else 1.5


# --------------------------------------------------------------------------- forces
@dataclass(frozen=True)
class Capacity:
    """Expected strengths of a brace, not divided by α_s."""

    Ry: float
    Rt: float
    Fy: float
    Fu: float
    Ag: float
    KL: float
    """0: the length of the brace is not given."""
    r: float
    Fne: float
    tension: float
    compression: float

    @property
    def post_buckling(self) -> float:
        return POST_BUCKLING * self.compression

    @property
    def slenderness(self) -> float:
        return self.KL / self.r if self.KL and self.r else 0.0


def _brace_ratios(brace: Brace) -> tuple[float, float]:
    return expected_ratios(brace.grade, "hss" if brace.section.kind is BraceKind.HSS else "shape")


def expected_steel(brace: Brace, library: Mapping[str, SteelGrade] | None = None) -> SteelGrade:
    """Steel of the brace with R_y F_y and R_t F_u (A3.2)."""
    Ry, Rt = _brace_ratios(brace)
    st = steel_grade(brace.grade, library)
    return st.model_copy(update={"Fy": Ry * st.Fy, "Fu": Rt * st.Fu})


def capacity(brace: Brace, system: BracedFrame,
             library: Mapping[str, SteelGrade] | None = None) -> Capacity:
    """Expected strengths of the brace. Without its length, yielding governs in
    compression, which is on the safe side."""
    Ry, Rt = _brace_ratios(brace)
    st = steel_grade(brace.grade, library)
    sec = brace.section
    r = sec.radius(brace.gusset.thickness)
    KL = brace.k * brace.length
    Fye = Ry * st.Fy
    factor = 0.877 if system is BracedFrame.SCBF else 1.0
    if KL > 0 and r > 0:
        Fe = math.pi**2 * st.E / (KL / r) ** 2
        Fne = 0.658 ** (Fye / Fe) * Fye if Fye / Fe <= 2.25 else 0.877 * Fe
    else:
        Fne = Fye / factor
    T = Fye * sec.area
    return Capacity(Ry, Rt, st.Fy, st.Fu, sec.area, KL, r, Fne, T,
                    min(T, Fne * sec.area / factor))


def one_kind_of_joint(*braces: Brace) -> None:
    """W-shape braces: the web and the flanges are joined both with bolts or both with welds
    (D2.2(b))."""
    for brace in braces:
        end = brace.w_end
        if end is not None and end.web is not None and end.flanges is not None and \
                isinstance(end.web.brace, PartWeld) != isinstance(end.flanges.brace, PartWeld):
            raise ValueError(f"{SPEC} D2.2(b): bolts and welds do not share the force of a "
                             "brace; join its web and its flanges in the same way")


def capacity_forces(joint: BeamColumnBrace, frame: SeismicFrame, f: BracingForces,
                    signs: Mapping[str, float] | None = None, post: bool = False,
                    method: Method = Method.LRFD) -> BracingForces:
    """Forces of the joint for capacity design, from those of a combination.

    ``signs`` gives the sense of each SCBF brace, by role, under the earthquake (tension
    positive); by default, the sign of its force in ``f``. ``post`` is analysis (b).
    """
    one_kind_of_joint(*(side.brace for _, side in joint.sides()))
    a = alpha_s(method)
    old = {"upper": f.upper, "lower": f.lower}
    new = dict(old)
    for role, side in joint.sides():
        cap = capacity(side.brace, frame.system, joint.library)
        P = old[role]
        if frame.system is BracedFrame.OCBF:
            new[role] = max(min(P, cap.tension / a), -cap.compression / a)
            continue
        sign = (signs or old).get(role, P)
        if sign == 0:
            new[role] = 0.0
        elif sign > 0:
            new[role] = cap.tension / a
        else:
            new[role] = -(cap.post_buckling if post else cap.compression) / a
    transfer = f.N_beam + sum(old[role] * math.sin(side.brace.theta)
                              for role, side in joint.sides())
    N = beam_axial_from_transfer(joint, transfer, new["upper"], new["lower"])
    return replace(f, upper=new["upper"], lower=new["lower"], N_beam=N)


def force_trace(brace: Brace, system: BracedFrame, P: float, post: bool, method: Method,
                combo: str, pre: str, library: Library = None) -> CheckResult:
    """How the force of the brace is obtained; not a check."""
    cap = capacity(brace, system, library)
    scbf = system is BracedFrame.SCBF
    clause = f"{SPEC} F2.3, F2.6c" if scbf else f"{SPEC} F1.6a"
    a = alpha_s(method)
    c = Calc(method, combo)
    c.step("R_y", r"\text{Table A3.2}", cap.Ry, clause=f"{SPEC} Table A3.2")
    c.step("R_t", r"\text{Table A3.2}", cap.Rt, clause=f"{SPEC} Table A3.2")
    T = c.step("T_{exp}", "R_y F_y A_g", cap.tension, Kind.FORCE, clause,
               F_y=(cap.Fy, Kind.STRESS), A_g=(cap.Ag, Kind.AREA))
    if cap.KL:
        c.step("L_c/r", "K L/r", cap.slenderness, clause=clause, r=(cap.r, Kind.LENGTH),
               KL=(cap.KL, Kind.LENGTH))
        c.step("F_{ne}", r"\text{AISC 360-22 E3 with } R_y F_y", cap.Fne, Kind.STRESS, clause)
    expr = r"\min(R_y F_y A_g,\ F_{ne} A_g/0.877)" if scbf else r"\min(R_y F_y A_g,\ F_{ne} A_g)"
    if not cap.KL:
        expr = r"R_y F_y A_g\ (\text{length not given})"
    C = c.step("C_{exp}", expr, cap.compression, Kind.FORCE, clause)
    if scbf:
        c.step("C_{pb}", r"0.3 C_{exp}", cap.post_buckling, Kind.FORCE, f"{SPEC} F2.3")
    c.step(r"\alpha_s", r"1.0\ \text{LRFD},\ 1.5\ \text{ASD}", a, clause=f"{SPEC} A3.2")
    if not scbf:
        expr = r"\text{overstrength force, limited to } T_{exp}/\alpha_s,\ C_{exp}/\alpha_s"
    elif P > 0:
        expr = r"T_{exp}/\alpha_s"
    else:
        expr = r"C_{pb}/\alpha_s" if post else r"C_{exp}/\alpha_s"
    pr = c.step("P_r", expr, P, Kind.FORCE, clause)
    return c.result(pre + "seismic_force", clause, abs(pr), max(T, C) / a, Kind.FORCE,
                    applicable=False)


def beam_moment(joint: BeamColumnBrace, method: Method = Method.LRFD,
                c: Calc | None = None) -> float:
    """Moment of option (b) of F2.6b, for a moment connection."""
    c = c or Calc(method)
    clause = f"{SPEC} F2.6b(b)"
    beam, col = joint.beam, joint.column
    Rb, Rc = (expected_ratios(s.grade)[0] for s in (beam, col))
    zb = _plastic_modulus(beam)
    zc = col.tf * col.bf**2 / 2 + (col.d - 2 * col.tf) * col.tw**2 / 4 if joint.on_web \
        else _plastic_modulus(col)
    n = 1 if joint.column_near_end else 2
    mb = c.step("M_{b}", r"1.1 R_y F_y Z_b", 1.1 * Rb * beam.material.Fy * zb, Kind.MOMENT,
                clause, R_y=(Rb, D), Z_b=(zb, Kind.SECTION_MODULUS))
    mc = c.step("M_{c}", r"1.1 \Sigma (R_y F_y Z_c)", 1.1 * n * Rc * col.material.Fy * zc,
                Kind.MOMENT, clause, R_y=(Rc, D), Z_c=(zc, Kind.SECTION_MODULUS), n=(n, D))
    return c.step("M_r", r"\min(M_b, M_c)/\alpha_s", min(mb, mc) / alpha_s(method),
                  Kind.MOMENT, clause)


WEB_PLATE = ("web_bolts", "web_plate_shear_yielding", "web_plate_shear_rupture",
             "web_plate_block_shear", "web_weld", "web_support_rupture")
"""Checks of the web plate of a moment connection."""


def _web_plate_shear(joint: BeamColumnBrace, frame: SeismicFrame, V: float, method: Method,
                     combo: str) -> list[CheckResult]:
    """Web plate of a moment connection to the column flange with the shear of plastic
    hinges at both ends of the beam (E1.6b(c)(5))."""
    bc = joint.beam_column
    assert isinstance(bc, MomentConnection)
    if frame.clear_length <= 0:
        raise ValueError("the moment connection of an SCBF needs the clear length of the beam")
    clause = f"{SPEC} F2.6b(c), E1.6b(c)(5), Eq. E1-1"
    Ry = expected_ratios(joint.beam.grade)[0]
    c = Calc(method, combo)
    mpr = c.step("M_{pr}", r"1.1 R_y F_y Z_b",
                 1.1 * Ry * joint.beam.material.Fy * _plastic_modulus(joint.beam), Kind.MOMENT,
                 clause, R_y=(Ry, D))
    vr = c.step("V_r", r"|V| + 2 M_{pr}/(\alpha_s L_{cf})",
                abs(V) + 2 * mpr / frame.clear_length / alpha_s(method), Kind.FORCE, clause,
                V=(V, Kind.FORCE), L_cf=(frame.clear_length, Kind.LENGTH))
    mc = replace(bc, beam=joint.beam, column=joint.w_column, panel_zone=False)
    out = []
    for r in check_moment_connection(mc, vr, 0.0, method, combo):
        key = r.id.removeprefix("moment.")
        if key in WEB_PLATE:
            out.append(_named(r.model_copy(update={
                "clause": f"{clause}; {r.clause}", "steps": tuple(c.steps) + r.steps}),
                "bracing.beam_column", f"seismic_{key}"))
    return out


def _available(joint: BeamColumnBrace, frame: SeismicFrame) -> None:
    one_kind_of_joint(*(side.brace for _, side in joint.sides()))
    if joint.on_hss and frame.system is BracedFrame.SCBF:
        raise ValueError("special frames (SCBF) are not available at an HSS column: the welded "
                         "gusset and the single plate do not give the rotation of F2.6b")


def replaced_checks(brace: Brace, system: BracedFrame, pre: str) -> set[str]:
    """Checks of the brace that capacity design leaves out or replaces."""
    out = {pre + "member_yield"}
    if system is BracedFrame.SCBF:
        out.add(pre + "member_rupture")  # covered by the net area of F2.5b(c)
        if brace.reinforcement is not None:
            # developed for its own expected strength instead (F2.5b(c))
            out |= {f"{pre}reinforcement_{k}_{end}" for k in ("weld", "base_metal")
                    for end in ("near", "far")}
    return out


def check_seismic_bracing(joint: BeamColumnBrace, frame: SeismicFrame, f: BracingForces,
                          method: Method = Method.LRFD, combo: str = "",
                          post: bool = False) -> list[CheckResult]:
    """Checks of the joint in a capacity-design combination, with the forces of
    :func:`capacity_forces`. :func:`seismic_detailing` is apart."""
    _available(joint, frame)
    moment = isinstance(joint.beam_column, MomentConnection)
    scbf = frame.system is BracedFrame.SCBF
    out: list[CheckResult] = []
    if scbf and moment and joint.on_web:
        f = replace(f, M_beam=max(abs(f.M_beam), beam_moment(joint, method)))
    steels = {role: expected_steel(side.brace, joint.library) for role, side in joint.sides()}
    skip = set()
    P = {"upper": f.upper, "lower": f.lower}
    for role, side in joint.sides():
        pre = f"bracing.{role}."
        skip |= replaced_checks(side.brace, frame.system, pre)
        trace = force_trace(side.brace, frame.system, P[role], post, method, combo, pre,
                            joint.library)
        out.append(trace.model_copy(update={"text_id": "check.bracing.seismic_force"}))
    out += [r for r in check_bracing(joint, f, method, combo, steels, on_axis=scbf)
            if r.id not in skip]
    if scbf and moment and not joint.on_web:
        out += _web_plate_shear(joint, frame, joint_forces(joint, f).V, method, combo)
    return out


# --------------------------------------------------------------------------- brace end
def restraint(joint: BeamColumnBrace,
              role: str) -> tuple[Brace, float, float, float, float, float]:
    """(brace, ec, a, x0, b, y0): the gusset is held along the beam in ``w ≤ y0`` up to
    ``u = a`` and next to the column in ``u ≤ x0`` up to ``w = b`` (0: not joined to the
    column)."""
    side = dict(joint.sides())[role]
    brace, ec = placed_brace(joint, role)
    lb, lc = welded_edges(gusset_polygon(brace, ec))
    y0 = 0.0
    if side.beam_angles is not None:
        beam: Any = side.beam_angles.connection.element
        lb = side.beam_angles.start - side.setback + beam.length
        y0 = side.beam_angles.connection.beam_bolt_line + beam.leh_beam - side.gap
    if isinstance(side.column, GussetWeld):
        return brace, ec, lb, 0.0, lc, y0
    if isinstance(side.column, GussetShear):
        conn = side.column.connection
        el: Any = conn.element
        a, lines, gage = _bolt_line(conn)
        x0 = a - side.setback + (lines - 1) * gage \
            + (el.leh_beam if isinstance(el, DoubleAngle) else el.leh)
        return brace, ec, lb, x0, side.column.bottom - side.gap + el.length, y0
    return brace, ec, lb, 0.0, 0.0, y0


def linear_clearance(joint: BeamColumnBrace, role: str) -> tuple[float, float]:
    """(clear length, position of the restraint line), along the axis of the brace."""
    brace, ec, a, x0, b, y0 = restraint(joint, role)
    f = frame_of(brace, ec)
    points = [(a, y0)] + ([(x0, b)] if b > 0 else [])
    line = max((u - f.wp[0]) * f.e[0] + (w - f.wp[1]) * f.e[1] for u, w in points)
    return brace.tip - line, line


def elliptical_clearance(joint: BeamColumnBrace, role: str) -> float:
    """Width of the widest band next to the ellipse that the end of the brace does not
    enter; 0 when it crosses the ellipse itself."""
    brace, ec, a, x0, b, y0 = restraint(joint, role)
    a, b = a - x0, b - y0
    if a <= 0 or b <= 0:
        return 0.0
    # from the opposite corner of the gusset, towards the joint
    points = [(max(a + x0 - u, 0.0), max(b + y0 - w, 0.0)) for u, w in end_corners(brace, ec)]

    def clear(gap: float) -> bool:
        p, q = a - gap, b - gap
        return all((x / p) ** 2 + (y / q) ** 2 <= 1.0 for x, y in points)

    if not clear(0.0):
        return 0.0
    low, high = 0.0, min(a, b) * (1 - 1e-9)
    if clear(high):
        return high
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (mid, high) if clear(mid) else (low, mid)
    return low


# --------------------------------------------------------------------------- detailing
def brace_ductility(brace: Brace, system: BracedFrame, pre: str,
                    library: Library = None) -> CheckResult:
    """Width-to-thickness ratio of the brace (Table D1.1a)."""
    high = system is BracedFrame.SCBF
    clause = f"{SPEC} {'F2.5a' if high else 'F1.5a'}, Table D1.1a"
    st = steel_grade(brace.grade, library)
    Ry = _brace_ratios(brace)[0]
    sec = brace.section
    c = Calc(Method.LRFD)
    root = st.E / (Ry * st.Fy)
    k: float
    if sec.kind is BraceKind.W:
        lam = c.step(r"\lambda", "b_f/(2 t_f)", sec.width / (2 * sec.t), clause=clause)
        k, expr, root = (0.30 if high else 0.38), r"\sqrt{E/(R_y F_y)}", math.sqrt(root)
    elif sec.kind is not BraceKind.HSS:
        lam = c.step(r"\lambda", "b/t", max(sec.leg, sec.width) / sec.t, clause=clause)
        k, expr, root = (0.30 if high else 0.38), r"\sqrt{E/(R_y F_y)}", math.sqrt(root)
    elif sec.round:
        lam = c.step(r"\lambda", "D/t", sec.height / sec.t, clause=clause)
        k, expr = (0.053 if high else 0.062), r"\,E/(R_y F_y)"
    else:
        lam = c.step(r"\lambda", "(H - 3t)/t", (max(sec.height, sec.width) - 3 * sec.t) / sec.t,
                     clause=clause)
        k, expr, root = (0.65 if high else 0.76), r"\sqrt{E/(R_y F_y)}", math.sqrt(root)
    limit = c.step(r"\lambda_{hd}" if high else r"\lambda_{md}", f"{k} {expr}", k * root,
                   clause=clause, R_y=(Ry, D), F_y=(st.Fy, Kind.STRESS))
    return c.result(pre + "ductility", clause, lam, limit, D)


def web_ductility(brace: Brace, system: BracedFrame, pre: str,
                  library: Mapping[str, SteelGrade] | None = None) -> CheckResult:
    """Width-to-thickness ratio of the web of a W-shape brace (Table D1.1a, Case 4): the
    same limit for both levels of ductility."""
    clause = f"{SPEC} {'F2.5a' if system is BracedFrame.SCBF else 'F1.5a'}, Table D1.1a"
    st = steel_grade(brace.grade, library)
    Ry = _brace_ratios(brace)[0]
    sec = brace.section
    c = Calc(Method.LRFD)
    lam = c.step(r"\lambda", "(d - 2 k_{des})/t_w", (sec.height - 2 * sec.kdes) / sec.tw,
                 clause=clause)
    limit = c.step(r"\lambda_{max}", r"1.49 \sqrt{E/(R_y F_y)}",
                   1.49 * math.sqrt(st.E / (Ry * st.Fy)), clause=clause, R_y=(Ry, D),
                   F_y=(st.Fy, Kind.STRESS))
    return c.result(pre + "web_ductility", clause, lam, limit, D)


def slenderness(cap: Capacity, limit: float, expr: str, clause: str, pre: str) -> CheckResult:
    c = Calc(Method.LRFD)
    s = c.step("L_c/r", "K L/r", cap.slenderness, clause=clause, KL=(cap.KL, Kind.LENGTH),
               r=(cap.r, Kind.LENGTH))
    limit = c.step("(L_c/r)_{max}", expr, limit, clause=clause)
    return c.result(pre + "slenderness", clause, s, limit, D)


def net_section(brace: Brace, method: Method, pre: str,
                library: Library = None) -> list[CheckResult]:
    """Effective net area and reinforcement of an SCBF brace (F2.5b(c))."""
    clause = f"{SPEC} F2.5b(c)"
    an, ae = net_area(brace)
    lay = reinforcement_layout(brace)
    c = Calc(method)
    if lay is None:
        c.step("A_n", r"\text{AISC 360-22 B4.3b}", an, Kind.AREA, clause)
        ae = c.step("A_e", r"U A_n\ \text{(AISC 360-22 D3)}", ae, Kind.AREA, clause)
    else:
        c.step("A_n", r"\text{AISC 360-22 B4.3b}", an - lay.area, Kind.AREA, clause)
        c.step("A_r", r"n_r t_r b_r" if brace.w_end is None
               else r"2 (b_r - 2 (d_h + 1/16)) t_r", lay.area, Kind.AREA, clause)
        ae = c.step("A_e", r"U_r (A_n + A_r)", ae, Kind.AREA, clause)
    out = [c.result(pre + "net_area", clause, brace.section.area, ae, Kind.AREA)]
    if lay is None:
        return out
    r = brace.plates
    st = steel_grade(r.grade, library)
    c = Calc(method)
    need = c.step("F_{y,br}", "", steel_grade(brace.grade, library).Fy, Kind.STRESS, clause)
    have = c.step("F_{y,r}", "", st.Fy, Kind.STRESS, clause)
    out.append(c.result(pre + "reinforcement_grade", clause, need, have, Kind.STRESS))
    # welds for the expected strength of each plate, on each side of the reduced section
    force = expected_ratios(r.grade, "plate")[0] * st.Fy * r.thickness * r.width \
        / alpha_s(method)
    keep = {f"{pre}reinforcement_{k}_{end}" for k in ("weld", "base_metal")
            for end in ("near", "far")}
    out += [x for x in reinforcement_checks(brace, 0.0, method, "", library, force=force,
                                            label=r"R_y F_y t_r b_r/\alpha_s") if x.id in keep]
    return out


def _brace_end(joint: BeamColumnBrace, role: str, frame: SeismicFrame,
               pre: str) -> CheckResult:
    clause = f"{SPEC} F2.6c.3(b); Commentary F2.6c.3"
    t = dict(joint.sides())[role].brace.gusset.thickness
    c = Calc(Method.LRFD)
    if frame.clearance is Clearance.LINEAR:
        gap, line = linear_clearance(joint, role)
        c.step("s_r", r"\text{restraint line, from the work point}", line, Kind.LENGTH, clause)
        gap = c.step(r"L_{free}", r"s_{end} - s_r", gap, Kind.LENGTH, clause)
        n = LINEAR
    else:
        _, _, a, x0, b, y0 = restraint(joint, role)
        c.step("a", r"\text{edge at the beam}", a - x0, Kind.LENGTH, clause)
        c.step("b", r"\text{edge at the column}", b - y0, Kind.LENGTH, clause)
        gap = c.step(r"L_{free}", r"\max g:\ \left(\frac{x}{a-g}\right)^2 + "
                     r"\left(\frac{y}{b-g}\right)^2 \le 1", elliptical_clearance(joint, role),
                     Kind.LENGTH, clause)
        n = ELLIPTICAL
    need = c.step(f"{n:g} t_g", f"{n:g} t_g", n * t, Kind.LENGTH, clause,
                  t_g=(t, Kind.THICKNESS))
    return c.result(pre + "hinge_clearance", clause, need, gap, Kind.LENGTH)


def gusset_weld_ductility(brace: Brace, size: float, method: Method, check_id: str,
                          library: Library = None) -> CheckResult:
    """Fillets of the size ``size`` on both faces of the gusset, along a flange (F2.6c.4)."""
    g, clause = brace.gusset, f"{SPEC} F2.6c.4"
    st = steel_grade(g.grade, library)
    Ry = expected_ratios(g.grade, "plate")[0]
    c = Calc(method)
    ru = c.step("r_u", r"0.6 R_y F_y t_g / \alpha_s",
                0.6 * Ry * st.Fy * g.thickness / alpha_s(method), Kind.FORCE_PER_LENGTH,
                clause, R_y=(Ry, D), F_y=(st.Fy, Kind.STRESS), t_g=(g.thickness, Kind.THICKNESS))
    rn = c.step("r_n", r"2 \times 0.60 F_{EXX} (0.707 w)",
                2 * 0.6 * ELECTRODES[brace.electrode].FEXX * size / math.sqrt(2),
                Kind.FORCE_PER_LENGTH, "AISC 360-22 J2.4", w=(size, Kind.THICKNESS))
    return c.result(check_id, clause, ru,
                    c.available(rn, WELD, Kind.FORCE_PER_LENGTH, clause, "r_n"),
                    Kind.FORCE_PER_LENGTH)


def _gusset_welds(joint: BeamColumnBrace, side: GussetSide, method: Method,
                  pre: str) -> list[CheckResult]:
    """Fillets of the gusset on the beam and on the column (F2.6c.4)."""
    edges = [("beam_weld_ductility", side.beam_weld)] if side.beam_angles is None else []
    if isinstance(side.column, GussetWeld):
        edges.append(("column_weld_ductility", side.column.size))
    return [gusset_weld_ductility(side.brace, size, method, pre + key, joint.library)
            for key, size in edges]


def _rotation_gap(joint: BeamColumnBrace) -> CheckResult:
    """The gaps at the column stay open with the joint turned 0.025 rad."""
    clause = f"{SPEC} F2.6b(a); OpenConex (geometry)"
    eb = joint.eb
    tops = {"upper": eb, "lower": eb}
    for role, side in joint.sides():
        brace, ec = placed_brace(joint, role)
        if side.column is not None:
            tops[role] += side.gap + welded_edges(gusset_polygon(brace, ec))[1]
    centre = (tops["upper"] - tops["lower"]) / 2
    parts = [(abs(sign * eb - centre), joint.beam_setback) for sign in (1, -1)]
    parts += [(abs((1 if role == "upper" else -1) * tops[role] - centre), side.setback)
              for role, side in joint.sides() if side.column is not None]
    arm, gap = max(parts, key=lambda q: q[0] / q[1] if q[1] > 0 else math.inf)
    c = Calc(Method.LRFD)
    y = c.step("y", r"\text{from the middle height of the joint}", arm, Kind.LENGTH, clause)
    need = c.step(r"\theta y", r"0.025\, y", ROTATION * y, Kind.LENGTH, clause)
    have = c.step("g", r"\text{gap at the column}", gap, Kind.LENGTH, clause)
    return _named(c.result("x", clause, need, have, Kind.LENGTH), "bracing.beam_column",
                  "rotation_gap")


def seismic_detailing(joint: BeamColumnBrace, frame: SeismicFrame,
                      method: Method = Method.LRFD) -> list[CheckResult]:
    """Requirements of AISC 341-22 that do not depend on the loads."""
    _available(joint, frame)
    out: list[CheckResult] = []
    scbf = frame.system is BracedFrame.SCBF
    for role, side in joint.sides():
        brace, _ = placed_brace(joint, role)
        pre = f"{brace.prefix}."
        part = [brace_ductility(brace, frame.system, pre, joint.library)]
        if brace.section.kind is BraceKind.W:
            part.append(web_ductility(brace, frame.system, pre, joint.library))
        if scbf:
            cap = capacity(brace, frame.system, joint.library)
            if cap.KL:
                part.append(slenderness(cap, SLENDERNESS, "200", f"{SPEC} F2.5b(a)", pre))
            part += net_section(brace, method, pre, joint.library)
            part.append(_brace_end(joint, role, frame, pre))
            part += _gusset_welds(joint, side, method, pre)
        out += titled(brace, part)
    if scbf and not isinstance(joint.beam_column, MomentConnection):
        out.append(_rotation_gap(joint))
    return out
