"""Shared helpers for the pytest suite (not itself a test module)."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Iterable, List, Optional

import numpy as np
import pytest

from openbrush.canvas import Canvas, Pointer
from openbrush.catalog import BrushCatalog, BrushDescriptor
from openbrush.math3d import Color, Quat, TrTransform, Vec3
from openbrush.stroke import ControlPoint, Stroke

INK_GUID = "f5c336cf-5108-4b40-ade9-c687504385ab"
SINGLE_SIDED_GUID = "f0a2298a-be80-432c-9fee-a86dcc06f4f9"
MARKER_GUID = "429ed64a-4e97-4466-84d3-145a861ef684"
WIREFRAME_GUID = "2c1a6a63-6552-4d23-86d7-58f6fba8581b"

QUAD_STRIP_CLASSES = frozenset(
    {
        "QuadStripBrush",
        "QuadStripBrushStretchUV",
        "QuadStripBrushDistanceUV",
        "QuadStripUnitizedUVBrush",
    }
)

GEOMETRY_CLASSES = frozenset(
    {
        "GeometryBrush",
        "FlatGeometryBrush",
        "ThickGeometryBrush",
        "TubeBrush",
        "SprayBrush",
        "MidpointPlusLifetimeSprayBrush",
        "GeniusParticlesBrush",
        "HullBrush",
        "ConcaveHullBrush",
        "SliceBrush",
        "SquareBrush",
        "Square3DPrintBrush",
        "PrintableBrush",
        "TetraBrush",
        "BubbleWandBrush",
    }
)

LAYOUT_ONLY_CLASSES = frozenset(
    {
        "BlocksBrushScript",
        "EnvironmentBrushScript",
        "PbrBrushScript",
        "SvgBrushScript",
    }
)

IMPLEMENTED_CLASSES = QUAD_STRIP_CLASSES | (GEOMETRY_CLASSES - {"GeometryBrush"}) | LAYOUT_ONLY_CLASSES


def get_desc(name_or_guid: str) -> BrushDescriptor:
    BrushCatalog.init()
    desc = BrushCatalog.get_brush(name_or_guid)
    if desc is None:
        desc = BrushCatalog.get_brush_by_name(name_or_guid)
    assert desc is not None, f"brush not found: {name_or_guid}"
    return desc


def make_circle_control_points(
    segments: int = 32, radius: float = 1.5
) -> List[ControlPoint]:
    """Exact MinimalExample.DrawCircle control point path."""
    path = []
    for i in range(segments):
        angle = i * 2.0 * math.pi / segments
        position = Vec3(math.cos(angle) * radius, math.sin(angle) * radius, 0.0)
        rotation = Quat.look_rotation(Vec3.forward, position)
        path.append(TrTransform.TRS(position, rotation, 1.0))

    control_points: List[ControlPoint] = []
    for vertex_index in range(len(path) - 1):
        control_points.append(
            ControlPoint(
                m_Pos=path[vertex_index].translation,
                m_Orient=path[vertex_index].rotation,
                m_Pressure=path[vertex_index].scale,
                m_TimestampMs=vertex_index,
            )
        )
    return control_points


def make_curve_control_points() -> List[ControlPoint]:
    """A 3D squiggle with a sharp reversal and varying pressure."""
    pts = [
        Vec3(0.0, 0.0, 0.0),
        Vec3(0.20, 0.05, 0.10),
        Vec3(0.45, -0.05, 0.20),
        Vec3(0.75, 0.15, 0.10),
        Vec3(0.50, -0.20, 0.30),
        Vec3(0.10, 0.10, 0.50),
        Vec3(0.90, 0.40, 0.20),
        Vec3(-0.20, 0.30, 0.10),
        Vec3(0.05, -0.25, 0.35),
        Vec3(0.60, 0.10, 0.05),
        Vec3(0.35, 0.35, -0.10),
    ]
    cps: List[ControlPoint] = []
    pressures = (1.0, 0.75, 0.5, 0.9, 1.0, 0.6, 0.8, 0.4, 1.0, 0.7, 1.0)
    for i, pos in enumerate(pts):
        nxt = pts[min(i + 1, len(pts) - 1)]
        delta = nxt - pos
        fwd = delta.normalized if delta.magnitude > 1e-6 else Vec3.forward
        rot = Quat.look_rotation(fwd, Vec3.up)
        cps.append(ControlPoint(pos, rot, pressures[i], i))
    return cps


def make_stroke(
    desc: BrushDescriptor,
    canvas: Canvas,
    control_points: Optional[Iterable[ControlPoint]] = None,
    *,
    color: Color = Color.blue,
    seed: int = 0,
    brush_size: float = 1.0,
    brush_scale: float = 1.0,
) -> Stroke:
    cps = list(control_points) if control_points is not None else make_circle_control_points()
    stroke = Stroke()
    stroke.m_Type = Stroke.Type.NotCreated
    stroke.m_IntendedCanvas = canvas
    stroke.m_BrushGuid = desc.brush_guid
    stroke.m_BrushScale = brush_scale
    stroke.m_BrushSize = brush_size
    stroke.m_Color = color
    stroke.m_Seed = seed
    stroke.m_ControlPoints = cps
    stroke.m_ControlPointsToDrop = [False] * len(cps)
    return stroke


def recreate_stroke(
    desc: BrushDescriptor,
    control_points: Optional[Iterable[ControlPoint]] = None,
    *,
    color: Color = Color.blue,
    seed: int = 0,
    brush_size: float = 1.0,
    brush_scale: float = 1.0,
):
    """Recreate a stroke and return ``(stroke, mesh, brush)``."""
    canvas = Canvas()
    stroke = make_stroke(
        desc,
        canvas,
        control_points,
        color=color,
        seed=seed,
        brush_size=brush_size,
        brush_scale=brush_scale,
    )
    pointer = Pointer(canvas)
    mesh = stroke.Recreate(pointer, TrTransform.identity, canvas)
    assert mesh is not None
    return stroke, mesh, stroke.m_Brush


def recreate_mesh(
    desc: BrushDescriptor,
    control_points: Optional[Iterable[ControlPoint]] = None,
    *,
    color: Color = Color.blue,
    seed: int = 0,
    brush_size: float = 1.0,
    brush_scale: float = 1.0,
):
    _, mesh, _ = recreate_stroke(
        desc,
        control_points,
        color=color,
        seed=seed,
        brush_size=brush_size,
        brush_scale=brush_scale,
    )
    return mesh


def mesh_checksum(mesh) -> str:
    h = hashlib.sha256()
    arrays = [
        ("vertices", mesh.vertices, "<f4"),
        ("triangles", mesh.triangles, "<i4"),
        ("normals", mesh.normals, "<f4"),
        ("colors", mesh.colors, "u1"),
        ("tangents", mesh.tangents, "<f4"),
        ("uv0", mesh.uv0, "<f4"),
    ]
    for name, arr, dtype in arrays:
        a = np.ascontiguousarray(arr, dtype=dtype)
        h.update(name.encode("ascii"))
        h.update(str(a.shape).encode("ascii"))
        h.update(a.tobytes())
    h.update(mesh.layout.describe().encode("ascii"))
    return h.hexdigest()


def full_mesh_checksum(mesh) -> str:
    """SHA-256 over every mesh channel (including uv1/uv2 and layout flags).

    The Phase 1a ``mesh_checksum`` digest is intentionally preserved for the
    recorded Ink regression; this helper covers the additional GeometryBrush
    channels (uv1, normal semantic, vertex-id/FBX flags).
    """
    h = hashlib.sha256()
    arrays = [
        ("vertices", mesh.vertices, "<f4"),
        ("triangles", mesh.triangles, "<i4"),
        ("normals", mesh.normals, "<f4"),
        ("colors", mesh.colors, "u1"),
        ("tangents", mesh.tangents, "<f4"),
        ("uv0", mesh.uv0, "<f4"),
        ("uv1", mesh.uv1, "<f4"),
        ("uv2", mesh.uv2, "<f4"),
    ]
    for name, arr, dtype in arrays:
        h.update(name.encode("ascii"))
        if arr is None:
            h.update(b"None")
            continue
        a = np.ascontiguousarray(arr, dtype=dtype)
        h.update(str(a.shape).encode("ascii"))
        h.update(a.tobytes())
    layout = mesh.layout
    h.update(layout.describe().encode("ascii"))
    flags = (
        layout.texcoord0.size,
        int(layout.texcoord0.semantic),
        layout.texcoord1.size,
        int(layout.texcoord1.semantic),
        layout.texcoord2.size,
        int(layout.texcoord2.semantic),
        bool(layout.bUseNormals),
        int(layout.normalSemantic),
        bool(layout.bUseColors),
        bool(layout.bUseTangents),
        bool(layout.bUseVertexIds),
        bool(layout.bFbxExportNormalAsTexcoord1),
    )
    h.update(repr(flags).encode("ascii"))
    return h.hexdigest()


def assert_mesh_matches_layout(mesh, layout, desc_name: str = "") -> None:
    """Assert mesh arrays/channels exactly match the given VertexLayout."""
    tag = f"{desc_name}: " if desc_name else ""
    ml = mesh.layout
    assert ml.texcoord0 == layout.texcoord0, f"{tag}texcoord0 {ml.texcoord0} != {layout.texcoord0}"
    assert ml.texcoord1 == layout.texcoord1, f"{tag}texcoord1 {ml.texcoord1} != {layout.texcoord1}"
    assert ml.texcoord2 == layout.texcoord2, f"{tag}texcoord2 {ml.texcoord2} != {layout.texcoord2}"
    assert ml.bUseNormals == layout.bUseNormals, f"{tag}bUseNormals"
    assert int(ml.normalSemantic) == int(layout.normalSemantic), f"{tag}normalSemantic"
    assert ml.bUseColors == layout.bUseColors, f"{tag}bUseColors"
    assert ml.bUseTangents == layout.bUseTangents, f"{tag}bUseTangents"
    assert ml.bUseVertexIds == layout.bUseVertexIds, f"{tag}bUseVertexIds"
    assert (
        ml.bFbxExportNormalAsTexcoord1 == layout.bFbxExportNormalAsTexcoord1
    ), f"{tag}bFbxExportNormalAsTexcoord1"

    n = mesh.num_verts
    for idx, (attr, info) in enumerate(
        (
            ("uv0", layout.texcoord0),
            ("uv1", layout.texcoord1),
            ("uv2", layout.texcoord2),
        )
    ):
        arr = getattr(mesh, attr)
        if info.size == 0:
            assert arr is None, f"{tag}{attr} should be None for size 0"
        else:
            assert arr is not None, f"{tag}{attr} missing"
            assert arr.shape == (n, info.size), f"{tag}{attr} shape {arr.shape}"
            assert arr.dtype == np.float32, f"{tag}{attr} dtype {arr.dtype}"
            assert np.isfinite(arr).all(), f"{tag}{attr} non-finite"

    if layout.bUseNormals:
        assert mesh.normals is not None and mesh.normals.shape == (n, 3)
        assert mesh.normals.dtype == np.float32
        assert np.isfinite(mesh.normals).all(), f"{tag}normals non-finite"
    else:
        assert mesh.normals is None, f"{tag}normals should be None"
    if layout.bUseColors:
        assert mesh.colors is not None and mesh.colors.shape == (n, 4)
        assert mesh.colors.dtype == np.uint8
    else:
        assert mesh.colors is None, f"{tag}colors should be None"
    if layout.bUseTangents:
        assert mesh.tangents is not None and mesh.tangents.shape == (n, 4)
        assert mesh.tangents.dtype == np.float32
        assert np.isfinite(mesh.tangents).all(), f"{tag}tangents non-finite"
    else:
        assert mesh.tangents is None, f"{tag}tangents should be None"


def assert_valid_mesh(mesh, desc_name: str = "") -> None:
    """Validate a generated MeshData: non-empty, finite, valid indices/bounds."""
    tag = f"{desc_name}: " if desc_name else ""
    assert mesh is not None, f"{tag}mesh is None"
    assert mesh.num_verts > 0, f"{tag}no vertices"
    assert mesh.num_tris > 0, f"{tag}no triangles"
    assert mesh.vertices.dtype == np.float32, f"{tag}vertices dtype"
    assert mesh.vertices.shape == (mesh.num_verts, 3), f"{tag}vertices shape"
    assert np.isfinite(mesh.vertices).all(), f"{tag}non-finite vertices"
    assert mesh.triangles.dtype == np.int32, f"{tag}triangles dtype"
    assert mesh.triangles.shape == (mesh.num_tris, 3), f"{tag}triangles shape"
    assert mesh.triangles.min() >= 0, f"{tag}negative index"
    assert mesh.triangles.max() < mesh.num_verts, f"{tag}index out of range"
    assert_mesh_matches_layout(mesh, mesh.layout, desc_name)
    assert mesh.bounds_min is not None and mesh.bounds_max is not None
    assert mesh.bounds_min.shape == (3,) and mesh.bounds_max.shape == (3,)
    assert np.isfinite(mesh.bounds_min).all(), f"{tag}non-finite bounds_min"
    assert np.isfinite(mesh.bounds_max).all(), f"{tag}non-finite bounds_max"
    assert np.all(mesh.bounds_max >= mesh.bounds_min), f"{tag}bounds inverted"


def assert_double_sided_pairing(
    mesh, ns: int, double_sided: bool, desc_name: str = ""
) -> None:
    """Verify vertex-pair and triangle-pair layout against GeometryBrush NS."""
    tag = f"{desc_name}: " if desc_name else ""
    assert ns in (1, 2), f"{tag}invalid NS {ns}"
    assert double_sided == (ns == 2), f"{tag}NS/double-sided mismatch"
    if not double_sided:
        return
    n = mesh.num_verts
    assert n % 2 == 0, f"{tag}NS=2 vert count not even"
    assert np.array_equal(mesh.vertices[0::2], mesh.vertices[1::2]) or np.array_equal(
        mesh.vertices[0::2].view(np.uint32), mesh.vertices[1::2].view(np.uint32)
    ), f"{tag}paired vertex positions differ"
    assert np.allclose(mesh.normals[0::2], -mesh.normals[1::2], atol=1e-6), (
        f"{tag}paired normals are not opposite"
    )
    assert np.array_equal(mesh.colors[0::2], mesh.colors[1::2]), (
        f"{tag}paired vertex colors differ"
    )
    if mesh.tangents is not None:
        assert np.allclose(
            mesh.tangents[0::2, :3], mesh.tangents[1::2, :3], atol=1e-6
        ), f"{tag}paired tangent xyz differ"
        assert np.allclose(
            mesh.tangents[0::2, 3], -mesh.tangents[1::2, 3], atol=1e-6
        ), f"{tag}paired tangent w not opposite"
    for attr in ("uv0", "uv1", "uv2"):
        arr = getattr(mesh, attr)
        if arr is not None:
            assert np.array_equal(arr[0::2], arr[1::2]), (
                f"{tag}paired {attr} differ"
            )
    tris = mesh.triangles
    assert tris.shape[0] % 2 == 0, f"{tag}NS=2 triangle count not even"
    for k in range(0, tris.shape[0], 2):
        front = tris[k]
        back = tris[k + 1]
        assert np.all(front % 2 == 0), f"{tag}front triangle {k} uses back vertex"
        assert back.tolist() == [
            int(front[2]) + 1,
            int(front[1]) + 1,
            int(front[0]) + 1,
        ], f"{tag}back triangle {k + 1} does not mirror front"


def assert_pressure_size_sanity(brush, desc: BrushDescriptor, desc_name: str = "") -> None:
    """Sanity-check PressuredSize and GetSpawnInterval across pressure values."""
    tag = f"{desc_name}: " if desc_name else ""
    pressures = (0.0, 0.25, 0.5, 0.75, 1.0)
    sizes = []
    spawns = []
    for p in pressures:
        s = brush.PressuredSize(p)
        assert math.isfinite(s), f"{tag}non-finite PressuredSize({p})"
        assert s >= 0.0, f"{tag}negative PressuredSize({p})"
        spawn = brush.GetSpawnInterval(p)
        assert math.isfinite(spawn), f"{tag}non-finite GetSpawnInterval({p})"
        assert spawn >= 0.0, f"{tag}negative GetSpawnInterval({p})"
        sizes.append(s)
        spawns.append(spawn)
    if desc.m_PressureSizeRange.x <= desc.m_PressureSizeRange.y:
        for a, b in zip(sizes, sizes[1:]):
            assert b >= a - 1e-12, f"{tag}PressuredSize not monotonic"
    expected_full = brush.BaseSize_LS
    assert sizes[-1] == pytest.approx(expected_full, rel=1e-6, abs=1e-12), (
        f"{tag}PressuredSize(1) != BaseSize_LS"
    )
    # Positive pressure / base size gives positive spawn interval.
    if brush.BaseSize_LS > 0.0 and desc.m_PressureSizeRange.y > 0.0:
        assert spawns[-1] > 0.0, f"{tag}GetSpawnInterval(1) not positive"
    return sizes, spawns


def repo_root() -> Path:
    return Path(__file__).resolve().parents[1]
