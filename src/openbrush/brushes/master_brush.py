"""Port of Assets/Scripts/Brushes/MasterBrush.cs."""

from __future__ import annotations

from typing import List, Optional

from ..geometry_pool import VertexLayout
from ..math3d import Color32, Vec2, Vec3, Vec4


class MasterBrush:
    """Fixed-size 1000-quad (6000-vertex) scratch geometry buffer."""

    kActiveStrokeQuads = 1000

    def __init__(self):
        num_quads = MasterBrush.kActiveStrokeQuads
        self.m_NumVerts = num_quads * 6
        self.m_Vertices: List[Vec3] = [Vec3.zero] * self.m_NumVerts
        self.m_Tris: List[int] = list(range(self.m_NumVerts))
        self.m_Normals: List[Vec3] = [Vec3.up] * self.m_NumVerts
        self.m_UVs: List[Vec2] = [Vec2.zero] * self.m_NumVerts
        self.m_UVWs: List[Vec3] = [Vec3.zero] * self.m_NumVerts
        self.m_Colors: List[Color32] = [Color32.white] * self.m_NumVerts
        self.m_Tangents: List[Vec4] = [Vec4.zero] * self.m_NumVerts
        self._vertex_layout: Optional[VertexLayout] = None

        quad_uvs = (
            Vec2(0.0, 0.0),
            Vec2(1.0, 0.0),
            Vec2(0.0, 1.0),
            Vec2(0.0, 1.0),
            Vec2(1.0, 0.0),
            Vec2(1.0, 1.0),
        )
        for i in range(num_quads):
            base = i * 6
            for j in range(6):
                idx = base + j
                uv = quad_uvs[j]
                self.m_UVs[idx] = Vec2(uv.x, uv.y)
                self.m_UVWs[idx] = Vec3(uv.x, uv.y, 0.0)
                self.m_Vertices[idx] = Vec3.zero
                self.m_Normals[idx] = Vec3.up
                self.m_Tris[idx] = idx
                self.m_Colors[idx] = Color32.white
                self.m_Tangents[idx] = Vec4.zero

    @property
    def NumVerts(self) -> int:
        return self.m_NumVerts

    num_verts = NumVerts

    @property
    def VertexLayout(self) -> Optional[VertexLayout]:
        return self._vertex_layout

    @VertexLayout.setter
    def VertexLayout(self, value: Optional[VertexLayout]):
        if value is not None:
            if value.texcoord0.size not in (2, 3):
                raise ValueError("MasterBrush requires uv0 size 2 or 3")
            if value.texcoord1.size != 0:
                raise ValueError("MasterBrush requires texcoord1 size 0")
        self._vertex_layout = value

    def Reset(self, numVerts: int = -1):
        count = self.m_NumVerts if numVerts < 0 else numVerts
        for i in range(count):
            self.m_Vertices[i] = Vec3.zero
        self._vertex_layout = None

    reset = Reset

    def OnPoolPut(self):
        pass

    def OnPoolGet(self):
        self.Reset()
