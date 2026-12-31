# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``moment_connection`` section of a project file and its conversion to the engine."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from openconex.connections.moment.end_plate import EXTENDED, EndPlate, EndPlateLayout
from openconex.connections.moment.fr_moment import (
    AccessHole,
    ColumnFace,
    FlangeDetail,
    FlangePlate,
    MomentConnection,
    WebPlate,
)
from openconex.connections.moment.seismic import (
    Prequalified,
    Seismic,
    SeismicSystem,
    expected_ratios,
    nominal_depth,
    section_properties,
)
from openconex.core.model import BoltSpec, IShape, required
from openconex.core.shapes import aisc_shapes
from openconex.io.shear_project import BoltInput
from openconex.units import Kind, to_internal

if TYPE_CHECKING:
    from openconex.io.project import Project, WSectionInput

__all__ = ["AccessHoleInput", "EndPlateInput", "FlangePlateInput", "MomentConnectionInput",
           "SeismicInput",
           "WebPlateInput", "moment_model"]

PREQUALIFIED_DETAIL = {
    Prequalified.RBS: FlangeDetail.WELDED_FLANGE,
    Prequalified.WUF_W: FlangeDetail.WELDED_FLANGE,
    Prequalified.BFP: FlangeDetail.BOLTED_FLANGE_PLATE,
    Prequalified.BUEEP: FlangeDetail.END_PLATE,
    Prequalified.BSEEP: FlangeDetail.END_PLATE,
}
"""Flange detail that each AISC 358 connection uses."""
PREQUALIFIED_LAYOUTS = {
    Prequalified.BUEEP: (EndPlateLayout.EXTENDED_4,),
    Prequalified.BSEEP: (EndPlateLayout.EXTENDED_4_STIFFENED,
                         EndPlateLayout.EXTENDED_8_STIFFENED),
}

Quantity = str | float


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class WebPlateInput(_Input):
    bolt: BoltInput = Field(default_factory=BoltInput)
    rows: int = Field(ge=1)
    spacing: Quantity
    length: Quantity
    thickness: Quantity
    lev: Quantity
    """Plate edge to the bottom bolt."""
    leh: Quantity
    """Bolt line to the plate edge."""
    weld: Quantity
    """Fillet weld on each side of the plate at the column flange."""


class FlangePlateInput(_Input):
    width: Quantity
    thickness: Quantity
    weld_to_column: Quantity | None = None
    """Fillet weld on each side of the plate at the column. Omitted (bolted plates to the
    column flange): CJP groove weld, as AISC 358 bfp needs."""
    unbraced_length: Quantity = 0.0
    """Length for the compression check (bolt spacing, or free length to the welds)."""
    weld_to_beam: Quantity | None = None
    """Welded plates: fillet weld size along the beam flange."""
    weld_length: Quantity | None = None
    """Welded plates: length of each longitudinal weld."""
    transverse_weld: bool = False


class AccessHoleInput(_Input):
    """Weld access hole in the beam web at the CJP flange welds (AISC 360-22 §J1.6)."""

    length: Quantity
    """From the toe of the weld preparation to the end of the hole."""
    height: Quantity
    radius: Quantity = "3/8 in"


class EndPlateInput(_Input):
    """Moment end plate (AISC Design Guide 16); two bolts per row."""

    layout: EndPlateLayout
    bolt: BoltInput = Field(default_factory=BoltInput)
    width: Quantity
    thickness: Quantity
    gage: Quantity
    pf: Quantity
    """First bolt row inside the flanges to the inner face of the tension flange."""
    pb: Quantity | None = None
    """Pitch between the bolt rows inside the flanges (two or more rows)."""
    pf_o: Quantity | None = None
    """Extended plates: outer bolt row to the outer face of the tension flange."""
    pext: Quantity | None = None
    """Extended plates: extension beyond the outer face of the tension flange."""
    ps_o: Quantity | None = None
    """flush_4_stiffened_between: outer bolt row to the stiffener."""
    stiffener_thickness: Quantity | None = None
    """flush_4_stiffened_between: stiffener thickness; 4ES, 8ES and 1/3 stiffened: the
    extension stiffener (omitted: equal to the beam web)."""
    stiffener_length: Quantity | None = None
    """Extension stiffener: length along the beam flange (omitted: h_st/tan 30°)."""
    stiffener_plate_weld: Quantity | None = None
    """Extension stiffener: fillet on each side to the end plate (omitted: CJP)."""
    stiffener_flange_weld: Quantity | None = None
    """Extension stiffener: fillet on each side to the beam flange (omitted: CJP)."""
    ps: Quantity | None = None
    """flush_4_stiffened_inside: bolt row to the stiffener."""
    snug_tight: bool = False
    pretension: Quantity | None = None
    """Bolt pretension T_b instead of AISC 360-22 Table J3.1."""
    web_weld: Quantity | None = None
    """Fillet weld on each side of the beam web (omitted: CJP groove weld)."""
    flange_weld: Quantity | None = None
    """Fillet weld at the beam flanges (omitted: CJP groove weld)."""
    weld_reinforcement: Quantity | None = None
    """CJP flange welds: reinforcing fillet leg (Design Guide 4: N = t_f + 2w)."""
    symmetric: bool = True
    """Same bolt pattern at both flanges; otherwise two bolts at the compression flange."""

    def missing(self) -> list[str]:
        layout = self.layout
        need = []
        if layout not in (EndPlateLayout.FLUSH_2, EndPlateLayout.EXTENDED_4,
                          EndPlateLayout.EXTENDED_4_STIFFENED):
            need.append("pb")
        if layout in EXTENDED:
            need += ["pf_o", "pext"]
        if layout is EndPlateLayout.FLUSH_4_STIFFENED_BETWEEN:
            need += ["ps_o", "stiffener_thickness"]
        if layout is EndPlateLayout.FLUSH_4_STIFFENED_INSIDE:
            need.append("ps")
        return [f"end_plate.{n}" for n in need if getattr(self, n) is None]


class SeismicInput(_Input):
    """Prequalified seismic connection (AISC 358-22 with AISC 341-22)."""

    connection: Prequalified
    """``rbs``, ``wuf_w``, ``bfp``, ``bueep`` (4E) or ``bseep`` (4ES, 8ES)."""
    system: SeismicSystem = SeismicSystem.SMF
    span: Quantity
    """Clear span of the beam between column faces, L_cf."""
    gravity_load: Quantity | None = None
    """Uniform factored gravity load on the beam (1.2D + f1 L + 0.15S), force per length."""
    gravity_shear: Quantity | None = None
    """Factored gravity shear at the plastic hinge, added to that of ``gravity_load``."""
    column_axial: Quantity | None = None
    """Factored axial compression of the columns at the joint (column-beam ratio)."""
    column_above: bool = True
    """The column continues above the joint (false at the roof)."""
    Ry_beam: float | None = Field(default=None, gt=0)
    """R_y of the beam; omitted: AISC 341-22 Table A3.2 for the beam steel."""
    Rt_beam: float | None = Field(default=None, gt=0)
    Ry_column: float | None = Field(default=None, gt=0)
    Ry_plate: float | None = Field(default=None, gt=0)
    """R_y of the plates of steel ``grade`` (bfp flange plates, wuf_w single plate,
    continuity plates); omitted: AISC 341-22 Table A3.2 for plates."""
    slab: bool = True
    """bfp: a concrete structural slab is provided (column up to W36; false: W14)."""
    rbs_a: Quantity | None = None
    """rbs: column face to the start of the cut."""
    rbs_b: Quantity | None = None
    """rbs: length of the cut."""
    rbs_c: Quantity | None = None
    """rbs: depth of the cut at its center (each flange edge)."""
    bfp_s1: Quantity | None = None
    """bfp: column face to the nearest bolt row."""
    stiffener_thickness: Quantity | None = None
    """bseep: thickness of the end-plate stiffener (steel ``grade``)."""
    column_shear: Quantity | None = None
    """smf: story shear in the column outside the panel zone, subtracted from the
    panel-zone shear."""
    column_height_above: Quantity | None = None
    """smf: beam centerline to the inflection point of the column above (usually half the
    story height); with ``column_height_below``, the column moments of the column-beam
    ratio are projected to the beam centerline."""
    column_height_below: Quantity | None = None
    """smf: beam centerline to the inflection point of the column below."""

    def missing(self) -> list[str]:
        need = []
        if self.connection is Prequalified.RBS:
            need = ["rbs_a", "rbs_b", "rbs_c"]
        elif self.connection is Prequalified.BFP:
            need = ["bfp_s1"]
        elif self.connection is Prequalified.BSEEP:
            need = ["stiffener_thickness"]
        return [f"seismic.{n}" for n in need if getattr(self, n) is None]


class MomentConnectionInput(_Input):
    type: FlangeDetail
    beam: str | WSectionInput
    beam_grade: str = "ASTM A992"
    column: str | WSectionInput
    """Column; the connection is to its flange."""
    column_grade: str = "ASTM A992"
    grade: str = "ASTM A572 Gr. 50"
    """Flange and web plates."""
    electrode: str = "E70XX"
    web: WebPlateInput | None = None
    """Single plate on the web (all types except ``end_plate``)."""
    end_plate: EndPlateInput | None = None
    """``end_plate``: the moment end plate."""
    top: FlangePlateInput | None = None
    """Flange plate (bolted: both plates; welded: the top, tension, plate)."""
    bottom: FlangePlateInput | None = None
    """Welded: the bottom plate. Bolted: optional, defaults to ``top``."""
    bolt: BoltInput | None = None
    """Bolted flange plates: flange bolts."""
    rows: int = Field(default=0, ge=0)
    """Bolted flange plates: bolts in each of the two lines."""
    spacing: Quantity | None = None
    gage: Quantity | None = None
    plate_lev: Quantity | None = None
    beam_lev: Quantity | None = None
    underrun: Quantity = "0.25 in"
    deformation_considered: bool = True
    column_near_end: bool = False
    """Flange force near the column end: all the end reductions of §J10."""
    column_end_distance: Quantity | None = None
    """From the column end to the outer face of the beam flange checked; replaces
    ``column_near_end`` and gives each limit state its own limit."""
    two_sided: bool = False
    support: ColumnFace = ColumnFace.FLANGE
    """``flange`` or ``web`` of the column (web: welded_flange or bolted_flange_plate)."""
    plate_extension: Quantity = "3/4 in"
    """Column web: extension of the connection plates past the column flange tips."""
    panel_zone: bool = False
    """Check the column panel zone (§J10.6) with ``column_V`` and ``column_P`` of the cases."""
    panel_zone_inelastic: bool = False
    """Panel zone deformation considered in the stability analysis (Eq. J10-11, J10-12)."""
    doubler_plate: Quantity | None = None
    """Total thickness of the web doubler plates (steel ``grade``)."""
    continuity_plate: Quantity | None = None
    """Thickness of the column continuity plates (transverse stiffeners), a pair at each
    beam flange (steel ``grade``)."""
    continuity_plate_width: Quantity | None = None
    """Width of each stiffener; omitted: (b_fc - t_wc)/2."""
    continuity_plate_clip: Quantity = "3/4 in"
    continuity_plate_full_depth: bool = True
    continuity_plate_length: Quantity | None = None
    """Omitted: the clear web depth (full depth) or half of it (partial depth)."""
    continuity_plate_weld: Quantity | None = None
    """Double-sided fillet weld to the column flanges; omitted: CJP."""
    continuity_plate_web_weld: Quantity | None = None
    """Double-sided fillet weld to the column web; omitted: not checked."""
    doubler_weld: Quantity | None = None
    """Fillet weld of the doubler plate to the column flanges; omitted: CJP."""
    seismic: SeismicInput | None = None
    """Prequalified seismic connection (AISC 358-22): capacity-design checks."""
    access_hole: AccessHoleInput | None = None
    """``welded_flange``: weld access hole geometry, checked against §J1.6 when given."""

    def missing(self) -> list[str]:
        missing: list[str] = self.seismic.missing() if self.seismic is not None else []
        if self.type is FlangeDetail.END_PLATE:
            if self.end_plate is None:
                return [*missing, "end_plate"]
            return missing + self.end_plate.missing()
        if self.web is None:
            missing.append("web")
        if self.support is ColumnFace.WEB and self.type is FlangeDetail.WELDED_FLANGE:
            missing += [n for n in ("top", "bottom") if getattr(self, n) is None]
        if self.type is FlangeDetail.BOLTED_FLANGE_PLATE:
            missing += [n for n in ("top", "bolt", "spacing", "gage", "plate_lev", "beam_lev")
                        if getattr(self, n) is None]
            if self.rows < 1:
                missing.append("rows")
        elif self.type is FlangeDetail.WELDED_FLANGE_PLATE:
            for name in ("top", "bottom"):
                plate = getattr(self, name)
                if plate is None:
                    missing.append(name)
                elif plate.weld_to_beam is None or plate.weld_length is None:
                    missing.append(f"{name}.weld_to_beam/weld_length")
        if self.type is not FlangeDetail.BOLTED_FLANGE_PLATE or \
                self.support is ColumnFace.WEB:  # only these plates may have a CJP weld
            missing += [f"{name}.weld_to_column" for name in ("top", "bottom")
                        if (plate := getattr(self, name)) is not None
                        and plate.weld_to_column is None]
        return missing


def _section(project: Project, section: str | WSectionInput, grade: str) -> tuple[IShape, float]:
    """I-shape and elastic section modulus S_x."""
    library = project.material_library()
    L = Kind.LENGTH
    if isinstance(section, str):
        shape = aisc_shapes().get(section)
        return shape.to_ishape(grade, materials=library), shape["Sx"]
    s = IShape(name=section.label(), d=project.quantity(section.d, L),
               bf=project.quantity(section.bf, L), tf=project.quantity(section.tf, L),
               tw=project.quantity(section.tw, L), k_des=project.quantity(section.k_des, L),
               grade=section.grade, materials=library)
    inertia = (s.bf * s.d**3 - (s.bf - s.tw) * (s.d - 2 * s.tf) ** 3) / 12
    return s, inertia / (s.d / 2)


def moment_model(project: Project) -> MomentConnection:
    """Engine model of the project's moment connection."""
    mc = project.require_moment_connection()
    L, T = Kind.LENGTH, Kind.THICKNESS
    library = project.material_library()
    bolts = project.bolt_library()

    def q(value: Quantity | None, kind: Kind = L, default: float = 0.0) -> float:
        return default if value is None else project.quantity(value, kind)

    def bolt(data: BoltInput) -> BoltSpec:
        return BoltSpec(diameter=q(data.diameter), grade=data.grade, threads=data.threads,
                        hole=data.hole, bolts=bolts)

    def plate(data: FlangePlateInput | None) -> FlangePlate | None:
        if data is None:
            return None
        return FlangePlate(width=q(data.width), thickness=q(data.thickness, T),
                           weld_to_column=q(data.weld_to_column, T),
                           unbraced_length=q(data.unbraced_length),
                           weld_to_beam=q(data.weld_to_beam, T),
                           weld_length=q(data.weld_length),
                           transverse_weld=data.transverse_weld)

    beam, Sx = _section(project, mc.beam, mc.beam_grade)
    column, _ = _section(project, mc.column, mc.column_grade)
    steel = library[mc.grade]
    w = mc.web
    web = None if w is None else WebPlate(
        bolt=bolt(w.bolt), rows=w.rows, spacing=q(w.spacing), length=q(w.length),
        thickness=q(w.thickness, T), lev=q(w.lev), leh=q(w.leh), weld=q(w.weld, T),
        Fy=steel.Fy, Fu=steel.Fu)
    end_plate = None
    e = mc.end_plate
    if mc.type is FlangeDetail.END_PLATE and e is not None:
        end_plate = EndPlate(
            layout=e.layout, bolt=bolt(e.bolt), width=q(e.width), thickness=q(e.thickness, T),
            gage=q(e.gage), pf=q(e.pf), Fy=steel.Fy, Fu=steel.Fu, pb=q(e.pb), pf_o=q(e.pf_o),
            pext=q(e.pext), ps_o=q(e.ps_o), stiffener_thickness=q(e.stiffener_thickness, T),
            stiffener_length=q(e.stiffener_length),
            stiffener_plate_weld=q(e.stiffener_plate_weld, T),
            stiffener_flange_weld=q(e.stiffener_flange_weld, T),
            ps=q(e.ps), snug_tight=e.snug_tight,
            pretension=None if e.pretension is None else project.quantity(e.pretension,
                                                                           Kind.FORCE),
            web_weld=q(e.web_weld, T), flange_weld=q(e.flange_weld, T),
            weld_reinforcement=q(e.weld_reinforcement, T), symmetric=e.symmetric)
    top = plate(mc.top)
    bottom = plate(mc.bottom)
    seismic = None
    if mc.seismic is not None:
        seismic = _seismic(project, mc, beam, column, q)
    if mc.type is FlangeDetail.BOLTED_FLANGE_PLATE and bottom is None:
        bottom = top
    return MomentConnection(
        detail=mc.type, beam=beam, beam_Sx=Sx, column=column, web=web, plate_Fy=steel.Fy,
        plate_Fu=steel.Fu, top=top, bottom=bottom,
        bolt=bolt(mc.bolt) if mc.bolt is not None else None, rows=mc.rows,
        spacing=q(mc.spacing), gage=q(mc.gage), plate_lev=q(mc.plate_lev),
        beam_lev=q(mc.beam_lev), underrun=q(mc.underrun),
        FEXX=project.electrode_library()[mc.electrode].FEXX,
        deformation_considered=mc.deformation_considered, column_near_end=mc.column_near_end,
        column_end_distance=None if mc.column_end_distance is None
        else q(mc.column_end_distance),
        two_sided=mc.two_sided, end_plate=end_plate,
        continuity_plate=q(mc.continuity_plate, T),
        continuity_plate_width=q(mc.continuity_plate_width),
        continuity_plate_clip=q(mc.continuity_plate_clip),
        continuity_plate_full_depth=mc.continuity_plate_full_depth,
        continuity_plate_length=q(mc.continuity_plate_length),
        continuity_plate_weld=q(mc.continuity_plate_weld, T),
        continuity_plate_web_weld=q(mc.continuity_plate_web_weld, T),
        doubler_weld=q(mc.doubler_weld, T), panel_zone=mc.panel_zone, support=mc.support,
        plate_extension=q(mc.plate_extension),
        panel_zone_inelastic=mc.panel_zone_inelastic, doubler_plate=q(mc.doubler_plate, T),
        seismic=seismic,
        access_hole=None if mc.access_hole is None else AccessHole(
            length=q(mc.access_hole.length), height=q(mc.access_hole.height),
            radius=q(mc.access_hole.radius)))


def _properties(section: str | WSectionInput, shape: IShape) -> tuple[float, float, float,
                                                                      float | None]:
    """(Z_x, A, weight per length as a force, nominal depth in) of a beam or column."""
    if isinstance(section, str):
        row = aisc_shapes().get(section)
        weight = to_internal(row["W"] * 9.80665, "N/m", Kind.FORCE_PER_LENGTH)
        return row["Zx"], row["A"], weight, nominal_depth(row.label)
    zx, area = section_properties(shape)
    weight = to_internal(area * 7850e-9 * 9.80665 * 1000, "N/m", Kind.FORCE_PER_LENGTH)
    return zx, area, weight, None


def needs_plate_ratio(mc: MomentConnectionInput, continuity_plate: float) -> bool:
    """The seismic checks use R_y of the plates (flange plates, single plate of a
    welded web, continuity plates of thickness ``continuity_plate``)."""
    s = required(mc.seismic, "seismic")
    return (s.connection is Prequalified.BFP or continuity_plate > 0
            or (s.connection is Prequalified.WUF_W and mc.web is not None))


def expected(grade: str, value: float | None, plate: bool = False,
             tensile: bool = False) -> float:
    """R_y (or R_t) given by the user or from AISC 341-22 Table A3.2."""
    if value is not None:
        return value
    ratios = expected_ratios(grade, plate)
    if ratios is None:
        raise ValueError(f"no AISC 341 R_y/R_t for {grade!r}: give them in seismic")
    return ratios[1] if tensile else ratios[0]


def _seismic(project: Project, mc: MomentConnectionInput, beam: IShape, column: IShape,
             q: Callable[..., float]) -> Seismic:
    s = required(mc.seismic, "seismic")
    library = project.material_library()
    beam_grade = mc.beam_grade if isinstance(mc.beam, str) else mc.beam.grade
    column_grade = mc.column_grade if isinstance(mc.column, str) else mc.column.grade
    bzx, ba, bw, bdepth = _properties(mc.beam, beam)
    czx, ca, _, cdepth = _properties(mc.column, column)
    plate = needs_plate_ratio(mc, q(mc.continuity_plate, Kind.THICKNESS))
    return Seismic(
        connection=s.connection, system=s.system, span=q(s.span), beam_Zx=bzx, beam_A=ba,
        beam_weight=bw, column_Zx=czx, column_A=ca,
        Ry_beam=expected(beam_grade, s.Ry_beam, beam.built_up),
        Rt_beam=expected(beam_grade, s.Rt_beam, beam.built_up, tensile=True),
        Ry_column=expected(column_grade, s.Ry_column, column.built_up),
        Ry_plate=expected(mc.grade, s.Ry_plate, plate=True) if plate else 1.0,
        gravity_load=q(s.gravity_load, Kind.FORCE_PER_LENGTH),
        gravity_shear=q(s.gravity_shear, Kind.FORCE),
        column_axial=q(s.column_axial, Kind.FORCE), column_above=s.column_above,
        beam_depth_label=bdepth, column_depth_label=cdepth, rbs_a=q(s.rbs_a),
        rbs_b=q(s.rbs_b), rbs_c=q(s.rbs_c), bfp_s1=q(s.bfp_s1),
        stiffener_thickness=q(s.stiffener_thickness, Kind.THICKNESS),
        stiffener_Fy=library[mc.grade].Fy, slab=s.slab,
        beam_rolled=isinstance(mc.beam, str) and not beam.built_up,
        column_shear=q(s.column_shear, Kind.FORCE),
        column_height_above=q(s.column_height_above),
        column_height_below=q(s.column_height_below))
