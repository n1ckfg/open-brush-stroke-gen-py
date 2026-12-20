"""Tests for GeometryPool, MeshData and the OBJ exporter."""

from __future__ import annotations

import numpy as np
import pytest

from openbrush.export import mesh_to_obj_string, write_obj
from openbrush.geometry_pool import (
    GeometryPool,
    MeshData,
    Semantic,
    TexcoordData,
    TexcoordInfo,
    VertexLayout,
)
from openbrush.math3d import Color32, Quat, TrTransform, Vec2, Vec3, Vec4


def _make_quad_pool():
    layout = VertexLayout(
        texcoord0=TexcoordInfo(3, Semantic.XyIsUvZIsDistance),
        texcoord1=TexcoordInfo(0, Semantic.Unspecified),
        texcoord2=TexcoordInfo(0, Semantic.Unspecified),
        bUseNormals=True,
        normalSemantic=Semantic.Unspecified,
        bUseColors=True,
        bUseTangents=True,
    )
    pool = GeometryPool()
    pool.Layout = layout
    pool.m_Vertices = [
        Vec3(0, 0, 0),
        Vec3(1, 0, 0),
        Vec3(0, 1, 0),
        Vec3(1, 1, 0),
    ]
    pool.m_Normals = [Vec3(0, 0, 1)] * 4
    pool.m_Colors = [Color32(255, 0, 0, 255)] * 4
    pool.m_Tangents = [Vec4(1, 0, 0, 1)] * 4
    pool.m_Texcoord0.v3 = [Vec3(x, y, 2.0) for x, y in [(0, 0), (1, 0), (0, 1), (1, 1)]]
    pool.m_Tris = [0, 1, 2, 1, 3, 2]
    return pool


def test_geometry_pool_default_layout_and_reset():
    pool = GeometryPool()
    assert pool.NumVerts == 0
    assert pool.NumTriIndices == 0
    assert pool.Layout.texcoord0.size == 2
    assert pool.Layout.bUseNormals and pool.Layout.bUseColors and pool.Layout.bUseTangents
    pool.NumVerts = 3
    assert pool.NumVerts == 3
    assert len(pool.m_Normals) == 3
    assert len(pool.m_Colors) == 3
    assert len(pool.m_Tangents) == 3
    assert len(pool.m_Texcoord0.v2) == 3
    pool.NumVerts = 1
    assert pool.NumVerts == 1
    assert len(pool.m_Normals) == 1
    pool.reset(False)
    assert pool.NumVerts == 0
    assert pool.Layout.texcoord0.size == 2
    # Keep-layout reset preserves custom layout.
    pool.Layout = _make_quad_pool().Layout
    pool.m_Vertices = [Vec3(1, 2, 3)]
    pool.reset(True)
    assert pool.NumVerts == 0
    assert pool.Layout.bUseNormals and pool.Layout.texcoord0.size == 3


def test_geometry_pool_num_verts_extends_texcoord_sizes():
    pool = GeometryPool()
    layout = pool.Layout
    layout.texcoord1 = TexcoordInfo(3, Semantic.Unspecified)
    pool.Layout = VertexLayout(
        texcoord0=TexcoordInfo(0, Semantic.Unspecified),
        texcoord1=TexcoordInfo(3, Semantic.Unspecified),
        texcoord2=TexcoordInfo(4, Semantic.Unspecified),
        bUseNormals=True,
        bUseColors=False,
        bUseTangents=False,
    )
    pool.NumVerts = 2
    assert len(pool.m_Texcoord1.v3) == 2
    assert len(pool.m_Texcoord2.v4) == 2
    assert len(pool.m_Colors) == 0
    assert pool.m_Texcoord2.v4[0] == Vec4(0, 0, 0, 0)


def test_geometry_pool_shift_forward():
    pool = _make_quad_pool()
    pool.append_pool(pool, 0, 4, 0, 6)
    assert pool.NumVerts == 8
    assert pool.NumTriIndices == 12
    assert pool.m_Tris[6:] == [4, 5, 6, 5, 7, 6]

    # C# ShiftForward removes `tris * 3` indices (its `tris` argument is
    # misleadingly named) and rebases remaining indices by `verts`.
    pool.shift_forward(4, 3)
    assert pool.NumVerts == 4
    assert len(pool.m_Normals) == 4
    assert len(pool.m_Texcoord0.v3) == 4
    assert pool.m_Tris == [1, 3, 2]
    assert pool.m_Vertices[0] == Vec3(0, 0, 0)
    assert pool.m_Colors == [Color32(255, 0, 0, 255)] * 4

    with pytest.raises(IndexError):
        pool.shift_forward(99, 0)
    with pytest.raises(IndexError):
        pool.shift_forward(0, 99)


def test_geometry_pool_append_with_transform_and_mesh_data():
    pool = _make_quad_pool()
    other = _make_quad_pool()
    xf = TrTransform.TRS(Vec3(10, 0, 0), Quat.angle_axis(90, Vec3.up), 2.0)
    pool.append_pool(other, 0, 4, 0, 6, left_transform=xf)
    assert pool.NumVerts == 8
    assert pool.NumTriIndices == 12
    # Second copy was transformed: (1,0,0)*2 -> (0,0,-2) + (10,0,0).
    assert pool.m_Vertices[4] == pytest.approx(Vec3(10, 0, 0), abs=1e-12)
    assert pool.m_Vertices[5] == pytest.approx(Vec3(10, 0, -2), abs=1e-12)
    # Normal rotated, tangent rotated (w preserved), uv.z scaled by xf.scale.
    assert pool.m_Normals[4] == pytest.approx(Vec3(1, 0, 0), abs=1e-12)
    assert pool.m_Tangents[4] == pytest.approx(Vec4(0, 0, -1, 1), abs=1e-12)
    assert pool.m_Texcoord0.v3[4] == pytest.approx(Vec3(0, 0, 4.0), abs=1e-12)
    # Triangles offset by 4.
    assert pool.m_Tris[6:] == [4, 5, 6, 5, 7, 6]
    assert pool.verify_sizes()

    mesh = pool.to_mesh_data()
    assert isinstance(mesh, MeshData)
    assert mesh.num_verts == 8
    assert mesh.num_tris == 4
    assert mesh.vertices.dtype == np.float32
    assert mesh.colors.dtype == np.uint8
    assert mesh.uv0.shape == (8, 3)
    assert mesh.uv1 is None and mesh.uv2 is None
    assert mesh.bounds_min == pytest.approx(np.array([0, 0, -2], dtype=np.float32))
    assert mesh.bounds_max == pytest.approx(np.array([10, 2, 0], dtype=np.float32))
    assert mesh.indices.tolist() == [0, 1, 2, 1, 3, 2, 4, 5, 6, 5, 7, 6]

    # Range copy subtracts start_vert from indices.
    sub = pool.copy_range_to_mesh(4, 4, 6, 6)
    assert sub.num_verts == 4
    assert sub.triangles.tolist() == [[0, 1, 2], [1, 3, 2]]
    assert sub.vertices[0] == pytest.approx(np.array([10, 0, 0], dtype=np.float32))

    # Layout mismatch is rejected.
    bad = GeometryPool()
    with pytest.raises(ValueError):
        pool.append_pool(bad, 0, 0, 0, 0)


def test_geometry_pool_clone_and_from_mesh_data():
    pool = _make_quad_pool()
    clone = pool.clone()
    assert clone.NumVerts == 4 and clone.NumTriIndices == 6
    assert clone.m_Vertices == pool.m_Vertices
    assert clone.m_Texcoord0.v3 == pool.m_Texcoord0.v3
    mesh = pool.to_mesh_data()
    rebuilt = GeometryPool.from_mesh_data(mesh)
    assert rebuilt.NumVerts == 4 and rebuilt.m_Tris == pool.m_Tris
    assert rebuilt.m_Colors == pool.m_Colors


def test_obj_export(tmp_path):
    mesh = _make_quad_pool().to_mesh_data()
    text = mesh_to_obj_string(mesh, object_name="quad")
    lines = text.splitlines()
    assert lines[0].startswith("#")
    assert "o quad" in lines
    assert sum(1 for l in lines if l.startswith("v ")) == 4
    assert sum(1 for l in lines if l.startswith("vt ")) == 4
    assert sum(1 for l in lines if l.startswith("vn ")) == 4
    faces = [l for l in lines if l.startswith("f ")]
    assert faces == [
        "f 1/1/1 2/2/2 3/3/3",
        "f 2/2/2 4/4/4 3/3/3",
    ]

    out = tmp_path / "sub" / "quad.obj"
    returned = write_obj(mesh, out, object_name="quad")
    assert out.read_text(encoding="utf-8") == returned
    assert returned == text

    # Plain path with no normals/uvs falls back to bare indices.
    plain = MeshData(
        vertices=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32),
        triangles=np.array([[0, 1, 2]], dtype=np.int32),
        layout=VertexLayout(),
    )
    assert "f 1 2 3" in mesh_to_obj_string(plain)
