# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Shapes by their own sizes: labels, properties against the catalog and use in a project."""

import pytest

from openconex.core.model import HSSKind, HSSShape
from openconex.core.own_shapes import OWN, own_label, own_properties, own_sizes
from openconex.core.shapes import ShapeDatabaseError, aisc_shapes


@pytest.mark.parametrize("label, key, sizes", [
    ("PL600X200X20X12", "I", (600, 200, 20, 12)),
    ("pl 24 x 8 x 3/4 x 1/2 in", "I", (609.6, 203.2, 19.05, 12.7)),
    ("PI600×200×16×300×25×12", "I2", (600, 200, 16, 300, 25, 12)),
    ("RHS200X100X8", "RHS", (200, 100, 8)), ("SHS150X8mm", "SHS", (150, 8)),
    ("CHS168.3X8", "CHS", (168.3, 8)), ("L100X75X8mm", "L", (100, 75, 8)),
    ("U10X3X1-1/8X1/2in", "U", (254, 76.2, 28.575, 12.7)),
])
def test_labels(label, key, sizes):
    found = own_sizes(label)
    assert found is not None and found[0] == key
    assert found[1] == pytest.approx(sizes)
    again = own_sizes(own_label(key, found[1]))
    assert again is not None and again[0] == key
    assert again[1] == pytest.approx(sizes, abs=0.006)  # two decimals of a millimetre


@pytest.mark.parametrize("label", ["L4X4X1/2", "L100X75X8", "HSS6X6X3/8", "W14X90", "2L4X4X1/2",
                                   "WT6X20", "PL600X200", "", "X", "S12X35"])
def test_not_own(label):
    assert own_sizes(label) is None


@pytest.mark.parametrize("label", ["PL600X200X300X12", "PL600X10X20X12", "RHS200X10X8",
                                   "CHS50X25", "L100X75X80mm", "PL0X200X20X12", "PL40X200X20X12"])
def test_sizes_that_are_not_a_section(label):
    with pytest.raises(ValueError, match="do not make a section"):
        own_sizes(label)
    with pytest.raises(ShapeDatabaseError):
        aisc_shapes().get(label)
    assert label not in aisc_shapes()


@pytest.mark.parametrize("key, name, columns, tolerance", [
    ("I", "W24X76", ("d", "bf", "tf", "tw"), 0.03),
    ("RHS", "HSS8X4X3/8", ("Ht", "B", "tdes"), 0.01),
    ("CHS", "HSS6.625X0.280", ("OD", "tdes"), 0.015), ("L", "L6X4X1/2", ("b", "d", "t"), 0.03),
    ("L", "L6X4X1/2", ("d", "b", "t"), 0.03), ("T", "WT7X34", ("d", "bf", "tf", "tw"), 0.03),
    ("2L", "2L4X3X3/8LLBB", ("d", "b", "t"), 0.03),
])
def test_properties_of_a_catalog_shape(key, name, columns, tolerance):
    """The sizes of a shape of the catalog give its properties, but for its fillets."""
    known = aisc_shapes().get(name).properties
    found = own_properties(key, [known[c] for c in columns])
    for k in ("A", "Ix", "Iy", "Sx", "Sy", "Zx", "Zy", "rx", "ry", "rz", "x", "y", "Cw", "rts",
              "ho", "C", "d", "b", "Ht", "B", "OD"):
        if known.get(k) and k in found:
            assert found[k] == pytest.approx(known[k], rel=tolerance), k


def test_tube_on_its_side():
    tall, flat = own_properties("RHS", (200, 100, 8)), own_properties("RHS", (100, 200, 8))
    assert (tall["Ix"], tall["Zy"]) == pytest.approx((flat["Iy"], flat["Zx"]))
    assert tall["Ix"] > 2 * tall["Iy"]


def test_sections_and_shapes():
    db = aisc_shapes()
    s = db.get("pl600x200x20x12")
    assert (s.label, s.type, s.own) == ("PL600X200X20X12", "W", True)
    assert s["A"] == pytest.approx(2 * 200 * 20 + 560 * 12)
    shape = s.to_ishape("ASTM A572 Gr. 50")
    assert shape.built_up and shape.k_des == 20
    assert not db.get("W14X90").to_ishape().built_up
    tube = db.get("SHS150X8").to_column("ASTM A500 Gr. C (rectangular)")
    assert isinstance(tube, HSSShape) and tube.kind is HSSKind.SQUARE and tube.t == 8
    pipe = db.get("CHS168.3X8").to_column("ASTM A500 Gr. C (round)")
    assert isinstance(pipe, HSSShape) and pipe.kind is HSSKind.ROUND and pipe.d == 168.3
    assert db.get("L75X100X8mm").label == "L100X75X8mm"
    assert "RHS200X100X8" in db and "RHS200X100X8" not in db.labels("HSS")


@pytest.mark.parametrize("key", [k for k, o in OWN.items() if not o.type])
def test_sections_that_the_connections_do_not_take(key):
    label = own_label(key, OWN[key].example)
    with pytest.raises(ShapeDatabaseError, match="not available"):
        aisc_shapes().get(label)
