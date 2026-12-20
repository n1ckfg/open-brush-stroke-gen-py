"""Tests for newly ported brushes, convex hull, Stroke reparent, and particle unpack."""

from __future__ import annotations

import math

import numpy as np
import pytest

from helpers import (
    assert_double_sided_pairing,
    assert_mesh_matches_layout,
    assert_valid_mesh,
    full_mesh_checksum,
    get_desc,
    make_circle_control_points,
    make_curve_control_points,
    make_stroke,
    recreate_mesh,
    recreate_stroke,
)
from openbrush.brushes import (
    BlocksBrushScript,
    BubbleWandBrush,
    ConcaveHullBrush,
    EnvironmentBrushScript,
    GeniusParticlesBrush,
    HullBrush,
    PbrBrushScript,
    PrintableBrush,
    SliceBrush,
    Square3DPrintBrush,
    SquareBrush,
    SvgBrushScript,
    TetraBrush,
    create_brush_for_descriptor,
)
from openbrush.canvas import Canvas, Pointer
from openbrush.catalog import BrushCatalog, BrushDescriptor
from openbrush.convex_hull import HullVertex, convex_hull_3d
from openbrush.geometry_pool import Semantic, TexcoordInfo
from openbrush.math3d import Color, Quat, TrTransform, Vec3
from openbrush.stroke import ControlPoint


# ---------------------------------------------------------------------------
# ConvexHull3D
# ---------------------------------------------------------------------------
def test_convex_hull_3d_cube_tetra_and_degeneracies():
    # Fewer than 4 vertices, coincident, collinear, coplanar -> None.
    assert convex_hull_3d([]) is None
    assert convex_hull_3d([HullVertex(Vec3(0, 0, 0)), HullVertex(Vec3(1, 0, 0)), HullVertex(Vec3(0, 1, 0))]) is None
    assert convex_hull_3d([HullVertex(Vec3(i, 0, 0)) for i in range(6)]) is None
    assert convex_hull_3d([
        HullVertex(Vec3(0, 0, 0)),
        HullVertex(Vec3(1, 0, 0)),
        HullVertex(Vec3(1, 1, 0)),
        HullVertex(Vec3(0, 1, 0)),
    ]) is None

    # Regular tetrahedron -> 4 vertices, 4 outward-wound faces.
    tet = [
        HullVertex(Vec3(0, 0, 0)),
        HullVertex(Vec3(1, 0, 0)),
        HullVertex(Vec3(0, 1, 0)),
        HullVertex(Vec3(0, 0, 1)),
    ]
    hull_t = convex_hull_3d(tet)
    assert hull_t is not None
    assert len(hull_t.points) == 4
    assert len(hull_t.faces) == 4
    centroid_t = Vec3(0.25, 0.25, 0.25)
    for f in hull_t.faces:
        v0, v1, v2 = (v.position for v in f.vertices)
        assert Vec3.dot(Vec3.cross(v1 - v0, v2 - v0), f.normal) > 0.0
        assert Vec3.dot(f.normal, centroid_t - v0) < 0.0

    # Unit cube + interior point -> 8 hull points, 12 triangular faces.
    cube = [
        HullVertex(Vec3(x, y, z))
        for x in (-1.0, 1.0)
        for y in (-1.0, 1.0)
        for z in (-1.0, 1.0)
    ]
    cube.append(HullVertex(Vec3(0.0, 0.0, 0.0)))
    hull_c = convex_hull_3d(cube)
    assert hull_c is not None
    assert len(hull_c.points) == 8
    assert len(hull_c.faces) == 12
    for f in hull_c.faces:
        v0, v1, v2 = (v.position for v in f.vertices)
        assert Vec3.dot(Vec3.cross(v1 - v0, v2 - v0), f.normal) > 0.0
        assert Vec3.dot(f.normal, Vec3.zero - v0) < 0.0

    # Determinism on a Fibonacci sphere point cloud.
    sphere = []
    for i in range(40):
        z = 1.0 - 2.0 * (i + 0.5) / 40.0
        r = math.sqrt(max(0.0, 1.0 - z * z))
        theta = i * 2.399963229728653
        sphere.append(HullVertex(Vec3(r * math.cos(theta), r * math.sin(theta), z)))
    h1 = convex_hull_3d(sphere)
    h2 = convex_hull_3d(sphere)
    assert h1 is not None and h2 is not None
    assert len(h1.faces) == len(h2.faces)
    assert len(h1.points) == len(h2.points)
    for f1, f2 in zip(h1.faces, h2.faces):
        assert f1.normal == f2.normal


# ---------------------------------------------------------------------------
# HullBrush & ConcaveHullBrush
# ---------------------------------------------------------------------------
def test_hull_brush_manifest_and_modes():
    names = ("ShinyHull", "MatteHull", "UnlitHull", "DiamondHull", "SmoothHull", "PassthroughHull")
    cps = make_curve_control_points()
    for name in names:
        desc = get_desc(name)
        assert desc.prefab_class == "HullBrush"
        _, mesh, brush = recreate_stroke(desc, cps)
        assert isinstance(brush, HullBrush)
        assert_valid_mesh(mesh, name)
        assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), name)
        assert_double_sided_pairing(mesh, brush.NS, brush.m_bDoubleSided, name)
        brush.CheckKnotInvariants()
        if name == "DiamondHull":
            assert brush.NS == 2 and brush.m_bDoubleSided is True
        else:
            assert brush.NS == 1 and brush.m_bDoubleSided is False

    # SmoothHull uses shared vertices (fewer verts than faceted ShinyHull for same tris).
    shiny = recreate_mesh(get_desc("ShinyHull"), cps)
    smooth = recreate_mesh(get_desc("SmoothHull"), cps)
    assert smooth.num_tris == shiny.num_tris
    assert smooth.num_verts < shiny.num_verts

    # Test Point & Tetrahedron conversions and SimplifyAtEnd / SimplifyInteractively.
    base = get_desc("ShinyHull").as_dict()
    for conv in (0, 1, 2):
        for smode in (0, 1, 2):
            d = BrushDescriptor({**base, "m_KnotConversion": conv, "m_SimplifyMode": smode})
            brush = create_brush_for_descriptor(TrTransform.identity, d, Color.blue, 1.0)
            for cp in cps:
                brush.UpdatePosition_LS(TrTransform.TRS(cp.m_Pos, cp.m_Orient, 1.0), cp.m_Pressure)
            brush.ApplyChangesToVisuals()
            mesh = brush.FinalizeSolitaryBrush()
            assert_valid_mesh(mesh, f"Hull conv={conv} smode={smode}")
            brush.CheckKnotInvariants()


def test_concave_hull_brush_manifest_and_conversions():
    desc = get_desc("ConcaveHull")
    assert desc.prefab_class == "ConcaveHullBrush"
    # Strictly coplanar 2D XY circle with QuillPen yields an empty hull faithfully.
    coplanar = recreate_mesh(desc, make_circle_control_points())
    assert coplanar.num_verts == 0 and coplanar.num_tris == 0

    # 3D curve produces valid geometry.
    curve = make_curve_control_points()
    _, mesh, brush = recreate_stroke(desc, curve)
    assert isinstance(brush, ConcaveHullBrush)
    assert_valid_mesh(mesh, "ConcaveHull curve")
    assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), "ConcaveHull")
    brush.CheckKnotInvariants()

    base = desc.as_dict()
    for conv in (0, 1, 2, 3, 4):
        for faceted in (0, 1):
            d = BrushDescriptor({**base, "m_KnotConversion": conv, "m_Faceted": faceted})
            b = create_brush_for_descriptor(TrTransform.identity, d, Color.blue, 1.0)
            for cp in curve:
                b.UpdatePosition_LS(TrTransform.TRS(cp.m_Pos, cp.m_Orient, 1.0), cp.m_Pressure)
            b.ApplyChangesToVisuals()
            m = b.FinalizeSolitaryBrush()
            assert_valid_mesh(m, f"ConcaveHull conv={conv} faceted={faceted}")
            b.CheckKnotInvariants()


# ---------------------------------------------------------------------------
# Slice, Square, Square3DPrint, Printable, Tetra, BubbleWand
# ---------------------------------------------------------------------------
def _drive_direct(brush, cps):
    for cp in cps:
        brush.m_CurrentSketchTimeSeconds = cp.m_TimestampMs * 0.001
        brush.UpdatePosition_LS(TrTransform.TRS(cp.m_Pos, cp.m_Orient, 1.0), cp.m_Pressure)
    brush.ApplyChangesToVisuals()
    return brush.FinalizeSolitaryBrush()


def test_slice_square_and_square3dprint_manifest():
    for name, cls in (
        ("Slice", SliceBrush),
        ("SquarePaper", SquareBrush),
        ("3D Printing Brush", Square3DPrintBrush),
    ):
        desc = get_desc(name)
        for label, cps in (("circle", make_circle_control_points()), ("curve", make_curve_control_points())):
            _, mesh, brush = recreate_stroke(desc, cps)
            assert isinstance(brush, cls)
            assert_valid_mesh(mesh, f"{name}[{label}]")
            assert_mesh_matches_layout(mesh, brush.GetVertexLayout(desc), name)
            brush.CheckKnotInvariants()
            assert full_mesh_checksum(mesh) == full_mesh_checksum(recreate_mesh(desc, cps))


def test_non_manifest_geometry_brushes():
    curve = make_curve_control_points()
    base_desc = get_desc("ThickGeometry")

    for cls in (PrintableBrush, TetraBrush):
        d = BrushDescriptor({**base_desc.as_dict(), "prefab_class": cls.__name__})
        b = create_brush_for_descriptor(TrTransform.identity, d, Color.blue, 1.0)
        assert isinstance(b, cls)
        m = _drive_direct(b, curve)
        assert_valid_mesh(m, cls.__name__)
        assert_mesh_matches_layout(m, b.GetVertexLayout(d), cls.__name__)
        b.CheckKnotInvariants()

    # BubbleWandBrush captures material uniforms deterministically.
    tube_desc = get_desc("NeonPulse")
    bw_desc = BrushDescriptor({**tube_desc.as_dict(), "prefab_class": "BubbleWandBrush"})
    bw = create_brush_for_descriptor(TrTransform.identity, bw_desc, Color.blue, 1.0)
    assert isinstance(bw, BubbleWandBrush)
    m = _drive_direct(bw, make_circle_control_points())
    assert_valid_mesh(m, "BubbleWandBrush")
    assert_mesh_matches_layout(m, bw.GetVertexLayout(bw_desc), "BubbleWandBrush")
    assert bw.material_radius > 0.0
    assert math.isfinite(bw.material_release_time)
    assert m.uv1 is not None and m.uv1.shape == (m.num_verts, 4)


# ---------------------------------------------------------------------------
# Layout-only brush scripts
# ---------------------------------------------------------------------------
def test_layout_only_brush_scripts():
    expected = (
        ("BlocksBasic", BlocksBrushScript, 0, 0, True, True),
        ("EnvironmentDiffuse", EnvironmentBrushScript, 2, 0, True, True),
        ("EnvironmentDiffuseLightMap", EnvironmentBrushScript, 2, 2, True, True),
        ("PbrTemplate", PbrBrushScript, 2, 0, True, True),
        ("SvgTemplate", SvgBrushScript, 2, 0, False, True),
    )
    for name, cls, uv0, uv1, normals, colors in expected:
        desc = get_desc(name)
        brush = create_brush_for_descriptor(TrTransform.identity, desc, Color.blue, 1.0)
        assert isinstance(brush, cls)
        layout = brush.GetVertexLayout(desc)
        assert layout.texcoord0.size == uv0
        assert layout.texcoord1.size == uv1
        assert layout.bUseNormals is normals
        assert layout.bUseColors is colors
        assert brush.ShouldDiscard() is True
        assert brush.GetNumUsedVerts() == 0
        assert brush.GetSpawnInterval(1.0) == 0.0
        mesh = brush.FinalizeSolitaryBrush()
        assert mesh.num_verts == 0 and mesh.num_tris == 0
        assert mesh.layout == layout


# ---------------------------------------------------------------------------
# Stroke.SetParentKeepWorldPosition & GeniusParticlesBrush.unpack_particle_quads
# ---------------------------------------------------------------------------
def test_stroke_set_parent_keep_world_position():
    desc = get_desc("Ink")
    canvas_a = Canvas(pose=TrTransform.T(Vec3(0.0, 0.0, 0.0)), name="A")
    canvas_b = Canvas(pose=TrTransform.T(Vec3(2.0, 0.0, 0.0)), name="B")
    cps = make_circle_control_points()

    # Uncreated stroke: updates parent & transforms control points.
    s_uncreated = make_stroke(desc, canvas_a, cps)
    orig_p0 = s_uncreated.m_ControlPoints[0].m_Pos
    s_uncreated.SetParentKeepWorldPosition(canvas_b)
    assert s_uncreated.Canvas is canvas_b
    expected_p0 = (canvas_b.Pose.inverse * canvas_a.Pose).MultiplyPoint(orig_p0)
    assert s_uncreated.m_ControlPoints[0].m_Pos == pytest.approx(expected_p0, abs=1e-9)

    # Created stroke with explicit transform: recreates on target canvas.
    s_created = make_stroke(desc, canvas_a, cps)
    pointer = Pointer(canvas_a)
    m1 = s_created.Recreate(pointer, TrTransform.identity, canvas_a)
    assert m1 is not None and s_created.m_Type == s_created.Type.BrushStroke
    left = TrTransform.T(Vec3(5.0, -1.0, 0.0))
    orig_pos = s_created.m_ControlPoints[0].m_Pos
    m2 = s_created.SetParentKeepWorldPosition(canvas_b, pointer, leftTransform=left)
    assert m2 is not None
    assert s_created.Canvas is canvas_b
    assert s_created.m_ControlPoints[0].m_Pos == pytest.approx(left.MultiplyPoint(orig_pos), abs=1e-9)
    assert m2.bounds_min[0] == pytest.approx(m1.bounds_min[0] + 5.0, abs=1e-4)


def test_particles_unpack_quads():
    desc = get_desc("Embers")
    mesh = recreate_mesh(desc, make_circle_control_points())
    quads = GeniusParticlesBrush.unpack_particle_quads(mesh)
    assert len(quads) == mesh.num_verts // 4
    q0 = quads[0]
    assert q0.corners.shape == (4, 3)
    assert q0.center.shape == (3,)
    assert q0.origin.shape == (3,)
    assert q0.uv_min.shape == (2,)
    assert q0.uv_max.shape == (2,)
    assert q0.color.shape == (4,)
    assert np.all(q0.uv_max >= q0.uv_min)
