# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""Uniform Force Method against AISC Design Guide 29 (kips and inches in the examples)."""

import math

import pytest

from openconex.connections.bracing.ufm import uniform_forces

THETA_51 = math.radians(47.2)
"""Examples 5.1 to 5.3: brace at 47.2° from the vertical."""
THETA_55 = math.atan(12 / 9)
"""Examples 5.5 to 5.7."""


def equilibrium(f, theta, eccentricity=0.0):
    """Residuals of the gusset: horizontal, vertical and moment about its corner."""
    sin, cos = math.sin(theta), math.cos(theta)
    brace = f.eb * sin - f.ec * cos - eccentricity
    return (f.Hb + f.Hc - sin, f.Vb + f.Vc - cos,
            brace - f.Vb * f.alpha_bar - f.Mb + f.Hc * f.beta_bar + f.Mc)


def test_example_5_1_general_case():
    f = uniform_forces(THETA_51, 7.0, 10.7, 17.5, 12.0)
    u = f.scaled(840)
    assert u["Vc"] == pytest.approx(302, rel=0.005)
    assert u["Hc"] == pytest.approx(176, rel=0.005)
    assert u["Vb"] == pytest.approx(269, rel=0.005)
    assert u["Hb"] == pytest.approx(440, rel=0.005)
    assert abs(u["Mb"]) < 0.005 * 269 * 17.5  # α = ᾱ in the example, rounded


def test_example_5_2_eccentric_work_point():
    """Special Case 1: work point at the gusset corner, η = 0.384."""
    e = 10.7 * math.sin(THETA_51) - 7.0 * math.cos(THETA_51)
    assert e == pytest.approx(3.09, abs=0.01)
    base = uniform_forces(THETA_51, 7.0, 10.7, 17.5, 12.0).scaled(840)
    f = uniform_forces(THETA_51, 7.0, 10.7, 17.5, 12.0, eccentricity=e, eta=0.384)
    u = f.scaled(840)
    assert u["Hc"] - base["Hc"] == pytest.approx(70.6, rel=0.005)
    assert u["Vc"] - base["Vc"] == pytest.approx(100, rel=0.005)
    assert base["Hb"] - u["Hb"] == pytest.approx(70.6, rel=0.005)
    assert base["Vb"] - u["Vb"] == pytest.approx(100, rel=0.005)
    assert u["M_beam"] == pytest.approx(998, rel=0.005)
    assert u["M_column"] / 2 == pytest.approx(801, rel=0.005)
    assert equilibrium(f, THETA_51, e) == pytest.approx((0, 0, 0), abs=1e-12)


def test_example_5_3_reduced_beam_shear():
    """Special Case 2: 102 of the 269 kips moved to the column edge."""
    u = uniform_forces(THETA_51, 7.0, 10.7, 17.5, 12.0, transfer=102 / 269).scaled(840)
    assert u["Vc"] == pytest.approx(404, rel=0.005)
    assert u["Vb"] == pytest.approx(167, rel=0.005)
    assert u["Mb"] == pytest.approx(1790, rel=0.005)


def test_example_5_5_column_web():
    f = uniform_forces(THETA_55, 0.0, 9.3, 16.2, 9.0)
    assert f.beta == pytest.approx(2.86, abs=0.015)
    u = f.scaled(270)
    assert u["Vb"] == pytest.approx(124, rel=0.005)
    assert u["Vc"] == pytest.approx(38.3, rel=0.01)
    assert u["Hb"] == pytest.approx(216, rel=0.005)
    assert (u["Hc"], u["Mb"], u["Mc"]) == (0.0, 0.0, 0.0)


def test_example_5_6_column_web_eccentric_work_point():
    """η = 1 on a column web: the Manual's Special Case 1, only shear on the edges."""
    u = uniform_forces(THETA_55, 0.0, 9.3, 12.0, 10.0, eccentricity=7.44).scaled(270)
    assert u["Hb"] == pytest.approx(216, rel=0.005)
    assert u["Vc"] == pytest.approx(162, rel=0.005)
    assert abs(u["Vb"]) < 1e-9
    assert u["M_beam"] == pytest.approx(2010, rel=0.005)


def test_example_5_7_column_web_reduced_beam_shear():
    u = uniform_forces(THETA_55, 0.0, 8.85, 16.3, 8.88, transfer=48 / 117).scaled(270)
    assert u["Vb"] == pytest.approx(69.0, rel=0.005)
    assert u["Vc"] == pytest.approx(93.0, rel=0.005)
    assert u["Mb"] == pytest.approx(782, rel=0.005)


def test_minimum_eccentricity_when_both_edges_are_welded():
    """Eq. 13-25: the centroids of Eq. 13-26 and 13-27 against a direct search."""
    tan, ec, eb, a, b = math.tan(THETA_51), 7.0, 10.7, 14.0, 13.0
    f = uniform_forces(THETA_51, ec, eb, a, b, welded_column=True)
    K = eb * tan - ec
    assert f.alpha - f.beta * tan == pytest.approx(K)
    cost = {beta: ((K + beta * tan - a) / a) ** 2 + ((beta - b) / b) ** 2
            for beta in (i / 1000 for i in range(1, 30000))}
    assert f.beta == pytest.approx(min(cost, key=cost.__getitem__), abs=1e-3)


@pytest.mark.parametrize("kwargs", [
    {"beta_bar": 11.0}, {"beta_bar": 11.0, "welded_column": True},
    {"beta_bar": 11.0, "transfer": 0.4},
    {"beta_bar": 11.0, "welded_column": True, "eccentricity": -2.0, "eta": 0.3},
    {"beta_bar": None}, {"beta_bar": None, "eccentricity": 1.5},
])
@pytest.mark.parametrize("ec", [0.0, 7.0])
def test_gusset_is_in_equilibrium(ec, kwargs):
    f = uniform_forces(THETA_51, ec, 10.7, 14.0, **kwargs)
    residual = equilibrium(f, THETA_51, kwargs.get("eccentricity", 0.0))
    assert residual == pytest.approx((0, 0, 0), abs=1e-12)


def test_special_case_3_takes_everything_on_the_beam():
    f = uniform_forces(THETA_55, 0.0, 9.3, 9.3 * math.tan(THETA_55), None)
    assert (f.Hb, f.Vb) == pytest.approx((0.8, 0.6))
    assert f.Mb == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError, match="Special Case 2"):
        uniform_forces(THETA_55, 0.0, 9.3, 12.0, None, transfer=0.5)
