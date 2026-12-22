# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``hss_splice`` section of a project file and its conversion to the engine.

Splice of two round, rectangular or square HSS; see
:mod:`openconex.connections.splice.hss`. The tubes are AISC catalog labels.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from openconex.connections.splice.hss import (
    BlindBolt,
    ButtPlateJoint,
    FlangeJoint,
    GrooveJoint,
    HSSForces,
    HSSSplice,
    HSSSpliceKind,
    SidePlateJoint,
    SidePlates,
    SplicePlate,
    SpliceStiffeners,
    ThroughPlateJoint,
    TubeWeld,
)
from openconex.core.loads import Forces
from openconex.core.model import BoltSpec, HSSKind, HSSShape
from openconex.core.shapes import aisc_shapes
from openconex.io.shear_project import BoltInput
from openconex.kernel.bolts import SlipClass
from openconex.units import Kind

if TYPE_CHECKING:
    from openconex.io.project import Project

__all__ = ["HSSSpliceInput", "catalog_tube", "hss_forces", "hss_splice_model",
           "tube_grade"]

Quantity = str | float

KIND_BLOCK = {HSSSpliceKind.ROUND_FLANGE: "flange", HSSSpliceKind.FLANGE_TWO_SIDES: "flange",
              HSSSpliceKind.FLANGE_FOUR_SIDES: "flange", HSSSpliceKind.GROOVE: "groove",
              HSSSpliceKind.BUTT_PLATE: "butt", HSSSpliceKind.THROUGH_PLATE: "through",
              HSSSpliceKind.SIDE_PLATES: "side"}
"""Block of the project that each configuration takes."""


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class HSSStiffenersInput(_Input):
    """Stiffeners (ribs) welded to each tube and to its plate (Design Guide 39)."""

    thickness: Quantity
    plate_weld: Quantity | None = None
    """Fillet on each side to the plate; omitted: CJP."""
    member_weld: Quantity | None = None
    """Fillet on each side to the tube; omitted: CJP."""
    height: Quantity | None = None
    """From the tube face; omitted: up to the plate edge."""
    length: Quantity | None = None
    """Along the tube; omitted: height/tan 30°."""
    between: bool = True
    walls: bool = False
    every: int = Field(default=1, ge=1)
    count: int = Field(default=0, ge=0)


class HSSFlangeInput(_Input):
    """Bolted end plates (round_flange, flange_two_sides, flange_four_sides)."""

    bolt: BoltInput = Field(default_factory=BoltInput)
    b: Quantity
    """Outer face of ``tube_a`` to the bolt line."""
    width: Quantity
    """Plate width along y (diameter of a round plate)."""
    depth: Quantity | None = None
    """Rectangular plates: along z."""
    thickness: Quantity
    thickness_b: Quantity | None = None
    """Plate of ``tube_b``; omitted: ``thickness``."""
    weld: Quantity
    """Fillet weld all around ``tube_a``."""
    weld_b: Quantity | None = None
    count: int = Field(default=0, ge=0)
    """Round: bolts on the circle."""
    rows_y: int = Field(default=0, ge=0)
    """Bolts on each of the two lines z = ±(H/2 + b)."""
    rows_z: int = Field(default=0, ge=0)
    """Bolts on each of the two lines y = ±(B/2 + b)."""
    pitch_y: Quantity | None = None
    pitch_z: Quantity | None = None
    slip_critical: bool = False
    slip_class: SlipClass = SlipClass.A
    stiffeners: HSSStiffenersInput | None = None


class HSSGrooveInput(_Input):
    weld: Literal["cjp", "pjp"] = "cjp"
    throat: Quantity | None = None
    """PJP: effective throat."""
    transition: bool = True
    """Thickness difference over 1/8 in. tapered (AWS D1.1)."""


class HSSButtInput(_Input):
    thickness: Quantity
    width: Quantity
    """Along y (diameter if round)."""
    depth: Quantity | None = None
    weld: Quantity
    weld_b: Quantity | None = None
    stiffeners: HSSStiffenersInput | None = None


class HSSThroughInput(_Input):
    thickness: Quantity
    width: Quantity
    weld: Quantity
    """Fillet size of the four weld lines of each plate on each tube."""
    weld_length: Quantity
    gap: Quantity
    """Free length between the tube ends."""
    cross_width: Quantity | None = None
    """Second plate along z (cross)."""
    slot_clearance: Quantity = "1/16 in"


class HSSSidePlatesInput(_Input):
    thickness: Quantity
    width: Quantity
    rows: int = Field(ge=2)
    spacing: Quantity
    lev_member: Quantity
    lev_plate: Quantity
    lines: int = Field(default=2, ge=1)
    gage: Quantity | None = None


class HSSBlindBoltInput(_Input):
    shear: Quantity
    """Manufacturer's nominal shear strength per bolt and shear plane."""
    hole: Quantity
    name: str = ""
    phi: float = Field(default=0.75, gt=0, le=1)
    omega: float = Field(default=2.0, ge=1)
    min_spacing: Quantity | None = None
    min_edge: Quantity | None = None


class HSSSideInput(_Input):
    bolt: BoltInput = Field(default_factory=BoltInput)
    gap: Quantity = 0.0
    plates_z: HSSSidePlatesInput | None = None
    """Plates on the faces ±z (across the width B)."""
    plates_y: HSSSidePlatesInput | None = None
    """Plates on the faces ±y (across the depth H)."""
    blind: HSSBlindBoltInput | None = None


class HSSSpliceInput(_Input):
    kind: HSSSpliceKind
    tube_a: str
    """AISC label of the lower (column) or left (beam) tube."""
    tube_b: str | None = None
    """Omitted: the same as ``tube_a``."""
    tube_grade: str | None = None
    """Omitted: ASTM A500 Gr. C (round or rectangular)."""
    grade: str = "ASTM A572 Gr. 50"
    """Plates and stiffeners."""
    electrode: str = "E70XX"
    flange: HSSFlangeInput | None = None
    groove: HSSGrooveInput | None = None
    butt: HSSButtInput | None = None
    through: HSSThroughInput | None = None
    side: HSSSideInput | None = None
    finished_ends: bool = True
    deformation_considered: bool = True

    def missing(self) -> list[str]:
        block = KIND_BLOCK[self.kind]
        out = [] if getattr(self, block) is not None else [block]
        extra = [name for name in set(KIND_BLOCK.values()) - {block}
                 if getattr(self, name) is not None]
        if extra:
            out.append(f"no {', '.join(sorted(extra))}")
        f = self.flange
        if f is not None and self.kind is HSSSpliceKind.FLANGE_FOUR_SIDES:
            out += [n for n in ("pitch_y", "pitch_z") if getattr(f, n) is None]
        if f is not None and self.kind is HSSSpliceKind.FLANGE_TWO_SIDES:
            if f.rows_y > 1 and f.pitch_y is None:
                out.append("pitch_y")
            if f.rows_z > 1 and f.pitch_z is None:
                out.append("pitch_z")
        if self.groove is not None and self.groove.weld == "pjp" and \
                self.groove.throat is None:
            out.append("groove.throat")
        return out


def catalog_tube(label: str) -> HSSKind:
    """Kind of an AISC HSS label; ``ValueError`` if it is not an HSS."""
    section = aisc_shapes().get(label)
    if section.type != "HSS":
        raise ValueError(f"{label}: not an HSS")
    return HSSKind.ROUND if section.properties.get("OD") else HSSKind.RECTANGULAR


def tube_grade(sp: HSSSpliceInput) -> str:
    """Steel of the tubes."""
    if sp.tube_grade:
        return sp.tube_grade
    shape = "round" if catalog_tube(sp.tube_a) is HSSKind.ROUND else "rectangular"
    return f"ASTM A500 Gr. C ({shape})"


def hss_splice_model(project: Project) -> HSSSplice:
    """Engine model of the project's HSS splice."""
    sp = project.require_hss_splice()
    library = project.material_library()
    steel = library[sp.grade]
    FEXX = project.electrode_library()[sp.electrode].FEXX
    bolts = project.bolt_library()
    L, T = Kind.LENGTH, Kind.THICKNESS
    grade = tube_grade(sp)

    def q(value: Quantity | None, kind: Kind = L, default: float = 0.0) -> float:
        return default if value is None else project.quantity(value, kind)

    def tube(label: str) -> HSSShape:
        shape = aisc_shapes().get(label).to_column(grade, materials=library)
        assert isinstance(shape, HSSShape)
        return shape

    def plate(t: Quantity) -> SplicePlate:
        return SplicePlate(q(t, T), steel.Fy, steel.Fu)

    def bolt(data: BoltInput) -> BoltSpec:
        return BoltSpec(diameter=q(data.diameter), grade=data.grade, threads=data.threads,
                        hole=data.hole, bolts=bolts)

    def ribs(st: HSSStiffenersInput | None) -> SpliceStiffeners | None:
        if st is None:
            return None
        return SpliceStiffeners(
            thickness=q(st.thickness, T), Fy=steel.Fy, FEXX=FEXX,
            plate_weld=q(st.plate_weld, T), member_weld=q(st.member_weld, T),
            height=q(st.height), length=q(st.length), between=st.between, walls=st.walls,
            every=st.every, count=st.count)

    flange = groove = butt = through = side = None
    if (f := sp.flange) is not None:
        flange = FlangeJoint(
            bolt=bolt(f.bolt), b=q(f.b), width=q(f.width), depth=q(f.depth),
            plate_a=plate(f.thickness), plate_b=plate(f.thickness_b or f.thickness),
            weld_a=TubeWeld(q(f.weld, T), FEXX),
            weld_b=TubeWeld(q(f.weld_b or f.weld, T), FEXX), count=f.count,
            rows_y=f.rows_y, rows_z=f.rows_z, pitch_y=q(f.pitch_y), pitch_z=q(f.pitch_z),
            slip_critical=f.slip_critical, slip_class=f.slip_class,
            stiffeners=ribs(f.stiffeners))
    if (g := sp.groove) is not None:
        groove = GrooveJoint(weld=g.weld, throat=q(g.throat, T), FEXX=FEXX,
                             transition=g.transition)
    if (b := sp.butt) is not None:
        butt = ButtPlateJoint(plate=plate(b.thickness), width=q(b.width),
                              weld_a=TubeWeld(q(b.weld, T), FEXX),
                              weld_b=TubeWeld(q(b.weld_b or b.weld, T), FEXX),
                              depth=q(b.depth), stiffeners=ribs(b.stiffeners))
    if (t := sp.through) is not None:
        through = ThroughPlateJoint(plate=plate(t.thickness), width=q(t.width),
                                    weld_size=q(t.weld, T), FEXX=FEXX,
                                    weld_length=q(t.weld_length), gap=q(t.gap),
                                    cross_width=q(t.cross_width),
                                    slot_clearance=q(t.slot_clearance))
    if (s := sp.side) is not None:
        def pair(p: HSSSidePlatesInput | None) -> SidePlates | None:
            if p is None:
                return None
            return SidePlates(plate=plate(p.thickness), width=q(p.width), rows=p.rows,
                              spacing=q(p.spacing), lev_member=q(p.lev_member),
                              lev_plate=q(p.lev_plate), lines=p.lines, gage=q(p.gage))

        blind = None
        if (bb := s.blind) is not None:
            blind = BlindBolt(shear=q(bb.shear, Kind.FORCE), hole=q(bb.hole), name=bb.name,
                              phi=bb.phi, omega=bb.omega, min_spacing=q(bb.min_spacing),
                              min_edge=q(bb.min_edge))
        side = SidePlateJoint(bolt=bolt(s.bolt), gap=q(s.gap), plates_z=pair(s.plates_z),
                              plates_y=pair(s.plates_y), blind=blind)
    return HSSSplice(kind=sp.kind, tube_a=tube(sp.tube_a), tube_b=tube(sp.tube_b or sp.tube_a),
                     flange=flange, groove=groove, butt=butt, through=through, side=side,
                     finished_ends=sp.finished_ends,
                     deformation_considered=sp.deformation_considered)


def hss_forces(f: Forces) -> HSSForces:
    """Forces of a combination in the axes of the HSS splice.

    ``P`` positive in compression (``N = -P``); ``V`` and ``M`` in the plane of the
    depth H (V_z, M_y), ``V_weak`` and ``M_weak`` in the plane of the width B (V_y,
    M_z) and ``T`` the torsion.
    """
    return HSSForces(N=-f.P, Vz=f.V2, My=f.M3, Vy=f.V3, Mz=f.M2, T=f.T)
