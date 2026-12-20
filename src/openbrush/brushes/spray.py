"""Port of Assets/Scripts/Brushes/SprayBrush.cs."""

from __future__ import annotations

import math
from typing import List

from ..geometry_pool import Semantic, TexcoordInfo, VertexLayout
from ..math3d import Quat, Vec2, Vec3
from .geometry_brush import GeometryBrush, Knot


class SprayBrush(GeometryBrush):
    PREFAB_CLASS = "SprayBrush"
    CSHARP_SOURCE = "Assets/Scripts/Brushes/SprayBrush.cs"

    kVertsInSolid = 4
    kTrisInSolid = 2
    kMaxQuadsPerKnot = 500

    kSaltMaxQuadsPerKnot = 12
    kSaltMaxSaltsPerQuad = 10
    kSaltPressure = 0
    kSaltRotation = 1
    kSaltPosition = 2
    kSaltAlpha = 5
    kSaltAtlas = 6

    BR = 0
    BL = 1
    FR = 2
    FL = 3

    def __init__(self):
        super().__init__(
            b_can_batch=True,
            upper_bound_verts_per_knot=self.kVertsInSolid,
            b_double_sided=True,
            b_smooth_positions=False,
        )
        self.m_TextureAtlas00 = Vec2(0.0, 0.0)
        self.m_TextureAtlas05 = Vec2(0.0, 0.5)
        self.m_TextureAtlas50 = Vec2(0.5, 0.0)
        self.m_TextureAtlas55 = Vec2(0.5, 0.5)
        self.m_DecayTimers: List[float] = []
        self.m_DecayedKnots = 0

    def CalculateSalt(self, knotIndex: int, quadIndex: int) -> int:
        pretendKnotIndex = knotIndex + self.m_DecayedKnots
        return self.kSaltMaxSaltsPerQuad * (
            pretendKnotIndex * self.kSaltMaxQuadsPerKnot
            + quadIndex % self.kSaltMaxQuadsPerKnot
        )

    calculate_salt = CalculateSalt

    def GetSpawnInterval(self, pressure01: float) -> float:
        size = self.PressuredSize(pressure01)
        rate = float(self.m_Desc.m_SprayRateMultiplier)
        if rate == 0.0:
            return math.nan if size == 0.0 else math.copysign(math.inf, size)
        return size / rate

    get_spawn_interval = GetSpawnInterval

    def AlwaysRebuildPreviewBrush(self) -> bool:
        return False

    def InitBrush(self, desc, localPointerXf):
        super().InitBrush(desc, localPointerXf)
        self.SetDoubleSided(desc)
        self.m_DecayTimers.clear()
        self.m_geometry.Layout = self.GetVertexLayout(desc)

    init_brush = InitBrush

    def GetVertexLayout(self, desc) -> VertexLayout:
        return VertexLayout(
            texcoord0=TexcoordInfo(2, Semantic.XyIsUv),
            texcoord1=TexcoordInfo(0, Semantic.Unspecified),
            bUseNormals=True,
            bUseColors=True,
            bUseTangents=True,
        )

    get_vertex_layout = GetVertexLayout

    def DecayBrush(self):
        knotsToShift = 0
        for i in range(len(self.m_DecayTimers)):
            self.m_DecayTimers[i] += self.m_DecayDeltaTime
            if self.m_DecayTimers[i] > self.kPreviewDuration:
                knotsToShift += 1
        del self.m_DecayTimers[:knotsToShift]
        self.RemoveInitialKnots(knotsToShift)
        self.m_DecayedKnots += knotsToShift

    decay_brush = DecayBrush

    def ResetBrushForPreview(self, localPointerXf):
        super().ResetBrushForPreview(localPointerXf)
        self.m_DecayTimers.clear()

    reset_brush_for_preview = ResetBrushForPreview

    def UpdatePositionImpl(self, pos: Vec3, ori, pressure: float) -> bool:
        keep = super().UpdatePositionImpl(pos, ori, pressure)
        if keep and self.m_PreviewMode:
            self.m_DecayTimers.append(0.0)
        return keep

    update_position_impl = UpdatePositionImpl

    def ControlPointsChanged(self, iKnot0: int):
        self.OnChanged_FrameKnots(iKnot0)
        self.ResizeGeometry()
        self.OnChanged_MakeGeometry(iKnot0)
        self.OnChanged_UVs(iKnot0)
        self.OnChanged_Tangents(iKnot0)

    control_points_changed = ControlPointsChanged

    def NeedsStraightEdgeProxy(self) -> bool:
        return True

    needs_straight_edge_proxy = NeedsStraightEdgeProxy

    def OnChanged_FrameKnots(self, iKnot0: int):
        prev = self.m_knots[iKnot0 - 1]
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            cur.iTri = prev.iTri + prev.nTri
            cur.iVert = prev.iVert + prev.nVert

            vMove = cur.point.m_Pos - prev.point.m_Pos
            cur.length = vMove.magnitude
            fMinDistanceToSpawn = self.GetSpawnInterval(cur.smoothedPressure)
            if cur.length < fMinDistanceToSpawn:
                cur.nTri = 0
                cur.nVert = 0
                cur.nRight = Vec3.zero
                cur.nSurface = Vec3.zero
            else:
                vFacing = vMove.normalized
                cur.nRight, cur.nSurface = self.ComputeSurfaceFrameNew(
                    Vec3.zero, vFacing, cur.point.m_Orient
                )
                iNumQuads = min(
                    int(cur.length / fMinDistanceToSpawn),
                    self.GetNumQuadsAllowed(),
                )
                cur.nTri = iNumQuads * self.kTrisInSolid * self.NS
                cur.nVert = iNumQuads * self.kVertsInSolid * self.NS
            self.m_knots[iKnot] = cur
            prev = cur

    def OnChanged_MakeGeometry(self, iKnot0: int):
        prev = self.m_knots[iKnot0 - 1]
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            if cur.HasGeometry:
                iNumQuads = cur.nTri // (self.kTrisInSolid * self.NS)
                vMoveDirection = (cur.point.m_Pos - prev.point.m_Pos).normalized
                fMinDistanceToSpawn = self.GetSpawnInterval(cur.smoothedPressure)
                vLastSpawnPos = prev.point.m_Pos
                iVertIndex = cur.iVert
                iTriIndex = cur.iTri
                alpha = self.PressuredOpacity(cur.smoothedPressure)

                for i in range(iNumQuads):
                    salt = self.CalculateSalt(iKnot, i)
                    vCenter = vLastSpawnPos
                    vRight = cur.nRight
                    vFacing = vMoveDirection

                    rotationVariance = self.m_Desc.m_RotationVariance
                    if rotationVariance > 0.0001:
                        qRotate = Quat.angle_axis(
                            self.m_rng.InRange(
                                salt + self.kSaltRotation,
                                -rotationVariance,
                                rotationVariance,
                            ),
                            cur.nSurface,
                        )
                        vRight = qRotate * vRight
                        vFacing = qRotate * vFacing

                    fSize = self.PressuredRandomSize(
                        cur.smoothedPressure, salt + self.kSaltPressure
                    )
                    vForwardOffset = (
                        vFacing * fSize * self.m_Desc.m_SizeRatio.x * 0.5
                    )
                    vRightOffset = (
                        vRight * fSize * self.m_Desc.m_SizeRatio.y * 0.5
                    )
                    vCenter = vCenter + (
                        fSize
                        * self.m_Desc.m_PositionVariance
                        * self.m_rng.InUnitSphere(salt + self.kSaltPosition)
                    )

                    self.SetTri(iTriIndex, iVertIndex, 0, self.BR, self.BL, self.FL)
                    self.SetTri(iTriIndex, iVertIndex, 1, self.BR, self.FL, self.FR)

                    if self.m_Desc.m_RandomizeAlpha:
                        alpha = self.m_rng.InRange(salt + self.kSaltAlpha, 0.0, 1.0)

                    self.SetVert(
                        iVertIndex, self.BR,
                        vCenter - vForwardOffset + vRightOffset,
                        cur.nSurface, self.m_Color, alpha,
                    )
                    self.SetVert(
                        iVertIndex, self.BL,
                        vCenter - vForwardOffset - vRightOffset,
                        cur.nSurface, self.m_Color, alpha,
                    )
                    self.SetVert(
                        iVertIndex, self.FR,
                        vCenter + vForwardOffset + vRightOffset,
                        cur.nSurface, self.m_Color, alpha,
                    )
                    self.SetVert(
                        iVertIndex, self.FL,
                        vCenter + vForwardOffset - vRightOffset,
                        cur.nSurface, self.m_Color, alpha,
                    )

                    iTriIndex += self.kTrisInSolid * self.NS
                    iVertIndex += self.kVertsInSolid * self.NS
                    vLastSpawnPos = vLastSpawnPos + vMoveDirection * fMinDistanceToSpawn
            prev = cur

    def OnChanged_UVs(self, iKnot0: int):
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            if cur.HasGeometry:
                iQuad = 0
                for iVertIndex in range(
                    cur.iVert,
                    cur.iVert + cur.nVert,
                    self.kVertsInSolid * self.NS,
                ):
                    salt = self.CalculateSalt(iKnot, iQuad)
                    if self.m_Desc.m_TextureAtlasV > 1:
                        rand = self.m_rng.InIntRange(salt + self.kSaltAtlas, 0, 4)
                        offset = self.m_TextureAtlas00
                        if rand == 1:
                            offset = self.m_TextureAtlas50
                        elif rand == 2:
                            offset = self.m_TextureAtlas05
                        elif rand == 3:
                            offset = self.m_TextureAtlas55
                        self.SetUv0(iVertIndex, self.BL, self.m_TextureAtlas00 + offset)
                        self.SetUv0(iVertIndex, self.FL, self.m_TextureAtlas50 + offset)
                        self.SetUv0(iVertIndex, self.BR, self.m_TextureAtlas05 + offset)
                        self.SetUv0(iVertIndex, self.FR, self.m_TextureAtlas55 + offset)
                    else:
                        self.SetUv0(iVertIndex, self.BL, Vec2(0.0, 0.0))
                        self.SetUv0(iVertIndex, self.FL, Vec2(1.0, 0.0))
                        self.SetUv0(iVertIndex, self.BR, Vec2(0.0, 1.0))
                        self.SetUv0(iVertIndex, self.FR, Vec2(1.0, 1.0))
                    iQuad += 1

    def OnChanged_Tangents(self, iKnot0: int):
        for iKnot in range(iKnot0, len(self.m_knots)):
            cur = self.m_knots[iKnot]
            if cur.HasGeometry:
                for iVertIndex in range(
                    cur.iVert,
                    cur.iVert + cur.nVert,
                    self.kVertsInSolid * self.NS,
                ):
                    vBL = self.m_geometry.m_Vertices[iVertIndex + self.BL * self.NS]
                    vFL = self.m_geometry.m_Vertices[iVertIndex + self.FL * self.NS]
                    vFacing = vFL - vBL
                    self.SetTangent(iVertIndex, self.BL, vFacing)
                    self.SetTangent(iVertIndex, self.BR, vFacing)
                    self.SetTangent(iVertIndex, self.FL, vFacing)
                    self.SetTangent(iVertIndex, self.FR, vFacing)

    def GetNumQuadsAllowed(self) -> int:
        max_num_verts = 0xFFFF
        iNumQuadsAllowed = (max_num_verts - self.GetNumUsedVerts()) // (
            self.kVertsInSolid * self.NS
        )
        return min(iNumQuadsAllowed, self.kMaxQuadsPerKnot)


__all__ = ["SprayBrush"]
