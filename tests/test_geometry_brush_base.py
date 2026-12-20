"""Tests for GeometryBrush base behavior and deterministic lifecycle helpers."""

from __future__ import annotations

import math

import numpy as np
import pytest

from helpers import (
    assert_mesh_matches_layout,
    assert_valid_mesh,
    get_desc,
    make_curve_control_points,
    make_stroke,
    recreate_stroke,
)
from openbrush.brushes import GeometryBrush, ThickGeometryBrush, create_brush_for_descriptor
from openbrush.brushes.geometry_brush import Knot
from openbrush.canvas import Canvas, Pointer
from openbrush.geometry_pool import Semantic, TexcoordInfo, VertexLayout
from openbrush.math3d import Color, Color32, Quat, TrTransform, Vec2, Vec3, Vec4
from openbrush.stroke import ControlPoint


def _new_brush(name="DoubleTaperedMarker", *, scale=1.0, size=1.0):
    desc = get_desc(name)
    xf = TrTransform.TRS(Vec3.zero, Quat.identity, scale)
    return create_brush_for_descriptor(xf, desc, Color.blue, size)


def _drive(brush, cps, *, apply=True):
    for cp in cps:
        if hasattr(brush, "m_CurrentSketchTimeSeconds") and not getattr(
            brush, "_sketch_time_explicit", False
        ):
            brush.m_CurrentSketchTimeSeconds = float(cp.m_TimestampMs) * 0.001
        brush.UpdatePosition_LS(
            TrTransform.TRS(cp.m_Pos, cp.m_Orient, brush.StrokeScale),
            cp.m_Pressure,
        )
    if apply:
        brush.ApplyChangesToVisuals()


def test_knot_and_control_point_copy_semantics():
    cp = ControlPoint(Vec3(1, 2, 3), Quat.angle_axis(30, Vec3.up), 0.5, 42)
    cp_copy = cp.copy()
    assert cp_copy is not cp
    assert cp_copy.m_Pos == cp.m_Pos
    assert cp_copy.m_Orient == cp.m_Orient
    assert cp_copy.m_Pressure == cp.m_Pressure
    assert cp_copy.m_TimestampMs == cp.m_TimestampMs
    cp_copy.m_Pos = Vec3(9, 9, 9)
    assert cp.m_Pos == Vec3(1, 2, 3)

    knot = Knot(
        point=cp,
        smoothedPos=Vec3(1, 2, 3),
        smoothedPressure=0.5,
        length=1.25,
        qFrame=Quat.identity,
        nRight=Vec3.right,
        nSurface=Vec3.up,
        iVert=4,
        iTri=2,
        nVert=8,
        nTri=4,
        startsGeometry=True,
        endsGeometry=True,
    )
    copy = knot.copy()
    assert copy is not knot
    assert copy.point is not knot.point
    assert copy.point.m_Pos == knot.point.m_Pos
    assert copy.smoothedPos == knot.smoothedPos
    assert copy.smoothedPressure == knot.smoothedPressure
    assert copy.length == knot.length
    assert copy.iVert == knot.iVert and copy.nVert == knot.nVert
    assert copy.iTri == knot.iTri and copy.nTri == knot.nTri
    assert copy.startsGeometry and copy.endsGeometry

    copy.point.m_Pos = Vec3(-1, -2, -3)
    copy.nVert = 99
    copy.iVert = 77
    copy.length = 9.0
    assert knot.point.m_Pos == Vec3(1, 2, 3)
    assert knot.nVert == 8
    assert knot.iVert == 4
    assert knot.length == 1.25


def test_init_brush_state_and_initial_knots():
    desc = get_desc("DoubleTaperedMarker")
    xf = TrTransform.TRS(Vec3(1, 2, 3), Quat.angle_axis(40, Vec3.forward), 1.5)
    brush = create_brush_for_descriptor(xf, desc, Color(0.2, 0.4, 0.6, 1.0), 2.0)

    assert isinstance(brush, GeometryBrush)
    assert brush.m_Desc is desc
    assert brush.m_bCanBatch is True
    assert brush.m_Color == Color(0.2, 0.4, 0.6, 1.0).to_color32()
    assert brush.BaseSize_PS == pytest.approx(2.0)
    assert brush.BaseSize_LS == pytest.approx(3.0)
    assert brush.POINTER_TO_LOCAL == pytest.approx(1.5)
    assert brush.LOCAL_TO_POINTER == pytest.approx(1.0 / 1.5)
    assert brush.m_LastSpawnXf.translation == pytest.approx(xf.translation)
    assert brush.m_LastSpawnXf.rotation == pytest.approx(xf.rotation, abs=1e-9)
    assert brush.m_LastSpawnXf.scale == pytest.approx(1.5)

    assert len(brush.m_knots) == 2
    for knot in brush.m_knots:
        assert knot.point.m_Pos == pytest.approx(xf.translation)
        assert knot.point.m_Orient == pytest.approx(xf.rotation, abs=1e-9)
        assert knot.point.m_Pressure == pytest.approx(1.0)
        assert knot.point.m_TimestampMs == 0
        assert knot.length == 0.0
        assert knot.smoothedPos == pytest.approx(xf.translation)
        assert knot.iVert == 0 and knot.nVert == 0
        assert knot.iTri == 0 and knot.nTri == 0
        assert not knot.HasGeometry
        assert knot.Frame is None
    # Struct value-copy semantics: the two initial knots own distinct points.
    assert brush.m_knots[0] is not brush.m_knots[1]
    assert brush.m_knots[0].point is not brush.m_knots[1].point

    assert brush.m_geometry is not None
    assert brush.m_geometry.Layout == brush.GetVertexLayout(desc)
    assert brush.m_geometry.NumVerts == 0
    assert brush.m_geometry.NumTriIndices == 0
    brush.CheckKnotInvariants()
    assert brush.AlwaysRebuildPreviewBrush() is True
    assert brush.GetNumUsedVerts() == 0
    assert brush.ShouldDiscard() is True
    assert brush.IsOutOfVerts() is False
    assert brush.ShouldCurrentLineEnd() is False
    assert brush.DistanceFromKnot(0, Vec3(1, 0, 0)) == pytest.approx(
        (Vec3(1, 0, 0) - xf.translation).magnitude
    )


def test_geometry_brush_base_is_abstract_for_control_points_changed():
    base = GeometryBrush(
        b_can_batch=True, upper_bound_verts_per_knot=4, b_double_sided=True
    )
    assert base.NS == 2
    assert base.m_bDoubleSided is True
    assert base.m_UpperBoundVertsPerKnot == 8
    with pytest.raises(NotImplementedError):
        base.ControlPointsChanged(1)


def test_set_double_sided_updates_ns_and_upper_bound():
    desc = get_desc("DoubleTaperedMarker")
    flat = create_brush_for_descriptor(TrTransform.identity, desc, Color.blue, 1.0)
    assert flat.NS == 2 and flat.m_bDoubleSided is True
    assert flat.m_UpperBoundVertsPerKnot == flat.kVertsInSolid * 2

    # Idempotent when already configured for backfaces.
    flat.SetDoubleSided(desc)
    assert flat.NS == 2
    assert flat.m_UpperBoundVertsPerKnot == flat.kVertsInSolid * 2

    # Toggling the descriptor flag back and forth updates NS / upper bound.
    no_back = type(desc)({**desc.as_dict(), "m_RenderBackfaces": False})
    flat.SetDoubleSided(no_back)
    assert flat.NS == 1 and flat.m_bDoubleSided is False
    assert flat.m_UpperBoundVertsPerKnot == flat.kVertsInSolid
    flat.SetDoubleSided(desc)
    assert flat.NS == 2 and flat.m_bDoubleSided is True
    assert flat.m_UpperBoundVertsPerKnot == flat.kVertsInSolid * 2

    # A fresh single-sided Flat descriptor initializes NS=1.
    single = create_brush_for_descriptor(
        TrTransform.identity, no_back, Color.blue, 1.0
    )
    assert single.NS == 1 and single.m_bDoubleSided is False
    assert single.m_UpperBoundVertsPerKnot == single.kVertsInSolid

    # ThickGeometryBrush never calls SetDoubleSided (matches C#); NS stays 1.
    thick = _new_brush("ThickGeometry")
    assert thick.m_Desc.m_RenderBackfaces is True
    assert thick.NS == 1 and thick.m_bDoubleSided is False


def test_update_position_smoothing_and_struct_value_semantics():
    desc = get_desc("TaperedMarker_Flat")
    flat = create_brush_for_descriptor(
        TrTransform.TRS(Vec3.zero, Quat.identity, 1.0), desc, Color.blue, 1.0
    )
    assert flat.m_bM11Compatibility is False
    assert flat.m_bSmoothPositions is True

    # First update retroactively sets initial pressure (non-M11 uses pressure).
    ori = Quat.angle_axis(10, Vec3.forward)
    keep = flat.UpdatePositionImpl(Vec3(0.5, 0, 0), ori, 0.7)
    assert keep is True
    assert len(flat.m_knots) == 3
    assert flat.m_knots[0].point.m_Pressure == pytest.approx(0.7)
    assert flat.m_knots[0].smoothedPressure == pytest.approx(0.7)
    assert flat.m_knots[1].point.m_Pos == Vec3(0.5, 0, 0)
    assert flat.m_knots[1].smoothedPos == Vec3(0.5, 0, 0)
    assert flat.m_knots[1].point.m_Orient == ori
    # Appended duplicate is a value copy at the updated knot's next geometry slot.
    assert flat.m_knots[2] is not flat.m_knots[1]
    assert flat.m_knots[2].point is not flat.m_knots[1].point
    assert flat.m_knots[2].point.m_Pos == Vec3(0.5, 0, 0)
    assert flat.m_knots[2].point.m_Pressure == pytest.approx(0.7)
    assert flat.m_knots[2].iVert == flat.m_knots[1].iVert + flat.m_knots[1].nVert
    assert flat.m_knots[2].iTri == flat.m_knots[1].iTri + flat.m_knots[1].nTri
    assert flat.m_knots[2].nVert == 0 and flat.m_knots[2].nTri == 0
    assert flat.m_FirstChangedControlPoint == 1
    # Pressure smoothing window is 0.20m * 10 units * scale = 2.0 here.
    k1 = math.pow(0.1, 0.5 / 2.0)
    assert flat.m_knots[1].smoothedPressure == pytest.approx(
        k1 * 0.7 + (1.0 - k1) * 0.7
    )

    # Second update with iUpdate=2 smooths the middle position with the .25/.5/.25 kernel.
    keep2 = flat.UpdatePositionImpl(Vec3(1.5, 0, 0), Vec3.zero and ori, 0.4)
    assert keep2 is True
    assert len(flat.m_knots) == 4
    assert flat.m_knots[1].smoothedPos == pytest.approx(Vec3(0.625, 0, 0))
    prev = flat.m_knots[1]
    distance = Vec3.distance(prev.point.m_Pos, Vec3(1.5, 0, 0))
    k = math.pow(0.1, distance / 2.0)
    expected_pressure = k * prev.smoothedPressure + (1.0 - k) * 0.4
    assert flat.m_knots[2].smoothedPressure == pytest.approx(expected_pressure)
    assert flat.m_FirstChangedControlPoint == 1

    # M11 compatibility uses initialPressure=0 and a narrower 0.1m smoothing window.
    m11_desc = get_desc("DoubleTaperedMarker")
    m11 = create_brush_for_descriptor(
        TrTransform.identity, m11_desc, Color.blue, 1.0
    )
    assert m11.m_bM11Compatibility is True
    assert m11.UpdatePositionImpl(Vec3(0.5, 0, 0), Quat.identity, 0.7) is True
    assert m11.m_knots[0].point.m_Pressure == 0.0
    assert m11.m_knots[0].smoothedPressure == 0.0
    k_m11 = math.pow(0.1, 0.5 / 1.0)
    assert m11.m_knots[1].smoothedPressure == pytest.approx(
        k_m11 * 0.0 + (1.0 - k_m11) * 0.7
    )

    # Preview mode also forces the initial pressure to zero.
    preview = _new_brush("TaperedMarker_Flat")
    preview.SetPreviewMode()
    assert preview.UpdatePositionImpl(Vec3(0.5, 0, 0), Quat.identity, 0.9) is True
    assert preview.m_knots[0].point.m_Pressure == 0.0
    assert preview.m_knots[0].smoothedPressure == 0.0


def test_update_position_keeps_only_beyond_spawn_interval():
    flat = _new_brush("TaperedMarker_Flat")
    # Small motion is shorter than the spawn interval; the cursor knot moves but
    # no new knot is appended.
    assert flat.UpdatePositionImpl(Vec3(0.01, 0, 0), Quat.identity, 1.0) is False
    assert len(flat.m_knots) == 2
    assert flat.m_knots[1].point.m_Pos == Vec3(0.01, 0, 0)
    assert flat.m_FirstChangedControlPoint == 1

    spawn = flat.GetSpawnInterval(1.0)
    assert flat.UpdatePositionImpl(Vec3(spawn + 0.05, 0, 0), Quat.identity, 1.0) is True
    assert len(flat.m_knots) == 3


def test_deferred_apply_and_finalize(mocker=None):
    desc = get_desc("ThickGeometry")
    brush = create_brush_for_descriptor(TrTransform.identity, desc, Color.blue, 1.0)
    cps = make_curve_control_points()
    # Feed without rebuilding; deferred state tracks the earliest changed knot.
    for cp in cps:
        brush.m_CurrentSketchTimeSeconds = float(cp.m_TimestampMs) * 0.001
        brush.UpdatePosition_LS(
            TrTransform.TRS(cp.m_Pos, cp.m_Orient, brush.StrokeScale), cp.m_Pressure
        )
    assert brush.m_FirstChangedControlPoint is not None
    first_changed = brush.m_FirstChangedControlPoint
    assert first_changed >= 1
    assert brush.mesh_data is None

    brush.ApplyChangesToVisuals()
    mesh = brush.mesh_data
    assert mesh is not None
    assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), desc.durable_name)
    assert_valid_mesh(mesh, desc.durable_name)
    assert brush.m_FirstChangedControlPoint is None
    assert brush.NumVerts == mesh.num_verts
    assert brush.NumTris == mesh.num_tris * 3
    brush.CheckKnotInvariants()

    # Re-applying with no pending change copies the same deterministic geometry.
    snapshot = np.array(mesh.vertices, copy=True)
    brush.ApplyChangesToVisuals()
    assert np.array_equal(brush.mesh_data.vertices, snapshot)
    assert brush.m_FirstChangedControlPoint is None

    finalized = brush.FinalizeSolitaryBrush()
    assert finalized is brush.mesh_data
    assert finalized is mesh or finalized.num_verts == mesh.num_verts
    assert brush.m_geometry is None
    assert brush.m_CachedNumVerts == finalized.num_verts
    assert brush.m_CachedNumTris == finalized.num_tris * 3
    assert brush.NumVerts == finalized.num_verts
    assert brush.NumTris == finalized.num_tris * 3
    finalized.recalculate_bounds()
    assert finalized.bounds_min is not None and finalized.bounds_max is not None
    assert np.all(finalized.bounds_max >= finalized.bounds_min)
    # Geometry-bearing APIs are safe no-ops after finalization.
    old_mesh = brush.mesh_data
    brush.ApplyChangesToVisuals()
    assert brush.mesh_data is old_mesh
    brush.CheckKnotInvariants()


def test_is_out_of_verts_soft_limit_and_should_discard():
    flat = _new_brush("TaperedMarker_Flat")
    upper = flat.m_UpperBoundVertsPerKnot
    assert upper == 8 * 1  # single-sided Flat: 4 * NS(=1)? see below
    # TaperedMarker_Flat is double-sided in the manifest, so NS=2 and upper=8.
    threshold = 0x10000 - upper
    # Use cached counts to avoid allocating 65k Python objects; IsOutOfVerts only
    # reads NumVerts / m_UpperBoundVertsPerKnot.
    flat.m_geometry = None
    flat.m_CachedNumVerts = threshold - 1
    assert flat.IsOutOfVerts() is False
    flat.m_CachedNumVerts = threshold
    assert flat.IsOutOfVerts() is True

    # Soft limit behavior.
    soft = _new_brush("TaperedMarker_Flat")
    soft.m_geometry = None
    soft.m_CachedNumVerts = soft.m_SoftVertexLimit
    assert soft.IsOutOfVerts() is False
    assert soft.ShouldCurrentLineEnd() is False
    soft.m_CachedNumVerts = soft.m_SoftVertexLimit + 1
    assert soft.ShouldCurrentLineEnd() is True

    # ShouldDiscard == GetNumUsedVerts() <= 0.
    disc = _new_brush("TaperedMarker_Flat")
    assert disc.GetNumUsedVerts() == 0
    assert disc.ShouldDiscard() is True
    disc.NumVerts = 1
    assert disc.GetNumUsedVerts() == 1
    assert disc.ShouldDiscard() is False
    disc.NumVerts = 0
    assert disc.ShouldDiscard() is True


def test_check_knot_invariants_accepts_valid_and_rejects_corruption():
    brush = _new_brush("TaperedMarker_Flat")
    brush.CheckKnotInvariants()

    # Invariant 0 / 0b checks on knot 0.
    bad = brush.m_knots[0].copy()
    bad.iTri = 1
    brush.m_knots[0] = bad
    with pytest.raises(AssertionError, match="Invariant 0$"):
        brush.CheckKnotInvariants()

    brush = _new_brush("TaperedMarker_Flat")
    bad = brush.m_knots[0].copy()
    bad.nVert = 1
    brush.m_knots[0] = bad
    with pytest.raises(AssertionError, match="Invariant 0b"):
        brush.CheckKnotInvariants()

    # Tri/vertex pointer checks on knot 1.
    for field in ("iTri", "iVert"):
        b = _new_brush("TaperedMarker_Flat")
        k1 = b.m_knots[1].copy()
        setattr(k1, field, -1)
        b.m_knots[1] = k1
        with pytest.raises(AssertionError, match="starts before prev at 1"):
            b.CheckKnotInvariants()

        b = _new_brush("TaperedMarker_Flat")
        k1 = b.m_knots[1].copy()
        setattr(k1, field, 1)
        b.m_knots[1] = k1
        with pytest.raises(AssertionError, match="non-contiguous at 1"):
            b.CheckKnotInvariants()

    # Shorten detection requires at least 3 knots.
    for field, nfield in (("iTri", "nTri"), ("iVert", "nVert")):
        b = _new_brush("TaperedMarker_Flat")
        k1 = b.m_knots[1].copy()
        setattr(k1, field, 0)
        setattr(k1, nfield, 2)
        k2 = b.m_knots[1].copy()
        setattr(k2, field, 1)
        setattr(k2, nfield, 0)
        b.m_knots[1] = k1
        b.m_knots.append(k2)
        with pytest.raises(AssertionError, match="shorten at 2"):
            b.CheckKnotInvariants()


def test_geometry_setters_double_sided_pairing():
    desc = get_desc("DoubleTaperedMarker")
    brush = create_brush_for_descriptor(TrTransform.identity, desc, Color.blue, 1.0)
    assert brush.NS == 2 and brush.m_bDoubleSided is True
    geom = brush.m_geometry
    geom.NumVerts = 4 * brush.NS
    geom.NumTriIndices = 2 * 3 * brush.NS * 2

    color = Color32(10, 20, 30, 40)
    brush.SetVert(0, 0, Vec3(1, 2, 3), Vec3(0, 1, 0), color, 0.5)
    assert geom.m_Vertices[0] == Vec3(1, 2, 3)
    assert geom.m_Vertices[1] == Vec3(1, 2, 3)
    assert geom.m_Normals[0] == Vec3(0, 1, 0)
    assert geom.m_Normals[1] == Vec3(0, -1, 0)
    expected_color = Color32(10, 20, 30, int(0.5 * 255))
    assert geom.m_Colors[0] == expected_color
    assert geom.m_Colors[1] == expected_color

    # Triangles mirror with back vertices +1 and reversed winding.
    brush.SetTri(0, 0, 0, 0, 1, 2)
    assert geom.m_Tris[0:6] == [0, brush.NS, 2 * brush.NS, 2 * brush.NS + 1, brush.NS + 1, 1]
    brush.SetTri(0, 0, 1, 1, 2, 3)
    assert geom.m_Tris[6:12] == [
        brush.NS,
        2 * brush.NS,
        3 * brush.NS,
        3 * brush.NS + 1,
        2 * brush.NS + 1,
        brush.NS + 1,
    ]

    # UV0/UV1 pairing for Vec2/Vec3 channels.
    uv0 = Vec2(0.25, 0.75)
    brush.SetUv0(0, 1, uv0)
    assert geom.m_Texcoord0.v2[brush.NS] == uv0
    assert geom.m_Texcoord0.v2[brush.NS + 1] == uv0
    uv1 = Vec3(0.1, 0.2, 0.3)
    brush.SetUv1(0, 2, uv1)
    assert geom.m_Texcoord1.v3[2 * brush.NS] == uv1
    assert geom.m_Texcoord1.v3[2 * brush.NS + 1] == uv1

    # Tangent is orthogonalized against the front normal and mirrored w on back.
    brush.SetVert(0, 2, Vec3(3, 4, 5), Vec3(0, 1, 0), color, 1.0)
    brush.SetTangent(0, 2, Vec3(1, 1, 0), w=1.0)
    front_t = geom.m_Tangents[2 * brush.NS]
    back_t = geom.m_Tangents[2 * brush.NS + 1]
    assert front_t == pytest.approx(Vec4(1.0, 0.0, 0.0, 1.0), abs=1e-6)
    assert back_t == pytest.approx(Vec4(1.0, 0.0, 0.0, -1.0), abs=1e-6)

    # Vec4 UV channels pair identically as well.
    brush.m_geometry.Layout = VertexLayout(
        texcoord0=TexcoordInfo(4, Semantic.XyIsUv),
        texcoord1=TexcoordInfo(4, Semantic.Vector),
        bUseNormals=True,
        bUseColors=True,
        bUseTangents=True,
    )
    geom = brush.m_geometry
    geom.NumVerts = 0
    geom.NumVerts = 4 * brush.NS
    uv0_4 = Vec4(1, 2, 3, 4)
    uv1_4 = Vec4(5, 6, 7, 8)
    brush.SetUv0(0, 0, uv0_4)
    brush.SetUv1(0, 0, uv1_4)
    assert geom.m_Texcoord0.v4[0] == uv0_4
    assert geom.m_Texcoord0.v4[1] == uv0_4
    assert geom.m_Texcoord1.v4[0] == uv1_4
    assert geom.m_Texcoord1.v4[1] == uv1_4

    # Single-sided brush (NS=1) does not write adjacent vertices/triangles/UVs.
    single_desc = type(desc)({**desc.as_dict(), "m_RenderBackfaces": False})
    single = create_brush_for_descriptor(
        TrTransform.identity, single_desc, Color.blue, 1.0
    )
    assert single.NS == 1 and single.m_bDoubleSided is False
    g = single.m_geometry
    g.NumVerts = 4
    g.NumTriIndices = 6
    single.SetVert(0, 0, Vec3(1, 2, 3), Vec3(0, 1, 0), color, 1.0)
    assert g.m_Vertices[0] == Vec3(1, 2, 3)
    assert g.m_Vertices[1] == Vec3.zero
    assert g.m_Normals[1] == Vec3.zero
    single.SetTri(0, 0, 0, 0, 1, 2)
    assert g.m_Tris[0:6] == [0, 1, 2, 0, 0, 0]
    single.SetUv0(0, 1, Vec2(0.2, 0.3))
    assert g.m_Texcoord0.v2[1] == Vec2(0.2, 0.3)
    assert g.m_Texcoord0.v2[2] == Vec2.zero
    single.SetUv1(0, 1, Vec3(0.4, 0.5, 0.6))
    assert g.m_Texcoord1.v3[1] == Vec3(0.4, 0.5, 0.6)
    assert g.m_Texcoord1.v3[2] == Vec3.zero
    single.SetVert(0, 2, Vec3(3, 4, 5), Vec3(0, 1, 0), color, 1.0)
    single.SetTangent(0, 2, Vec3(1, 1, 0), w=1.0)
    assert g.m_Tangents[2] == pytest.approx(Vec4(1.0, 0.0, 0.0, 1.0), abs=1e-6)


def test_remove_initial_knots_shifts_knots_and_geometry():
    desc = get_desc("ThickGeometry")
    brush = create_brush_for_descriptor(TrTransform.identity, desc, Color.blue, 1.0)
    _drive(brush, make_curve_control_points())
    assert brush.NumVerts > 0 and len(brush.m_knots) > 3

    # No-op for zero.
    old_vert_count = brush.m_geometry.NumVerts
    old_tri_count = brush.m_geometry.NumTriIndices
    brush.m_FirstChangedControlPoint = 2
    brush.RemoveInitialKnots(0)
    assert brush.m_geometry.NumVerts == old_vert_count
    assert brush.m_geometry.NumTriIndices == old_tri_count
    assert brush.m_FirstChangedControlPoint == 2

    old_knots = [k.copy() for k in brush.m_knots]
    old_verts = [Vec3(v.x, v.y, v.z) for v in brush.m_geometry.m_Vertices]
    old_tris = list(brush.m_geometry.m_Tris)
    # The knot that becomes the new knot 0 is old knot 1; its geometry is the
    # prefix shifted out of the pool.
    vert_shift = old_knots[1].iVert + old_knots[1].nVert
    tri_shift = old_knots[1].iTri + old_knots[1].nTri
    assert vert_shift > 0 and tri_shift > 0

    brush.m_FirstChangedControlPoint = 3
    brush.RemoveInitialKnots(1)
    assert len(brush.m_knots) == len(old_knots) - 1
    assert brush.m_FirstChangedControlPoint == max(3 - 1, 1)
    new_k0 = brush.m_knots[0]
    assert new_k0.iVert == 0 and new_k0.nVert == 0
    assert new_k0.iTri == 0 and new_k0.nTri == 0
    assert new_k0.point.m_Pos == pytest.approx(old_knots[1].point.m_Pos)
    for i in range(1, len(brush.m_knots)):
        old = old_knots[i + 1]
        cur = brush.m_knots[i]
        assert cur.iVert == old.iVert - vert_shift
        assert cur.iTri == old.iTri - tri_shift
        assert cur.nVert == old.nVert and cur.nTri == old.nTri
    brush.CheckKnotInvariants()
    assert brush.m_geometry.NumVerts == len(old_verts) - vert_shift
    assert brush.m_geometry.NumTriIndices == len(old_tris) - tri_shift * 3
    for i, expected in enumerate(old_verts[vert_shift:]):
        got = brush.m_geometry.m_Vertices[i]
        assert got.x == expected.x and got.y == expected.y and got.z == expected.z
    assert brush.m_geometry.m_Tris == [
        t - vert_shift for t in old_tris[tri_shift * 3:]
    ]

    # First changed index clamps to 1 when shifted below 1.
    brush.m_FirstChangedControlPoint = 0
    # Need valid next knot state; restore first knot before removing again.
    b2 = create_brush_for_descriptor(TrTransform.identity, desc, Color.blue, 1.0)
    _drive(b2, make_curve_control_points())
    b2.m_FirstChangedControlPoint = 0
    b2.RemoveInitialKnots(1)
    assert b2.m_FirstChangedControlPoint == 1


def test_sketch_time_helpers_and_birth_time_switches():
    brush = _new_brush("TaperedMarker_Flat")
    assert brush.m_CurrentSketchTimeSeconds == 0.0
    assert brush.m_ForceDeterministicBirthTimeForExport is True
    assert brush.m_SketchStartTimeSeconds == 0.0
    assert brush._sketch_time_explicit is False

    brush.SetSketchTime(2.345)
    assert brush.m_CurrentSketchTimeSeconds == pytest.approx(2.345)
    assert brush._sketch_time_explicit is True
    brush.m_CurrentSketchTimeSeconds = 1.0
    assert brush._sketch_time_explicit is True  # explicit flag remains sticky

    brush.m_SketchStartTimeSeconds = 1.25
    assert brush.SketchTimeToLevelLoadTime(3.0) == pytest.approx(1.75)
    knot = brush.m_knots[0].copy()
    knot.point.m_TimestampMs = 2500
    assert brush.GetKnotCreationTimeSinceLevelLoad(knot) == 0.0
    brush.m_ForceDeterministicBirthTimeForExport = False
    assert brush.GetKnotCreationTimeSinceLevelLoad(knot) == pytest.approx(1.25)

    # UpdatePositionImpl records sketch time as integer milliseconds.
    brush2 = _new_brush("TaperedMarker_Flat")
    brush2.SetSketchTime(1.234)
    brush2.UpdatePositionImpl(Vec3(0.5, 0, 0), Quat.identity, 1.0)
    assert brush2.m_knots[1].point.m_TimestampMs == 1234
    brush2.SetSketchTime(0.0)
    brush2.UpdatePositionImpl(Vec3(1.0, 0, 0), Quat.identity, 1.0)
    assert brush2.m_knots[-1].point.m_TimestampMs == 0


def test_pointer_replay_timestamps_and_explicit_sketch_time():
    desc = get_desc("DoubleTaperedMarker")
    cps = make_curve_control_points()
    for i, cp in enumerate(cps):
        cp.m_TimestampMs = i * 37

    canvas = Canvas()
    stroke = make_stroke(desc, canvas, cps)
    pointer = Pointer(canvas)
    line = pointer.BeginLineFromMemory(stroke, canvas)
    assert line is not None
    pointer.UpdateLineFromStroke(stroke)
    assert len(line.m_knots) >= 3
    timestamps = [k.point.m_TimestampMs for k in line.m_knots]
    assert timestamps[0] == 0
    cp_timestamps = {cp.m_TimestampMs for cp in cps}
    assert set(timestamps[1:]).issubset(cp_timestamps)
    assert line.m_knots[-1].point.m_TimestampMs == cps[-1].m_TimestampMs

    # Explicit SetSketchTime disables replay clock overwrites.
    canvas2 = Canvas()
    stroke2 = make_stroke(desc, canvas2, cps)
    pointer2 = Pointer(canvas2)
    line2 = pointer2.BeginLineFromMemory(stroke2, canvas2)
    line2.SetSketchTime(1.25)
    pointer2.UpdateLineFromStroke(stroke2)
    assert all(
        k.point.m_TimestampMs == 1250 for k in line2.m_knots[1:]
    ), [k.point.m_TimestampMs for k in line2.m_knots]


def test_reset_brush_for_preview():
    desc = get_desc("ThickGeometry")
    brush = create_brush_for_descriptor(TrTransform.identity, desc, Color.blue, 1.0)
    _drive(brush, make_curve_control_points())
    assert len(brush.m_knots) > 2
    xf = TrTransform.TRS(Vec3(4, -2, 7), Quat.angle_axis(55, Vec3.up), 1.25)
    brush.ResetBrushForPreview(xf)
    assert brush.m_LastSpawnXf.translation == pytest.approx(xf.translation)
    assert brush.m_LastSpawnXf.scale == pytest.approx(1.25)
    assert len(brush.m_knots) == 2
    assert brush.m_knots[0] is not brush.m_knots[1]
    assert brush.m_knots[0].point is not brush.m_knots[1].point
    for knot in brush.m_knots:
        assert knot.point.m_Pos == pytest.approx(xf.translation)
        assert knot.point.m_Orient == pytest.approx(xf.rotation, abs=1e-9)
        assert knot.point.m_Pressure == 1.0
        assert knot.point.m_TimestampMs == 0
        assert knot.length == 0.0
        assert knot.smoothedPos == pytest.approx(xf.translation)
        assert knot.iVert == 0 and knot.nVert == 0
        assert knot.iTri == 0 and knot.nTri == 0
    brush.CheckKnotInvariants()


def test_timestamp_written_through_recreate_into_finalized_brush():
    desc = get_desc("DoubleTaperedMarker")
    _, mesh, brush = recreate_stroke(desc, make_curve_control_points())
    assert_valid_mesh(mesh, desc.durable_name)
    brush.CheckKnotInvariants()
    assert all(
        k.point.m_TimestampMs >= 0 for k in brush.m_knots
    )
