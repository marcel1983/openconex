# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``truss_support`` section of a project file and its conversion to the engine.

Truss support on a column through two bolted plates; see
:mod:`openconex.connections.truss.support`. The column is an AISC catalog
rectangular or square HSS (column plate welded to its face, stiffeners between
the bolt rows) or a W shape (the truss plate is bolted to its flange).

The load cases of the project give the column force at the joint (``P``,
compression positive, and ``M``); the forces of each member end come in
``member_forces``, by case and member, and are combined with the same factors.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from openconex.connections.truss.support import (
    BoltLayout,
    ColumnForces,
    ColumnSide,
    EndForces,
    MemberEnd,
    Panel,
    Plate,
    Stiffener,
    TrussSupport,
    WColumnSide,
)
from openconex.core.loads import LoadCombination
from openconex.core.model import BoltSpec, HSSShape, IShape
from openconex.core.shapes import aisc_shapes
from openconex.io.shear_project import BoltInput
from openconex.units import Kind

if TYPE_CHECKING:
    from openconex.io.project import Project

__all__ = ["TrussSupportInput", "column_kind", "combined_member_forces", "truss_model"]

Quantity = str | float


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class TrussPlateInput(_Input):
    width: Quantity
    """Across the plates (y)."""
    thickness: Quantity
    top: Quantity
    """Bolt-group centroid up to the top edge."""
    bottom: Quantity
    """Bolt-group centroid down to the bottom edge."""


class TrussStiffenerInput(_Input):
    """Stiffeners between the bolt rows, welded to the column plate and the HSS
    sidewalls."""

    thickness: Quantity
    plate_leg: Quantity
    """Weld length on the column plate."""
    wall_leg: Quantity
    """Weld length on the HSS sidewall."""
    weld: Quantity


class TrussMemberInput(_Input):
    """A truss member welded to the truss plate."""

    name: str = Field(min_length=1)
    role: Literal["top_chord", "bottom_chord", "diagonal", "vertical"]
    angle: float = Field(ge=-90, le=90)
    """θ in degrees from the horizontal, positive upward, pointing into the truss."""
    z: Quantity
    """Height of the work point above the bolt-group centroid (negative below)."""
    x: Quantity = 0.0
    """Distance of the work point from the bolt plane."""
    section: str | None = None
    """AISC label (``2L4X4X3/8``, ``HSS6X6X1/4``); gives the area."""
    area: Quantity | None = None
    """Gross area; omitted: that of ``section``."""
    grade: str = "ASTM A36"
    weld: Quantity
    """Fillet size of the end welds."""
    weld_length: Quantity
    """Total length of the end welds."""
    weld_modulus: Quantity
    """Section modulus of the weld lines per unit throat, for M (length²)."""
    U: float = Field(default=1.0, gt=0, le=1)
    """Shear lag factor at the end (Table D3.1)."""


class MemberForceInput(_Input):
    """Forces one member end applies to the joint in one load case (member axes)."""

    case: str
    member: str
    N: Quantity = 0.0
    """Axial, positive in tension."""
    V: Quantity = 0.0
    """Shear in the truss plane."""
    V_out: Quantity = 0.0
    """Shear out of the truss plane."""
    T: Quantity = 0.0
    """Torsion."""
    M: Quantity = 0.0
    """In-plane bending."""
    M_out: Quantity = 0.0
    """Out-of-plane bending."""


class TrussSupportInput(_Input):
    column: str
    """AISC label of the column: rectangular or square HSS, or W."""
    column_grade: str | None = None
    """Omitted: ASTM A500 Gr. C (rectangular) for HSS, ASTM A992 for W."""
    near_end: bool = False
    """W column: it ends at the joint, within d of the bolts."""
    grade: str = "ASTM A572 Gr. 50"
    """Plates and stiffeners."""
    electrode: str = "E70XX"
    bolt: BoltInput = Field(default_factory=BoltInput)
    rows: int = Field(ge=2)
    columns: int = Field(default=2, ge=1)
    pitch: Quantity
    gage: Quantity
    slip_critical: bool = False
    column_plate: TrussPlateInput | None = None
    """HSS column: plate welded to the column face."""
    truss_plate: TrussPlateInput
    column_c: Quantity | None = None
    """HSS column: bolt centreline to the HSS sidewall (yield-line panel). W column:
    bolt to the face of the web (Part 9 T-stub); omitted: gage/2 − tw/2."""
    truss_c: Quantity
    """Bolt centreline to the support line on the truss plate (member leg weld)."""
    stiffener: TrussStiffenerInput | None = None
    corner_weld_length: Quantity | None = None
    """HSS column: length of each flare-bevel weld of the column plate to the corners."""
    process: Literal["SMAW", "FCAW", "GMAW", "SAW"] = "SMAW"
    members: list[TrussMemberInput] = Field(min_length=1)
    member_forces: list[MemberForceInput] = Field(default_factory=list)
    deformation_considered: bool = True

    def missing(self, hss: bool) -> list[str]:
        out: list[str] = []
        if hss:
            out += [n for n in ("column_plate", "column_c", "corner_weld_length")
                    if getattr(self, n) is None]
        elif self.column_plate is not None or self.stiffener is not None:
            out.append("no column_plate or stiffener on a W column")
        out += [f"members[{m.name}].area or section" for m in self.members
                if m.area is None and m.section is None]
        return out


def column_kind(label: str) -> Literal["hss", "w"]:
    """``hss`` for a rectangular or square HSS, ``w`` for a W shape."""
    section = aisc_shapes().get(label)
    if section.type == "HSS" and not section.properties.get("OD"):
        return "hss"
    if section.type == "W":
        return "w"
    raise ValueError(f"{label}: the column must be a rectangular HSS or a W shape")


def column_grade(sp: TrussSupportInput) -> str:
    if sp.column_grade:
        return sp.column_grade
    return "ASTM A500 Gr. C (rectangular)" if column_kind(sp.column) == "hss" \
        else "ASTM A992"


def truss_model(project: Project) -> TrussSupport:
    """Engine model of the project's truss support."""
    sp = project.require_truss_support()
    library = project.material_library()
    steel = library[sp.grade]
    FEXX = project.electrode_library()[sp.electrode].FEXX
    L, T, A = Kind.LENGTH, Kind.THICKNESS, Kind.AREA

    def q(value: Quantity | None, kind: Kind = L, default: float = 0.0) -> float:
        return default if value is None else project.quantity(value, kind)

    bolt = BoltSpec(diameter=q(sp.bolt.diameter), grade=sp.bolt.grade,
                    threads=sp.bolt.threads, hole=sp.bolt.hole, bolts=project.bolt_library())
    pretension = 0.0
    if sp.slip_critical:
        from openconex.connections.splice.angle import _pretension
        pretension = _pretension(bolt)
    layout = BoltLayout(bolt, rows=sp.rows, columns=sp.columns, pitch=q(sp.pitch),
                        gage=q(sp.gage), slip_critical=sp.slip_critical,
                        pretension=pretension)

    def plate(p: TrussPlateInput) -> Plate:
        return Plate(q(p.width), q(p.thickness, T), steel.Fy, steel.Fu, top=q(p.top),
                     bottom=q(p.bottom))

    grade = column_grade(sp)
    section = aisc_shapes().get(sp.column)
    column: ColumnSide | WColumnSide
    stiffener = None
    if column_kind(sp.column) == "hss":
        tube = section.to_column(grade, materials=library)
        assert isinstance(tube, HSSShape)
        st = sp.stiffener
        if st is not None:
            stiffener = Stiffener(thickness=q(st.thickness, T), plate_leg=q(st.plate_leg),
                                  wall_leg=q(st.wall_leg), weld_size=q(st.weld, T),
                                  Fy=steel.Fy, FEXX=FEXX)
        column = ColumnSide(B=tube.bf, H=tube.d, t=tube.t, Fy=library[grade].Fy,
                            stiffener=stiffener,
                            corner_weld_length=q(sp.corner_weld_length), FEXX=FEXX,
                            process=sp.process)
        assert sp.column_plate is not None
        column_plate = plate(sp.column_plate)
    else:
        shape: IShape = section.to_ishape(grade, materials=library)
        column = WColumnSide(shape, near_end=sp.near_end)
        column_plate = plate(sp.truss_plate)          # not used: the flange takes its place
    spacing = (q(sp.pitch) - stiffener.thickness) if stiffener is not None else None
    members = []
    for m in sp.members:
        mat = library[m.grade]
        area = q(m.area, A) if m.area is not None else aisc_shapes().get(m.section or "")["A"]
        members.append(MemberEnd(m.name, m.role, m.angle, q(m.z), area, mat.Fy, mat.Fu,
                                 q(m.weld, T), q(m.weld_length), q(m.weld_modulus, A),
                                 FEXX=FEXX, x=q(m.x), U=m.U))
    if sp.column_c is not None:
        column_c = q(sp.column_c)
    else:                                          # W column: bolt to the face of the web
        column_c = q(sp.gage) / 2 - (column.shape.tw / 2 if isinstance(column, WColumnSide)
                                     else 0.0)
    return TrussSupport(tuple(members), layout, column_plate, plate(sp.truss_plate),
                        Panel(column_c, spacing), Panel(q(sp.truss_c)),
                        column, deformation_considered=sp.deformation_considered)


def case_member_forces(project: Project) -> dict[str, dict[str, EndForces]]:
    """Member end forces of each load case, by case and member."""
    sp = project.require_truss_support()
    F, M = Kind.FORCE, Kind.MOMENT
    out: dict[str, dict[str, EndForces]] = {c.name: {} for c in project.cases}
    for f in sp.member_forces:
        out[f.case][f.member] = EndForces(
            N=project.quantity(f.N, F), Vz=project.quantity(f.V, F),
            Vy=project.quantity(f.V_out, F), Mx=project.quantity(f.T, M),
            My=project.quantity(f.M, M), Mz=project.quantity(f.M_out, M))
    return out


def combined_member_forces(project: Project, combo: LoadCombination
                           ) -> tuple[dict[str, EndForces], ColumnForces]:
    """Factored member end forces and column forces of one combination."""
    from openconex.core.loads import combine
    by_case = case_member_forces(project)
    totals: dict[str, list[float]] = {}
    for case, factor in combo.factors.items():
        for name, f in by_case[case].items():
            acc = totals.setdefault(name, [0.0] * 6)
            for i, v in enumerate((f.N, f.Vy, f.Vz, f.Mx, f.My, f.Mz)):
                acc[i] += factor * v
    members = {name: EndForces(*v) for name, v in totals.items()}
    col = combine(combo, project.case_forces())
    return members, ColumnForces(P=-col.P, M=col.M3)

