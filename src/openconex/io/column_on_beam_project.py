# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``column_on_beam`` section of a project file and its conversion to the engine.

Column (W or HSS) supported on the top flange of a W beam
(:mod:`openconex.connections.column_on_beam.support`, configurations A-1 to A-4) or on
the top face of a rectangular HSS beam
(:mod:`openconex.connections.column_on_beam.hss_beam`, B-1). The beam type follows the
catalog label of ``beam``.

The load cases give the column end forces at the top of the plate (or at the face of
the beam when the column is welded directly), in beam axes: ``P`` (compression
positive), ``V`` along the beam, ``V_weak`` across it, ``M`` in the plane of the beam
(about y), ``M_weak`` about the beam axis and ``T`` (torsion about the column axis).
The beam moment and axial force at the column come in ``beam_forces`` and, with a
column below (A-4), its end forces in ``lower_forces``, by case; both are combined
with the factors of each combination.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from openconex.connections.column_on_beam.hss_beam import (
    CapPlate,
    ColumnOnHSSBeam,
    HSSBeamSide,
)
from openconex.connections.column_on_beam.support import (
    BasePlate,
    BeamForces,
    BeamSide,
    BearingStiffeners,
    BoltGrid,
    ColumnBaseForces,
    ColumnOnBeam,
    ColumnSection,
    ColumnWeld,
)
from openconex.core.loads import LoadCombination
from openconex.core.model import BoltSpec, HSSKind, HSSShape
from openconex.core.shapes import aisc_shapes
from openconex.io.shear_project import BoltInput
from openconex.units import Kind

if TYPE_CHECKING:
    from openconex.io.project import Project

__all__ = ["ColumnOnBeamInput", "beam_kind", "column_on_beam_model", "combined_forces"]

Quantity = str | float


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ColumnWeldInput(_Input):
    kind: Literal["fillet", "cjp"] = "fillet"
    size: Quantity | None = None
    """Fillet leg; not used with CJP."""


class PlateInput(_Input):
    """Base plate (W beam, bolted) or cap plate (HSS beam, welded to the tube)."""

    length: Quantity
    """Along the beam."""
    width: Quantity
    """Across the beam."""
    thickness: Quantity
    weld: Quantity | None = None
    """HSS beam: fillet of the plate to the tube."""


class BoltGridInput(_Input):
    bolt: BoltInput = Field(default_factory=BoltInput)
    rows: int = Field(default=2, ge=1)
    """Along the beam."""
    columns: int = Field(default=2, ge=2)
    """Across the beam."""
    pitch: Quantity
    gage: Quantity
    slip_critical: bool = False


class StiffenersInput(_Input):
    """Bearing stiffeners on both sides of the beam web (A-2, A-4)."""

    thickness: Quantity
    width: Quantity
    """Width of each stiffener from the web face."""
    pairs: Literal[1, 2] = 2
    clip: Quantity = 0.0
    weld: Quantity | None = None
    """Fillet to the web on both faces; omitted: not checked."""
    full_depth: bool = True


class BeamForceInput(_Input):
    """Beam forces at the column in one load case."""

    case: str
    M: Quantity = 0.0
    """Strong-axis moment (C_r of §J10.4; Q_f of an HSS beam)."""
    N: Quantity = 0.0
    """Axial force, tension positive (HSS beam, Q_f)."""


class LowerForceInput(_Input):
    """End forces of the column below (A-4) at its top in one load case, beam axes."""

    case: str
    P: Quantity = 0.0
    """Axial, compression positive."""
    V: Quantity = 0.0
    V_weak: Quantity = 0.0
    M: Quantity = 0.0
    M_weak: Quantity = 0.0
    T: Quantity = 0.0


class ColumnOnBeamInput(_Input):
    beam: str
    """AISC label of the beam: W, or rectangular or square HSS."""
    beam_grade: str | None = None
    """Omitted: ASTM A992 for W, ASTM A500 Gr. C (rectangular) for HSS."""
    column: str
    """AISC label of the column: W or HSS (rectangular, square or round)."""
    column_grade: str | None = None
    """Omitted: ASTM A992 for W, ASTM A500 Gr. C for HSS."""
    web_along_beam: bool = True
    """The depth d of the column runs along the beam; False turns it 90°."""
    eccentricity: Quantity = 0.0
    """Offset of the column axis from the beam web, across the beam (W beam)."""
    milled: bool = False
    """Column end finished to bear (§J1.4): compression by contact."""
    grade: str = "ASTM A572 Gr. 50"
    """Plates and stiffeners."""
    electrode: str = "E70XX"
    weld: ColumnWeldInput = Field(default_factory=ColumnWeldInput)
    plate: PlateInput | None = None
    bolts: BoltGridInput | None = None
    stiffeners: StiffenersInput | None = None
    through: bool = False
    """A-4: a column below the beam with the same plate, bolts and weld."""
    lower_column: str | None = None
    """Column below (A-4); omitted: same as ``column``."""
    end_distance: Quantity | None = None
    """Column axis to the end of the beam; omitted: in the span."""
    flanges_braced_at_load: bool = False
    """Relative lateral movement of the beam flanges restrained at the column (§J10.4)."""
    unbraced_length: Quantity | None = None
    """l of §J10.4."""
    loaded_flange_restrained: bool = True
    torsion_span: Quantity | None = None
    """Distance between the torsional restraints of the beam on both sides."""
    torsion_position: Quantity | None = None
    """From one torsional restraint to the column; omitted: mid-span."""
    beam_forces: list[BeamForceInput] = Field(default_factory=list)
    lower_forces: list[LowerForceInput] = Field(default_factory=list)
    deformation_considered: bool = True

    def problems(self, hss_beam: bool) -> list[str]:
        """What the block lacks or has in excess for its beam type."""
        out: list[str] = []
        if self.weld.kind == "fillet" and self.weld.size is None:
            out.append("weld.size")
        if hss_beam:
            extra = [n for n in ("bolts", "stiffeners", "lower_column", "unbraced_length",
                                 "torsion_span", "torsion_position") if getattr(self, n)]
            if self.through:
                extra.append("through")
            if extra:
                out.append(f"no {', '.join(extra)} on an HSS beam")
            if self.plate is not None and self.plate.weld is None:
                out.append("plate.weld")
        else:
            if (self.plate is None) != (self.bolts is None):
                out.append("plate and bolts together (or neither)")
            if self.through and self.plate is None:
                out.append("plate and bolts for a column below (through)")
            if self.lower_column is not None and not self.through:
                out.append("through for lower_column")
            if not (self.through or self.flanges_braced_at_load) and \
                    self.unbraced_length is None:
                out.append("unbraced_length (§J10.4) or flanges_braced_at_load")
        return out


def beam_kind(label: str) -> Literal["w", "hss"]:
    """``w`` for a W beam, ``hss`` for a rectangular or square HSS beam."""
    section = aisc_shapes().get(label)
    if section.type == "W":
        return "w"
    if section.type == "HSS" and not section.properties.get("OD"):
        return "hss"
    raise ValueError(f"{label}: the beam must be a W shape or a rectangular HSS")


def _member_grade(label: str, grade: str | None) -> str:
    if grade:
        return grade
    section = aisc_shapes().get(label)
    if section.type == "HSS":
        return "ASTM A500 Gr. C (round)" if section.properties.get("OD") else \
            "ASTM A500 Gr. C (rectangular)"
    return "ASTM A992"


def beam_grade(sp: ColumnOnBeamInput) -> str:
    return _member_grade(sp.beam, sp.beam_grade)


def column_grade(sp: ColumnOnBeamInput, label: str | None = None) -> str:
    return _member_grade(label or sp.column, sp.column_grade if label is None or
                         label == sp.column else None)


def column_section_kind(label: str) -> None:
    """Raise if ``label`` is not a W or HSS column."""
    section = aisc_shapes().get(label)
    if section.type not in ("W", "HSS"):
        raise ValueError(f"{label}: the column must be a W shape or an HSS")


def column_on_beam_model(project: Project) -> ColumnOnBeam | ColumnOnHSSBeam:
    """Engine model of the project's column on a beam."""
    sp = project.column_on_beam
    assert sp is not None
    library = project.material_library()
    steel = library[sp.grade]
    FEXX = project.electrode_library()[sp.electrode].FEXX
    L, T = Kind.LENGTH, Kind.THICKNESS

    def q(value: Quantity | None, kind: Kind = L) -> float:
        return 0.0 if value is None else project.quantity(value, kind)

    def opt(value: Quantity | None) -> float | None:
        return None if value is None else project.quantity(value, L)

    def column(label: str) -> ColumnSection:
        grade = column_grade(sp, label)
        return ColumnSection(aisc_shapes().get(label).to_column(grade, materials=library),
                             sp.web_along_beam)

    weld = ColumnWeld(sp.weld.kind, q(sp.weld.size, T), FEXX)
    beam_section = aisc_shapes().get(sp.beam)
    grade_b = beam_grade(sp)
    if beam_kind(sp.beam) == "hss":
        tube = beam_section.to_column(grade_b, materials=library)
        assert isinstance(tube, HSSShape) and tube.kind is not HSSKind.ROUND
        cap = None
        if sp.plate is not None:
            cap = CapPlate(q(sp.plate.length), q(sp.plate.width), q(sp.plate.thickness, T),
                           steel.Fy, steel.Fu, q(sp.plate.weld, T), FEXX)
        return ColumnOnHSSBeam(column(sp.column), HSSBeamSide(tube, opt(sp.end_distance)),
                               weld, cap, milled=sp.milled)
    beam = BeamSide(beam_section.to_ishape(grade_b, materials=library),
                    end_distance=opt(sp.end_distance),
                    flanges_braced_at_load=sp.flanges_braced_at_load,
                    unbraced_length=opt(sp.unbraced_length),
                    loaded_flange_restrained=sp.loaded_flange_restrained,
                    torsion_span=opt(sp.torsion_span),
                    torsion_position=opt(sp.torsion_position))
    plate = grid = stiffeners = None
    if sp.plate is not None:
        plate = BasePlate(q(sp.plate.length), q(sp.plate.width), q(sp.plate.thickness, T),
                          steel.Fy, steel.Fu)
    if sp.bolts is not None:
        b = sp.bolts
        bolt = BoltSpec(diameter=q(b.bolt.diameter), grade=b.bolt.grade,
                        threads=b.bolt.threads, hole=b.bolt.hole,
                        bolts=project.bolt_library())
        pretension = 0.0
        if b.slip_critical:
            from openconex.connections.splice.angle import _pretension
            pretension = _pretension(bolt)
        grid = BoltGrid(bolt, b.rows, b.columns, q(b.pitch), q(b.gage), b.slip_critical,
                        pretension)
    if sp.stiffeners is not None:
        st = sp.stiffeners
        stiffeners = BearingStiffeners(q(st.thickness, T), q(st.width), steel.Fy, st.pairs,
                                       q(st.clip), q(st.weld, T), FEXX, st.full_depth)
    lower = column(sp.lower_column) if sp.through and sp.lower_column else None
    return ColumnOnBeam(column(sp.column), beam, weld, plate, grid, stiffeners,
                        through=sp.through, lower_column=lower,
                        eccentricity=q(sp.eccentricity), milled=sp.milled,
                        deformation_considered=sp.deformation_considered)


def _base_forces(P: float, V: float, V_weak: float, M: float, M_weak: float, T: float
                 ) -> ColumnBaseForces:
    return ColumnBaseForces(N=-P, Vx=V, Vy=V_weak, Mx=M_weak, My=M, T=T)


def combined_forces(project: Project, combo: LoadCombination
                    ) -> tuple[ColumnBaseForces, BeamForces, ColumnBaseForces | None]:
    """Factored column forces, beam forces and forces of the column below (A-4; None
    when no case gives them) of one combination."""
    from openconex.core.loads import combine
    sp = project.column_on_beam
    assert sp is not None
    F, M = Kind.FORCE, Kind.MOMENT
    f = combine(combo, project.case_forces())
    column = _base_forces(f.P, f.V2, f.V3, f.M3, f.M2, f.T)
    beam_M = beam_N = 0.0
    for b in sp.beam_forces:
        factor = combo.factors.get(b.case, 0.0)
        beam_M += factor * project.quantity(b.M, M)
        beam_N += factor * project.quantity(b.N, F)
    lower = None
    if sp.lower_forces:
        acc = [0.0] * 6
        for low in sp.lower_forces:
            factor = combo.factors.get(low.case, 0.0)
            for i, (key, kind) in enumerate((("P", F), ("V", F), ("V_weak", F), ("M", M),
                                             ("M_weak", M), ("T", M))):
                acc[i] += factor * project.quantity(getattr(low, key), kind)
        lower = _base_forces(*acc)
    return column, BeamForces(M=beam_M, N=beam_N), lower
