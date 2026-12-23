# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Seismic design of chevron braces and of their beam (AISC 341-22 Chapters F1 and F2).

The braces, their expected strengths and the checks that they share with the beam-column
joint are those of :mod:`.seismic`. This module adds what belongs to braces that meet the
beam between its supports.

Which brace pulls. The earthquake is applied in one direction per analysis (F2.3), so in
each gusset one brace pulls and the other pushes, whatever the gravity load does. The
direction is the one of the horizontal force that the braces of the gusset leave in the
combination.

SCBF (:func:`seismic_forces`, F2.3, F2.6c). Analysis (a): expected strengths in tension and
in compression. Analysis (b): the brace in compression keeps 0.3 of its strength, and the
unbalanced vertical force bends the beam. With ``limited_beam`` (F2.3, Exception (d)) the
tension used for the flexure and the axial force of the beam is not more than the expected
strength in compression; the beam then yields next to the gusset, which is a protected zone
(F2.5c(c)). The joint, and the shear that it leaves in the beam, keep the full tension.

OCBF. The joint takes the overstrength forces, limited to the expected strengths (F1.6a),
and the beam also has to resist F1.4a (``post``): the overstrength force of the brace in
tension with 0.3 P_n of the one in compression.

The forces ``beam_shear`` and ``beam_moment`` come from the loads on the beam without the
support of the braces (F1.4a(a)). When the combination gives the axial force of the beam,
the change of the horizontal force of the braces is shared by both sides of the joint; that
is an interpretation of the program.

Lateral bracing (F1.4a(b), F2.4b): the beam is continuous and both flanges are braced at the
joint. Its strength and stiffness are those of a point brace of Specification Appendix 6
for M_r = R_y F_y Z/α_s and C_d = 1 (D1.2a); in an OCBF, where D1.2a does not apply, that
M_r is on the safe side. In an SCBF the spacing of the bracing is limited by Eq. D1-2 and
the beam is highly ductile (F2.5a, Table D1.1b).

End of the brace (Commentary F2.6c.3): ``horizontal``, the brace stays 6 t from the line
where the gusset is held, along the beam (Roeder et al., 2011); ``linear``, it ends 2 t
before the line across its axis through the farthest restrained point.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.kernel import w_member as km
from openconex.kernel.design import Calc, Resistance
from openconex.units import Kind

from .brace import Brace, BraceKind, Library, end_corners, frame_of, steel_grade, titled
from .chevron import (
    SIDES,
    ChevronForces,
    ChevronJoint,
    _beam_checks,
    _length_of,
    _named,
    beam_forces,
    check_chevron,
    edge_forces,
    placed_braces,
)
from .seismic import (
    LINEAR,
    POST_BUCKLING,
    SLENDERNESS,
    SPEC,
    BracedFrame,
    alpha_s,
    brace_ductility,
    capacity,
    expected_ratios,
    expected_steel,
    force_trace,
    gusset_weld_ductility,
    net_section,
    one_kind_of_joint,
    replaced_checks,
    slenderness,
    web_ductility,
)

__all__ = ["BeamBracing", "ChevronClearance", "ChevronFrame", "beam_seismic_forces",
           "bracing_demand", "check_seismic_chevron", "chevron_clearance", "nominal_compression",
           "seismic_chevron_detailing", "seismic_forces"]

HORIZONTAL = 6.0
"""Clearance to the beam, in thicknesses of the gusset (Commentary F2.6c.3)."""
STABILITY = Resistance(0.75, 2.00)
"""Stiffness of the lateral bracing of beams (AISC 360-22 Appendix 6.3)."""
D = Kind.DIMENSIONLESS
BEAM = ("beam_flexure", "beam_compression", "beam_interaction")
"""Checks of the beam as a member; its shear belongs to the joint."""


class ChevronClearance(StrEnum):
    HORIZONTAL = "horizontal"
    LINEAR = "linear"


@dataclass(frozen=True)
class BeamBracing:
    """Lateral bracing of each flange of the beam at the joint."""

    strength: float
    """Available strength for the method of the combinations [N]."""
    stiffness: float
    """[N/mm]"""


@dataclass(frozen=True)
class ChevronFrame:
    """Seismic data of a chevron joint."""

    system: BracedFrame = BracedFrame.SCBF
    clearance: ChevronClearance = ChevronClearance.HORIZONTAL
    limited_beam: bool = False
    """SCBF: Exception (d) of F2.3 for the beam."""
    bracing: BeamBracing | None = None
    """None: the needed strength and stiffness are reported without a check."""

    def __post_init__(self) -> None:
        BracedFrame(self.system)
        ChevronClearance(self.clearance)
        if self.limited_beam and self.system == BracedFrame.OCBF:
            raise ValueError(f"{SPEC} F2.3, Exception (d), is for special frames only")


# --------------------------------------------------------------------------- forces
def nominal_compression(brace: Brace, library: Library = None) -> float:
    """P_n of the brace as a member (Specification E3), with F_y."""
    st, sec = steel_grade(brace.grade, library), brace.section
    slender = _length(brace) / sec.radius(brace.gusset.thickness)
    Fe = math.pi**2 * st.E / slender**2
    Fn = 0.658 ** (st.Fy / Fe) * st.Fy if st.Fy / Fe <= 2.25 else 0.877 * Fe
    return Fn * sec.area


def _length(brace: Brace) -> float:
    """KL. Without it the force left after buckling would be too large, which is unsafe for
    the beam."""
    if brace.k * brace.length <= 0:
        raise ValueError("the seismic design of chevron braces needs the length of each brace")
    return brace.k * brace.length


def _braces(joint: ChevronJoint) -> list[tuple[str, str, Brace]]:
    return [(role, side, b) for role, g in joint.gussets()
            for side, b in zip(SIDES, (g.right, g.left), strict=True)]


def _pulls(joint: ChevronJoint, f: ChevronForces,
           signs: Mapping[str, float] | None) -> dict[tuple[str, str], bool | None]:
    """Whether each brace pulls under the earthquake; None: its gusset has no force."""
    out: dict[tuple[str, str], bool | None] = {}
    for role, g in joint.gussets():
        right, left = f.of(role)
        V = right * math.cos(math.radians(g.right.angle)) \
            - left * math.cos(math.radians(g.left.angle))
        sign = (signs or {}).get(role, V)
        out[role, "right"] = None if sign == 0 else sign > 0
        out[role, "left"] = None if sign == 0 else sign < 0
    return out


def _horizontal(joint: ChevronJoint, f: ChevronForces) -> float:
    return sum(e.V for e in edge_forces(joint, f).values())


def _with_braces(joint: ChevronJoint, f: ChevronForces,
                 new: Mapping[tuple[str, str], float]) -> ChevronForces:
    out = replace(f, **{f"{role}_{side}": P for (role, side), P in new.items()})
    if f.beam_axial is None:
        return out
    return replace(out, beam_axial=f.beam_axial
                   + (_horizontal(joint, out) - _horizontal(joint, f)) / 2)


def seismic_forces(joint: ChevronJoint, frame: ChevronFrame, f: ChevronForces,
                   post: bool = False, method: Method = Method.LRFD,
                   signs: Mapping[str, float] | None = None) -> ChevronForces:
    """Forces for the design of the joint, from those of a combination.

    ``signs`` gives by gusset the sign of the force of its right brace under the earthquake;
    by default, that of the horizontal force of the gusset in ``f``. ``post`` is analysis
    (b) of an SCBF and changes nothing here in an OCBF (:func:`beam_seismic_forces`).
    """
    one_kind_of_joint(*(b for _, _, b in _braces(joint)))
    a, new = alpha_s(method), {}
    pulls = _pulls(joint, f, signs)
    for role, side, brace in _braces(joint):
        _length(brace)
        cap = capacity(brace, frame.system, joint.library)
        P, pull = f.of(role)[SIDES.index(side)], pulls[role, side]
        if frame.system == BracedFrame.OCBF:
            P = max(min(P, cap.tension / a), -cap.compression / a)
        elif pull is None:
            P = 0.0
        else:
            P = cap.tension / a if pull else \
                -(cap.post_buckling if post else cap.compression) / a
        new[role, side] = P
    return _with_braces(joint, f, new)


def beam_seismic_forces(joint: ChevronJoint, frame: ChevronFrame, f: ChevronForces,
                        post: bool = False, method: Method = Method.LRFD,
                        signs: Mapping[str, float] | None = None) -> ChevronForces:
    """Forces for the design of the beam as a member; see :func:`seismic_forces`."""
    base = seismic_forces(joint, frame, f, post, method, signs)
    a, new = alpha_s(method), {}
    pulls = _pulls(joint, f, signs)
    for role, side, brace in _braces(joint):
        P, pull = base.of(role)[SIDES.index(side)], pulls[role, side]
        if frame.system == BracedFrame.SCBF:
            if frame.limited_beam and pull:
                cap = capacity(brace, frame.system, joint.library)
                P = min(P, cap.compression / a)
        elif post and pull is not None:
            limit = POST_BUCKLING * nominal_compression(brace, joint.library) / a
            P = max(P, 0.0) if pull else max(min(P, 0.0), -limit)
        new[role, side] = P
    return _with_braces(joint, f, new)


# --------------------------------------------------------------------------- beam
def _beam_trace(joint: ChevronJoint, frame: ChevronFrame, fb: ChevronForces, method: Method,
                combo: str, clause: str) -> CheckResult:
    """Vertical and horizontal forces of the braces on the beam; not a check."""
    c = Calc(method, combo)
    for role, side, brace in _braces(joint):
        P = fb.of(role)[SIDES.index(side)]
        name = rf"P_{{\text{{{role} {side}}}}}"
        if frame.system == BracedFrame.OCBF and P < 0:
            pn = nominal_compression(brace, joint.library)
            c.step(name, r"-\min(|P|,\ 0.3 P_n/\alpha_s)", P, Kind.FORCE, clause,
                   P_n=(pn, Kind.FORCE))
        else:
            c.step(name, r"\text{tension limited to } C_{exp}/\alpha_s" if frame.limited_beam
                   else r"\text{force of the brace}", P, Kind.FORCE, clause)
    edges = edge_forces(joint, fb, method)
    R = c.step("R_v", r"\Sigma P \sin \gamma",
               sum(e.N if role == "upper" else -e.N for role, e in edges.items()), Kind.FORCE,
               clause)
    H = c.step("H", r"\Sigma P \cos \gamma", sum(e.V for e in edges.values()), Kind.FORCE,
               clause)
    top = max(abs(R), abs(H), 1.0)
    return _named(c.result("x", clause, abs(R), top, Kind.FORCE, applicable=False), "bracing",
                  "beam_unbalanced_force")


def _web_ductility(joint: ChevronJoint, N: float, method: Method, combo: str) -> CheckResult:
    """Web of the beam of an SCBF, highly ductile (Table D1.1b, Case 13(4))."""
    beam, clause = joint.beam, f"{SPEC} F2.5a, Table D1.1b"
    Ry, s = expected_ratios(beam.grade)[0], km.w_section(beam)
    fye = Ry * beam.material.Fy
    c = Calc(method, combo)
    ca = c.step("C_a", r"\frac{\alpha_s P_r}{R_y F_y A_g}", alpha_s(method) * N / (fye * s.A),
                clause=clause, P_r=(N, Kind.FORCE), A_g=(s.A, Kind.AREA), R_y=(Ry, D))
    lam = c.step(r"\lambda", "h/t_w", s.web, clause=clause)
    k = 2.45 * (1 - 1.04 * ca) if ca <= 0.113 else max(2.26 * (1 - 0.38 * ca), 1.56)
    limit = c.step(r"\lambda_{hd}", r"2.45 (1 - 1.04 C_a) \sqrt{E/(R_y F_y)}" if ca <= 0.113
                   else r"\max(2.26 (1 - 0.38 C_a),\ 1.56) \sqrt{E/(R_y F_y)}",
                   k * math.sqrt(E_STEEL / fye), clause=clause)
    return _named(c.result("x", clause, lam, limit, D), "bracing", "beam_web_ductility")


def check_seismic_chevron(joint: ChevronJoint, frame: ChevronFrame, f: ChevronForces,
                          method: Method = Method.LRFD, combo: str = "", post: bool = False,
                          signs: Mapping[str, float] | None = None) -> list[CheckResult]:
    """Checks for the capacity design of a combination ``f`` with the earthquake.

    Run it with ``post`` False and True. :func:`seismic_chevron_detailing` is apart.
    """
    scbf = frame.system == BracedFrame.SCBF
    system = BracedFrame(frame.system)
    fc = seismic_forces(joint, frame, f, post, method, signs)
    fb = beam_seismic_forces(joint, frame, f, post, method, signs)
    clause = f"{SPEC} F2.3{', Exception (d)' if frame.limited_beam else ''}" if scbf \
        else f"{SPEC} {'F1.4a' if post else 'F1.5c'}"
    edges = edge_forces(joint, fb, method)
    beam = [r.model_copy(update={"clause": f"{clause}; {r.clause}"})
            for r in _beam_checks(joint, fb, edges, method, combo)
            if r.id.removeprefix("bracing.") in (*BEAM, "beam_shear")]
    out = [_beam_trace(joint, frame, fb, method, combo, clause)]
    if scbf:
        bf = beam_forces(joint, fb, edges)
        out.append(_web_ductility(joint, max(-bf.N_left, -bf.N_right, 0.0), method, combo))
    elif post:
        return out + beam  # the forces of the joint are those of the other analysis
    skip = {f"bracing.{k}" for k in BEAM}
    steels = {}
    for role, side, brace in _braces(joint):
        name = f"{role}.{side}"
        steels[name] = expected_steel(brace, joint.library)
        pre = f"bracing.{name}."
        skip |= replaced_checks(brace, system, pre)
        trace = force_trace(brace, system, fc.of(role)[SIDES.index(side)], post, method, combo,
                            pre, joint.library)
        out.append(trace.model_copy(update={"text_id": "check.bracing.seismic_force"}))
    out += [r for r in check_chevron(joint, fc, method, combo, steels) if r.id not in skip]
    return out + [r for r in beam if r.id != "bracing.beam_shear"]


# --------------------------------------------------------------------------- detailing
def chevron_clearance(joint: ChevronJoint, role: str, side: str,
                      clearance: ChevronClearance) -> tuple[float, float]:
    """(clear length, position of the line where the gusset is held).

    ``horizontal``: both from the flange. ``linear``: along the axis of the brace, the line
    from its work point.
    """
    g = dict(joint.gussets())[role]
    brace = placed_braces(joint, role)[side]
    held, y0 = (g.right_edge if side == "right" else g.left_edge), 0.0
    if g.angles is not None:
        conn = g.angles.connection
        el: Any = conn.element
        start = g.angles.start - g.left_edge
        held = start + _length_of(conn) if side == "right" else -start
        y0 = conn.beam_bolt_line + el.leh_beam
    f = frame_of(brace, 0.0)
    # in the frame of the gusset, whose edge is ``gap`` away from the flange
    w0 = y0 - g.gap if g.angles is not None else 0.0
    if clearance == ChevronClearance.HORIZONTAL:
        return min(w for _, w in end_corners(brace, 0.0)) - w0, w0 + g.gap
    line = (held - f.wp[0]) * f.e[0] + (w0 - f.wp[1]) * f.e[1]
    return brace.tip - line, line


def _brace_end(joint: ChevronJoint, role: str, side: str, frame: ChevronFrame, t: float,
               check_id: str) -> CheckResult:
    clause = f"{SPEC} F2.6c.3(b); Commentary F2.6c.3"
    gap, line = chevron_clearance(joint, role, side, ChevronClearance(frame.clearance))
    c = Calc(Method.LRFD)
    if frame.clearance == ChevronClearance.LINEAR:
        n, origin = LINEAR, r"\text{restraint line, from the work point}"
    else:
        n, origin = HORIZONTAL, r"\text{restraint line, from the flange}"
    c.step("s_r", origin, line, Kind.LENGTH, clause)
    gap = c.step("L_{free}", r"\text{from that line to the brace}", gap, Kind.LENGTH, clause)
    need = c.step(f"{n:g} t_g", f"{n:g} t_g", n * t, Kind.LENGTH, clause,
                  t_g=(t, Kind.THICKNESS))
    return c.result(check_id, clause, need, gap, Kind.LENGTH)


def bracing_demand(joint: ChevronJoint, method: Method = Method.LRFD, c: Calc | None = None,
                   clause: str = f"{SPEC} D1.2a") -> tuple[float, float]:
    """Strength and stiffness of the lateral bracing of each flange at the joint."""
    if joint.span is None:
        raise ValueError("the lateral bracing of the beam needs its span")
    c = c or Calc(method)
    beam, s = joint.beam, km.w_section(joint.beam)
    Ry = expected_ratios(beam.grade)[0]
    # the joint is a braced point, so the span is cut there
    side = max(joint.at, joint.span - joint.at)
    lbr = side if joint.Lb is None else min(joint.Lb, side)
    mr = c.step("M_r", r"R_y F_y Z/\alpha_s", Ry * beam.material.Fy * s.Zx / alpha_s(method),
                Kind.MOMENT, f"{SPEC} Eq. D1-1", R_y=(Ry, D), Z=(s.Zx, Kind.SECTION_MODULUS))
    P = c.step("P_{br}", r"0.02 M_r C_d/h_o", 0.02 * mr / s.ho, Kind.FORCE, clause,
               C_d=(1.0, D), h_o=(s.ho, Kind.LENGTH))
    factor = 1 / STABILITY.phi if method is Method.LRFD else STABILITY.omega
    beta = c.step(r"\beta_{br}", r"\frac{1}{\phi} \frac{10 M_r C_d}{L_{br} h_o}"
                  if method is Method.LRFD else r"\Omega \frac{10 M_r C_d}{L_{br} h_o}",
                  factor * 10 * mr / (lbr * s.ho), Kind.FORCE_PER_LENGTH, clause,
                  L_br=(lbr, Kind.LENGTH))
    return P, beta


def _beam_detailing(joint: ChevronJoint, frame: ChevronFrame,
                    method: Method) -> list[CheckResult]:
    beam, s = joint.beam, km.w_section(joint.beam)
    out: list[CheckResult] = []
    scbf = frame.system == BracedFrame.SCBF
    if scbf:
        Ry = expected_ratios(beam.grade)[0]
        clause = f"{SPEC} F2.5a, Table D1.1b"
        root = E_STEEL / (Ry * beam.material.Fy)
        c = Calc(method)
        lam = c.step(r"\lambda", "b_f/(2 t_f)", s.flange, clause=clause)
        limit = c.step(r"\lambda_{hd}", r"0.30 \sqrt{E/(R_y F_y)}", 0.30 * math.sqrt(root),
                       clause=clause, R_y=(Ry, D))
        out.append(_named(c.result("x", clause, lam, limit, D), "bracing",
                          "beam_flange_ductility"))
        if joint.span is not None:
            clause = f"{SPEC} F2.4b(b), Eq. D1-2"
            c = Calc(method)
            lb = c.step("L_b", r"\text{laterally unbraced length}",
                        joint.span if joint.Lb is None else joint.Lb, Kind.LENGTH, clause)
            limit = c.step("L_{b,max}", r"0.17 r_y E/(R_y F_y)", 0.17 * s.ry * root,
                           Kind.LENGTH, clause, r_y=(s.ry, Kind.LENGTH))
            out.append(_named(c.result("x", clause, lb, limit, Kind.LENGTH), "bracing",
                              "beam_brace_spacing"))
    if joint.span is None:
        return out
    clause = f"{SPEC} {'F2.4b, D1.2a' if scbf else 'F1.4a(b)'}; AISC 360-22 Appendix 6.3.1b"
    have = frame.bracing
    for i, key in enumerate(("beam_bracing_strength", "beam_bracing_stiffness")):
        c = Calc(method)
        need = bracing_demand(joint, method, c, clause)[i]
        given = None if have is None else (have.strength, have.stiffness)[i]
        out.append(_named(c.result("x", clause, need, need if given is None else given,
                                   (Kind.FORCE, Kind.FORCE_PER_LENGTH)[i],
                                   applicable=given is not None), "bracing", key))
    return out


def seismic_chevron_detailing(joint: ChevronJoint, frame: ChevronFrame,
                              method: Method = Method.LRFD) -> list[CheckResult]:
    """Requirements of AISC 341-22 that do not depend on the loads."""
    one_kind_of_joint(*(b for _, _, b in _braces(joint)))
    out: list[CheckResult] = []
    scbf, system = frame.system == BracedFrame.SCBF, BracedFrame(frame.system)
    for role, g in joint.gussets():
        for side, brace in placed_braces(joint, role).items():
            _length(brace)
            pre = f"{brace.prefix}."
            st, cap = steel_grade(brace.grade, joint.library), \
                capacity(brace, system, joint.library)
            part = [brace_ductility(brace, system, pre, joint.library)]
            if brace.section.kind is BraceKind.W:
                part.append(web_ductility(brace, system, pre, joint.library))
            if scbf:
                part.append(slenderness(cap, SLENDERNESS, "200", f"{SPEC} F2.5b(a)", pre))
                part += net_section(brace, method, pre, joint.library)
                part.append(_brace_end(joint, role, side, frame, g.thickness,
                                       pre + "hinge_clearance"))
            else:
                part.append(slenderness(cap, 4 * math.sqrt(st.E / st.Fy), r"4 \sqrt{E/F_y}",
                                        f"{SPEC} F1.5b, Eq. F1-1", pre))
            out += titled(brace, part)
        if scbf and g.angles is None:
            r = gusset_weld_ductility(g.right, g.weld, method, "x", joint.library)
            out.append(_named(r, f"bracing.{role}", "beam_weld_ductility"))
    return out + _beam_detailing(joint, frame, method)
