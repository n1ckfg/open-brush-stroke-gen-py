"""Ports of ControlPoint.cs, StrokeData.cs and Stroke.cs."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, List, Optional

from .canvas import Canvas, InvalidOperationError, Pointer
from .math3d import Color, Quat, TrTransform, Vec3


@dataclass
class ControlPoint:
    m_Pos: Vec3 = field(default_factory=lambda: Vec3.zero)
    m_Orient: Quat = field(default_factory=lambda: Quat.identity)
    m_Pressure: float = 1.0
    m_TimestampMs: int = 0

    # Pythonic aliases.
    @property
    def pos(self) -> Vec3:
        return self.m_Pos

    @pos.setter
    def pos(self, value: Vec3):
        self.m_Pos = value

    @property
    def orient(self) -> Quat:
        return self.m_Orient

    @orient.setter
    def orient(self, value: Quat):
        self.m_Orient = value

    @property
    def pressure(self) -> float:
        return self.m_Pressure

    @pressure.setter
    def pressure(self, value: float):
        self.m_Pressure = float(value)

    @property
    def timestamp_ms(self) -> int:
        return self.m_TimestampMs

    @timestamp_ms.setter
    def timestamp_ms(self, value: int):
        self.m_TimestampMs = int(value)

    def copy(self) -> "ControlPoint":
        return ControlPoint(
            self.m_Pos, self.m_Orient, self.m_Pressure, self.m_TimestampMs
        )


class StrokeData:
    def __init__(self, existing: Optional["StrokeData"] = None):
        self.m_Color: Any = Color(0.0, 0.0, 0.0, 0.0)
        self.m_BrushGuid: Optional[str] = None
        self.m_BrushSize: float = 1.0
        self.m_BrushScale: float = 1.0
        self.m_ControlPoints: List[ControlPoint] = []
        self.m_Seed: int = 0
        self.m_Guid: Optional[str] = str(uuid.uuid4())
        if existing is not None:
            self.m_Color = existing.m_Color
            self.m_BrushGuid = existing.m_BrushGuid
            self.m_BrushSize = existing.m_BrushSize
            self.m_BrushScale = existing.m_BrushScale
            self.m_Seed = existing.m_Seed
            self.m_ControlPoints = [cp.copy() for cp in existing.m_ControlPoints]
            self.m_Guid = str(uuid.uuid4())


class Stroke(StrokeData):
    class Type(IntEnum):
        NotCreated = 0
        BrushStroke = 1
        BatchedBrushStroke = 2

    def __init__(self, existing: Optional[StrokeData] = None):
        super().__init__(existing)
        self.m_Type = Stroke.Type.NotCreated
        self.m_IntendedCanvas: Optional[Canvas] = None
        self.m_Object: Any = None
        self.m_ControlPointsToDrop: List[bool] = []
        self.mesh_data = None
        self.m_Mesh = None
        self.m_Brush = None
        self._canvas: Optional[Canvas] = None
        if existing is not None and hasattr(existing, "m_ControlPointsToDrop"):
            self.m_ControlPointsToDrop = list(existing.m_ControlPointsToDrop)

    # ------------------------------------------------------------------
    # Canvas / lifecycle
    # ------------------------------------------------------------------
    @property
    def Canvas(self) -> Optional[Canvas]:
        if self.m_Type == Stroke.Type.NotCreated:
            return self.m_IntendedCanvas
        if self.m_Type == Stroke.Type.BrushStroke:
            return self._canvas
        raise InvalidOperationError("Batched strokes have no Canvas")

    @property
    def canvas(self) -> Optional[Canvas]:
        return self.Canvas

    def Uncreate(self):
        self.m_IntendedCanvas = self.Canvas
        if self.m_Object is not None:
            self.m_Object = None
        self._canvas = None
        self.m_Brush = None
        self.mesh_data = None
        self.m_Mesh = None
        self.m_Type = Stroke.Type.NotCreated

    uncreate = Uncreate

    def SetParent(self, canvas: Canvas):
        prevCanvas = self.Canvas
        if prevCanvas is canvas:
            return
        if self.m_Type == Stroke.Type.BrushStroke:
            self._canvas = canvas
        elif self.m_Type == Stroke.Type.NotCreated:
            self.m_IntendedCanvas = canvas

    set_parent = SetParent

    def SetParentKeepWorldPosition(
        self,
        canvas: Canvas,
        pointer: Optional[Pointer] = None,
        leftTransform: Optional[TrTransform] = None,
    ):
        """Port of Stroke.SetParentKeepWorldPosition (preserves scene-relative pose)."""
        prevCanvas = self.Canvas
        if prevCanvas is canvas:
            return
        left_val = (
            leftTransform
            if leftTransform is not None
            else (canvas.Pose.inverse * prevCanvas.Pose)
        )
        was_transformed = (
            leftTransform is not None
            and not TrTransform.Approximately(prevCanvas.Pose, leftTransform)
        )
        if self.m_Type == Stroke.Type.NotCreated or not was_transformed:
            self.SetParent(canvas)
            self.LeftTransformControlPoints(left_val)
            return
        if self.m_Type == Stroke.Type.BrushStroke:
            if pointer is None:
                pointer = Pointer(canvas)
            self.Uncreate()
            self.m_IntendedCanvas = canvas
            self.LeftTransformControlPoints(leftTransform)
            mesh = pointer.RecreateLineFromMemory(self)
            if mesh is not None:
                self.mesh_data = mesh
                self.m_Mesh = mesh
            return mesh

    set_parent_keep_world_position = SetParentKeepWorldPosition

    def LeftTransformControlPoints(
        self, leftTransform: TrTransform, absoluteScale: bool = False
    ):
        for cp in self.m_ControlPoints:
            xfOld = TrTransform.TR(cp.m_Pos, cp.m_Orient)
            xfNew = leftTransform * xfOld
            cp.m_Pos = xfNew.translation
            cp.m_Orient = xfNew.rotation
        self.m_BrushScale *= (
            abs(leftTransform.scale)
            if absoluteScale
            else leftTransform.scale
        )

    left_transform_control_points = LeftTransformControlPoints

    def Recreate(
        self,
        pointer: Optional[Pointer] = None,
        leftTransform: Optional[TrTransform] = None,
        canvas: Optional[Canvas] = None,
        absoluteScale: bool = False,
        *,
        left_transform: Optional[TrTransform] = None,
    ):
        if left_transform is not None and leftTransform is None:
            leftTransform = left_transform
        if pointer is None:
            pointer = Pointer(canvas if canvas is not None else self.Canvas)

        if leftTransform is not None or self.m_Type == Stroke.Type.NotCreated:
            self.Uncreate()
            if canvas is not None:
                self.SetParent(canvas)
            if leftTransform is not None:
                self.LeftTransformControlPoints(leftTransform, absoluteScale)
            mesh = pointer.RecreateLineFromMemory(self)
            if mesh is not None:
                self.mesh_data = mesh
                self.m_Mesh = mesh
            return mesh
        elif canvas is not None:
            self.SetParent(canvas)
            return self.mesh_data
        else:
            # Same logic error as Stroke.cs: already created, not moving, not
            # reparenting; there is nothing to do.
            raise InvalidOperationError("Nothing to do")

    recreate = Recreate


StrokeType = Stroke.Type

__all__ = [
    "ControlPoint",
    "StrokeData",
    "Stroke",
    "StrokeType",
    "Canvas",
    "Pointer",
]
