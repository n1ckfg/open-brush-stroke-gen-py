"""Ports of the QuadStripBrush UV variants.

* QuadStripBrushDistanceUV.cs
* QuadStripBrushStretchUV.cs
* QuadStripUnitizedUVBrush.cs
"""

from __future__ import annotations

from typing import List

from ..geometry_pool import Semantic, TexcoordInfo, VertexLayout
from ..math3d import Color32, TrTransform, Vec2, Vec3
from .base import METERS_TO_UNITS
from .quad_strip import QuadStripBrush


def _clamp_byte(v: float) -> int:
    iv = int(v)
    if iv < 0:
        return 0
    if iv > 255:
        return 255
    return iv


class _UVRequest:
    __slots__ = ("back", "front")

    def __init__(self):
        self.back = -1
        self.front = -1

    @property
    def is_valid(self) -> bool:
        return self.back != -1

    def clear(self):
        self.back = -1
        self.front = -1

    def set(self, back: int, front: int):
        self.back = back
        self.front = front


# ----------------------------------------------------------------------
# QuadStripBrushDistanceUV
# ----------------------------------------------------------------------
class QuadStripBrushDistanceUV(QuadStripBrush):
    kOpacityFadeDistanceMeters_PS = 0.025

    def __init__(self, b_can_batch: bool = True):
        super().__init__(b_can_batch=b_can_batch)
        self._tangent_request = _UVRequest()

    def InitBrush(self, desc, localPointerXf: TrTransform):
        super().InitBrush(desc, localPointerXf)
        self._tangent_request.clear()

    init_brush = InitBrush

    def ResetBrushForPreview(self, localPointerXf: TrTransform):
        super().ResetBrushForPreview(localPointerXf)
        self._tangent_request.clear()

    reset_brush_for_preview = ResetBrushForPreview

    def UpdateUVsForSegment(self, iQuad0: int, iQuad1: int, size: float):
        rMasterBrush = self.m_Geometry
        fadeDistance = (
            self.kOpacityFadeDistanceMeters_PS
            * METERS_TO_UNITS
            * self.POINTER_TO_LOCAL
        )
        stride = self.Stride
        quadsPerSolid = 2 if self.m_EnableBackfaces else 1
        iSolid0 = iQuad0 // quadsPerSolid
        iSolid1 = iQuad1 // quadsPerSolid

        # Update UVs for the newest solid plus the two before it.
        for iSolid in range(max(iSolid0, iSolid1 - 3), iSolid1):
            iVert = iSolid * stride
            if iSolid == iSolid0:
                random01 = self.m_rng.In01(iSolid0 * stride)
                prevU = random01
                numV = int(self.m_Desc.m_TextureAtlasV)
                iAtlas = int(random01 * 3331) % numV
                prevV0 = iAtlas / float(numV)
                prevV1 = (iAtlas + 1) / float(numV)
            else:
                prevU = rMasterBrush.m_UVs[iVert - stride + 4].x
                prevV0 = rMasterBrush.m_UVs[iVert - stride + 4].y
                prevV1 = rMasterBrush.m_UVs[iVert - stride + 5].y
            length = self.SolidLength(rMasterBrush.m_Vertices, iSolid)
            nextU = prevU + self.m_Desc.m_TileRate * (length / size)

            rMasterBrush.m_UVs[iVert + 0] = Vec2(prevU, prevV0)
            rMasterBrush.m_UVs[iVert + 2] = Vec2(prevU, prevV1)
            rMasterBrush.m_UVs[iVert + 3] = Vec2(prevU, prevV1)
            rMasterBrush.m_UVs[iVert + 1] = Vec2(nextU, prevV0)
            rMasterBrush.m_UVs[iVert + 4] = Vec2(nextU, prevV0)
            rMasterBrush.m_UVs[iVert + 5] = Vec2(nextU, prevV1)
            if self.m_EnableBackfaces:
                self.MirrorQuadFace(rMasterBrush.m_UVs, iVert)

            prevU = nextU

        # Update opacity for segment.
        totalDist = 0.0
        for iSolid in range(iSolid1 - 1, iSolid0 - 1, -1):
            leadingA = _clamp_byte(255 * min(1.0, totalDist / fadeDistance))
            totalDist += self.SolidLength(rMasterBrush.m_Vertices, iSolid)
            trailingA = _clamp_byte(255 * min(1.0, totalDist / fadeDistance))
            if iSolid == iSolid0:
                trailingA = 0

            iVert = iSolid * stride
            colors = rMasterBrush.m_Colors
            for idx in (iVert + 0, iVert + 2, iVert + 3):
                c = colors[idx]
                colors[idx] = Color32(c.r, c.g, c.b, trailingA)
            for idx in (iVert + 1, iVert + 4, iVert + 5):
                c = colors[idx]
                colors[idx] = Color32(c.r, c.g, c.b, leadingA)
            if self.m_EnableBackfaces:
                self.MirrorQuadFace(colors, iVert)

            if iSolid != iSolid0:
                if rMasterBrush.m_Colors[iVert - 6 + 5].a == trailingA:
                    break

        self._lazy_update_tangents_for_segment(iQuad0, iQuad1)

    update_uvs_for_segment = UpdateUVsForSegment

    def ApplyChangesToVisuals(self):
        self._flush_update_tangent_request()
        super().ApplyChangesToVisuals()

    apply_changes_to_visuals = ApplyChangesToVisuals

    def _lazy_update_tangents_for_segment(self, iQuad0: int, iQuad1: int):
        req = self._tangent_request
        if req.is_valid and req.back != iQuad0:
            self._flush_update_tangent_request()
        if req.is_valid:
            iQuad1 = max(iQuad1, req.front)
        req.set(iQuad0, iQuad1)

    def _flush_update_tangent_request(self):
        rMasterBrush = self.m_Geometry
        req = self._tangent_request
        if not req.is_valid:
            return
        quadsPerSolid = 2 if self.m_EnableBackfaces else 1
        iSolid0 = req.back // quadsPerSolid
        iSolid1 = req.front // quadsPerSolid
        req.clear()

        self.ComputeTangentSpaceForQuads(
            rMasterBrush.m_Vertices,
            rMasterBrush.m_UVs,
            rMasterBrush.m_Normals,
            rMasterBrush.m_Tangents,
            self.Stride,
            iSolid0 * self.Stride,
            iSolid1 * self.Stride,
        )
        if self.m_EnableBackfaces:
            for iSolid in range(iSolid0, iSolid1):
                self.MirrorTangents(rMasterBrush.m_Tangents, iSolid * self.Stride)

    def UpdateUVs(self, iQuad0: int, iQuad1: int, size: float):
        self.UpdateUVsForSegment(self.m_InitialQuadIndex, iQuad1, size)

    update_uvs = UpdateUVs

    def UpdateUVsForQuad(self, iQuadIndex: int):
        pass

    update_uvs_for_quad = UpdateUVsForQuad


# ----------------------------------------------------------------------
# QuadStripBrushStretchUV
# ----------------------------------------------------------------------
class QuadStripBrushStretchUV(QuadStripBrush):
    def __init__(self, b_can_batch: bool = True):
        super().__init__(b_can_batch=b_can_batch)
        self.m_StoreWidthInTexcoord0Z = False
        self.m_QuadLengths: List[float] = []
        self._uv_request = _UVRequest()

    def InitBrush(self, desc, localPointerXf: TrTransform):
        sw = getattr(desc, "m_StoreWidthInTexcoord0Z", None)
        if sw is None:
            sw = getattr(desc, "store_width_in_texcoord0z", False)
        self.m_StoreWidthInTexcoord0Z = bool(sw)
        super().InitBrush(desc, localPointerXf)
        self.m_QuadLengths = [0.0] * self.m_NumQuads
        self._uv_request.clear()

    init_brush = InitBrush

    def GetVertexLayout(self, desc) -> VertexLayout:
        layout = VertexLayout()
        layout.bUseColors = True
        layout.bUseNormals = True
        layout.bUseTangents = True
        layout.uv0Size = 3 if self.m_StoreWidthInTexcoord0Z else 2
        layout.uv0Semantic = (
            Semantic.XyIsUvZIsDistance
            if self.m_StoreWidthInTexcoord0Z
            else Semantic.XyIsUv
        )
        layout.uv1Size = 0
        return layout

    get_vertex_layout = GetVertexLayout

    def UpdateUVsForQuad(self, iQuadIndex: int):
        rMasterBrush = self.m_Geometry
        fQuadLength = self.QuadLength(rMasterBrush.m_Vertices, iQuadIndex)
        self.m_QuadLengths[iQuadIndex] = fQuadLength
        if self.m_EnableBackfaces:
            self.m_QuadLengths[iQuadIndex + 1] = fQuadLength

    update_uvs_for_quad = UpdateUVsForQuad

    def UpdateUVsForSegment(
        self, iSegmentBack: int, iSegmentFront: int, size: float
    ):
        req = self._uv_request
        if req.is_valid and req.back != iSegmentBack:
            self.FlushUpdateUVRequest()
        if req.is_valid:
            iSegmentFront = max(iSegmentFront, req.front)
        req.set(iSegmentBack, iSegmentFront)

    update_uvs_for_segment = UpdateUVsForSegment

    def ApplyChangesToVisuals(self):
        self.FlushUpdateUVRequest()
        super().ApplyChangesToVisuals()

    apply_changes_to_visuals = ApplyChangesToVisuals

    def FlushUpdateUVRequest(self):
        rMasterBrush = self.m_Geometry
        req = self._uv_request
        if not req.is_valid:
            return
        iSegmentBack = req.back
        iSegmentFront = req.front
        req.clear()

        quadsPerSolid = 2 if self.m_EnableBackfaces else 1
        numSolids = (iSegmentFront - iSegmentBack) // quadsPerSolid

        random01 = self.m_rng.In01(iSegmentBack * 6)
        numV = int(self.m_Desc.m_TextureAtlasV)
        iAtlas = int(random01 * numV)
        fYStart = iAtlas / float(numV)
        fYEnd = (iAtlas + 1) / float(numV)

        fSegmentLength = 0.0
        for iSolid in range(numSolids):
            fSegmentLength += self.m_QuadLengths[
                iSegmentBack + (iSolid * quadsPerSolid)
            ]
        if fSegmentLength == 0:
            fSegmentLength = 1.0

        fRunningLength = 0.0
        for iSolid in range(numSolids):
            iQuadIndex = iSegmentBack + (iSolid * quadsPerSolid)
            iVertIndex = iQuadIndex * 6
            thisSolidLength = self.m_QuadLengths[iQuadIndex]
            fXStart = fRunningLength / fSegmentLength
            fXEnd = (fRunningLength + thisSolidLength) / fSegmentLength
            fRunningLength += thisSolidLength

            rMasterBrush.m_UVs[iVertIndex] = Vec2(fXStart, fYStart)
            rMasterBrush.m_UVs[iVertIndex + 1] = Vec2(fXEnd, fYStart)
            rMasterBrush.m_UVs[iVertIndex + 2] = Vec2(fXStart, fYEnd)
            rMasterBrush.m_UVs[iVertIndex + 3] = Vec2(fXStart, fYEnd)
            rMasterBrush.m_UVs[iVertIndex + 4] = Vec2(fXEnd, fYStart)
            rMasterBrush.m_UVs[iVertIndex + 5] = Vec2(fXEnd, fYEnd)

            if self.m_StoreWidthInTexcoord0Z:
                for i in range(6):
                    uv = rMasterBrush.m_UVs[iVertIndex + i]
                    rMasterBrush.m_UVWs[iVertIndex + i] = Vec3(uv.x, uv.y, 0.0)

        self.ComputeTangentSpaceForQuads(
            rMasterBrush.m_Vertices,
            rMasterBrush.m_UVs,
            rMasterBrush.m_Normals,
            rMasterBrush.m_Tangents,
            quadsPerSolid * 6,
            iSegmentBack * 6,
            iSegmentFront * 6,
        )

        if self.m_StoreWidthInTexcoord0Z:
            for iSolid in range(numSolids):
                iQuadIndex = iSegmentBack + (iSolid * quadsPerSolid)
                iVertIndex = iQuadIndex * 6
                width = (
                    rMasterBrush.m_Vertices[iVertIndex + 0]
                    - rMasterBrush.m_Vertices[iVertIndex + 2]
                ).magnitude
                for i in range(6):
                    uvw = rMasterBrush.m_UVWs[iVertIndex + i]
                    rMasterBrush.m_UVWs[iVertIndex + i] = Vec3(uvw.x, uvw.y, width)

        if self.m_EnableBackfaces:
            for iSolid in range(numSolids):
                iQuadIndex = iSegmentBack + (iSolid * quadsPerSolid)
                iVertIndex = iQuadIndex * 6
                if self.m_StoreWidthInTexcoord0Z:
                    self.MirrorQuadFace(rMasterBrush.m_UVWs, iVertIndex)
                else:
                    self.MirrorQuadFace(rMasterBrush.m_UVs, iVertIndex)
                self.MirrorTangents(rMasterBrush.m_Tangents, iVertIndex)

    flush_update_uv_request = FlushUpdateUVRequest

    def UpdateUVs(self, iQuad0: int, iQuad1: int, size: float):
        iNumQuadsPer = 2 if self.m_EnableBackfaces else 1
        for i in range(iQuad0, iQuad1, iNumQuadsPer):
            self.UpdateUVsForQuad(i)
        self.UpdateUVsForSegment(self.m_InitialQuadIndex, iQuad1, size)

    update_uvs = UpdateUVs

    def FinalizeSolitaryBrush(self):
        self.FlushUpdateUVRequest()
        return super().FinalizeSolitaryBrush()

    finalize_solitary_brush = FinalizeSolitaryBrush


# ----------------------------------------------------------------------
# QuadStripUnitizedUVBrush
# ----------------------------------------------------------------------
class QuadStripUnitizedUVBrush(QuadStripBrush):
    def UpdateUVs(self, iQuad0: int, iQuad1: int, size: float):
        rMasterBrush = self.m_Geometry
        iNumQuadsCreated = iQuad1 - iQuad0
        quadsPerSolid = 2 if self.m_EnableBackfaces else 1
        for i in range(iNumQuadsCreated, 0, -quadsPerSolid):
            iIndex = (iQuad1 - i) * 6
            rMasterBrush.m_UVs[iIndex] = Vec2(0.0, 1.0)
            rMasterBrush.m_UVs[iIndex + 1] = Vec2(1.0, 1.0)
            rMasterBrush.m_UVs[iIndex + 2] = Vec2(0.0, 0.0)
            rMasterBrush.m_UVs[iIndex + 3] = Vec2(0.0, 0.0)
            rMasterBrush.m_UVs[iIndex + 4] = Vec2(1.0, 1.0)
            rMasterBrush.m_UVs[iIndex + 5] = Vec2(1.0, 0.0)

        self.ComputeTangentSpaceForQuads(
            rMasterBrush.m_Vertices,
            rMasterBrush.m_UVs,
            rMasterBrush.m_Normals,
            rMasterBrush.m_Tangents,
            quadsPerSolid * 6,
            iQuad0 * 6,
            iQuad1 * 6,
        )

        if self.m_EnableBackfaces:
            for i in range(iNumQuadsCreated, 0, -quadsPerSolid):
                iIndex = (iQuad1 - i) * 6
                self.MirrorQuadFace(rMasterBrush.m_UVs, iIndex)
                self.MirrorTangents(rMasterBrush.m_Tangents, iIndex)

    update_uvs = UpdateUVs

    def UpdateUVsForQuad(self, iQuadIndex: int):
        pass

    update_uvs_for_quad = UpdateUVsForQuad

    def UpdateUVsForSegment(self, iSegmentBack: int, iSegmentFront: int, size: float):
        pass

    update_uvs_for_segment = UpdateUVsForSegment


__all__ = [
    "QuadStripBrushDistanceUV",
    "QuadStripBrushStretchUV",
    "QuadStripUnitizedUVBrush",
]
