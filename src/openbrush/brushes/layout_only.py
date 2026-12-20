"""Layout-only brush scripts (Blocks, Environment, PBR, SVG).

In Unity Open Brush these classes exist purely to declare a
``GeometryPool.VertexLayout`` for imported/procedural geometry; they do not
generate stroke triangles from control points.
"""

from __future__ import annotations

from ..geometry_pool import GeometryPool, MeshData, Semantic, TexcoordInfo, VertexLayout
from ..math3d import TrTransform
from .base import BaseBrushScript


class LayoutOnlyBrushScript(BaseBrushScript):
    """Base for Unity brush scripts that only declare a VertexLayout."""

    IS_LAYOUT_ONLY = True

    def __init__(self):
        super().__init__(b_can_batch=True)
        self.mesh_data: MeshData | None = None

    def InitBrush(self, desc, localPointerXf: TrTransform):
        super().InitBrush(desc, localPointerXf)

    init_brush = InitBrush

    def UpdatePositionImpl(self, vPos, ori, fPressure) -> bool:
        return True

    update_position_impl = UpdatePositionImpl

    def GetNumUsedVerts(self) -> int:
        return 0

    get_num_used_verts = GetNumUsedVerts

    def GetSpawnInterval(self, pressure01: float) -> float:
        return 0.0

    get_spawn_interval = GetSpawnInterval

    def ShouldDiscard(self) -> bool:
        return True

    should_discard = ShouldDiscard

    def IsOutOfVerts(self) -> bool:
        return False

    is_out_of_verts = IsOutOfVerts

    def ApplyChangesToVisuals(self) -> None:
        return None

    apply_changes_to_visuals = ApplyChangesToVisuals

    def FinalizeSolitaryBrush(self) -> MeshData:
        layout = self.GetVertexLayout(self.m_Desc)
        pool = GeometryPool()
        pool.Layout = layout
        mesh = pool.to_mesh_data()
        mesh.recalculate_bounds()
        self.mesh_data = mesh
        return mesh

    finalize_solitary_brush = FinalizeSolitaryBrush


class BlocksBrushScript(LayoutOnlyBrushScript):
    """Port of Assets/Scripts/Brushes/BlocksBrushScript.cs."""

    PREFAB_CLASS = "BlocksBrushScript"
    CSHARP_SOURCE = "Assets/Scripts/Brushes/BlocksBrushScript.cs"

    def GetVertexLayout(self, desc) -> VertexLayout:
        return VertexLayout(
            bUseColors=True,
            bUseNormals=True,
            bUseTangents=False,
            bUseVertexIds=False,
        )

    get_vertex_layout = GetVertexLayout


class EnvironmentBrushScript(LayoutOnlyBrushScript):
    """Port of Assets/Scripts/Brushes/EnvironmentBrushScript.cs."""

    PREFAB_CLASS = "EnvironmentBrushScript"
    CSHARP_SOURCE = "Assets/Scripts/Brushes/EnvironmentBrushScript.cs"

    def __init__(self):
        super().__init__()
        self.m_UvSetCount: int = 0

    def InitBrush(self, desc, localPointerXf: TrTransform):
        super().InitBrush(desc, localPointerXf)
        self.m_UvSetCount = int(getattr(desc, "m_UvSetCount", 0) or 0)

    init_brush = InitBrush

    def GetVertexLayout(self, desc) -> VertexLayout:
        uv_count = (
            int(getattr(desc, "m_UvSetCount", self.m_UvSetCount) or 0)
            if desc is not None
            else self.m_UvSetCount
        )
        return VertexLayout(
            texcoord0=TexcoordInfo(2, Semantic.XyIsUv),
            texcoord1=TexcoordInfo(2 if uv_count == 1 else 0, Semantic.XyIsUv),
            bUseNormals=True,
            bUseColors=True,
            bUseTangents=False,
        )

    get_vertex_layout = GetVertexLayout


class PbrBrushScript(LayoutOnlyBrushScript):
    """Port of Assets/Scripts/Brushes/PbrBrushScript.cs."""

    PREFAB_CLASS = "PbrBrushScript"
    CSHARP_SOURCE = "Assets/Scripts/Brushes/PbrBrushScript.cs"

    def GetVertexLayout(self, desc) -> VertexLayout:
        return VertexLayout(
            texcoord0=TexcoordInfo(2, Semantic.XyIsUv),
            bUseNormals=True,
            bUseColors=True,
            bUseTangents=False,
        )

    get_vertex_layout = GetVertexLayout


class SvgBrushScript(LayoutOnlyBrushScript):
    """Port of Assets/Scripts/Brushes/SvgBrushScript.cs."""

    PREFAB_CLASS = "SvgBrushScript"
    CSHARP_SOURCE = "Assets/Scripts/Brushes/SvgBrushScript.cs"

    def GetVertexLayout(self, desc) -> VertexLayout:
        return VertexLayout(
            texcoord0=TexcoordInfo(2, Semantic.XyIsUv),
            bUseNormals=False,
            bUseColors=True,
            bUseTangents=False,
        )

    get_vertex_layout = GetVertexLayout


__all__ = [
    "LayoutOnlyBrushScript",
    "BlocksBrushScript",
    "EnvironmentBrushScript",
    "PbrBrushScript",
    "SvgBrushScript",
]
