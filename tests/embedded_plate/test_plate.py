# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Forces of the studs: published examples, statics and hand calculations."""

import math

import pytest

from openconex.connections.embedded_plate.plate import (
    STUD_HEADS,
    Attachment,
    EmbeddedPlate,
    concrete_modulus,
    headed_stud,
    stud_grid,
    stud_shear,
    stud_tension,
)
from openconex.core.materials import E_STEEL
from openconex.units import Kind, from_internal, to_internal


def inch(v):
    return to_internal(v, "in", Kind.LENGTH)


def ksi(v):
    return to_internal(v, "ksi", Kind.STRESS)


def kip(v):
    return to_internal(v, "kip", Kind.FORCE)


def kips(v):
    return from_internal(v, Kind.FORCE, "kip")


def kip_in(v):
    return kip(v) * inch(1)


def plate(B, H, t, stud, studs, Fy=36):
    return EmbeddedPlate(inch(B), inch(H), inch(t), ksi(Fy), ksi(58), stud, studs)


def ex10():
    """ACI 355.3R-11 Example 10: 24 x 24 x 1 1/2 in., eight 7/8 x 8 3/16 in. studs."""
    return plate(24, 24, 1.5, headed_stud(inch(0.875), inch(8.1875)),
                 stud_grid(3, 3, inch(10.5), inch(10.5), perimeter=True))


def b2a():
    """ACI 349.2R-07 Example B2(a): 7 x 7 x 5/8 in., four 1/2 x 5 5/8 in. studs."""
    return plate(7, 7, 0.625, headed_stud(inch(0.5), inch(5.625)),
                 stud_grid(2, 2, inch(5), inch(5)))


def test_stud_dimensions():
    """A_brg of ACI 349.2R-07 Table 6, and h_ef of its Example A3 and of 355.3R-11 Ex. 10."""
    for d, area in ((0.375, 0.33), (0.5, 0.59), (0.625, 0.92), (0.75, 0.79), (0.875, 0.88),
                    (1.0, 1.29)):
        s = headed_stud(inch(d), inch(6))
        assert from_internal(s.bearing_area, Kind.AREA, "in**2") == pytest.approx(area, abs=0.006)
    assert sorted(STUD_HEADS) == [0.375, 0.5, 0.625, 0.75, 0.875, 1.0]
    small = plate(6, 6, 0.375, headed_stud(inch(0.625), inch(6.75)),
                  stud_grid(2, 1, inch(3), 0))
    assert small.hef == pytest.approx(inch(6.63), rel=0.001)
    assert ex10().hef == pytest.approx(inch(9.125), rel=0.001)


def test_plate_outside_the_breakout():
    """A plate wider than the breakout surface does not add its thickness to h_ef."""
    p = plate(40, 6, 0.5, headed_stud(inch(0.5), inch(4)), stud_grid(2, 1, inch(3), 0))
    assert p.hef == pytest.approx(inch(4 - 0.125 - 0.312))


def test_355_example_10():
    """M = 360 kip-in: 6.20 kips per stud in the top row, 23.6 in the group (with the
    compression fixed at the toe of the beam)."""
    beam = Attachment(inch(6.75), inch(14))
    d = stud_tension(ex10(), beam, ksi(4.5), 0.0, kip_in(360))
    assert kips(max(d.tension)) == pytest.approx(6.20, rel=0.04)
    assert 0.88 < kips(d.total) / 23.6 < 1.0
    # Without any strip around the beam the lever arm is shorter and the tension larger.
    toe = stud_tension(ex10(), beam, ksi(4.5), 0.0, kip_in(360), projection=0.0)
    assert max(toe.tension) > max(d.tension)
    assert toe.centre[1] > d.centre[1]


def test_349_example_b2a():
    """M = 70 kip-in: T = 14.0 kips in the pair, with the compression at 2t."""
    d = stud_tension(b2a(), Attachment(inch(3), inch(3)), ksi(4), 0.0, kip_in(70))
    assert d.tension[:2] == (0.0, 0.0)
    assert 1.0 < kips(d.total) / 14.0 < 1.1


def test_one_way_bending_by_hand():
    """Cracked rectangular section: b c²/2 E_c = A_s E_s (d - c)."""
    p, a = b2a(), Attachment(inch(3), inch(3))
    d = stud_tension(p, a, ksi(4), 0.0, kip_in(70))
    b = inch(5.5)
    depth = inch(2.75 + 2.5)
    As = 2 * p.stud.area * E_STEEL / concrete_modulus(ksi(4))
    c = (-As + math.sqrt(As**2 + 2 * b * As * depth)) / b
    assert d.total == pytest.approx(kip_in(70) / (depth - c / 3))
    assert d.centre[1] == pytest.approx(-(inch(2.75) - c / 3))


@pytest.mark.parametrize(("N", "Mx", "My"), [(0, 105, 0), (0, 105, 35), (10, 105, 10),
                                             (-30, 105, 10), (-30, 0, 0), (30, 0, 0),
                                             (5, 0, 60), (0, -80, -20)])
def test_equilibrium(N, Mx, My):
    p = plate(10, 14, 0.625, headed_stud(inch(0.75), inch(6)),
              stud_grid(2, 3, inch(6), inch(4.5)))
    d = stud_tension(p, Attachment(inch(0.375), inch(9)), ksi(4), kip(N), kip_in(Mx),
                     kip_in(My))
    C, (cx, cy) = d.compression, d.centre
    assert min(d.tension) >= 0 and C >= 0
    assert d.total - C == pytest.approx(kip(N), abs=1)
    my = sum(t * x for t, (x, _) in zip(d.tension, p.studs, strict=True)) - C * cx
    mx = sum(t * y for t, (_, y) in zip(d.tension, p.studs, strict=True)) - C * cy
    assert mx == pytest.approx(kip_in(Mx), abs=200)
    assert my == pytest.approx(kip_in(My), abs=200)
    x0, x1, y0, y1 = d.region
    assert C == 0 or (x0 <= cx <= x1 and y0 <= cy <= y1)


def test_no_load():
    d = stud_tension(b2a(), Attachment(inch(3), inch(3)), ksi(4), 0.0, 0.0)
    assert d.total == d.compression == 0.0


def test_shear_and_torsion():
    """V = 40 kips, 1 in. off, on 2 x 2 studs at 6 in.: V/4 and T r/J with J = 72 in²."""
    studs = stud_grid(2, 2, inch(6), inch(6))
    f = [(kips(a), kips(b)) for a, b in stud_shear(studs, kip(40), inch(1))]
    t = 40 * 3 / 72
    assert f == [pytest.approx(v) for v in ((-t, -10 + t), (-t, -10 - t), (t, -10 + t),
                                            (t, -10 - t))]


def test_bad_input():
    with pytest.raises(ValueError, match="outside the embedded plate"):
        plate(4, 4, 0.5, headed_stud(inch(0.5), inch(4)), stud_grid(2, 2, inch(6), inch(6)))
    with pytest.raises(ValueError, match="at least two"):
        plate(4, 4, 0.5, headed_stud(inch(0.5), inch(4)), stud_grid(1, 1, 0, 0))
    with pytest.raises(ValueError, match="no standard"):
        headed_stud(inch(0.6), inch(4))
