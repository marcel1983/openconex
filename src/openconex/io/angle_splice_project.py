# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 The OpenConex contributors
"""``angle_splice`` section of a project file and its conversion to the engine.

Bolted splice of a single angle (L) or of two angles back to back (2L); see
:mod:`openconex.connections.splice.angle`. The members are AISC catalog angles:
the first leg of the label (``L6X4X1/2``: 6 in.) is the vertical leg ``v`` (the
back-to-back leg of a 2L), the second one the horizontal leg ``h``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

from openconex.connections.splice.angle import (
    Angle,
    AngleForces,
    AngleSplice,
    AngleSpliceKind,
    LegSplice,
    SpliceAngle,
)
from openconex.core.loads import Forces
from openconex.core.model import BoltSpec
from openconex.core.shapes import aisc_shapes
from openconex.io.shear_project import BoltInput
from openconex.kernel.bolts import SlipClass
from openconex.units import Kind

if TYPE_CHECKING:
    from openconex.io.project import Project

__all__ = ["AngleSpliceInput", "LegSpliceInput", "angle_forces", "angle_splice_model",
           "catalog_angle"]

Quantity = str | float


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class LegSpliceInput(_Input):
    """Bolts of one leg and its splice plate (the same on both sides of the joint)."""

    bolt: BoltInput = Field(default_factory=BoltInput)
    rows: int = Field(ge=1)
    """Bolts in each gage line, on each side of the joint."""
    spacing: Quantity
    gage: Quantity
    """Heel (back of the other leg) to the first gage line."""
    lev_member: Quantity
    """Member end to the nearest bolt row."""
    lev_plate: Quantity
    """Last bolt row to the plate end."""
    lines: int = Field(default=1, ge=1, le=3)
    gage2: Quantity | None = None
    """Between gage lines (two or more lines)."""
    width: Quantity | None = None
    """Splice plate (not used by the nested configurations)."""
    thickness: Quantity | None = None
    edge: Quantity | None = None
    """Plate edge nearer the heel to the first line; omitted: plate centred on the lines."""


class AngleSpliceInput(_Input):
    kind: AngleSpliceKind
    member_a: str
    """AISC label of one angle of the first member (``L6X6X3/8``); for a 2L, one of
    its two angles."""
    member_b: str | None = None
    """Second member; omitted: the same as ``member_a``."""
    member_grade: str = "ASTM A36"
    grade: str = "ASTM A572 Gr. 50"
    """Splice plates and splice angles."""
    v: LegSpliceInput | None = None
    """Vertical leg (back-to-back leg of a 2L)."""
    h: LegSpliceInput | None = None
    """Horizontal (outstanding) leg."""
    splice_angle: str | None = None
    """Nested configurations: AISC label of the splice angle."""
    back_gap: Quantity | None = None
    """2L: distance between the backs of the vertical legs."""
    joint_gap: Quantity = "1/4 in"
    """Between the member ends."""
    filler_developed: bool = False
    deformation_considered: bool = True
    slip_critical: bool = False
    slip_class: SlipClass = SlipClass.A

    def missing(self) -> list[str]:
        k = self.kind
        out: list[str] = []
        if k is AngleSpliceKind.ONE_LEG and (self.v is None) == (self.h is None):
            out.append("v or h (one of them)")
        if k in (AngleSpliceKind.BOTH_LEGS, AngleSpliceKind.NESTED,
                 AngleSpliceKind.DOUBLE_PLATES, AngleSpliceKind.DOUBLE_NESTED):
            out += [n for n in ("v", "h") if getattr(self, n) is None]
        if k is AngleSpliceKind.DOUBLE_CENTRAL and self.v is None:
            out.append("v")
        if k.nested and self.splice_angle is None:
            out.append("splice_angle")
        if k.double and self.back_gap is None:
            out.append("back_gap")
        if not k.nested:
            for name in ("v", "h"):
                leg = getattr(self, name)
                if leg is not None and (leg.width is None or leg.thickness is None):
                    out.append(f"{name}.width/thickness")
        for name in ("v", "h"):
            leg = getattr(self, name)
            if leg is not None and leg.lines > 1 and leg.gage2 is None:
                out.append(f"{name}.gage2")
        return out


def catalog_angle(label: str) -> tuple[float, float, float, float, float]:
    """(leg_v, leg_h, t, k_des, A) of an AISC single angle, in mm and mm²."""
    section = aisc_shapes().get(label)
    if section.type != "L":
        raise ValueError(f"{label}: not a single angle (L)")
    p = section.properties                    # the catalog gives the first leg as b
    b, d, t, area = (p[key] for key in ("b", "d", "t", "A"))
    if b is None or d is None or t is None or area is None:
        raise ValueError(f"{label}: incomplete catalog row")
    return b, d, t, p.get("kdes") or 0.0, area


def angle_splice_model(project: Project) -> AngleSplice:
    """Engine model of the project's angle splice."""
    sp = project.require_angle_splice()
    library = project.material_library()
    member, plate = library[sp.member_grade], library[sp.grade]
    bolts = project.bolt_library()

    def q(value: Quantity | None, kind: Kind = Kind.LENGTH, default: float = 0.0) -> float:
        return default if value is None else project.quantity(value, kind)

    def angle(label: str) -> Angle:
        v, h, t, kdes, area = catalog_angle(label)
        return Angle(v, h, t, member.Fy, member.Fu, kdes=kdes, name=label, A=area)

    def leg(data: LegSpliceInput | None) -> LegSplice | None:
        if data is None:
            return None
        bolt = BoltSpec(diameter=q(data.bolt.diameter), grade=data.bolt.grade,
                        threads=data.bolt.threads, hole=data.bolt.hole, bolts=bolts)
        return LegSplice(bolt, rows=data.rows, spacing=q(data.spacing), gage=q(data.gage),
                         lev_member=q(data.lev_member), lev_plate=q(data.lev_plate),
                         lines=data.lines, gage2=q(data.gage2), width=q(data.width),
                         thickness=q(data.thickness, Kind.THICKNESS), Fy=plate.Fy,
                         Fu=plate.Fu, edge=None if data.edge is None else q(data.edge))

    splice_angle = None
    if sp.splice_angle is not None:
        v, h, t, _, _ = catalog_angle(sp.splice_angle)
        splice_angle = SpliceAngle(v, h, t, plate.Fy, plate.Fu)
    return AngleSplice(
        kind=sp.kind, member_a=angle(sp.member_a), member_b=angle(sp.member_b or sp.member_a),
        v=leg(sp.v), h=leg(sp.h), splice_angle=splice_angle, back_gap=q(sp.back_gap),
        joint_gap=q(sp.joint_gap), filler_developed=sp.filler_developed,
        deformation_considered=sp.deformation_considered, slip_critical=sp.slip_critical,
        slip_class=sp.slip_class)


def angle_forces(f: Forces) -> AngleForces:
    """Forces of a combination in the axes of the angle splice.

    The load cases keep the project convention: ``P`` positive in compression
    (``N = -P``), ``V`` and ``M`` in the plane of the vertical legs (V_z, M_y) and
    ``V_weak`` and ``M_weak`` in the plane of the horizontal legs (V_y, M_z).
    """
    return AngleForces(N=-f.P, Vz=f.V2, My=f.M3, Vy=f.V3, Mz=f.M2)
