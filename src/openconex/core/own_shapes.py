# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Steel shapes by their own sizes, in a label such as ``PL600X200X20X12`` or ``RHS200X100X8``.

A label with sizes takes the place of one of the AISC catalog wherever a project asks for a
shape: :meth:`openconex.core.shapes.ShapeDatabase.get` gives the section with its properties
computed here. Sizes are in mm or, when the label ends in ``in``, in inches.

The fillets of I-shapes, channels, angles and tees are left out, on the safe side. A rectangular
tube has the rounded corners of the HSS of the catalog (outside radius of 2t); its thickness is
the design one.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache

__all__ = ["OWN", "Own", "own_label", "own_properties", "own_sizes"]

DENSITY = 7850e-9
"""Steel [kg/mm³]."""


@dataclass(frozen=True)
class Own:
    """A kind of section given by its own sizes."""

    prefix: str
    sizes: tuple[str, ...]
    """What each number of the label is, in its order."""
    example: tuple[float, ...]
    type: str = ""
    """Type of the AISC catalog it is used as; empty: the connections of the catalog do not take
    it."""
    unit: bool = False
    """The label always ends in its unit: without it, it would be one of the catalog."""


OWN = {
    "I": Own("PL", ("d", "f", "tf", "tw"), (600, 200, 20, 12), "W"),
    "I2": Own("PI", ("d", "bt", "tt", "bb", "tb", "tw"), (600, 200, 16, 300, 25, 12)),
    "BOX": Own("BOX", ("d", "b", "tz", "ty"), (400, 300, 20, 16)),
    "CHS": Own("CHS", ("D", "t"), (168.3, 8), "HSS"),
    "RHS": Own("RHS", ("d", "b", "t"), (200, 100, 8), "HSS"),
    "SHS": Own("SHS", ("a", "t"), (150, 8), "HSS"),
    "U": Own("U", ("d", "f", "tf", "tw"), (200, 75, 11, 8), "C"),
    "L": Own("L", ("lz", "ly", "t"), (100, 75, 8), "L", unit=True),
    "2L": Own("2L", ("lz", "ly", "t"), (100, 75, 8), "2L", unit=True),
    "T": Own("T", ("d", "f", "tf", "tw"), (200, 200, 16, 10), "WT"),
}
"""``I``: three plates with equal flanges; ``I2``: with different flanges (top, bottom); ``BOX``:
four plates; ``CHS``, ``RHS`` and ``SHS``: round, rectangular and square tubes; ``U``: channel;
``L`` and ``2L``: angle and double angle, by their legs; ``T``: tee."""

_NUMBER = r"\d+(?:\.\d+)?(?:-\d+/\d+)?|\d+/\d+"
_LABEL = re.compile(rf"([A-Z0-9]*?[A-Z])\s*((?:{_NUMBER})(?:X(?:{_NUMBER}))+)\s*(MM|IN|)$")


def _value(text: str) -> float:
    whole, _, rest = text.rpartition("-")
    top, _, under = rest.partition("/")
    return float(whole or 0) + float(top) / float(under or 1)


@cache
def own_sizes(label: str, check: bool = True) -> tuple[str, tuple[float, ...]] | None:
    """(key of :data:`OWN`, sizes [mm]) of a label with its own sizes: ``PL600X200X20X12``,
    ``PL24X8X3/4X1/2in``. None when it is not one. ``check``: raise ``ValueError`` for sizes
    that do not make a section."""
    text = re.sub(r"\s*X\s*", "X", label.strip().upper().replace("×", "X"))
    found = _LABEL.match(text)
    key = next((k for k, o in OWN.items() if found and o.prefix == found[1]), "")
    if not found or not key or (OWN[key].unit and not found[3]):
        return None
    k = 25.4 if found[3] == "IN" else 1.0
    sizes = tuple(k * _value(v) for v in found[2].split("X"))
    if len(sizes) != len(OWN[key].sizes):
        return None
    if check and not _is_section(key, dict(zip(OWN[key].sizes, sizes, strict=True))):
        raise ValueError(f"{label}: these sizes do not make a section; check the thicknesses "
                         "and the order of the numbers")
    return key, sizes


def _is_section(key: str, v: dict[str, float]) -> bool:
    if min(v.values()) <= 0:
        return False
    if key == "CHS":
        return 2 * v["t"] < v["D"]
    if key == "SHS":
        return 2 * v["t"] < v["a"]
    if key == "RHS":
        return 2 * v["t"] < min(v["d"], v["b"])
    if key == "BOX":
        return 2 * v["tz"] < v["d"] and 2 * v["ty"] < v["b"]
    if key in ("L", "2L"):
        return v["t"] < min(v["lz"], v["ly"])
    if key == "I2":
        return v["tt"] + v["tb"] < v["d"] and v["tw"] < min(v["bt"], v["bb"])
    return (1 if key == "T" else 2) * v["tf"] < v["d"] and v["tw"] < v["f"]


def own_label(key: str, sizes: Sequence[float], inches: bool = False) -> str:
    """The label of a section by its own sizes [mm]."""
    own = OWN[key]
    unit = "in" if inches else "mm" if own.unit else ""
    return own.prefix + "X".join(f"{v / 25.4:.4f}".rstrip("0").rstrip(".") if inches else
                                 f"{v:.2f}".rstrip("0").rstrip(".") for v in sizes) + unit


# -- properties ------------------------------------------------------------------------------

Rect = tuple[float, float, float, float]
"""x0, y0, x1, y1 [mm]."""


def _plates(rects: Sequence[Rect]) -> dict[str, float]:
    """Properties of rectangles that do not overlap, about the axes x and y of their centroid;
    ``x`` and ``y`` are its distances to the left and lower edges."""
    area = [(x1 - x0) * (y1 - y0) for x0, y0, x1, y1 in rects]
    A = sum(area)
    cx = sum(a * (r[0] + r[2]) / 2 for a, r in zip(area, rects, strict=True)) / A
    cy = sum(a * (r[1] + r[3]) / 2 for a, r in zip(area, rects, strict=True)) / A
    ix = iy = ixy = 0.0
    for a, (x0, y0, x1, y1) in zip(area, rects, strict=True):
        dx, dy = (x0 + x1) / 2 - cx, (y0 + y1) / 2 - cy
        ix += a * ((y1 - y0) ** 2 / 12 + dy**2)
        iy += a * ((x1 - x0) ** 2 / 12 + dx**2)
        ixy += a * dx * dy
    left, low = min(r[0] for r in rects), min(r[1] for r in rects)
    right, top = max(r[2] for r in rects), max(r[3] for r in rects)
    return {"A": A, "W": A * 1000 * DENSITY, "x": cx - left, "y": cy - low, "Ix": ix, "Iy": iy,
            "Ixy": ixy, "Sx": ix / max(cy - low, top - cy), "Sy": iy / max(cx - left, right - cx),
            "Zx": _plastic([(r[1], r[3], r[2] - r[0]) for r in rects], A),
            "Zy": _plastic([(r[0], r[2], r[3] - r[1]) for r in rects], A),
            "rx": math.sqrt(ix / A), "ry": math.sqrt(iy / A)}


def _plastic(strips: Sequence[tuple[float, float, float]], area: float) -> float:
    """Plastic modulus of strips (from, to, width) across the axis."""
    def below(v: float) -> float:
        return sum(w * min(max(v - a, 0.0), b - a) for a, b, w in strips)

    marks = sorted({v for a, b, _ in strips for v in (a, b)})
    neutral = marks[0]
    for a, b in itertools.pairwise(marks):
        lo, hi = below(a), below(b)
        if lo <= area / 2 <= hi and hi > lo:
            neutral = a + (b - a) * (area / 2 - lo) / (hi - lo)
            break
    return sum(w * (abs(b - neutral) * (b - neutral) - abs(a - neutral) * (a - neutral)) / 2
               for a, b, w in strips)


def _i_shape(d: float, f: float, tf: float, tw: float) -> dict[str, float]:
    p = _plates([(-f / 2, -d / 2, f / 2, -d / 2 + tf), (-f / 2, d / 2 - tf, f / 2, d / 2),
                 (-tw / 2, -d / 2 + tf, tw / 2, d / 2 - tf)])
    ho, h = d - tf, d - 2 * tf
    cw = p["Iy"] * ho**2 / 4
    # the web reaches the flanges: the size of the welds of the plates is not in the label
    return {k: p[k] for k in ("A", "W", "Ix", "Iy", "Sx", "Sy", "Zx", "Zy", "rx", "ry")} | {
        "d": d, "bf": f, "tf": tf, "tw": tw, "kdes": tf, "kdet": tf, "T": h, "ho": ho, "Cw": cw,
        "J": (2 * f * tf**3 + ho * tw**3) / 3, "rts": math.sqrt(math.sqrt(p["Iy"] * cw) / p["Sx"]),
        "bf/2tf": f / (2 * tf), "h/tw": h / tw}


def _rounded(b: float, h: float, r: float) -> tuple[float, float, float]:
    """Area, I and Z about the axis parallel to ``b`` of a rectangle with corners of radius
    ``r``."""
    # four corners lost: each a square r × r less a quarter circle
    lost = (1 - math.pi / 4) * r * r
    # from the edges of the square to the centroid of what is lost
    c = r * (1 - (10 - 3 * math.pi) / (12 - 3 * math.pi)) if r else 0.0
    arm = h / 2 - r + c
    own = r**4 * (1 / 3 - math.pi / 16) - lost * c**2 if r else 0.0
    return (b * h - 4 * lost, b * h**3 / 12 - 4 * (own + lost * arm**2),
            b * h**2 / 4 - 4 * lost * arm)


def _tube(H: float, B: float, t: float) -> dict[str, float]:
    def ring(b: float, h: float) -> tuple[float, ...]:
        ro, ri = min(2 * t, b / 2, h / 2), max(min(t, b / 2 - t, h / 2 - t), 0.0)
        return tuple(x - y for x, y in zip(_rounded(b, h, ro), _rounded(b - 2 * t, h - 2 * t, ri),
                                           strict=True))

    (A, ix, zx), (_, iy, zy) = ring(B, H), ring(H, B)
    rc = 1.5 * t
    perimeter = 2 * (B - t + H - t) - 2 * rc * (4 - math.pi)
    enclosed = (B - t) * (H - t) - rc**2 * (4 - math.pi)
    J = 4 * enclosed**2 * t / perimeter + perimeter * t**3 / 3
    return {"A": A, "W": A * 1000 * DENSITY, "Ht": H, "B": B, "h": H - 3 * t, "b": B - 3 * t,
            "tnom": t, "tdes": t, "b/tdes": (B - 3 * t) / t, "h/tdes": (H - 3 * t) / t,
            "Ix": ix, "Iy": iy, "Sx": 2 * ix / H, "Sy": 2 * iy / B, "Zx": zx, "Zy": zy,
            "rx": math.sqrt(ix / A), "ry": math.sqrt(iy / A), "J": J,
            "C": 2 * (B - t) * (H - t) * t - 4.5 * (4 - math.pi) * t**3}


def _pipe(D: float, t: float) -> dict[str, float]:
    d = D - 2 * t
    A, i = math.pi / 4 * (D**2 - d**2), math.pi / 64 * (D**4 - d**4)
    z, r = (D**3 - d**3) / 6, math.sqrt(i / A)
    return {"A": A, "W": A * 1000 * DENSITY, "OD": D, "ID": d, "tnom": t, "tdes": t, "D/t": D / t,
            "Ix": i, "Iy": i, "Sx": 2 * i / D, "Sy": 2 * i / D, "Zx": z, "Zy": z, "rx": r, "ry": r,
            "J": 2 * i, "C": 4 * i / D}


def _angle(a: float, b: float, t: float) -> dict[str, float]:
    long, short = max(a, b), min(a, b)
    p = _plates([(0.0, 0.0, t, long), (t, 0.0, short, t)])
    mean, half = (p["Ix"] + p["Iy"]) / 2, (p["Ix"] - p["Iy"]) / 2
    iz = mean - math.hypot(half, p.pop("Ixy"))
    # the catalog calls b the long leg, and measures x from its back
    return p | {"d": short, "b": long, "t": t, "kdes": t, "kdet": t, "b/t": long / t, "Iz": iz,
                "rz": math.sqrt(iz / p["A"]), "J": (long + short - t) * t**3 / 3}


def _double_angle(vertical: float, out: float, t: float) -> dict[str, float]:
    """Back to back along ``vertical``, without a gap."""
    p = _plates([(-t, 0.0, t, vertical), (-out, 0.0, -t, t), (t, 0.0, out, t)])
    return {k: v for k, v in p.items() if k not in ("x", "Ixy")} | {
        "d": vertical, "b": out, "t": t, "b/t": max(vertical, out) / t}


def _tee(d: float, f: float, tf: float, tw: float) -> dict[str, float]:
    """``y`` from the outer face of the flange."""
    p = _plates([(-f / 2, 0.0, f / 2, tf), (-tw / 2, tf, tw / 2, d)])
    return {k: v for k, v in p.items() if k not in ("x", "Ixy")} | {
        "d": d, "bf": f, "tf": tf, "tw": tw, "kdes": tf, "kdet": tf, "bf/2tf": f / (2 * tf),
        "D/t": d / tw, "J": (f * tf**3 + (d - tf / 2) * tw**3) / 3}


def _channel(d: float, f: float, tf: float, tw: float) -> dict[str, float]:
    """``x`` from the back of the web."""
    p = _plates([(0.0, 0.0, f, tf), (0.0, d - tf, f, d), (0.0, tf, tw, d - tf)])
    return {k: v for k, v in p.items() if k not in ("y", "Ixy")} | {
        "d": d, "bf": f, "tf": tf, "tw": tw, "kdes": tf, "kdet": tf, "T": d - 2 * tf,
        "ho": d - tf, "h/tw": (d - 2 * tf) / tw,
        "J": (2 * (f - tw / 2) * tf**3 + (d - tf) * tw**3) / 3}


def own_properties(key: str, sizes: Sequence[float]) -> dict[str, float]:
    """Properties [mm] of a section of :data:`OWN`, with the names of the AISC catalog."""
    if key == "SHS":
        return _tube(sizes[0], sizes[0], sizes[1])
    make: dict[str, Callable[..., dict[str, float]]] = {
        "I": _i_shape, "RHS": _tube, "CHS": _pipe, "L": _angle, "2L": _double_angle, "T": _tee,
        "U": _channel}
    if key not in make:
        raise ValueError(f"no catalog properties for {OWN[key].prefix} sections")
    return make[key](*sizes)
