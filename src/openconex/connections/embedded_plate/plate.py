# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Embedded plate, its headed studs and the forces of each stud.

Coordinates on the face of the plate, seen from the beam: ``x`` to the right and ``y`` up
from the centre of the plate.

Tension (:func:`stud_tension`): the plate turns as a rigid body. A stud works only in
tension, with stiffness E_s A_se, and the concrete only in compression, with modulus E_c
over the area where the plate can press on it (transformed section; the anchor forces of
ACI 318-19 Chapter 17 come from an elastic analysis, §R17.2.1). That area is the attachment
plus a strip ``projection`` around it, so a thin plate does not count on bearing at its far
edge; ACI 349.2R-07 (Example B2) places the compression at two plate thicknesses from the
attachment.

Shear (:func:`stud_shear`): equal shares plus the torsion on the polar inertia of the group.

Units: N, mm, MPa.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from openconex.core.materials import E_STEEL
from openconex.kernel.anchors import shank_area
from openconex.units import Kind, from_internal, to_internal

__all__ = [
    "STUD_HEADS", "Attachment", "Distribution", "EmbeddedPlate", "HeadedStud",
    "concrete_modulus", "headed_stud", "stud_grid", "stud_shear", "stud_tension",
]

Point = tuple[float, float]


def _inch(v: float) -> float:
    return to_internal(v, "in", Kind.LENGTH)


STUD_HEADS: dict[float, tuple[float, float, float]] = {
    0.375: (0.75, 0.281, 0.125),
    0.5: (1.0, 0.312, 0.125),
    0.625: (1.25, 0.312, 0.187),
    0.75: (1.25, 0.375, 0.187),
    0.875: (1.375, 0.375, 0.187),
    1.0: (1.625, 0.5, 0.25),
}
"""Shank diameter: (head diameter, head thickness, length lost in welding) [in.], from
ACI 349.2R-07 Table 6. AWS D1.1:2020 Figure 9.1 gives the same head diameters."""


@dataclass(frozen=True)
class HeadedStud:
    """Headed stud, AWS D1.1:2020 Type B by default (Table 9.1: 65 and 51 ksi)."""

    diameter: float
    length: float
    """After welding, from the back of the plate to the end of the head."""
    head_diameter: float
    head_thickness: float
    Fu: float = to_internal(65, "ksi", Kind.STRESS)
    Fy: float = to_internal(51, "ksi", Kind.STRESS)

    @property
    def area(self) -> float:
        return shank_area(self.diameter)

    @property
    def bearing_area(self) -> float:
        """A_brg: head minus shank."""
        return shank_area(self.head_diameter) - self.area


def headed_stud(diameter: float, length: float, **steel: float) -> HeadedStud:
    """Standard stud of a nominal ``length`` before welding."""
    d = round(from_internal(diameter, Kind.LENGTH, "in"), 3)
    if d not in STUD_HEADS:
        raise ValueError(f"no standard headed stud of {d} in.")
    head, thick, burn = (_inch(v) for v in STUD_HEADS[d])
    return HeadedStud(diameter, length - burn, head, thick, **steel)


def stud_grid(cols: int, rows: int, gage: float, pitch: float,
              perimeter: bool = False) -> tuple[Point, ...]:
    """Studs centred on the plate; ``perimeter`` leaves out the inner ones."""
    return tuple(((i - (cols - 1) / 2) * gage, (j - (rows - 1) / 2) * pitch)
                 for j in range(rows) for i in range(cols)
                 if not perimeter or i in (0, cols - 1) or j in (0, rows - 1))


@dataclass(frozen=True)
class EmbeddedPlate:
    width: float
    height: float
    thickness: float
    Fy: float
    Fu: float
    stud: HeadedStud
    studs: tuple[Point, ...]
    """Position of each stud (:func:`stud_grid`)."""

    def __post_init__(self) -> None:
        if len(self.studs) < 2:
            raise ValueError("an embedded plate needs at least two studs")
        if any(abs(x) > self.width / 2 or abs(y) > self.height / 2 for x, y in self.studs):
            raise ValueError("there are studs outside the embedded plate")

    @property
    def overhang(self) -> float:
        """Largest distance from the outer studs to the edge of the plate."""
        xs, ys = zip(*self.studs, strict=True)
        return max(self.width / 2 - max(xs), self.width / 2 + min(xs),
                   self.height / 2 - max(ys), self.height / 2 + min(ys))

    @property
    def hef(self) -> float:
        """Effective embedment, from the face of the concrete to the bearing face of the head.

        The plate is flush with the concrete, so its thickness counts while the plate stays
        inside the breakout surface (ACI 349.2R-07, note of Example B1(b)); otherwise the
        embedment starts at the back of the plate.
        """
        behind = self.stud.length - self.stud.head_thickness
        full = behind + self.thickness
        return full if self.overhang <= 1.5 * full else behind

    @property
    def spacing(self) -> float:
        """Least distance between studs."""
        return min(math.dist(a, b) for i, a in enumerate(self.studs)
                   for b in self.studs[i + 1:])


@dataclass(frozen=True)
class Attachment:
    """Rectangle of the steel welded to the plate: the shear tab, or a beam or tube."""

    width: float
    height: float
    x: float = 0.0
    y: float = 0.0

    def gap(self, p: Point) -> Point:
        """Horizontal and vertical distance from a point to the attachment."""
        return (max(abs(p[0] - self.x) - self.width / 2, 0.0),
                max(abs(p[1] - self.y) - self.height / 2, 0.0))


def concrete_modulus(fc: float) -> float:
    """E_c = 57 000 √f'c in psi, normal-weight concrete (ACI 318-19 §19.2.2.1(b))."""
    return to_internal(57_000 * math.sqrt(from_internal(fc, Kind.STRESS, "psi")), "psi",
                       Kind.STRESS)


@dataclass(frozen=True)
class Distribution:
    tension: tuple[float, ...]
    """Of each stud, in the order of the plate."""
    compression: float
    """Resultant on the concrete."""
    centre: Point
    """Where that resultant acts."""
    region: tuple[float, float, float, float]
    """Area where the plate may press: x0, x1, y0, y1."""

    @property
    def total(self) -> float:
        return sum(self.tension)


def _half_plane(poly: Sequence[Point], a: float, b: float, c: float) -> list[Point]:
    """Part of a convex polygon where a + b y + c x < 0."""
    out: list[Point] = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        fp, fq = a + b * p[1] + c * p[0], a + b * q[1] + c * q[0]
        if fp < 0:
            out.append(p)
        if (fp < 0) != (fq < 0):
            t = fp / (fp - fq)
            out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _moments(poly: Sequence[Point]) -> tuple[float, ...]:
    """∫1, ∫y, ∫x, ∫y², ∫x², ∫xy over a counter-clockwise polygon."""
    s = [0.0] * 6
    for (x0, y0), (x1, y1) in zip(poly, (*poly[1:], *poly[:1]), strict=True):
        k = x0 * y1 - x1 * y0
        s[0] += k / 2
        s[1] += k * (y0 + y1) / 6
        s[2] += k * (x0 + x1) / 6
        s[3] += k * (y0 * y0 + y0 * y1 + y1 * y1) / 12
        s[4] += k * (x0 * x0 + x0 * x1 + x1 * x1) / 12
        s[5] += k * (x0 * y1 + 2 * x0 * y0 + 2 * x1 * y1 + x1 * y0) / 24
    return tuple(s)


def _solve(m: list[list[float]], v: Sequence[float]) -> list[float] | None:
    a = [[*row, b] for row, b in zip(m, v, strict=True)]
    for i in range(3):
        p = max(range(i, 3), key=lambda r: abs(a[r][i]))
        if abs(a[p][i]) < 1e-12:
            return None
        a[i], a[p] = a[p], a[i]
        for r in range(3):
            if r != i:
                f = a[r][i] / a[i][i]
                a[r] = [x - f * y for x, y in zip(a[r], a[i], strict=True)]
    return [a[i][3] / a[i][i] for i in range(3)]


def stud_tension(plate: EmbeddedPlate, attachment: Attachment, fc: float, N: float, Mx: float,
                 My: float = 0.0, projection: float | None = None) -> Distribution:
    """Tension of the studs for a pull ``N`` (positive away from the concrete), ``Mx``
    (positive: tension at the top) and ``My`` (positive: tension on the right).

    ``projection``: strip around the attachment that presses on the concrete; None: 2 t.
    """
    c = 2 * plate.thickness if projection is None else projection
    B, H = plate.width / 2, plate.height / 2
    region = (max(attachment.x - attachment.width / 2 - c, -B),
              min(attachment.x + attachment.width / 2 + c, B),
              max(attachment.y - attachment.height / 2 - c, -H),
              min(attachment.y + attachment.height / 2 + c, H))
    if region[0] >= region[1] or region[2] >= region[3]:
        raise ValueError("the attachment is outside the embedded plate")
    none = Distribution((0.0,) * len(plate.studs), 0.0, (0.0, 0.0), region)
    # Lengths scaled by L and forces by F keep the 3 x 3 system well conditioned.
    L = max(B, H)
    F = max(abs(N), abs(Mx) / L, abs(My) / L)
    if F <= 0:
        return none
    studs = [(x / L, y / L) for x, y in plate.studs]
    x0, x1, y0, y1 = (v / L for v in region)
    rect = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    k_c = concrete_modulus(fc) * L * L / (E_STEEL * plate.stud.area)
    load = (N / F, Mx / L / F, My / L / F)

    def parts(u: Sequence[float]) -> tuple[list[list[float]], list[float]]:
        active = [p for p in studs if u[0] + u[1] * p[1] + u[2] * p[0] > 0]
        poly = _half_plane(rect, *u)
        m = [k_c * v for v in _moments(poly)] if len(poly) > 2 else [0.0] * 6
        for x, y in active:
            for i, v in enumerate((1.0, y, x, y * y, x * x, x * y)):
                m[i] += v
        k = [[m[0], m[1], m[2]], [m[1], m[3], m[5]], [m[2], m[5], m[4]]]
        r = [q - sum(a * b for a, b in zip(row, u, strict=True))
             for q, row in zip(load, k, strict=True)]
        return k, r

    def size(r: Iterable[float]) -> float:
        return math.sqrt(sum(v * v for v in r))

    u: list[float] = [load[0], load[1], load[2]]
    k, r = parts(u)
    for _ in range(200):
        if size(r) < 1e-9:
            break
        # A little of the full stiffness keeps the step defined while few parts work.
        damped = [[v + (1e-9 if i == j else 0.0) for j, v in enumerate(row)]
                  for i, row in enumerate(k)]
        du = _solve(damped, r)
        if du is None:
            break
        t = 1.0
        while t > 1e-6:
            new = [a + t * b for a, b in zip(u, du, strict=True)]
            k2, r2 = parts(new)
            if size(r2) < size(r) * (1 - 1e-4 * t):
                break
            t /= 2
        else:
            break
        u, k, r = new, k2, r2
    if size(r) > 1e-6:
        raise ValueError("the studs and the concrete cannot balance the forces on the plate")
    tension = tuple(max(u[0] + u[1] * y + u[2] * x, 0.0) * F for x, y in studs)
    poly = _half_plane(rect, *u)
    m = _moments(poly) if len(poly) > 2 else (0.0,) * 6
    C = -(u[0] * m[0] + u[1] * m[1] + u[2] * m[2]) * k_c * F
    if C <= 1e-9 * F:
        return Distribution(tension, 0.0, (0.0, 0.0), region)
    cy = -(u[0] * m[1] + u[1] * m[3] + u[2] * m[5]) * k_c * F * L / C
    cx = -(u[0] * m[2] + u[1] * m[5] + u[2] * m[4]) * k_c * F * L / C
    return Distribution(tension, C, (cx, cy), region)


def stud_shear(studs: Sequence[Point], V: float, x: float = 0.0) -> tuple[Point, ...]:
    """Shear (x, y) of each stud for a force ``V`` down, applied at ``x``."""
    n = len(studs)
    xc, yc = sum(p[0] for p in studs) / n, sum(p[1] for p in studs) / n
    J = sum((p[0] - xc) ** 2 + (p[1] - yc) ** 2 for p in studs)
    T = -V * (x - xc) / J if J else 0.0  # counter-clockwise, per polar inertia
    return tuple((-T * (p[1] - yc), -V / n + T * (p[0] - xc)) for p in studs)
