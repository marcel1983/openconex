# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Beam whose depth varies next to the column: tapered built-up beam (VC-7) and rolled or
built-up beam with a haunch under it (VC-8). AISC 360-22 Sections F4, F5, G2.1 and J10.

The section over the column is ``BeamAtColumn.shape``: the deepest one, with the plate of the
bottom flange and the web next to it. :class:`VariableDepth` says how the depth falls to
each side:

* the bottom flange is parallel to the cap plate along ``flat``, centred on the column, and
  then rises with the angle of each side (tapered beam) or up to the end of the haunch;
* the top flange may also fall, with the angle ``top_left`` or ``top_right`` from the column
  axis.

What it adds to the joint:

1. Section at the column by elastic theory: the plates are often slender and a haunched
   section has three flanges. Yield moment on both faces, local buckling of the compressed
   flange and bending of a slender web (R_pg). Shear of each web panel. Lateral-torsional
   buckling belongs to the design of the member.
2. An inclined flange carries part of the shear: V_w = V + M (tan a_b + tan a_t)/h_o, which
   falls under the negative moment of a support and grows when the moment reverses.
3. At each break of a flange its force F = |M|/h_o has a component F sin(a) across the
   beam. It pulls the flange away from the web when the bottom flange is compressed and
   pushes on the web when it is in tension. The web takes it (§J10.1 to §J10.3), or the
   stiffeners at the break.
4. The weld of the web to the flange (and of the haunch to the beam) takes the shear flow
   with the concentrated forces.

F is an upper bound: |M|/h_o leaves out what the web takes, and the moment at the column is
used at the breaks. The end of a haunch uses the moment M + V L there, without the load on
the beam along L.

Units: N, mm, MPa; angles in degrees.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from openconex.connections.column_on_beam.support import BearingStiffeners
from openconex.core.checks import CheckResult
from openconex.core.loads import Method
from openconex.core.materials import E_STEEL
from openconex.core.model import IShape
from openconex.kernel import local, welds
from openconex.kernel.design import FLEXURE, SPEC, TENSION_YIELD, Calc, Resistance
from openconex.units import Kind

__all__ = ["MAX_ANGLE", "Haunch", "VariableDepth", "elastic_section", "variable_depth_checks"]

PREFIX = "beam_on_column"
MAX_ANGLE = 30.0
"""Largest angle of a flange with the beam axis [degrees]."""
SHEAR = Resistance(0.90, 1.67)
D = Kind.DIMENSIONLESS


@dataclass(frozen=True)
class Haunch:
    """Web and flange plates (or a cut shape) welded under the bottom flange of ``beam``.
    Its flange and web are those of ``BeamAtColumn.shape``."""

    beam: IShape
    left: float
    """From the column axis to the end of the haunch."""
    right: float
    """0 when the beam ends over the flat part of the bottom flange."""


@dataclass(frozen=True)
class VariableDepth:
    flat: float
    """Length of the bottom flange parallel to the cap plate, centred on the column."""
    left: float = 0.0
    """Angle of the bottom flange of a tapered beam on the -x side; the depth falls away from
    the column. Not used with a haunch, whose lengths give it."""
    right: float = 0.0
    top_left: float = 0.0
    """Angle of the top flange, positive when it falls away from the column. A straight
    sloped top flange has opposite angles on both sides."""
    top_right: float = 0.0
    web_weld: float = 0.0
    """Fillet on both faces of the web to its flanges (and to the beam over a haunch)."""
    FEXX: float = 482.633
    stiffeners: BearingStiffeners | None = None
    """A pair at each break of the bottom flange."""
    haunch: Haunch | None = None

    def __post_init__(self) -> None:
        if max(abs(a) for a in (self.left, self.right, self.top_left, self.top_right)
               ) > MAX_ANGLE:
            raise ValueError("the angle of the flanges is limited to 30 degrees")
        if self.left < 0 or self.right < 0:
            raise ValueError("the beam must be deepest over the column")
        if self.flat <= 0:
            raise ValueError("give the length of the flat bottom flange over the column")
        h = self.haunch
        if h is not None and (max(h.left, h.right) <= 0 or any(
                0 < x <= self.flat / 2 for x in (h.left, h.right)) or min(h.left, h.right) < 0):
            raise ValueError("the haunch must go beyond the flat bottom flange")

    def bottom(self, shape: IShape) -> tuple[float, float]:
        """Angles of the bottom flange on both sides [degrees]."""
        if self.haunch is None:
            return self.left, self.right
        depth = shape.d - self.haunch.beam.d
        if depth <= shape.tf:
            raise ValueError("the section over the column must be deeper than the beam with its "
                             "haunch flange")
        out = [math.degrees(math.atan(depth / (x - self.flat / 2))) if x > 0 else 0.0
               for x in (self.haunch.left, self.haunch.right)]
        if max(out) > MAX_ANGLE:
            raise ValueError("the angle of the flanges is limited to 30 degrees")
        return out[0], out[1]


# ---------------------------------------------------------------- section

@dataclass(frozen=True)
class ElasticSection:
    I: float  # noqa: E741
    S_top: float
    S_bottom: float
    top: tuple[float, float]
    """Width and thickness of the top flange."""
    bottom: tuple[float, float]
    panels: tuple[tuple[float, float], ...]
    """(clear depth, thickness) of each web panel."""
    y: float
    """Neutral axis from the bottom face."""


def elastic_section(shape: IShape, haunch: Haunch | None) -> ElasticSection:
    """Section of the plates over the column, without fillets."""
    if haunch is None:
        plates = [(shape.bf, shape.tf, shape.tf / 2),
                  (shape.tw, shape.d - 2 * shape.tf, shape.d / 2),
                  (shape.bf, shape.tf, shape.d - shape.tf / 2)]
        top = (shape.bf, shape.tf)
        panels: tuple[tuple[float, float], ...] = ((shape.d - 2 * shape.tf, shape.tw),)
    else:
        b, base = haunch.beam, shape.d - haunch.beam.d
        plates = [(shape.bf, shape.tf, shape.tf / 2),
                  (shape.tw, base - shape.tf, (base + shape.tf) / 2),
                  (b.bf, b.tf, base + b.tf / 2),
                  (b.tw, b.d - 2 * b.tf, base + b.d / 2),
                  (b.bf, b.tf, shape.d - b.tf / 2)]
        top = (b.bf, b.tf)
        panels = ((base - shape.tf, shape.tw), (b.d - 2 * b.tf, b.tw))
    area = sum(w * h for w, h, _ in plates)
    y = sum(w * h * c for w, h, c in plates) / area
    inertia = sum(w * h**3 / 12 + w * h * (c - y) ** 2 for w, h, c in plates)
    return ElasticSection(inertia, inertia / (shape.d - y), inertia / y, top,
                          (shape.bf, shape.tf), panels, y)


def _flexure(shape: IShape, haunch: Haunch | None, moments: tuple[float, float],
             method: Method, combo: str) -> CheckResult:
    """§F4 and §F5 without lateral-torsional buckling and without plastic moment."""
    s = elastic_section(shape, haunch)
    Fy = min(shape.material.Fy, haunch.beam.material.Fy if haunch else math.inf)
    root = math.sqrt(E_STEEL / Fy)
    clause = f"{SPEC} §F4, §F5"

    def one(M: float) -> CheckResult:
        c = Calc(method, combo)
        flange, Sc, St = ((s.bottom, s.S_bottom, s.S_top) if M < 0
                          else (s.top, s.S_top, s.S_bottom))
        c.step("I_x", r"\text{plates over the column}", s.I, Kind.MOMENT_OF_INERTIA, clause)
        # the panel next to the compressed flange; h_c is twice its part in compression
        h, tw = s.panels[0] if M < 0 else s.panels[-1]
        depth = (s.y - flange[1]) if M < 0 else (shape.d - s.y - flange[1])
        hc = c.step("h_c", r"\text{twice the compressed web}", 2 * min(depth, h), Kind.LENGTH,
                    clause)
        lam = c.step(r"\lambda", r"\frac{b_f}{2 t_f}", flange[0] / (2 * flange[1]),
                     clause=f"{SPEC} Table B4.1b", b_f=(flange[0], Kind.LENGTH),
                     t_f=(flange[1], Kind.THICKNESS))
        kc = min(max(4 / math.sqrt(hc / tw), 0.35), 0.76)
        lp, lr = 0.38 * root, 0.95 * math.sqrt(kc * E_STEEL / (0.7 * Fy))
        if lam <= lp:
            fcr = Fy
        elif lam <= lr:
            fcr = Fy - 0.3 * Fy * (lam - lp) / (lr - lp)
        else:
            fcr = min(0.9 * E_STEEL * kc / lam**2, 0.7 * Fy)
        fcr = c.step("F_{cr}", r"F_y;\ F_y - 0.3 F_y \frac{\lambda - \lambda_{pf}}"
                     r"{\lambda_{rf} - \lambda_{pf}};\ \frac{0.9 E k_c}{\lambda^2}", fcr,
                     Kind.STRESS, f"{SPEC} Eq. F5-8, F5-9", k_c=(kc, D))
        aw = min(hc * tw / (flange[0] * flange[1]), 10.0)
        rpg = 1.0
        if hc / tw > 5.7 * root:
            rpg = min(1.0, 1 - aw / (1200 + 300 * aw) * (hc / tw - 5.7 * root))
        rpg = c.step("R_{pg}", r"1 - \frac{a_w}{1200 + 300 a_w}\left(\frac{h_c}{t_w} - "
                     r"5.7\sqrt{\frac{E}{F_y}}\right) \le 1", rpg, clause=f"{SPEC} Eq. F5-6",
                     a_w=(aw, D))
        mn = c.step("M_n", r"\min(R_{pg} F_{cr} S_{xc},\ F_y S_{xt})",
                    min(rpg * fcr * Sc, Fy * St), Kind.MOMENT, clause,
                    S_xc=(Sc, Kind.SECTION_MODULUS), S_xt=(St, Kind.SECTION_MODULUS))
        return c.result(f"{PREFIX}.beam_flexure", clause, abs(M),
                        c.available(mn, FLEXURE, Kind.MOMENT, clause, "M_n"), Kind.MOMENT)

    return max((one(M) for M in moments), key=lambda r: r.ratio)


def _shear(shape: IShape, haunch: Haunch | None, V: float, method: Method, combo: str
           ) -> CheckResult:
    """§G2.1 over the web panels, with the smallest C_v1."""
    s = elastic_section(shape, haunch)
    clause = f"{SPEC} §G2.1, Eq. G2-1"
    c = Calc(method, combo)
    grades = [shape.material.Fy] + ([haunch.beam.material.Fy] if haunch else [])
    # the web area reaches the outer faces of the flanges
    base = shape.d - haunch.beam.d if haunch else shape.d
    depths = [base] + ([haunch.beam.d] if haunch else [])
    cv = min(1.0, *(1.10 * math.sqrt(5.34 * E_STEEL / fy) / (h / t)
                    for (h, t), fy in zip(s.panels, grades, strict=True)))
    c.step("C_{v1}", r"\min\left(1,\ \frac{1.10 \sqrt{k_v E/F_y}}{h/t_w}\right)", cv,
           clause=clause)
    vn = c.step("V_n", r"\Sigma\, 0.6 F_y d t_w C_{v1}",
                sum(0.6 * fy * d * t * cv
                    for fy, d, (_, t) in zip(grades, depths, s.panels, strict=True)),
                Kind.FORCE, clause)
    return c.result(f"{PREFIX}.beam_shear", clause, V,
                    c.available(vn, SHEAR, Kind.FORCE, clause, "V_n"), Kind.FORCE)


# ---------------------------------------------------------------- breaks of the flanges

@dataclass(frozen=True)
class _Break:
    """Force across the beam where a flange changes its direction."""

    R: float
    """Positive pulls the flange away from the web."""
    shape: IShape
    """Section whose flange and web take it."""
    lb: float
    near_yield: bool
    near_crippling: bool


def _tag(check: CheckResult, key: str) -> CheckResult:
    return check.model_copy(update={"id": f"{PREFIX}.{key}", "text_id": f"check.{PREFIX}.{key}"})


def _off(check: CheckResult) -> CheckResult:
    return check.model_copy(update={"applicable": False})


def _tan(angle: float) -> float:
    return math.tan(math.radians(angle))


def _with_trace(check: CheckResult, c: Calc) -> CheckResult:
    return check.model_copy(update={"steps": tuple(c.steps) + tuple(check.steps)})


def _force(c: Calc, M: float, ho: float, angle: float) -> float:
    """Component across the beam of the flange force, for |M|."""
    clause = "equilibrium at the break of the flange"
    F = c.step("F", r"\frac{|M|}{h_o}", abs(M) / ho, Kind.FORCE, clause, M=(M, Kind.MOMENT),
               h_o=(ho, Kind.LENGTH))
    return c.step("R", r"F \sin\alpha", F * math.sin(math.radians(abs(angle))), Kind.FORCE,
                  clause, alpha=(angle, D))


def _break_checks(key: str, breaks: list[tuple[Calc, _Break]], method: Method, combo: str,
                  stiffened: bool = False) -> list[CheckResult]:
    """The web and the flange under the worst of the breaks (§J10.1 to §J10.3)."""
    found: dict[str, list[CheckResult]] = {}
    for c, b in breaks:
        pull, push = max(b.R, 0.0), max(-b.R, 0.0)
        for name, r in (
                ("bending", local.flange_local_bending(b.shape, pull, method, b.near_yield,
                                                       combo)),
                ("yielding", local.web_local_yielding(b.shape, b.lb, abs(b.R), method,
                                                      b.near_yield, combo)),
                ("crippling", local.web_local_crippling(b.shape, b.lb, push, method,
                                                        b.near_crippling, combo))):
            found.setdefault(name, []).append(_with_trace(_tag(r, f"{key}_{name}"), c))
    out = [max(rs, key=lambda r: r.ratio) for rs in found.values()]
    return [_off(r) for r in out] if stiffened else out


def _stiffener_checks(st: BearingStiffeners, s: IShape, R: float, trace: Calc, method: Method,
                      combo: str) -> list[CheckResult]:
    """A pair at the break: yielding of the plates and their welds to the flange and web."""
    clause = f"{SPEC} §J10.8, §J4.1"
    c = Calc(method, combo)
    width = st.width - st.clip
    A = c.step("A_{st}", r"2 (b_s - clip) t_s", 2 * width * st.thickness, Kind.AREA, clause)
    rn = c.step("R_n", "F_y A_{st}", st.Fy * A, Kind.FORCE, clause)
    out = [_with_trace(c.result(f"{PREFIX}.kink_stiffener", clause, abs(R),
                                c.available(rn, TENSION_YIELD, Kind.FORCE, clause), Kind.FORCE),
                       trace)]
    c = Calc(method, combo)
    clear = s.d - 2 * s.tf
    length = (clear if st.full_depth else clear / 2) - 2 * st.clip
    # four lines on the web and four on the flange carry the same force
    line = min(4 * length, 4 * width)
    f = c.step("f", r"\frac{R}{4 \min(l_s - 2\,clip,\ b_s - clip)}", abs(R) / line,
               Kind.FORCE_PER_LENGTH, f"{SPEC} §J2.4", l_s=(length, Kind.LENGTH))
    r = welds.fillet_weld_per_length(st.weld_size, st.FEXX, f, method, 0.0, combo)
    return [*out, _with_trace(_tag(r, "kink_stiffener_weld"), c)]


def variable_depth_checks(shape: IShape, profile: VariableDepth,
                          shears: tuple[float, float], moments: tuple[float, float],
                          bearing: list[tuple[float, float]], end_distance: float | None,
                          method: Method, combo: str = "") -> list[CheckResult]:
    """Checks that the variable depth adds, and the section over the column.

    ``shears`` and ``moments`` are those of each side of the beam at the column (moment
    positive with the bottom flange in tension) and ``bearing`` the forces that the column
    puts on the bottom flange next to the web, with their length (force, l_b)."""
    haunch = profile.haunch
    ho = shape.d - shape.tf
    bottom, top = profile.bottom(shape), (profile.top_left, profile.top_right)
    out = [_flexure(shape, haunch, moments, method, combo)]

    # shear: at the column with the whole V, beyond the breaks with the inclined flanges
    shear = []
    for V, M, ab, at in zip(shears, moments, bottom, top, strict=True):
        c = Calc(method, combo)
        vw = c.step("V_w", r"\left|V + \frac{M (\tan\alpha_b + \tan\alpha_t)}{h_o}\right|",
                    abs(V + M * (_tan(ab) + _tan(at)) / ho), Kind.FORCE,
                    "equilibrium of the inclined flanges", V=(V, Kind.FORCE),
                    M=(M, Kind.MOMENT), alpha_b=(ab, D), alpha_t=(at, D))
        shear.append(_with_trace(_shear(shape, haunch, max(abs(V), vw), method, combo), c))
    out.append(max(shear, key=lambda r: r.ratio))
    Vmax = max(r.demand for r in shear)

    def near(x: float, reach: float) -> bool:
        return end_distance is not None and end_distance - x < reach

    # breaks of the bottom flange next to the column
    kinks: list[tuple[Calc, _Break]] = []
    for side, (M, angle) in enumerate(zip(moments, bottom, strict=True)):
        x = profile.flat / 2 if side else -profile.flat / 2
        if angle and not (end_distance is not None and x >= end_distance):
            c = Calc(method, combo)
            R = _force(c, M, ho, angle)
            kinks.append((c, _Break(R if M < 0 else -R, shape, 0.0, near(x, shape.d),
                                    near(x, shape.d / 2))))
    st = profile.stiffeners
    pulls = [(abs(b.R), 0.0) for _, b in kinks] if st is None else []
    if kinks:
        out += _break_checks("kink", kinks, method, combo, st is not None)
        if st is not None:
            c, worst = max(kinks, key=lambda k: abs(k[1].R))
            out += _stiffener_checks(st, shape, worst.R, c, method, combo)

    # ridge of the top flange over the column
    if any(top):
        c = Calc(method, combo)
        upper = shape if haunch is None else haunch.beam
        R = c.step("R", r"\left|\frac{M_1 \sin\alpha_1 + M_2 \sin\alpha_2}{h_o}\right|",
                   abs(sum(M * math.sin(math.radians(a))
                           for M, a in zip(moments, top, strict=True))) / ho, Kind.FORCE,
                   "equilibrium at the break of the flange",
                   M_1=(moments[0], Kind.MOMENT), M_2=(moments[1], Kind.MOMENT),
                   alpha_1=(top[0], D), alpha_2=(top[1], D))
        # its sense depends on the side that governs: both are checked
        out += _break_checks("ridge", [(c, _Break(s * R, upper, 0.0, near(0.0, upper.d),
                                                  near(0.0, upper.d / 2)))
                                       for s in (1, -1)], method, combo)
        if haunch is None:  # the top flange of the haunched beam is not welded here
            pulls.append((R, 0.0))

    # ends of the haunch, on the web of the beam
    if haunch is not None:
        ends = []
        h_beam = haunch.beam.d - haunch.beam.tf
        for side, (V, M, angle, L) in enumerate(zip(shears, moments, bottom,
                                                    (haunch.left, haunch.right), strict=True)):
            if L <= 0 or (side and end_distance is not None and L >= end_distance):
                continue
            c = Calc(method, combo)
            M_end = c.step("M", r"M + V L", M + V * L, Kind.MOMENT,
                           "beam between the column and the end of the haunch",
                           V=(V, Kind.FORCE), L=(L, Kind.LENGTH))
            R = _force(c, M_end, h_beam, angle)
            x = L if side else -L
            ends.append((c, _Break(-R if M_end < 0 else R, haunch.beam, shape.tf,
                                   near(x, haunch.beam.d), near(x, haunch.beam.d / 2))))
        if ends:
            out += _break_checks("haunch_end", ends, method, combo)

    # weld of the web to the flanges
    c = Calc(method, combo)
    clause = f"{SPEC} §J2.4; Manual Part 8"
    q = c.step("q", r"\frac{V_w}{h_o}", Vmax / ho, Kind.FORCE_PER_LENGTH, clause,
               V_w=(Vmax, Kind.FORCE), h_o=(ho, Kind.LENGTH))
    k = max(shape.k_des, shape.tf)
    local_force = max((R / (lb + 5 * k) for R, lb in [*pulls, *bearing]), default=0.0)
    n = c.step("n", r"\max\frac{R}{l_b + 5k}", local_force, Kind.FORCE_PER_LENGTH, clause,
               k=(k, Kind.LENGTH))
    f = c.step("f", r"\frac{\sqrt{q^2 + n^2}}{2}", math.hypot(q, n) / 2, Kind.FORCE_PER_LENGTH,
               clause)
    r = welds.fillet_weld_per_length(profile.web_weld, profile.FEXX, f, method, 0.0, combo)
    out.append(_with_trace(_tag(r, "web_flange_weld"), c))
    return out
