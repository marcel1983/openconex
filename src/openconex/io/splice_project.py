# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``splice`` section of a project file and its conversion to the engine."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field

from openconex.connections.splice.splice import (
    BeamSplice,
    ColumnSplice,
    FlangeSplice,
    WebSplice,
)
from openconex.connections.splice.welded import (
    AccessHole,
    ButtPlate,
    ButtStiffeners,
    PlateWeld,
    WeldedBeamSplice,
    WeldedColumnSplice,
    WeldedPlate,
)
from openconex.core.model import BoltSpec, required
from openconex.io.moment_project import _section
from openconex.io.shear_project import BoltInput
from openconex.units import Kind

if TYPE_CHECKING:
    from openconex.io.project import Project, WSectionInput

__all__ = ["BEAM_JOINTS", "COLUMN_JOINTS", "ButtPlateInput", "ButtStiffenersInput",
           "FlangeSpliceInput", "PlateWeldInput", "SpliceAccessHoleInput", "SpliceInput",
           "SpliceJoint", "SpliceModel", "SpliceType", "WebSpliceInput",
           "WeldedPlateInput", "splice_model"]

Quantity = str | float


class SpliceType(StrEnum):
    BEAM = "beam"
    COLUMN = "column"


class SpliceJoint(StrEnum):
    BOLTED = "bolted"
    """Bolted splice plates at the flanges (and at the web)."""
    CJP = "cjp"
    """Complete-joint-penetration groove welds (beam: flanges and web; column: flanges and
    web)."""
    PLATES = "plates"
    """Beams: flange plates fillet-welded to the flanges and bolted web plates."""
    PJP = "pjp"
    """Columns: partial-joint-penetration groove welds."""
    SHOP_WELDED = "shop_welded"
    """Columns: flange plates welded to the lower column, bolted to the upper one."""
    BUTT_PLATE = "butt_plate"
    """Columns of different depth: butt plate between them, fillet-welded all around."""


BEAM_JOINTS = (SpliceJoint.BOLTED, SpliceJoint.CJP, SpliceJoint.PLATES)
COLUMN_JOINTS = (SpliceJoint.BOLTED, SpliceJoint.PJP, SpliceJoint.CJP,
                 SpliceJoint.SHOP_WELDED, SpliceJoint.BUTT_PLATE)

SpliceModel = BeamSplice | ColumnSplice | WeldedBeamSplice | WeldedColumnSplice


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class FlangeSpliceInput(_Input):
    """Flange splice plates, the same at both flanges and on both sides of the splice."""

    bolt: BoltInput = Field(default_factory=BoltInput)
    rows: int = Field(ge=1)
    """Bolts in each of the two lines, on each side of the splice."""
    spacing: Quantity
    gage: Quantity
    width: Quantity
    """Outer plate width."""
    thickness: Quantity
    """Outer plate thickness."""
    lev_member: Quantity
    """Member end to the nearest bolt row."""
    lev_plate: Quantity
    """Farthest bolt row to the plate end."""
    inner_width: Quantity | None = None
    """Beam splices: width of each of the two inner plates (bolts in double shear)."""
    inner_thickness: Quantity | None = None


class WebSpliceInput(_Input):
    """Two web plates, one on each face of the web; bolts in double shear."""

    bolt: BoltInput = Field(default_factory=BoltInput)
    rows: int = Field(ge=1)
    """Bolts in each vertical line."""
    spacing: Quantity
    """Vertical spacing."""
    columns: int = Field(default=1, ge=1, le=4)
    """Vertical bolt lines on each side of the splice."""
    column_spacing: Quantity | None = None
    height: Quantity
    """Plate height (the bolts are centred on it)."""
    thickness: Quantity
    """Thickness of each plate."""
    lev_member: Quantity
    """Member end to the nearest bolt line."""
    leh_plate: Quantity
    """Farthest bolt line to the plate end."""


class SpliceAccessHoleInput(_Input):
    """Weld access holes of a CJP beam splice (§J1.6)."""

    length: Quantity
    """From the toe of the weld preparation to the end of the hole."""
    height: Quantity


class PlateWeldInput(_Input):
    """Fillet welds of a flange plate to the member, on one side of the splice."""

    size: Quantity
    length: Quantity
    """Length of each of the two longitudinal welds."""
    transverse: bool = False
    """Also a transverse weld across the plate end."""
    setback: Quantity = 0.0
    """Member end to the start of the welds."""


class WeldedPlateInput(_Input):
    """Beam splices welded with plates: flange plate on the outer face of each flange."""

    width: Quantity
    thickness: Quantity


class ButtStiffenersInput(_Input):
    """Stiffeners of a butt plate on the shallower column (Design Guide 39 detailing)."""

    thickness: Quantity
    plate_weld: Quantity | None = None
    """Fillet on each side to the butt plate; omitted: CJP."""
    member_weld: Quantity | None = None
    """Fillet on each side to the column flange; omitted: CJP."""
    height: Quantity | None = None
    """From the flange face; omitted: to the outer face of the deeper flange."""
    length: Quantity | None = None
    """Along the column; omitted: height/tan 30°."""
    count: int = Field(default=2, ge=2, le=8)
    """Stiffeners per flange, equally spaced across it."""


class ButtPlateInput(_Input):
    """Butt plate between columns of different depth."""

    thickness: Quantity
    width: Quantity
    """Across the flanges."""
    depth: Quantity
    """Along the web."""
    weld_upper: Quantity
    """Fillet of the upper column to the plate, all around."""
    weld_lower: Quantity
    stiffeners: ButtStiffenersInput | None = None


class SpliceInput(_Input):
    type: SpliceType
    joint: SpliceJoint = SpliceJoint.BOLTED
    """How the members are joined; see :class:`SpliceJoint`."""
    beam: str | WSectionInput | None = None
    """Beam splices: the spliced beam."""
    beam_grade: str = "ASTM A992"
    upper: str | WSectionInput | None = None
    """Column splices: upper column."""
    lower: str | WSectionInput | None = None
    """Column splices: lower column (the fillers make up half the depth difference)."""
    column_grade: str = "ASTM A992"
    grade: str = "ASTM A572 Gr. 50"
    """Splice plates, butt plate and its stiffeners."""
    electrode: str = "E70XX"
    """Welded joints."""
    flange: FlangeSpliceInput | None = None
    """Bolted flange plates: ``bolted`` and ``shop_welded`` joints."""
    web: WebSpliceInput | None = None
    """Web plates: required for bolted and ``plates`` beam splices, optional otherwise
    (strong-axis shear)."""
    access_hole: SpliceAccessHoleInput | None = None
    """Beam ``cjp``: weld access holes."""
    flange_plate: WeldedPlateInput | None = None
    """Beam ``plates``: flange plates."""
    plate_weld: PlateWeldInput | None = None
    """Beam ``plates`` and column ``shop_welded``: fillet welds of the flange plates."""
    flange_throat: Quantity | None = None
    """Column ``pjp``: effective throat E of the flange welds."""
    web_throat: Quantity | None = None
    """Column ``pjp``: effective throat of the web weld; omitted: web not welded."""
    butt_plate: ButtPlateInput | None = None
    """Column ``butt_plate``: the plate, its welds and stiffeners."""
    gap: Quantity | None = None
    """Gap between the member ends; omitted: 1/2 in. for beams, 0 for columns."""
    finished_ends: bool = True
    """Column splices: ends finished to bear; compression is transferred by bearing."""
    filler_developed: bool = False
    """Column splices: fillers extended and developed (§J5.2), no bolt reduction."""
    deformation_considered: bool = True

    def missing(self) -> list[str]:
        J = SpliceJoint
        beam = self.type is SpliceType.BEAM
        needed = ["beam"] if beam else ["upper", "lower"]
        needed += {
            J.BOLTED: ["flange", "web"] if beam else ["flange"],
            J.CJP: ["access_hole"] if beam else [],
            J.PLATES: ["flange_plate", "plate_weld", "web"],
            J.PJP: ["flange_throat"],
            J.SHOP_WELDED: ["flange", "plate_weld"],
            J.BUTT_PLATE: ["butt_plate"],
        }[self.joint]
        out = [n for n in needed if getattr(self, n) is None]
        f = self.flange
        if f is not None and (f.inner_width is None) != (f.inner_thickness is None):
            out.append("flange.inner_width/inner_thickness")
        if self.web is not None and self.web.columns > 1 and self.web.column_spacing is None:
            out.append("web.column_spacing")
        return out


def splice_model(project: Project) -> SpliceModel:
    """Engine model of the project's splice."""
    sp = project.require_splice()
    L, T = Kind.LENGTH, Kind.THICKNESS
    steel = project.material_library()[sp.grade]
    bolts = project.bolt_library()

    def q(value: Quantity | None, kind: Kind = L, default: float = 0.0) -> float:
        return default if value is None else project.quantity(value, kind)

    def bolt(data: BoltInput) -> BoltSpec:
        return BoltSpec(diameter=q(data.diameter), grade=data.grade, threads=data.threads,
                        hole=data.hole, bolts=bolts)

    f = sp.flange
    flange = None if f is None else FlangeSplice(
        bolt=bolt(f.bolt), rows=f.rows, spacing=q(f.spacing), gage=q(f.gage),
        width=q(f.width), thickness=q(f.thickness, T), lev_member=q(f.lev_member),
        lev_plate=q(f.lev_plate), Fy=steel.Fy, Fu=steel.Fu, inner_width=q(f.inner_width),
        inner_thickness=q(f.inner_thickness, T))
    w = sp.web
    web = None if w is None else WebSplice(
        bolt=bolt(w.bolt), rows=w.rows, spacing=q(w.spacing), height=q(w.height),
        thickness=q(w.thickness, T), lev_member=q(w.lev_member), leh_plate=q(w.leh_plate),
        Fy=steel.Fy, Fu=steel.Fu, columns=w.columns, column_spacing=q(w.column_spacing))
    J = sp.joint
    FEXX = project.electrode_library()[sp.electrode].FEXX
    pw = sp.plate_weld
    weld = None if pw is None else PlateWeld(
        size=q(pw.size, T), length=q(pw.length), FEXX=FEXX, transverse=pw.transverse,
        setback=q(pw.setback))
    if sp.type is SpliceType.BEAM:
        if sp.beam is None:
            raise ValueError("beam is required")
        beam, Sx = _section(project, sp.beam, sp.beam_grade)
        gap = q(sp.gap, default=project.quantity("0.5 in", L))
        if J is SpliceJoint.BOLTED:
            return BeamSplice(beam=beam, beam_Sx=Sx, flange=required(flange, "flange"),
                              web=required(web, "web"), gap=gap,
                              deformation_considered=sp.deformation_considered)
        if J is SpliceJoint.CJP:
            hole = required(sp.access_hole, "access_hole")
            return WeldedBeamSplice(beam=beam, joint="cjp",
                                    access_hole=AccessHole(q(hole.length), q(hole.height)),
                                    deformation_considered=sp.deformation_considered)
        if J is SpliceJoint.PLATES:
            fp = required(sp.flange_plate, "flange_plate")
            plate = WeldedPlate(width=q(fp.width), thickness=q(fp.thickness, T),
                                Fy=steel.Fy, Fu=steel.Fu, weld=required(weld, "plate_weld"))
            return WeldedBeamSplice(beam=beam, joint="plates", plate=plate,
                                    web=required(web, "web"), gap=gap,
                                    deformation_considered=sp.deformation_considered)
        raise ValueError(f"beam splices take joint bolted, cjp or plates, not {J.value}")
    if sp.upper is None or sp.lower is None:
        raise ValueError("upper and lower are required")
    upper, _ = _section(project, sp.upper, sp.column_grade)
    lower, _ = _section(project, sp.lower, sp.column_grade)
    gap = q(sp.gap)
    if J is SpliceJoint.BOLTED:
        return ColumnSplice(upper=upper, lower=lower, flange=required(flange, "flange"),
                            web=web, gap=gap, finished_ends=sp.finished_ends,
                            filler_developed=sp.filler_developed,
                            deformation_considered=sp.deformation_considered)
    if J is SpliceJoint.PLATES:
        raise ValueError("column splices take joint bolted, pjp, cjp, shop_welded or "
                         "butt_plate, not plates")
    butt = None
    if J is SpliceJoint.BUTT_PLATE:
        bp = required(sp.butt_plate, "butt_plate")
        st = bp.stiffeners
        ribs = None if st is None else ButtStiffeners(
            thickness=q(st.thickness, T), Fy=steel.Fy, FEXX=FEXX,
            plate_weld=q(st.plate_weld, T), member_weld=q(st.member_weld, T),
            height=q(st.height), length=q(st.length), count=st.count)
        butt = ButtPlate(thickness=q(bp.thickness, T), width=q(bp.width), depth=q(bp.depth),
                         Fy=steel.Fy, Fu=steel.Fu, FEXX=FEXX, weld_upper=q(bp.weld_upper, T),
                         weld_lower=q(bp.weld_lower, T), stiffeners=ribs)
    joints: dict[SpliceJoint, Literal["pjp", "cjp", "shop_welded", "butt_plate"]] = {
        SpliceJoint.PJP: "pjp", SpliceJoint.CJP: "cjp", SpliceJoint.SHOP_WELDED: "shop_welded",
        SpliceJoint.BUTT_PLATE: "butt_plate"}
    return WeldedColumnSplice(
        upper=upper, lower=lower, joint=joints[J], FEXX=FEXX,
        flange_throat=q(sp.flange_throat, T), web_throat=q(sp.web_throat, T),
        flange=flange if J is SpliceJoint.SHOP_WELDED else None,
        weld=weld if J is SpliceJoint.SHOP_WELDED else None, web=web, butt=butt,
        gap=gap, finished_ends=sp.finished_ends, filler_developed=sp.filler_developed,
        deformation_considered=sp.deformation_considered)
