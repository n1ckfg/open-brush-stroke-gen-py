"""Tests for QuadStrip brush family generation and lifecycle."""

from __future__ import annotations

import math

import numpy as np
import pytest

from helpers import (
    IMPLEMENTED_CLASSES,
    QUAD_STRIP_CLASSES,
    INK_GUID,
    MARKER_GUID,
    SINGLE_SIDED_GUID,
    WIREFRAME_GUID,
    get_desc,
    make_circle_control_points,
    make_curve_control_points,
    make_stroke,
    mesh_checksum,
    recreate_mesh,
)
from openbrush.brushes import (
    BRUSH_CLASSES,
    STUB_BRUSHES,
    STUB_PREFAB_CLASSES,
    QuadStripBrushDistanceUV,
    QuadStripBrushStretchUV,
    QuadStripUnitizedUVBrush,
    create_brush_for_descriptor,
)
from openbrush.canvas import Canvas, InvalidOperationError, Pointer
from openbrush.catalog import BrushCatalog
from openbrush.math3d import Color, Color32, Quat, TrTransform, Vec3
from openbrush.stroke import ControlPoint, Stroke


def _assert_valid_mesh(mesh, desc_name: str):
    assert mesh is not None, desc_name
    assert mesh.num_verts > 0, desc_name
    assert mesh.num_tris > 0, desc_name
    for arr_name in ("vertices", "normals", "tangents", "uv0"):
        arr = getattr(mesh, arr_name)
        assert arr is not None, f"{desc_name}: {arr_name} missing"
        assert arr.dtype == np.float32, f"{desc_name}: {arr_name} dtype"
        assert np.isfinite(arr).all(), f"{desc_name}: non-finite {arr_name}"
    assert mesh.colors is not None and mesh.colors.dtype == np.uint8
    assert mesh.colors.shape == (mesh.num_verts, 4)
    assert mesh.triangles.shape == (mesh.num_tris, 3)
    assert mesh.triangles.min() >= 0
    assert mesh.triangles.max() < mesh.num_verts
    assert mesh.bounds_min is not None and mesh.bounds_max is not None
    assert np.all(mesh.bounds_max >= mesh.bounds_min)
    assert np.isfinite(mesh.bounds_min).all() and np.isfinite(mesh.bounds_max).all()


@pytest.mark.parametrize("guid", [INK_GUID, SINGLE_SIDED_GUID, MARKER_GUID, WIREFRAME_GUID])
@pytest.mark.parametrize("path_kind", ["circle", "curve"])
def test_basic_brushes_generate_valid_mesh(guid, path_kind):
    desc = get_desc(guid)
    cps = make_circle_control_points() if path_kind == "circle" else make_curve_control_points()
    mesh = recreate_mesh(desc, cps)
    _assert_valid_mesh(mesh, f"{desc.durable_name}/{path_kind}")


def test_all_manifest_quad_strip_brushes_generate():
    BrushCatalog.init()
    implemented = [
        b for b in BrushCatalog.manifest_brushes() if b.prefab_class in QUAD_STRIP_CLASSES
    ]
    assert len(implemented) == 43
    seen_classes = set()
    for desc in implemented:
        for cps in (make_circle_control_points(), make_curve_control_points()):
            mesh = recreate_mesh(desc, cps)
            _assert_valid_mesh(mesh, desc.durable_name)
            assert mesh.num_verts % 6 == 0
            if desc.m_RenderBackfaces:
                assert mesh.num_verts % 12 == 0
        seen_classes.add(desc.prefab_class)
    # QuadStripBrush is the ported base class; no manifest prefab uses it directly.
    assert seen_classes == QUAD_STRIP_CLASSES - {"QuadStripBrush"}


@pytest.mark.parametrize(
    "guid",
    [
        INK_GUID,
        SINGLE_SIDED_GUID,
        MARKER_GUID,
        WIREFRAME_GUID,
        "b468c1fb-f254-41ed-8ec9-57030bc5660c",  # TaperedFlat
    ],
)
@pytest.mark.parametrize("path_kind", ["circle", "curve"])
def test_two_recreations_are_bit_identical(guid, path_kind):
    desc = get_desc(guid)
    cps = make_circle_control_points() if path_kind == "circle" else make_curve_control_points()
    a = recreate_mesh(desc, cps)
    b = recreate_mesh(desc, cps)
    assert a.layout == b.layout
    assert mesh_checksum(a) == mesh_checksum(b)
    for attr in ("vertices", "triangles", "normals", "colors", "tangents", "uv0"):
        assert np.array_equal(getattr(a, attr), getattr(b, attr)), attr


def test_recreation_with_different_seed_changes_stochastic_brush():
    # Marker has randomized alpha/texture choice driven by the stroke seed.
    desc = get_desc(MARKER_GUID)
    cps = make_circle_control_points()
    a = recreate_mesh(desc, cps, seed=0)
    b = recreate_mesh(desc, cps, seed=1234)
    assert np.array_equal(a.vertices, b.vertices)
    assert not (
        np.array_equal(a.colors, b.colors) and np.array_equal(a.uv0, b.uv0)
    )


def test_single_sided_vs_double_sided_geometry():
    cps = make_circle_control_points()
    ink = recreate_mesh(get_desc(INK_GUID), cps)
    single = recreate_mesh(get_desc(SINGLE_SIDED_GUID), cps)
    assert ink.num_verts == single.num_verts * 2
    assert ink.num_tris == single.num_tris * 2

    # Backfaces exist exactly when m_RenderBackfaces is set.
    assert get_desc(INK_GUID).m_RenderBackfaces
    assert not get_desc(SINGLE_SIDED_GUID).m_RenderBackfaces

    # Double-sided quads: every 12-vertex block is front (6) + back (6).
    # C# maps front vertex order [0,1,2,3,4,5] to back [0,2,1,3,5,4].
    perm = [0, 2, 1, 3, 5, 4]
    for q in range(ink.num_verts // 12):
        base = q * 12
        front_v = ink.vertices[base:base + 6]
        back_v = ink.vertices[base + 6:base + 12]
        front_n = ink.normals[base:base + 6]
        back_n = ink.normals[base + 6:base + 12]
        assert np.allclose(back_v, front_v[perm], atol=1e-5)
        assert np.allclose(back_n, -front_n[perm], atol=1e-5)


def test_backface_colors_and_hue_shift():
    cps = make_circle_control_points()
    ink = recreate_mesh(get_desc(INK_GUID), cps, color=Color.blue)
    # Ink has hue shift 0: both sides share the stroke color.
    assert np.all(ink.colors[:, 0] == 0)
    assert np.all(ink.colors[:, 1] == 0)
    assert np.all(ink.colors[:, 2] == 255)
    assert np.all(ink.colors[:, 3] == 255)

    double_flat = get_desc("DoubleFlat")
    assert double_flat.m_BackfaceHueShift != 0
    mesh = recreate_mesh(double_flat, cps, color=Color.blue)
    assert mesh.num_verts % 12 == 0
    front = mesh.colors[0:6]
    back = mesh.colors[6:12]
    assert np.all(front == np.array([0, 0, 255, 255], dtype=np.uint8))
    # 120-degree hue shift from blue is red.
    assert np.all(back == np.array([255, 0, 0, 255], dtype=np.uint8))


def test_hue_shift_zero_preserves_declared_backface_color():
    # With m_BackfaceHueShift == 0, backface colors equal the stroke color for
    # every 12-vert block even when geometry is doubled.
    desc = get_desc(INK_GUID)
    mesh = recreate_mesh(desc, make_curve_control_points(), color=Color(0.2, 0.4, 0.8, 1.0))
    expected = Color(0.2, 0.4, 0.8, 1.0).to_color32()
    for q in range(mesh.num_verts // 12):
        base = q * 12
        assert np.all(mesh.colors[base:base + 6] == np.array(tuple(expected), dtype=np.uint8))
        assert np.all(mesh.colors[base + 6:base + 12] == np.array(tuple(expected), dtype=np.uint8))


def test_hypercolor_store_width_in_texcoord0z():
    desc = get_desc("Hypercolor")
    assert desc.store_width_in_texcoord0z or desc.m_StoreWidthInTexcoord0Z
    mesh = recreate_mesh(desc, make_circle_control_points())
    assert mesh.uv0.shape == (mesh.num_verts, 3)
    assert mesh.layout.texcoord0.size == 3
    assert "XyIsUvZIsDistance" in mesh.layout.describe()
    # Width values are positive distances and XY stays in [0, 1].
    assert np.all(mesh.uv0[:, 2] > 0)
    assert np.all(mesh.uv0[:, 0] >= 0) and np.all(mesh.uv0[:, 0] <= 1.0001)
    assert np.all(mesh.uv0[:, 1] >= 0) and np.all(mesh.uv0[:, 1] <= 1.0001)


def test_uv_modes_and_layouts():
    cps = make_circle_control_points()
    ink = recreate_mesh(get_desc(INK_GUID), cps)
    assert ink.uv0.shape == (ink.num_verts, 2)
    assert "TEXCOORD0(2:XyIsUv)" in ink.layout.describe()
    # Stretch UV atlas: v spans [0, 1/textureAtlasV] clamped to [0,1].
    assert ink.uv0[:, 0].min() >= 0 and ink.uv0[:, 0].max() <= 1.0
    assert ink.uv0[:, 1].min() >= 0 and ink.uv0[:, 1].max() <= 1.0

    marker = recreate_mesh(get_desc(MARKER_GUID), cps)
    assert marker.uv0.shape == (marker.num_verts, 2)
    # DistanceUV sets width in UV x? At minimum all finite and in range.
    assert np.isfinite(marker.uv0).all()

    wire = recreate_mesh(get_desc(WIREFRAME_GUID), cps)
    assert wire.uv0.shape == (wire.num_verts, 2)
    # Unitized UV: every 12-vert double-sided quad has unit square corners.
    assert wire.uv0.min() == pytest.approx(0.0)
    assert wire.uv0.max() == pytest.approx(1.0)


def test_curve_bounds_enclose_control_points_roughly():
    desc = get_desc(INK_GUID)
    cps = make_circle_control_points(segments=32, radius=1.5)
    mesh = recreate_mesh(desc, cps)
    # Ink extends slightly beyond radius due to brush size.
    assert mesh.bounds_max[0] >= 1.5
    assert mesh.bounds_max[1] >= 1.5
    assert mesh.bounds_min[0] <= -1.5
    assert mesh.bounds_min[1] <= -1.5
    assert abs(mesh.bounds_min[2]) < 0.5 and abs(mesh.bounds_max[2]) < 0.5
    # The ribbon lies in the XY plane, so its normals point along +/-Z.
    assert np.allclose(np.abs(mesh.normals[:, 2]), 1.0, atol=1e-5)
    assert np.allclose(mesh.normals[:, :2], 0.0, atol=1e-5)


def test_control_point_drop_is_skipped():
    desc = get_desc(INK_GUID)
    canvas = Canvas()
    cps = make_circle_control_points()
    stroke = make_stroke(desc, canvas, cps)
    stroke.m_ControlPointsToDrop = [False] * len(cps)
    for i in range(0, len(cps), 3):
        stroke.m_ControlPointsToDrop[i] = True
    dropped = stroke.Recreate(Pointer(canvas), TrTransform.identity, canvas)
    full = recreate_mesh(desc, cps)
    assert dropped.num_verts < full.num_verts


def test_stroke_left_transform_and_canvas_lifecycle():
    desc = get_desc(INK_GUID)
    canvas_a = Canvas(name="A")
    canvas_b = Canvas(name="B")
    cps = make_circle_control_points()
    stroke = make_stroke(desc, canvas_a, cps)
    pointer = Pointer(canvas_a)

    left = TrTransform.TRS(Vec3(1, 2, 0), Quat.angle_axis(90, Vec3.forward), 2.0)
    original_pos = cps[0].m_Pos
    mesh = stroke.Recreate(pointer, left, canvas_a)
    assert mesh is not None and stroke.m_Type == Stroke.Type.BrushStroke
    assert stroke.Canvas is canvas_a
    assert stroke.mesh_data is mesh and stroke.m_Mesh is mesh
    assert stroke.m_Brush is not None and stroke.m_Brush.Stroke is stroke
    # LeftTransformControlPoints scales brush scale by left scale.
    assert stroke.m_BrushScale == pytest.approx(2.0)
    assert stroke.m_ControlPoints[0].m_Pos == pytest.approx(
        left.MultiplyPoint(original_pos), abs=1e-9
    )

    # Recreate on an already-created stroke with nothing to do raises.
    with pytest.raises(InvalidOperationError):
        stroke.Recreate(pointer)

    # Reparent only returns the existing mesh unchanged.
    old_mesh = stroke.mesh_data
    same = stroke.Recreate(pointer, None, canvas_b)
    assert same is old_mesh
    assert stroke.Canvas is canvas_b

    # Uncreate returns to NotCreated and remembers intended canvas.
    stroke.Uncreate()
    assert stroke.m_Type == Stroke.Type.NotCreated
    assert stroke.m_IntendedCanvas is canvas_b
    assert stroke.Canvas is canvas_b
    assert stroke.mesh_data is None and stroke.m_Object is None
    # Recreating from scratch works again.
    mesh2 = stroke.Recreate(Pointer(canvas_b), None, canvas_b)
    assert mesh2 is not None and mesh2.num_verts > 0


def test_pointer_begin_line_unknown_brush_returns_none():
    canvas = Canvas()
    stroke = make_stroke(get_desc(INK_GUID), canvas)
    stroke.m_BrushGuid = "not-a-real-guid"
    pointer = Pointer(canvas)
    assert pointer.RecreateLineFromMemory(stroke) is None
    assert pointer.m_CurrentLine is None


def test_pointer_get_transform_for_line():
    canvas = Canvas(pose=TrTransform.T(Vec3(5, 0, 0)))
    pointer = Pointer(canvas)
    xf = TrTransform.TRS(Vec3(1, 2, 3), Quat.angle_axis(30, Vec3.up), 1.0)
    got = pointer.GetTransformForLine(canvas, xf)
    # C# takes xf_RS translated by forward then InvMul against canvas pose.
    expected = TrTransform.InvMul(
        canvas.Pose, TrTransform(xf.translation + xf.forward, xf.rotation, 1.0)
    )
    assert got.translation == pytest.approx(expected.translation, abs=1e-12)
    assert got.rotation == pytest.approx(expected.rotation, abs=1e-9)
    assert got.scale == pytest.approx(expected.scale, abs=1e-12)


def test_unported_brush_classes_have_clear_stubs():
    BrushCatalog.init()
    for prefab_class in STUB_PREFAB_CLASSES:
        assert prefab_class not in BRUSH_CLASSES
        assert prefab_class in STUB_BRUSHES
        cls = STUB_BRUSHES[prefab_class]
        assert issubclass(cls, object)
    # A manifest brush of an unported class fails loudly at creation.
    desc = next(b for b in BrushCatalog.manifest_brushes() if b.prefab_class in STUB_PREFAB_CLASSES)
    xf = TrTransform.TRS(Vec3.zero, Quat.identity, 1.0)
    with pytest.raises(NotImplementedError):
        create_brush_for_descriptor(xf, desc, Color.blue, 1.0)
    # Instantiating the stub directly also raises on any operation.
    stub_cls = STUB_BRUSHES[desc.prefab_class]
    stub = stub_cls()
    with pytest.raises(NotImplementedError):
        stub.GetSpawnInterval(1.0)
    with pytest.raises(NotImplementedError):
        stub.ApplyChangesToVisuals()


def test_dispatch_classes_match_implemented_family():
    assert set(BRUSH_CLASSES) == IMPLEMENTED_CLASSES
    assert BRUSH_CLASSES["QuadStripBrushStretchUV"] is QuadStripBrushStretchUV
    assert BRUSH_CLASSES["QuadStripBrushDistanceUV"] is QuadStripBrushDistanceUV
    assert BRUSH_CLASSES["QuadStripUnitizedUVBrush"] is QuadStripUnitizedUVBrush
