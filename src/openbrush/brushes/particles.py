"""Geometry-only port of Assets/Scripts/Brushes/GeniusParticlesBrush.cs."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import List

import numpy as np

from ..geometry_pool import MeshData, Semantic, TexcoordInfo, VertexLayout
from ..math3d import DEG2RAD, Quat, Vec3, Vec4, inverse_lerp, lerp
from .base import METERS_TO_UNITS
from .geometry_brush import GeometryBrush, Knot


@dataclass
class ParticleQuadData:
    """Unpacked vertex-data contract for one ``GeniusParticlesBrush`` quad."""

    corners: np.ndarray  # shape (4, 3) float32
    center: np.ndarray  # shape (3,) float32 (stored in NORMAL)
    origin: np.ndarray  # shape (3,) float32 (stored in TEXCOORD1)
    rotation_rad: float  # stored in TEXCOORD0.z
    birth_time: float  # stored in TEXCOORD0.w (negative in preview mode)
    uv_min: np.ndarray  # shape (2,) float32
    uv_max: np.ndarray  # shape (2,) float32
    color: np.ndarray  # shape (4,) uint8 (RGBA)


class GeniusParticlesBrush(GeometryBrush):
    PREFAB_CLASS = "GeniusParticlesBrush"
    CSHARP_SOURCE = "Assets/Scripts/Brushes/GeniusParticlesBrush.cs"

    kSpawnInterval_PS = 0.0025 * METERS_TO_UNITS
    kSingleParticleTriggerPressure = 0.8
    kVertsInSolid = 4
    kTrisInSolid = 2

    kSaltMaxParticlesPerKnot = 16
    kSaltMaxSaltsPerParticle = 16
    kSaltPressure = 0
    kSaltAlpha = 1
    kSaltOnSphere = 2
    kSaltRotation = 4
    kSaltRoll = 7
    kSaltAtlas = 8

    kBr = 0
    kBl = 1
    kFr = 2
    kFl = 3

    def __init__(self):
        super().__init__(
            b_can_batch=True,
            upper_bound_verts_per_knot=self.kVertsInSolid,
            b_double_sided=False,
            b_smooth_positions=False,
        )
        self.m_TextureAtlas00 = Vec4(0.0, 0.0, 0.0, 0.0)
        self.m_TextureAtlas05 = Vec4(0.0, 0.5, 0.0, 0.0)
        self.m_TextureAtlas50 = Vec4(0.5, 0.0, 0.0, 0.0)
        self.m_TextureAtlas55 = Vec4(0.5, 0.5, 0.0, 0.0)
        self.m_DecayTimers: List[float] = []
        self.m_DecayedKnots = 0
        self.m_DistancePointerTravelled = -1.0
        self.m_LastPos = Vec3.zero
        self.m_LengthsAtKnot: List[float] = [0.0]
        self.m_SpawnInterval = 0.0
        self.m_ParticleSizeScale = 0.0

    def CalculateSalt(self, knotIndex: int, particleIndex: int) -> int:
        pretendKnotIndex = knotIndex + self.m_DecayedKnots
        return self.kSaltMaxSaltsPerParticle * (
            pretendKnotIndex * self.kSaltMaxParticlesPerKnot + particleIndex
        )

    calculate_salt = CalculateSalt

    def GetSpawnInterval(self, pressure01: float) -> float:
        return self.m_SpawnInterval

    get_spawn_interval = GetSpawnInterval

    def DistanceFromKnot(self, knotIndex: int, pos: Vec3) -> float:
        distance = super().DistanceFromKnot(knotIndex, pos)
        if knotIndex == len(self.m_knots) - 2:
            distance = self.m_DistancePointerTravelled
        return distance

    distance_from_knot = DistanceFromKnot

    def AlwaysRebuildPreviewBrush(self) -> bool:
        return False

    def InitBrush(self, desc, localPointerXf):
        super().InitBrush(desc, localPointerXf)
        self.m_DecayTimers.clear()
        self.m_geometry.Layout = self.GetVertexLayout(desc)
        rate = float(self.m_Desc.m_ParticleRate)
        spawn_numerator = self.kSpawnInterval_PS * self.POINTER_TO_LOCAL
        if rate == 0.0:
            self.m_SpawnInterval = (
                math.nan
                if spawn_numerator == 0.0
                else math.copysign(math.inf, spawn_numerator)
            )
        else:
            self.m_SpawnInterval = spawn_numerator / rate
        size_min = float(self.m_Desc.m_BrushSizeRange.x)
        speed = float(self.m_Desc.m_ParticleSpeed)
        if size_min == 0.0:
            self.m_ParticleSizeScale = (
                math.nan if speed == 0.0 else math.copysign(math.inf, speed)
            )
        else:
            self.m_ParticleSizeScale = speed / size_min

    init_brush = InitBrush

    def GetVertexLayout(self, desc) -> VertexLayout:
        return VertexLayout(
            texcoord0=TexcoordInfo(4, Semantic.XyIsUv),
            texcoord1=TexcoordInfo(3, Semantic.Position),
            bUseNormals=True,
            normalSemantic=Semantic.Position,
            bUseColors=True,
            bUseTangents=False,
            bUseVertexIds=True,
            bFbxExportNormalAsTexcoord1=True,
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

        if knotsToShift > 0:
            lengthReduction = (
                math.floor(self.m_LengthsAtKnot[knotsToShift] / self.m_SpawnInterval)
                * self.m_SpawnInterval
            )
            newCount = len(self.m_LengthsAtKnot) - knotsToShift
            for i in range(1, newCount):
                self.m_LengthsAtKnot[i] = (
                    self.m_LengthsAtKnot[i + knotsToShift] - lengthReduction
                )
            del self.m_LengthsAtKnot[newCount:]
        self.m_DecayedKnots += knotsToShift

    decay_brush = DecayBrush

    def UpdatePositionImpl(self, pos: Vec3, ori: Quat, pressure: float) -> bool:
        result = super().UpdatePositionImpl(pos, ori, pressure)
        if self.m_DistancePointerTravelled < 0.0:
            self.m_DistancePointerTravelled = 0.0
        else:
            self.m_DistancePointerTravelled += (pos - self.m_LastPos).magnitude
        self.m_LastPos = pos
        if self.m_PreviewMode and result:
            self.m_DecayTimers.append(0.0)
        return result

    update_position_impl = UpdatePositionImpl

    def ResetBrushForPreview(self, localPointerXf):
        super().ResetBrushForPreview(localPointerXf)
        self.m_DecayTimers.clear()

    reset_brush_for_preview = ResetBrushForPreview

    def ControlPointsChanged(self, firstKnotIndex: int):
        numKnots = len(self.m_knots)
        previousIndex = 0 if firstKnotIndex == 0 else firstKnotIndex - 1
        self.InvalidateLengthsFromKnot(firstKnotIndex)

        particlesAtPrev = self.TotalParticlesAtKnot(previousIndex)
        for knotIndex in range(firstKnotIndex, numKnots):
            particlesAtCur = self.TotalParticlesAtKnot(knotIndex)
            particlesForKnot = particlesAtCur - particlesAtPrev
            if knotIndex == numKnots - 1:
                particlesForKnot += 1
            self.SetGeometrySpaceForKnot(knotIndex, particlesForKnot)
            particlesAtPrev = particlesAtCur

        self.ResizeGeometry()

        prev = self.m_knots[previousIndex]
        particlesAtPrev = self.TotalParticlesAtKnot(previousIndex)
        prevLength = self.StrokeLengthAtKnot(previousIndex)
        for knotIndex in range(firstKnotIndex, numKnots):
            cur = self.m_knots[knotIndex]
            particlesForKnot = cur.nTri // self.kTrisInSolid
            curLength = self.StrokeLengthAtKnot(knotIndex)
            for i in range(particlesForKnot):
                particleDistOnStroke = (particlesAtPrev + i) * self.m_SpawnInterval
                lerpRatio = inverse_lerp(prevLength, curLength, particleDistOnStroke)
                particlePos = Vec3.lerp(
                    prev.point.m_Pos, cur.point.m_Pos, lerpRatio
                )
                if knotIndex == numKnots - 1 and i == particlesForKnot - 1:
                    particlePos = cur.point.m_Pos
                salt = self.CalculateSalt(knotIndex, i)
                size = self.PressuredRandomSize(
                    cur.smoothedPressure, salt + self.kSaltPressure
                )
                self.CreateParticleGeometry(knotIndex, i, particlePos, size)
            particlesAtPrev = math.floor(curLength / self.m_SpawnInterval) + 1
            prevLength = curLength
            prev = cur

    control_points_changed = ControlPointsChanged

    def NeedsStraightEdgeProxy(self) -> bool:
        return True

    needs_straight_edge_proxy = NeedsStraightEdgeProxy

    def FinalizeSolitaryBrush(self):
        self.FinalizeParticleMesh()
        return super().FinalizeSolitaryBrush()

    finalize_solitary_brush = FinalizeSolitaryBrush

    def StrokeLengthAtKnot(self, knotIndex: int) -> float:
        numLengths = len(self.m_LengthsAtKnot)
        if knotIndex < numLengths:
            return self.m_LengthsAtKnot[knotIndex]
        assert knotIndex != 0
        self.m_LengthsAtKnot.extend([0.0] * (knotIndex + 1 - numLengths))
        prev = self.m_knots[numLengths - 1]
        length = self.m_LengthsAtKnot[numLengths - 1]
        for i in range(numLengths, knotIndex + 1):
            cur = self.m_knots[i]
            interKnot = (cur.point.m_Pos - prev.point.m_Pos).magnitude
            length += interKnot
            self.m_LengthsAtKnot[i] = length
            prev = cur
        return length

    stroke_length_at_knot = StrokeLengthAtKnot

    def InvalidateLengthsFromKnot(self, knotIndex: int):
        target = max(knotIndex, 1)
        if len(self.m_LengthsAtKnot) > target:
            del self.m_LengthsAtKnot[target:]
        elif len(self.m_LengthsAtKnot) < target:
            self.m_LengthsAtKnot.extend([0.0] * (target - len(self.m_LengthsAtKnot)))

    invalidate_lengths_from_knot = InvalidateLengthsFromKnot

    def TotalParticlesAtKnot(self, knotIndex: int) -> int:
        if knotIndex == 0:
            return 0
        return (
            math.floor(self.StrokeLengthAtKnot(knotIndex) / self.m_SpawnInterval) + 1
        )

    total_particles_at_knot = TotalParticlesAtKnot

    def FinalizeParticleMesh(self):
        final = self.m_knots[len(self.m_knots) - 1]
        if final.nTri <= (self.kTrisInSolid * self.NS):
            del self.m_knots[-1]
        else:
            final.nTri -= self.kTrisInSolid * self.NS
            final.nVert -= self.kVertsInSolid * self.NS
            self.m_knots[len(self.m_knots) - 1] = final
        self.ResizeGeometry()

        if len(self.m_knots) == 2:
            final = self.m_knots[1]
            lastParticle = (final.nTri // self.kTrisInSolid) - 1
            pressure = max(
                self.kSingleParticleTriggerPressure, final.smoothedPressure
            )
            salt = self.CalculateSalt(1, lastParticle)
            size = self.PressuredRandomSize(pressure, salt)
            pos = self.m_knots[0].point.m_Pos
            self.CreateParticleGeometry(1, lastParticle, pos, size)

    finalize_particle_mesh = FinalizeParticleMesh

    def SetGeometrySpaceForKnot(self, knotIndex: int, particleCount: int):
        cur = self.m_knots[knotIndex]
        prev = self.m_knots[knotIndex - 1] if knotIndex > 0 else Knot()
        cur.iTri = prev.iTri + prev.nTri
        cur.iVert = prev.iVert + prev.nVert
        cur.length = (cur.point.m_Pos - prev.point.m_Pos).magnitude
        cur.nRight = Vec3(1.0, 0.0, 0.0)
        cur.nTri = self.kTrisInSolid * particleCount
        cur.nVert = self.kVertsInSolid * particleCount
        self.m_knots[knotIndex] = cur

    set_geometry_space_for_knot = SetGeometrySpaceForKnot

    def CreateParticleGeometry(
        self, knotIndex: int, particleIndex: int, pos: Vec3, size: float
    ):
        cur = self.m_knots[knotIndex]
        vertIndex = cur.iVert + particleIndex * self.kVertsInSolid * self.NS
        triIndex = cur.iTri + particleIndex * self.kTrisInSolid * self.NS
        salt = self.CalculateSalt(knotIndex, particleIndex)

        if self.m_Desc.m_RandomizeAlpha:
            alpha = self.m_rng.In01(salt + self.kSaltAlpha)
        else:
            alpha = self.m_Desc.m_Opacity * lerp(
                self.m_Desc.m_PressureOpacityRange.x,
                self.m_Desc.m_PressureOpacityRange.y,
                cur.smoothedPressure,
            )

        randomOffset = (
            self.m_rng.OnUnitSphere(salt + self.kSaltOnSphere)
            * size
            * self.m_ParticleSizeScale
        )
        center = pos + randomOffset
        randomDirection = self.m_rng.Rotation(salt + self.kSaltRotation)
        upOffset = randomDirection * (Vec3.up * size * 0.5)
        rightOffset = randomDirection * (Vec3.right * size * 0.5)

        self.SetTri(triIndex, vertIndex, 0, self.kBr, self.kBl, self.kFl)
        self.SetTri(triIndex, vertIndex, 1, self.kBr, self.kFl, self.kFr)

        self.SetVert(
            vertIndex, self.kBr, center - upOffset + rightOffset,
            center, self.m_Color, alpha,
        )
        self.SetVert(
            vertIndex, self.kBl, center - upOffset - rightOffset,
            center, self.m_Color, alpha,
        )
        self.SetVert(
            vertIndex, self.kFr, center + upOffset + rightOffset,
            center, self.m_Color, alpha,
        )
        self.SetVert(
            vertIndex, self.kFl, center + upOffset - rightOffset,
            center, self.m_Color, alpha,
        )

        knotCreationTimeSinceLevelLoad = self.GetKnotCreationTimeSinceLevelLoad(cur)
        time = -knotCreationTimeSinceLevelLoad if self.m_PreviewMode else knotCreationTimeSinceLevelLoad
        halfRotateRange = self.m_Desc.m_ParticleInitialRotationRange / 2.0
        rotation = self.m_rng.InRange(
            salt + self.kSaltRoll, -halfRotateRange, halfRotateRange
        ) * DEG2RAD

        uv0 = Vec4(0.0, 0.0, rotation, time)
        uv1 = pos

        if self.m_Desc.m_TextureAtlasV > 1:
            rand = self.m_rng.InIntRange(salt + self.kSaltAtlas, 0, 4)
            offset = self.m_TextureAtlas00
            if rand == 1:
                offset = self.m_TextureAtlas50
            elif rand == 2:
                offset = self.m_TextureAtlas05
            elif rand == 3:
                offset = self.m_TextureAtlas55
            self.SetUv0(vertIndex, self.kBl, self.m_TextureAtlas00 + offset + uv0)
            self.SetUv0(vertIndex, self.kFl, self.m_TextureAtlas50 + offset + uv0)
            self.SetUv0(vertIndex, self.kBr, self.m_TextureAtlas05 + offset + uv0)
            self.SetUv0(vertIndex, self.kFr, self.m_TextureAtlas55 + offset + uv0)
        else:
            self.SetUv0(vertIndex, self.kBl, uv0 + (self.m_TextureAtlas00 * 2.0))
            self.SetUv0(vertIndex, self.kFl, uv0 + (self.m_TextureAtlas50 * 2.0))
            self.SetUv0(vertIndex, self.kBr, uv0 + (self.m_TextureAtlas05 * 2.0))
            self.SetUv0(vertIndex, self.kFr, uv0 + (self.m_TextureAtlas55 * 2.0))
        self.SetUv1(vertIndex, self.kBl, uv1)
        self.SetUv1(vertIndex, self.kFl, uv1)
        self.SetUv1(vertIndex, self.kBr, uv1)
        self.SetUv1(vertIndex, self.kFr, uv1)

    create_particle_geometry = CreateParticleGeometry

    @staticmethod
    def unpack_particle_quads(mesh: MeshData) -> List[ParticleQuadData]:
        """Unpack particle quads from a finalized ``GeniusParticlesBrush`` mesh."""
        if mesh is None or mesh.num_verts == 0:
            return []
        if mesh.num_verts % GeniusParticlesBrush.kVertsInSolid != 0:
            raise ValueError(
                f"Expected vertex count divisible by 4, got {mesh.num_verts}"
            )
        if mesh.normals is None or mesh.uv0 is None or mesh.uv1 is None or mesh.colors is None:
            raise ValueError("Particle mesh is missing required normals/uv0/uv1/colors")
        quads: List[ParticleQuadData] = []
        n_quads = mesh.num_verts // 4
        for q in range(n_quads):
            base = q * 4
            uv_xy = mesh.uv0[base : base + 4, :2]
            quads.append(
                ParticleQuadData(
                    corners=mesh.vertices[base : base + 4].copy(),
                    center=mesh.normals[base].copy(),
                    origin=mesh.uv1[base].copy(),
                    rotation_rad=float(mesh.uv0[base, 2]),
                    birth_time=float(mesh.uv0[base, 3]),
                    uv_min=uv_xy.min(axis=0).copy(),
                    uv_max=uv_xy.max(axis=0).copy(),
                    color=mesh.colors[base].copy(),
                )
            )
        return quads


__all__ = ["GeniusParticlesBrush", "ParticleQuadData"]
