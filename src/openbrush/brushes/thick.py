"""Port of Assets/Scripts/Brushes/ThickGeometryBrush.cs."""

from __future__ import annotations

import math
from typing import List

from ..geometry_pool import Semantic, TexcoordInfo, VertexLayout
from ..math3d import Vec2, Vec3
from .base import METERS_TO_UNITS
from .geometry_brush import GeometryBrush, Knot


class ThickGeometryBrush(GeometryBrush):
    PREFAB_CLASS = "ThickGeometryBrush"
    CSHARP_SOURCE = "Assets/Scripts/Brushes/ThickGeometryBrush.cs"

    kVertsInSolid = 12
    kSharedVertsInSolidPair = 6
    kTrisInSolid = 8
    kSharedTrisInSolidPair = 0

    BRT = 0
    BRB = 1
    BMT = 2
    BMB = 3
    BLT = 4
    BLB = 5
    FRT = 6
    FRB = 7
    FMT = 8
    FMB = 9
    FLT = 10
    FLB = 11

    UVStyle_Distance = 0
    UVStyle_Stretch = 1

    kSolidMinLengthMeters_PS = 0.002
    kMinMoveLengthMeters_PS = 5e-4
    kBreakAngleScalar = 2.0
    kSolidAspectRatio = 0.2

    def __init__(self):
        super().__init__(
            b_can_batch=True,
            upper_bound_verts_per_knot=self.kVertsInSolid,
            b_double_sided=False,
        )
        self.m_TextureEdgeChop = 0.1
        self.m_uvStyle = self.UVStyle_Distance

    def InitBrush(self, desc, localPointerXf):
        # Serialized prefab fields are overlaid by the descriptor in this port.
        self.m_TextureEdgeChop = float(
            getattr(desc, "m_TextureEdgeChop", self.m_TextureEdgeChop)
        )
        self.m_uvStyle = int(getattr(desc, "m_uvStyle", self.m_uvStyle))
        super().InitBrush(desc, localPointerXf)
        self.m_geometry.Layout = self.GetVertexLayout(desc)

    init_brush = InitBrush

    def GetVertexLayout(self, desc) -> VertexLayout:
        return VertexLayout(
            texcoord0=TexcoordInfo(2, Semantic.Unspecified),
            texcoord1=TexcoordInfo(0, Semantic.Unspecified),
            bUseNormals=True,
            bUseColors=True,
            bUseTangents=True,
        )

    get_vertex_layout = GetVertexLayout

    def GetSpawnInterval(self, pressure01: float) -> float:
        return (
            self.kSolidMinLengthMeters_PS * METERS_TO_UNITS * self.POINTER_TO_LOCAL
            + self.PressuredSize(pressure01) * self.kSolidAspectRatio
        )

    get_spawn_interval = GetSpawnInterval

    def ControlPointsChanged(self, iKnot0: int):
        self.OnChanged_FrameKnots(iKnot0)
        self.ResizeGeometry()

        start = iKnot0 - 1 if self.m_knots[iKnot0 - 1].HasGeometry else iKnot0
        self.OnChanged_MakeVertsAndNormals(start)

        if self.m_uvStyle == self.UVStyle_Stretch:
            self.OnChanged_StretchUVs(iKnot0)
        else:
            self.OnChanged_DistanceUVs(iKnot0)

        start = iKnot0 - 1 if self.m_knots[iKnot0 - 1].HasGeometry else iKnot0
        self.OnChanged_Tangents(start)

    control_points_changed = ControlPointsChanged

    def OnChanged_FrameKnots(self, iKnot0: int):
        minMove = (
            self.kMinMoveLengthMeters_PS * METERS_TO_UNITS * self.POINTER_TO_LOCAL
        )
        prev = self.m_knots[iKnot0 - 1]
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            shouldBreak = False
            vMove = cur.point.m_Pos - prev.point.m_Pos
            cur.length = vMove.magnitude
            if cur.length < minMove:
                shouldBreak = True
            # C# divides directly (unlike Flat's guarded tangent).
            nMove = vMove / cur.length if cur.length != 0.0 else Vec3.zero
            vPreferredRight = (
                Vec3.cross(cur.point.m_Orient * Vec3.forward, nMove)
                if self.m_Desc.m_BackIsInvisible
                else prev.nRight
            )
            cur.nRight, cur.nSurface = self.ComputeSurfaceFrameNew(
                vPreferredRight, nMove, cur.point.m_Orient
            )
            if prev.HasGeometry:
                fWidthHeightRatio = cur.length / self.PressuredSize(
                    cur.smoothedPressure
                )
                fBreakAngle = (
                    math.atan(fWidthHeightRatio) * (180.0 / math.pi)
                    * self.kBreakAngleScalar
                )
                vPrevMove = (
                    prev.point.m_Pos - self.m_knots[iKnot - 2].point.m_Pos
                )
                if Vec3.angle(vPrevMove, vMove) > fBreakAngle:
                    shouldBreak = True

            if shouldBreak:
                cur.iTri = prev.iTri + prev.nTri
                cur.nTri = 0
                cur.iVert = prev.iVert + prev.nVert
                cur.nVert = 0
                cur.nRight = Vec3.zero
                cur.nSurface = Vec3.zero
            else:
                cur.iTri = prev.iTri + prev.nTri
                cur.iVert = prev.iVert + prev.nVert
                if prev.HasGeometry:
                    cur.iTri -= self.kSharedTrisInSolidPair * self.NS
                    cur.iVert -= self.kSharedVertsInSolidPair * self.NS
                cur.nTri = self.kTrisInSolid * self.NS
                cur.nVert = self.kVertsInSolid * self.NS
            self.m_knots[iKnot] = cur
            prev = cur

    def OnChanged_MakeVertsAndNormals(self, iKnot0: int):
        belly = 1.0 / 8.0
        hypotenuse = math.sqrt(1.0 + belly * belly)
        sinTheta = belly / hypotenuse
        cosTheta = 1.0 / hypotenuse

        prev = self.m_knots[iKnot0 - 1]
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            if cur.HasGeometry:
                isStart = not prev.HasGeometry
                isEnd = self.IsPenultimate(iKnot)

                j = 0
                self.SetTri(cur.iTri, cur.iVert, j, self.BRT, self.BMT, self.FMT)
                j += 1
                self.SetTri(cur.iTri, cur.iVert, j, self.BRT, self.FMT, self.FRT)
                j += 1
                self.SetTri(cur.iTri, cur.iVert, j, self.BRB, self.FRB, self.FMB)
                j += 1
                self.SetTri(cur.iTri, cur.iVert, j, self.BRB, self.FMB, self.BMB)
                j += 1
                self.SetTri(cur.iTri, cur.iVert, j, self.BMB, self.FLB, self.BLB)
                j += 1
                self.SetTri(cur.iTri, cur.iVert, j, self.BMB, self.FMB, self.FLB)
                j += 1
                self.SetTri(cur.iTri, cur.iVert, j, self.BMT, self.FLT, self.FMT)
                j += 1
                self.SetTri(cur.iTri, cur.iVert, j, self.BMT, self.BLT, self.FLT)

                nUp = cur.nSurface
                if isStart:
                    size = self.PressuredSize(prev.smoothedPressure)
                    alpha = self.PressuredOpacity(prev.smoothedPressure)
                    r = cur.nRight * (size / 2.0)
                    p = prev.point.m_Pos
                    self.SetVert(cur.iVert, self.BRT, p + r, nUp, self.m_Color, alpha)
                    self.SetVert(cur.iVert, self.BRB, p + r, -nUp, self.m_Color, alpha)
                    self.SetVert(cur.iVert, self.BMT, p, nUp, self.m_Color, alpha)
                    self.SetVert(cur.iVert, self.BMB, p, -nUp, self.m_Color, alpha)
                    self.SetVert(cur.iVert, self.BLT, p - r, nUp, self.m_Color, alpha)
                    self.SetVert(cur.iVert, self.BLB, p - r, -nUp, self.m_Color, alpha)

                size = self.PressuredSize(cur.smoothedPressure)
                alpha = self.PressuredOpacity(cur.smoothedPressure)
                r = cur.nRight * (size / 2.0)
                u = cur.nSurface * (belly * size / 2.0)
                if isEnd:
                    cosUp = nUp
                    u = Vec3.zero
                    sinRt = Vec3.zero
                else:
                    cosUp = cosTheta * cur.nSurface
                    sinRt = sinTheta * cur.nRight

                p = cur.point.m_Pos
                self.SetVert(cur.iVert, self.FRT, p + r, cosUp + sinRt, self.m_Color, alpha)
                self.SetVert(cur.iVert, self.FRB, p + r, -cosUp + sinRt, self.m_Color, alpha)
                self.SetVert(cur.iVert, self.FMT, p + u, nUp, self.m_Color, alpha)
                self.SetVert(cur.iVert, self.FMB, p - u, -nUp, self.m_Color, alpha)
                self.SetVert(cur.iVert, self.FLT, p - r, cosUp - sinRt, self.m_Color, alpha)
                self.SetVert(cur.iVert, self.FLB, p - r, -cosUp - sinRt, self.m_Color, alpha)
            prev = cur

    def IsPenultimate(self, iKnot: int) -> bool:
        return iKnot + 1 == len(self.m_knots) or not self.m_knots[iKnot + 1].HasGeometry

    is_penultimate = IsPenultimate

    def OnChanged_StretchUVs(self, iChangedKnot: int):
        iKnot0 = iChangedKnot
        while self.m_knots[iKnot0 - 1].HasGeometry:
            iKnot0 -= 1
        while iKnot0 < len(self.m_knots):
            totalLength = 0.0
            iKnot1 = iKnot0
            while iKnot1 < len(self.m_knots):
                cur = self.m_knots[iKnot1]
                if not cur.HasGeometry:
                    break
                totalLength += cur.length
                iKnot1 += 1

            random01 = self.m_rng.In01(int(self.m_knots[iKnot0].iVert) - 1)
            numV = self.m_Desc.m_TextureAtlasV
            iAtlas = int(random01 * 3331) % numV
            v0 = (iAtlas + self.m_TextureEdgeChop) / float(numV)
            v1 = (iAtlas + 1.0 - self.m_TextureEdgeChop) / float(numV)
            vMid = (v0 + v1) / 2.0

            distance = 0.0
            for iKnot in range(iKnot0, iKnot1):
                cur = self.m_knots[iKnot]
                distance += cur.length
                u = distance / totalLength if totalLength != 0.0 else 0.0
                if iKnot == iKnot0:
                    self.SetUv0(cur.iVert, self.BLT, Vec2(0.0, v0))
                    self.SetUv0(cur.iVert, self.BLB, Vec2(0.0, v0))
                    self.SetUv0(cur.iVert, self.BRT, Vec2(0.0, v1))
                    self.SetUv0(cur.iVert, self.BRB, Vec2(0.0, v1))
                    self.SetUv0(cur.iVert, self.BMT, Vec2(0.0, vMid))
                    self.SetUv0(cur.iVert, self.BMB, Vec2(0.0, vMid))
                self.SetUv0(cur.iVert, self.FLT, Vec2(u, v0))
                self.SetUv0(cur.iVert, self.FLB, Vec2(u, v0))
                self.SetUv0(cur.iVert, self.FRT, Vec2(u, v1))
                self.SetUv0(cur.iVert, self.FRB, Vec2(u, v1))
                self.SetUv0(cur.iVert, self.FMT, Vec2(u, vMid))
                self.SetUv0(cur.iVert, self.FMB, Vec2(u, vMid))
            iKnot0 = iKnot1 + 1

    def OnChanged_DistanceUVs(self, iKnot0: int):
        prev = self.m_knots[iKnot0 - 1]
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            if cur.HasGeometry:
                if prev.HasGeometry:
                    u0v0 = self.m_geometry.m_Texcoord0.v2[
                        prev.iVert + self.FLT * self.NS
                    ]
                    u0 = u0v0.x
                    v0 = u0v0.y
                    v1 = self.m_geometry.m_Texcoord0.v2[
                        prev.iVert + self.FRT * self.NS
                    ].y
                else:
                    random01 = self.m_rng.In01(cur.iVert - 1)
                    u0 = random01
                    numV = self.m_Desc.m_TextureAtlasV
                    iAtlas = int(random01 * 3331) % numV
                    v0 = (iAtlas + self.m_TextureEdgeChop) / float(numV)
                    v1 = (iAtlas + 1.0 - self.m_TextureEdgeChop) / float(numV)
                    vMid = (v0 + v1) / 2.0
                    self.SetUv0(cur.iVert, self.BLT, Vec2(u0, v0))
                    self.SetUv0(cur.iVert, self.BLB, Vec2(u0, v0))
                    self.SetUv0(cur.iVert, self.BRT, Vec2(u0, v1))
                    self.SetUv0(cur.iVert, self.BRB, Vec2(u0, v1))
                    self.SetUv0(cur.iVert, self.BMT, Vec2(u0, vMid))
                    self.SetUv0(cur.iVert, self.BMB, Vec2(u0, vMid))

                length = self.m_knots[iKnot].length
                size = self.PressuredSize(self.m_knots[iKnot].smoothedPressure)
                u1 = u0 + self.m_Desc.m_TileRate * (
                    length / size if size != 0.0 else math.inf
                )
                vMid = (v0 + v1) / 2.0
                self.SetUv0(cur.iVert, self.FLT, Vec2(u1, v0))
                self.SetUv0(cur.iVert, self.FLB, Vec2(u1, v0))
                self.SetUv0(cur.iVert, self.FRT, Vec2(u1, v1))
                self.SetUv0(cur.iVert, self.FRB, Vec2(u1, v1))
                self.SetUv0(cur.iVert, self.FMT, Vec2(u1, vMid))
                self.SetUv0(cur.iVert, self.FMB, Vec2(u1, vMid))
            prev = cur

    def OnChanged_Tangents(self, iKnot0: int):
        prev = self.m_knots[iKnot0 - 1]
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            if cur.HasGeometry:
                vS, unused = self.ComputeST(
                    self.m_geometry.m_Vertices,
                    self.m_geometry.m_Texcoord0.v2,
                    cur.iVert,
                    self.BRT,
                    self.BMT,
                    self.FMT,
                )
                if not prev.HasGeometry:
                    for vp in (
                        self.BLT, self.BLB, self.BRT, self.BRB,
                        self.BMT, self.BMB,
                    ):
                        self.SetTangent(cur.iVert, vp, vS)
                for vp in (
                    self.FLT, self.FLB, self.FRT, self.FRB,
                    self.FMT, self.FMB,
                ):
                    self.SetTangent(cur.iVert, vp, vS)
            prev = cur


__all__ = ["ThickGeometryBrush"]
