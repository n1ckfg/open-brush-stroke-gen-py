"""Phase 1b tests for Flat/Thick/Tube/Spray/MidpointSpray/Particles brushes."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np
import pytest

from helpers import (
    GEOMETRY_CLASSES,
    assert_double_sided_pairing,
    assert_mesh_matches_layout,
    assert_pressure_size_sanity,
    assert_valid_mesh,
    full_mesh_checksum,
    get_desc,
    make_circle_control_points,
    make_curve_control_points,
    make_stroke,
    recreate_mesh,
    recreate_stroke,
)
from openbrush.brushes import create_brush_for_descriptor
from openbrush.canvas import Canvas, Pointer
from openbrush.catalog import BrushCatalog, BrushDescriptor
from openbrush.geometry_pool import Semantic, TexcoordInfo
from openbrush.math3d import Color, Quat, TrTransform, Vec3


def _new_brush(name_or_desc, *, scale=1.0, size=1.0, color=Color.blue):
    desc = name_or_desc if isinstance(name_or_desc, BrushDescriptor) else get_desc(name_or_desc)
    xf = TrTransform.TRS(Vec3.zero, Quat.identity, scale)
    return create_brush_for_descriptor(xf, desc, color, size)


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


def _replay_with_mutation(desc, cps, mutate):
    """Replay a stroke like Canvas, allowing brush tuning before updates."""
    canvas = Canvas()
    stroke = make_stroke(desc, canvas, cps)
    pointer = Pointer(canvas)
    line = pointer.BeginLineFromMemory(stroke, canvas)
    assert line is not None
    mutate(line)
    pointer.UpdateLineFromStroke(stroke)
    line.ApplyChangesToVisuals()
    mesh = line.FinalizeSolitaryBrush()
    return line, mesh


def _recreate_with_brush_mutation(desc, cps, mutate):
    line, mesh = _replay_with_mutation(desc, cps, mutate)
    return line, mesh


def _replay_direct(
    desc,
    cps,
    *,
    color=Color.blue,
    seed=0,
    brush_size=1.0,
    brush_scale=1.0,
):
    """Replay using an explicit descriptor (bypassing catalog lookup by guid)."""
    stroke = make_stroke(
        desc,
        Canvas(),
        cps,
        color=color,
        seed=seed,
        brush_size=brush_size,
        brush_scale=brush_scale,
    )
    cp0 = cps[0]
    xf_cs = TrTransform.TRS(cp0.m_Pos, cp0.m_Orient, brush_scale)
    brush = create_brush_for_descriptor(xf_cs, desc, color, brush_size)
    brush.SetIsLoading()
    brush.RandomSeed = seed
    for cp in cps:
        if not getattr(brush, "_sketch_time_explicit", False):
            brush.m_CurrentSketchTimeSeconds = float(cp.m_TimestampMs) * 0.001
        brush.UpdatePosition_LS(
            TrTransform.TRS(cp.m_Pos, cp.m_Orient, brush.StrokeScale),
            cp.m_Pressure,
        )
    brush.ApplyChangesToVisuals()
    mesh = brush.FinalizeSolitaryBrush()
    return stroke, mesh, brush


def _geometry_manifest_descriptors():
    BrushCatalog.init()
    return [
        d
        for d in BrushCatalog.manifest_brushes()
        if d.prefab_class in GEOMETRY_CLASSES and d.prefab_class != "GeometryBrush"
    ]


# ---------------------------------------------------------------------------
# Full manifest sweep
# ---------------------------------------------------------------------------
def test_geometry_manifest_descriptors_sweep():
    descriptors = _geometry_manifest_descriptors()
    assert len(descriptors) == 57
    counts = Counter(d.prefab_class for d in descriptors)
    assert counts == {
        "TubeBrush": 25,
        "GeniusParticlesBrush": 7,
        "FlatGeometryBrush": 6,
        "HullBrush": 6,
        "SprayBrush": 5,
        "MidpointPlusLifetimeSprayBrush": 3,
        "ThickGeometryBrush": 1,
        "ConcaveHullBrush": 1,
        "SliceBrush": 1,
        "SquareBrush": 1,
        "Square3DPrintBrush": 1,
    }

    paths = (
        ("circle", make_circle_control_points()),
        ("curve", make_curve_control_points()),
    )
    for desc in descriptors:
        for label, cps in paths:
            # ConcaveHullBrush with QuillPen is strictly coplanar on a 2D XY
            # circle and faithfully yields an empty hull.
            if desc.prefab_class == "ConcaveHullBrush" and label == "circle":
                continue
            tag = f"{desc.durable_name}[{label}]"
            _, mesh, brush = recreate_stroke(desc, cps)
            assert_valid_mesh(mesh, tag)
            assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), tag)
            assert_double_sided_pairing(
                mesh, brush.NS, brush.m_bDoubleSided, tag
            )
            assert full_mesh_checksum(mesh) == full_mesh_checksum(
                recreate_mesh(desc, cps)
            ), f"{tag}: recreation is not deterministic"
            brush.CheckKnotInvariants()
            assert_pressure_size_sanity(brush, desc, tag)


# ---------------------------------------------------------------------------
# FlatGeometryBrush
# ---------------------------------------------------------------------------
FLAT_NAMES = (
    "DoubleTaperedMarker",
    "DoubleTaperedFlat",
    "Electricity",
    "TaperedMarker_Flat",
    "DuctTapeGeometry",
    "InkGeometry",
)


def test_flat_manifest_layouts_uvs_and_double_siding():
    for name in FLAT_NAMES:
        desc = get_desc(name)
        assert desc.prefab_class == "FlatGeometryBrush"
        cps = make_circle_control_points()
        _, mesh, brush = recreate_stroke(desc, cps)
        tag = desc.durable_name
        assert_valid_mesh(mesh, tag)
        assert brush.NS == 2 and brush.m_bDoubleSided is True
        assert brush.m_bM11Compatibility == bool(desc.m_M11Compatibility)
        assert brush.m_bOffsetInTexcoord1 == bool(desc.m_bOffsetInTexcoord1)
        assert brush.m_uvStyle == int(desc.m_uvStyle)
        # Layout / channel assertions.
        assert mesh.layout.texcoord0 == TexcoordInfo(2, Semantic.XyIsUv)
        if desc.m_bOffsetInTexcoord1:
            assert mesh.layout.texcoord1 == TexcoordInfo(3, Semantic.Vector)
            assert mesh.uv1 is not None and mesh.uv1.shape == (mesh.num_verts, 3)
            assert np.isfinite(mesh.uv1).all()
            assert abs(float(mesh.uv1.min())) > 0.0
            # Offset UV1 is mirrored left/right around the stroke.
            assert float(mesh.uv1.max()) == pytest.approx(
                -float(mesh.uv1.min()), abs=1e-4
            )
        else:
            assert mesh.layout.texcoord1 == TexcoordInfo(0, Semantic.Unspecified)
            assert mesh.uv1 is None
        assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), tag)
        assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, tag)
        brush.CheckKnotInvariants()
        assert_pressure_size_sanity(brush, desc, tag)

        # Every generated solid knot has 8 vertices and 4 triangles.
        geom_knots = [k for k in brush.m_knots if k.HasGeometry]
        assert len(geom_knots) > 0
        assert {k.nVert for k in geom_knots} == {8}
        assert {k.nTri for k in geom_knots} == {4}
        last = geom_knots[-1]
        assert mesh.num_verts == last.iVert + last.nVert
        assert mesh.num_tris == sum(k.nTri for k in geom_knots)

        # UV style checks.
        if int(desc.m_uvStyle) == 1:  # stretch
            assert float(mesh.uv0[:, 0].min()) == pytest.approx(0.0, abs=1e-5)
            assert float(mesh.uv0[:, 0].max()) <= 1.0 + 1e-5
            assert float(mesh.uv0[:, 0].max()) > 0.5
        else:  # distance
            assert float(mesh.uv0[:, 0].max()) > 1.5
            assert float(mesh.uv0[:, 0].min()) > 0.0

        if name == "InkGeometry":
            # Atlas 4: only the second vertical half-row is used.
            assert float(mesh.uv0[:, 1].min()) == pytest.approx(0.25, abs=1e-6)
            assert float(mesh.uv0[:, 1].max()) == pytest.approx(0.5, abs=1e-6)
        elif name in ("DoubleTaperedMarker", "DoubleTaperedFlat", "Electricity"):
            assert float(mesh.uv0[:, 1].min()) == pytest.approx(0.0, abs=1e-5)
            assert float(mesh.uv0[:, 1].max()) == pytest.approx(1.0, abs=1e-5)
            assert brush.m_bM11Compatibility is True
        else:
            assert name in ("TaperedMarker_Flat", "DuctTapeGeometry")
            if name == "TaperedMarker_Flat":
                assert brush.m_bM11Compatibility is False
            assert float(mesh.uv0[:, 1].min()) == pytest.approx(0.0, abs=1e-5)
            assert float(mesh.uv0[:, 1].max()) == pytest.approx(1.0, abs=1e-5)


def test_flat_m11_conversion_changes_geometry():
    for name in ("DoubleTaperedMarker", "TaperedMarker_Flat"):
        desc = get_desc(name)
        toggled = BrushDescriptor(
            {**desc.as_dict(), "m_M11Compatibility": not desc.m_M11Compatibility}
        )
        cps = make_circle_control_points()
        _, m1, b1 = _replay_direct(desc, cps)
        _, m2, b2 = _replay_direct(toggled, cps)
        assert b1.m_bM11Compatibility == bool(desc.m_M11Compatibility)
        assert b2.m_bM11Compatibility == bool(toggled.m_M11Compatibility)
        assert_valid_mesh(m1, name)
        assert_valid_mesh(m2, name + " toggled")
        assert full_mesh_checksum(m1) != full_mesh_checksum(m2)
        assert m1.num_verts == m2.num_verts
        assert m1.num_tris == m2.num_tris


def test_flat_single_sided_override_matches_ns():
    base = get_desc("DoubleTaperedMarker")
    single_desc = BrushDescriptor(
        {**base.as_dict(), "m_RenderBackfaces": False}
    )
    cps = make_circle_control_points()
    _, mesh, brush = _replay_direct(single_desc, cps)
    assert_valid_mesh(mesh, "flat single sided")
    assert brush.NS == 1 and brush.m_bDoubleSided is False
    assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, "flat single")
    assert_mesh_matches_layout(mesh, brush.GetVertexLayout(single_desc), "flat single")
    # Half the vertices/triangles compared with the double-sided manifest brush.
    double_mesh = recreate_mesh(base, cps)
    assert mesh.num_verts * 2 == double_mesh.num_verts
    assert mesh.num_tris * 2 == double_mesh.num_tris


# ---------------------------------------------------------------------------
# ThickGeometryBrush
# ---------------------------------------------------------------------------
def test_thick_geometry_layout_counts_and_edge_chop():
    desc = get_desc("ThickGeometry")
    assert desc.prefab_class == "ThickGeometryBrush"
    assert desc.m_RenderBackfaces is True

    cps = make_circle_control_points()
    _, mesh, brush = recreate_stroke(desc, cps)
    tag = "ThickGeometry"
    assert_valid_mesh(mesh, tag)
    # Thick never calls SetDoubleSided: NS stays 1 despite m_RenderBackfaces.
    assert brush.NS == 1 and brush.m_bDoubleSided is False
    assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, tag)
    assert brush.GetVertexLayout(desc) == mesh.layout
    assert mesh.layout.describe() == (
        "POSITION, NORMAL(Unspecified), COLOR(RGBA8), TANGENT(float4), "
        "TEXCOORD0(2:Unspecified)"
    )
    assert mesh.layout.texcoord0 == TexcoordInfo(2, Semantic.Unspecified)
    assert mesh.layout.texcoord1 == TexcoordInfo(0, Semantic.Unspecified)
    assert mesh.uv1 is None
    assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), tag)

    geom_knots = [k for k in brush.m_knots if k.HasGeometry]
    assert len(geom_knots) > 0
    assert {k.nVert for k in geom_knots} == {12}
    assert {k.nTri for k in geom_knots} == {8}
    last = geom_knots[-1]
    assert mesh.num_verts == last.iVert + last.nVert
    assert mesh.num_tris == sum(k.nTri for k in geom_knots)
    brush.CheckKnotInvariants()
    assert_pressure_size_sanity(brush, desc, tag)

    # Default m_TextureEdgeChop=0.1 trims the V range of distance UVs.
    edge = brush.m_TextureEdgeChop
    assert edge == pytest.approx(0.1)
    assert float(mesh.uv0[:, 1].min()) == pytest.approx(edge, abs=1e-5)
    assert float(mesh.uv0[:, 1].max()) == pytest.approx(1.0 - edge, abs=1e-5)
    assert float(mesh.uv0[:, 0].max()) > 1.5

    # Overriding edge chop changes the V range while keeping the same topology.
    desc2 = BrushDescriptor({**desc.as_dict(), "m_TextureEdgeChop": 0.25})
    _, mesh2, brush2 = _replay_direct(desc2, cps)
    assert brush2.m_TextureEdgeChop == pytest.approx(0.25)
    assert float(mesh2.uv0[:, 1].min()) == pytest.approx(0.25, abs=1e-5)
    assert float(mesh2.uv0[:, 1].max()) == pytest.approx(0.75, abs=1e-5)
    assert mesh2.num_verts == mesh.num_verts and mesh2.num_tris == mesh.num_tris

    # Stretch UV style remaps x into [0,1] for the same geometry.
    desc3 = BrushDescriptor({**desc.as_dict(), "m_uvStyle": 1})
    _, mesh3, brush3 = _replay_direct(desc3, cps)
    assert brush3.m_uvStyle == 1
    assert float(mesh3.uv0[:, 0].min()) == pytest.approx(0.0, abs=1e-5)
    assert float(mesh3.uv0[:, 0].max()) == pytest.approx(1.0, abs=1e-5)
    assert mesh3.num_verts == mesh.num_verts and mesh3.num_tris == mesh.num_tris


# ---------------------------------------------------------------------------
# TubeBrush
# ---------------------------------------------------------------------------
def test_tube_manifest_layouts_counts_and_modifiers():
    BrushCatalog.init()
    tubes = [
        d for d in BrushCatalog.manifest_brushes() if d.prefab_class == "TubeBrush"
    ]
    assert len(tubes) == 25
    cps = make_circle_control_points()

    for desc in tubes:
        tag = desc.durable_name
        _, mesh, brush = recreate_stroke(desc, cps)
        assert_valid_mesh(mesh, tag)
        # Tube never calls SetDoubleSided: NS is always 1.
        assert brush.NS == 1 and brush.m_bDoubleSided is False
        assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, tag)
        assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), tag)
        assert brush.m_PointsInClosedCircle == desc.m_PointsInClosedCircle
        assert brush.m_EndCaps == bool(desc.m_EndCaps)
        assert brush.m_HardEdges == bool(desc.m_HardEdges)
        assert brush.m_uvStyle == int(desc.m_uvStyle)
        assert brush.m_ShapeModifier == int(desc.m_ShapeModifier)

        # All manifest tubes store radius in uv0.z.
        assert mesh.layout.texcoord0 == TexcoordInfo(3, Semantic.XyIsUvZIsDistance)
        assert mesh.layout.texcoord1 == TexcoordInfo(0, Semantic.Unspecified)
        assert mesh.uv0.shape == (mesh.num_verts, 3)
        assert float(mesh.uv0[:, 2].min()) >= 0.0
        assert float(mesh.uv0[:, 2].max()) > 0.0

        points = int(desc.m_PointsInClosedCircle)
        circle = points * 2 if desc.m_HardEdges else points + 1
        cap_verts = points if desc.m_EndCaps else 0
        geom_indices = [
            i for i, k in enumerate(brush.m_knots) if k.nVert > 0 or k.nTri > 0
        ]
        assert geom_indices, tag
        for i in geom_indices:
            k = brush.m_knots[i]
            is_start = i == 0 or not brush.m_knots[i - 1].HasGeometry
            is_end = (
                i + 1 == len(brush.m_knots)
                or not brush.m_knots[i + 1].HasGeometry
            )
            caps = int(is_start) + int(is_end)
            assert k.nVert == 2 * circle + cap_verts * caps, (
                tag,
                i,
                k.nVert,
                circle,
                cap_verts,
                caps,
            )
            assert k.nTri == 2 * points + cap_verts * caps, (
                tag,
                i,
                k.nTri,
                points,
                cap_verts,
                caps,
            )
        last = brush.m_knots[geom_indices[-1]]
        assert mesh.num_verts == last.iVert + last.nVert
        assert mesh.num_tris == sum(k.nTri for k in brush.m_knots)

        if int(desc.m_uvStyle) == 1:
            assert float(mesh.uv0[:, 0].min()) == pytest.approx(0.0, abs=1e-5)
            assert float(mesh.uv0[:, 0].max()) <= 1.0 + 1e-5
            assert float(mesh.uv0[:, 0].max()) > 0.5

        if int(desc.m_ShapeModifier) != 0:
            assert brush.m_Displacements is not None
            assert len(brush.m_Displacements) == mesh.num_verts
            # Modifier output differs from the same descriptor with modifier 0.
            plain_desc = BrushDescriptor({**desc.as_dict(), "m_ShapeModifier": 0})
            _, mesh, brush = _replay_direct(desc, cps)
            _, plain_mesh, _ = _replay_direct(plain_desc, cps)
            assert_valid_mesh(mesh, tag)
            assert_valid_mesh(plain_mesh, tag + " plain")
            assert not np.allclose(mesh.vertices, plain_mesh.vertices), tag
            assert np.array_equal(mesh.triangles, plain_mesh.triangles), tag
        else:
            assert brush.m_Displacements is None

        brush.CheckKnotInvariants()
        assert_pressure_size_sanity(brush, desc, tag)


def test_tube_radius_in_z_switch_changes_layout_and_uv_width():
    base = get_desc("NeonPulse")
    desc = BrushDescriptor(
        {**base.as_dict(), "m_TubeStoreRadiusInTexcoord0Z": False}
    )
    cps = make_circle_control_points()
    _, mesh, brush = _replay_direct(desc, cps)
    assert_valid_mesh(mesh, "NeonPulse radius off")
    assert mesh.layout.texcoord0 == TexcoordInfo(2, Semantic.XyIsUv)
    assert mesh.uv0 is not None and mesh.uv0.shape == (mesh.num_verts, 2)
    assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), "radius off")
    assert brush.NS == 1


def test_tube_reset_preview_clears_displacements():
    desc = get_desc("Petal")
    assert desc.m_ShapeModifier == 5
    brush = _new_brush(desc)
    _drive(brush, make_circle_control_points())
    assert brush.m_Displacements is not None and len(brush.m_Displacements) > 0
    xf = TrTransform.TRS(Vec3(2, -1, 4), Quat.angle_axis(30, Vec3.up), 1.0)
    brush.ResetBrushForPreview(xf)
    assert brush.m_Displacements == []
    assert len(brush.m_knots) == 2
    brush.CheckKnotInvariants()


# ---------------------------------------------------------------------------
# SprayBrush
# ---------------------------------------------------------------------------
def test_spray_manifest_layouts_uvs_and_spawn_interval():
    names = (
        "Splatter",
        "CoarseBristles",
        "DotMarker",
        "Leaves2",
        "Leaves",
    )
    cps = make_circle_control_points()
    for name in names:
        desc = get_desc(name)
        assert desc.prefab_class == "SprayBrush"
        _, mesh, brush = recreate_stroke(desc, cps)
        assert_valid_mesh(mesh, name)
        expected_ns = 2 if desc.m_RenderBackfaces else 1
        assert brush.NS == expected_ns
        assert brush.m_bDoubleSided == bool(desc.m_RenderBackfaces)
        if name == "Leaves":
            assert brush.NS == 1 and brush.m_bDoubleSided is False
        else:
            assert brush.NS == 2 and brush.m_bDoubleSided is True
        assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, name)
        assert mesh.layout.texcoord0 == TexcoordInfo(2, Semantic.XyIsUv)
        assert mesh.layout.texcoord1 == TexcoordInfo(0, Semantic.Unspecified)
        assert mesh.uv1 is None
        assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), name)
        brush.CheckKnotInvariants()
        assert_pressure_size_sanity(brush, desc, name)

        # Spawn interval is size / rate.
        rate = float(desc.m_SprayRateMultiplier)
        for p in (0.0, 0.5, 1.0):
            assert brush.GetSpawnInterval(p) == pytest.approx(
                brush.PressuredSize(p) / rate
            )

        # Every quad is 4 * NS vertices and 2 * NS triangles.
        assert mesh.num_verts % (4 * brush.NS) == 0
        assert mesh.num_tris % (2 * brush.NS) == 0
        assert mesh.num_tris == (mesh.num_verts // 4) * 2
        geom_knots = [k for k in brush.m_knots if k.HasGeometry]
        assert len(geom_knots) > 0
        assert {k.nVert % (4 * brush.NS) for k in geom_knots} == {0}
        assert {k.nTri % (2 * brush.NS) for k in geom_knots} == {0}
        last = geom_knots[-1]
        assert mesh.num_verts == last.iVert + last.nVert
        assert mesh.num_tris == sum(k.nTri for k in geom_knots)

        # Atlas V=4 produces quadrants in {0, 0.5, 1}; atlas V=1 uses {0, 1}.
        xs = set(np.round(mesh.uv0[:, 0], 4).tolist())
        ys = set(np.round(mesh.uv0[:, 1], 4).tolist())
        if int(desc.m_TextureAtlasV) > 1:
            assert xs <= {0.0, 0.5, 1.0}, (name, xs)
            assert ys <= {0.0, 0.5, 1.0}, (name, ys)
            assert 0.0 in xs and 1.0 in xs
            assert 0.0 in ys and 1.0 in ys
        else:
            assert xs <= {0.0, 1.0}, (name, xs)
            assert ys <= {0.0, 1.0}, (name, ys)
            assert xs == {0.0, 1.0}
            assert ys == {0.0, 1.0}


def test_spray_preview_decay_and_salt_shift():
    desc = get_desc("Splatter")
    brush = _new_brush(desc)
    assert brush.m_DecayDeltaTime == pytest.approx(1.0 / 60.0)
    assert brush.AlwaysRebuildPreviewBrush() is False
    brush.SetPreviewMode()
    brush.ResetBrushForPreview(TrTransform.identity)
    cps = make_circle_control_points()
    _drive(brush, cps[:10], apply=False)
    brush.ApplyChangesToVisuals()
    assert len(brush.m_knots) == 7
    assert len(brush.m_DecayTimers) == 5
    assert brush.NumVerts > 0 and brush.mesh_data.num_verts == brush.NumVerts
    before_verts = brush.mesh_data.num_verts
    assert before_verts > 0
    salt_before = brush.CalculateSalt(0, 0)

    # Below the 0.2s preview lifetime nothing decays.
    brush.m_DecayDeltaTime = 0.15
    brush.DecayBrush()
    brush.ApplyChangesToVisuals()
    assert brush.m_DecayedKnots == 0
    assert len(brush.m_knots) == 7
    assert len(brush.m_DecayTimers) == 5
    assert brush.CalculateSalt(0, 0) == salt_before
    brush.CheckKnotInvariants()

    # Continue drawing, then advance past the lifetime.
    for cp in cps[10:12]:
        brush.UpdatePosition_LS(
            TrTransform.TRS(cp.m_Pos, cp.m_Orient, brush.StrokeScale),
            cp.m_Pressure,
        )
    brush.ApplyChangesToVisuals()
    assert len(brush.m_knots) == 8
    assert len(brush.m_DecayTimers) == 6

    brush.m_DecayDeltaTime = 0.10
    brush.DecayBrush()
    brush.ApplyChangesToVisuals()
    assert brush.m_DecayedKnots == 5
    assert len(brush.m_knots) == 3
    assert len(brush.m_DecayTimers) == 1
    # CalculateSalt uses pretendKnotIndex = knot + m_DecayedKnots.
    assert brush.CalculateSalt(0, 0) == brush.kSaltMaxSaltsPerQuad * (
        5 * brush.kSaltMaxQuadsPerKnot
    )
    assert brush.NumVerts > 0 and brush.mesh_data.num_verts == brush.NumVerts
    assert_valid_mesh(brush.mesh_data, "Splatter decayed")
    brush.CheckKnotInvariants()

    # Reset for preview restores the 2-knot state and clears decay timers.
    xf = TrTransform.TRS(Vec3(3, 2, 1), Quat.angle_axis(15, Vec3.forward), 1.0)
    brush.ResetBrushForPreview(xf)
    assert len(brush.m_knots) == 2
    assert brush.m_DecayTimers == []
    brush.CheckKnotInvariants()


# ---------------------------------------------------------------------------
# MidpointPlusLifetimeSprayBrush
# ---------------------------------------------------------------------------
def test_midpoint_manifest_layouts_and_birth_time():
    names = ("HyperGrid", "WaveformParticles", "DanceFloor")
    cps = make_circle_control_points()
    for name in names:
        desc = get_desc(name)
        assert desc.prefab_class == "MidpointPlusLifetimeSprayBrush"
        assert desc.m_RenderBackfaces is True
        _, mesh, brush = recreate_stroke(desc, cps)
        assert_valid_mesh(mesh, name)
        # Midpoint never calls SetDoubleSided -> NS=1 despite backfaces.
        assert brush.NS == 1 and brush.m_bDoubleSided is False
        assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, name)
        assert mesh.layout.texcoord0 == TexcoordInfo(2, Semantic.XyIsUv)
        assert mesh.layout.texcoord1 == TexcoordInfo(4, Semantic.Vector)
        assert mesh.layout.bUseNormals and mesh.layout.bUseColors
        assert mesh.layout.bUseTangents
        assert mesh.normals is not None and mesh.tangents is not None
        assert mesh.uv1 is not None and mesh.uv1.shape == (mesh.num_verts, 4)
        assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), name)
        # Deterministic export birth time default => uv1.w is 0.
        assert np.all(mesh.uv1[:, 3] == 0.0)
        assert brush.m_ForceDeterministicBirthTimeForExport is True
        # Midpoint has no preview-decay overrides in C#; base rebuild default.
        assert brush.AlwaysRebuildPreviewBrush() is True
        brush.CheckKnotInvariants()
        assert_pressure_size_sanity(brush, desc, name)
        rate = float(desc.m_SprayRateMultiplier)
        for p in (0.0, 0.5, 1.0):
            assert brush.GetSpawnInterval(p) == pytest.approx(
                brush.PressuredSize(p) / rate
            )


def test_midpoint_non_deterministic_birth_time_fills_uv1_w():
    desc = get_desc("HyperGrid")
    cps = make_curve_control_points()

    def mutate(line):
        line.m_ForceDeterministicBirthTimeForExport = False
        line.m_SketchStartTimeSeconds = 0.005

    line, mesh = _replay_with_mutation(desc, cps, mutate)
    assert_valid_mesh(mesh, "HyperGrid birth")
    assert line.m_ForceDeterministicBirthTimeForExport is False
    assert mesh.uv1 is not None
    w = mesh.uv1[:, 3]
    assert np.isfinite(w).all()
    assert np.any(np.abs(w) > 1e-6)
    # Expected times derive from each geometry knot's timestamp.
    geom_expected = [
        k.point.m_TimestampMs * 0.001 - line.m_SketchStartTimeSeconds
        for k in line.m_knots
        if k.HasGeometry
    ]
    assert geom_expected
    for value in np.unique(np.round(w, 5)):
        assert min(abs(value - e) for e in geom_expected) < 1e-4
    assert float(w.max()) == pytest.approx(max(geom_expected), abs=1e-4)
    line.CheckKnotInvariants()

    # Changing deterministic flag does not alter topology or uv0.
    _, default_mesh, _ = recreate_stroke(desc, cps)
    assert mesh.num_verts == default_mesh.num_verts
    assert mesh.num_tris == default_mesh.num_tris


# ---------------------------------------------------------------------------
# GeniusParticlesBrush
# ---------------------------------------------------------------------------
PARTICLE_NAMES = (
    "Embers",
    "Smoke",
    "Snow",
    "Stars",
    "Bubbles",
    "Dots",
    "Rising Bubbles",
)


def test_particles_manifest_layouts_attributes_and_uvs():
    cps = make_circle_control_points()
    for name in PARTICLE_NAMES:
        desc = get_desc(name)
        assert desc.prefab_class == "GeniusParticlesBrush"
        assert desc.m_RenderBackfaces is True
        _, mesh, brush = recreate_stroke(desc, cps)
        assert_valid_mesh(mesh, name)
        # Never double sided despite manifest backfaces.
        assert brush.NS == 1 and brush.m_bDoubleSided is False
        assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, name)

        layout = brush.GetVertexLayout(desc)
        assert layout.texcoord0 == TexcoordInfo(4, Semantic.XyIsUv)
        assert layout.texcoord1 == TexcoordInfo(3, Semantic.Position)
        assert layout.bUseNormals and layout.normalSemantic == Semantic.Position
        assert layout.bUseColors
        assert layout.bUseTangents is False
        assert layout.bUseVertexIds is True
        assert layout.bFbxExportNormalAsTexcoord1 is True
        assert mesh.tangents is None
        assert mesh.normals is not None and mesh.normals.shape == (mesh.num_verts, 3)
        assert mesh.colors is not None and mesh.colors.shape == (mesh.num_verts, 4)
        assert mesh.uv0 is not None and mesh.uv0.shape == (mesh.num_verts, 4)
        assert mesh.uv1 is not None and mesh.uv1.shape == (mesh.num_verts, 3)
        assert_mesh_matches_layout(mesh, layout, name)

        # Each particle is one quad of 4 vertices / 2 triangles and is NS=1.
        assert mesh.num_verts % 4 == 0
        assert mesh.num_tris == (mesh.num_verts // 4) * 2
        assert mesh.num_verts > 0
        quads = mesh.num_verts // 4
        normals = mesh.normals.reshape(quads, 4, 3)
        uv1 = mesh.uv1.reshape(quads, 4, 3)
        uv0 = mesh.uv0.reshape(quads, 4, 4)
        colors = mesh.colors.reshape(quads, 4, 4)
        # All 4 vertices of a particle share the center position (as normal and
        # uv1) and per-particle color alpha.
        assert np.allclose(normals[:, 0], normals[:, 1], atol=1e-6)
        assert np.allclose(normals[:, 0], normals[:, 2], atol=1e-6)
        assert np.allclose(normals[:, 0], normals[:, 3], atol=1e-6)
        assert np.allclose(uv1[:, 0], uv1[:, 1], atol=1e-6)
        assert np.allclose(uv1[:, 0], uv1[:, 2], atol=1e-6)
        assert np.allclose(uv1[:, 0], uv1[:, 3], atol=1e-6)
        assert np.array_equal(colors[:, 0], colors[:, 1])
        assert np.array_equal(colors[:, 0], colors[:, 2])
        assert np.array_equal(colors[:, 0], colors[:, 3])
        # Random atlas layer selection plus unit quad UVs.
        if int(desc.m_TextureAtlasV) > 1:
            xs = set(np.round(mesh.uv0[:, 0], 4).tolist())
            ys = set(np.round(mesh.uv0[:, 1], 4).tolist())
            assert xs <= {0.0, 0.5, 1.0}, (name, xs)
            assert ys <= {0.0, 0.5, 1.0}, (name, ys)
        else:
            xs = set(np.round(mesh.uv0[:, 0], 4).tolist())
            ys = set(np.round(mesh.uv0[:, 1], 4).tolist())
            assert xs == {0.0, 1.0}, (name, xs)
            assert ys == {0.0, 1.0}, (name, ys)
        # default deterministic birth time => w time component is zero.
        assert np.all(uv0[:, :, 3] == 0.0)
        # Rotation component bounded by half the descriptor initial rotation.
        half_rot_rad = desc.m_ParticleInitialRotationRange * 0.5 * math.pi / 180.0
        assert np.all(np.abs(uv0[:, :, 2]) <= abs(half_rot_rad) + 1e-5)

        geom_knots = [k for k in brush.m_knots if k.HasGeometry]
        assert len(geom_knots) > 0
        assert {k.nVert % 4 for k in geom_knots} == {0}
        assert {k.nTri % 2 for k in geom_knots} == {0}
        last = geom_knots[-1]
        assert mesh.num_verts == last.iVert + last.nVert
        assert mesh.num_tris == sum(k.nTri for k in brush.m_knots)
        brush.CheckKnotInvariants()
        assert_pressure_size_sanity(brush, desc, name)


def test_particles_seed_determinism_and_sensitivity():
    desc = get_desc("Embers")
    cps = make_curve_control_points()
    m_a = recreate_mesh(desc, cps, seed=7)
    m_b = recreate_mesh(desc, cps, seed=7)
    m_c = recreate_mesh(desc, cps, seed=8)
    assert full_mesh_checksum(m_a) == full_mesh_checksum(m_b)
    assert full_mesh_checksum(m_a) != full_mesh_checksum(m_c)
    assert_valid_mesh(m_a, "Embers seed 7")
    assert_valid_mesh(m_c, "Embers seed 8")


def test_particles_preview_time_is_negative_and_decay_works():
    desc = get_desc("Embers")
    # Preview mode with non-deterministic birth time yields negative uv0.w.
    brush = _new_brush(desc)
    brush.SetPreviewMode()
    brush.ResetBrushForPreview(TrTransform.identity)
    brush.m_ForceDeterministicBirthTimeForExport = False
    brush.m_SketchStartTimeSeconds = 0.0
    brush.SetSketchTime(0.0)
    cps = make_curve_control_points()
    for cp in cps:
        brush.SetSketchTime(cp.m_TimestampMs * 0.001)
        brush.UpdatePosition_LS(
            TrTransform.TRS(cp.m_Pos, cp.m_Orient, brush.StrokeScale),
            cp.m_Pressure,
        )
    brush.ApplyChangesToVisuals()
    mesh = brush.FinalizeSolitaryBrush()
    assert_valid_mesh(mesh, "Embers preview")
    times = mesh.uv0[:, 3]
    assert np.all(times <= 0.0)
    assert np.any(times < -1e-6)
    brush.CheckKnotInvariants()

    # Preview decay path with deterministic mode as in the editor.
    living = _new_brush(desc)
    living.SetPreviewMode()
    living.ResetBrushForPreview(TrTransform.identity)
    _drive(living, make_circle_control_points()[:10], apply=False)
    living.ApplyChangesToVisuals()
    assert len(living.m_knots) == 10
    assert len(living.m_DecayTimers) == 8
    assert len(living.m_LengthsAtKnot) >= 10
    assert living.NumVerts > 0

    living.m_DecayDeltaTime = 0.15
    living.DecayBrush()
    living.ApplyChangesToVisuals()
    assert living.m_DecayedKnots == 0
    assert len(living.m_knots) == 10
    assert len(living.m_DecayTimers) == 8

    living.m_DecayDeltaTime = 0.10
    living.DecayBrush()
    living.ApplyChangesToVisuals()
    assert living.m_DecayedKnots == 8
    assert len(living.m_knots) == 2
    assert len(living.m_DecayTimers) == 0
    # Finalized fallback ensures at least one particle remains.
    assert living.NumVerts >= 4
    assert living.mesh_data is not None
    assert_valid_mesh(living.mesh_data, "Embers decayed")
    living.CheckKnotInvariants()

    # Reset clears timers and returns to 2 knots.
    living.ResetBrushForPreview(TrTransform.identity)
    assert len(living.m_knots) == 2
    assert living.m_DecayTimers == []
    living.CheckKnotInvariants()


def test_particles_finalize_single_particle_fallback():
    desc = get_desc("Embers")
    from openbrush.stroke import ControlPoint

    cps = [ControlPoint(Vec3.zero, Quat.identity, 1.0, 0)]
    # A single-point stroke has one trailing particle which Finalize keeps as
    # the minimum-size fallback particle (2 knots, nTri == 2).
    _, mesh, brush = recreate_stroke(desc, cps)
    assert_valid_mesh(mesh, "Embers fallback")
    assert mesh.num_verts == 4
    assert mesh.num_tris == 2
    assert len(brush.m_knots) == 2
    assert np.all(mesh.uv0[:, 3] == 0.0)
    # Every quad vertex shares the same uv1 position.
    assert np.allclose(mesh.uv1, mesh.uv1[0])
    brush.CheckKnotInvariants()
