"""Performance shortcuts must not change any output.

* QuadStrip UV/tangent passes skip quads whose vertices were not written
  (``WriteTrackedList``); forcing a full recompute must give the same mesh.
* ``convex_hull_3d`` evaluates distances in plain Python for small inputs and
  NumPy for large ones; both must give the same hull.
* ``MasterBrush`` copies its scratch lists from a shared template; instances
  must not share list objects.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from helpers import (
    QUAD_STRIP_CLASSES,
    get_desc,
    make_curve_control_points,
    mesh_checksum,
    recreate_mesh,
)
from openbrush import convex_hull
from openbrush.brushes.master_brush import MasterBrush, WriteTrackedList
from openbrush.catalog import BrushCatalog
from openbrush.math3d import Quat, Vec3
from openbrush.stroke import ControlPoint


def _helix_control_points(n: int = 300):
    cps = []
    for i in range(n):
        t = i / (n - 1) * 6.0 * math.pi
        cps.append(
            ControlPoint(
                m_Pos=Vec3(math.cos(t), math.sin(t), 0.05 * t),
                m_Orient=Quat.identity,
                m_Pressure=0.5 + 0.4 * math.sin(3.0 * t),
                m_TimestampMs=i * 16,
            )
        )
    return cps


def _quad_strip_guids():
    BrushCatalog.init()
    return sorted(
        {d.brush_guid for d in BrushCatalog.manifest_brushes() if d.prefab_class in QUAD_STRIP_CLASSES}
    )


@pytest.mark.parametrize("guid", _quad_strip_guids())
@pytest.mark.parametrize("path_kind", ["helix", "curve"])
def test_quad_strip_skipping_matches_full_recompute(monkeypatch, guid, path_kind):
    desc = get_desc(guid)
    cps = _helix_control_points() if path_kind == "helix" else make_curve_control_points()
    fast = recreate_mesh(desc, cps)
    # Report every list as fully written: each pass recomputes from the start,
    # as Unity does.
    monkeypatch.setattr(WriteTrackedList, "take_min_written", lambda self: 0)
    full = recreate_mesh(desc, cps)
    assert mesh_checksum(fast) == mesh_checksum(full)


def _hull(points):
    verts = []
    for p in points:
        v = convex_hull.HullVertex()
        v.set_data(Vec3(*p))
        verts.append(v)
    hull = convex_hull.convex_hull_3d(verts)
    if hull is None:
        return None
    index = {id(v): i for i, v in enumerate(verts)}
    return (
        [(tuple(index[id(x)] for x in f.vertices), (f.normal.x, f.normal.y, f.normal.z)) for f in hull.faces],
        [index[id(p)] for p in hull.points],
    )


def _clouds():
    rng = np.random.default_rng(5)
    yield rng.normal(size=(400, 3))
    yield np.stack(np.meshgrid(*[np.arange(4.0)] * 3), -1).reshape(-1, 3)  # exact ties
    t = rng.random((300, 2))
    th, ph = 2 * np.pi * t[:, 0], np.arccos(2 * t[:, 1] - 1)
    yield np.c_[np.sin(ph) * np.cos(th), np.sin(ph) * np.sin(th), np.cos(ph)]
    yield np.repeat(rng.normal(size=(12, 3)), 3, axis=0)  # duplicates
    yield rng.normal(size=(10, 3))


@pytest.mark.parametrize("cloud", list(_clouds()), ids=["gauss", "grid", "sphere", "dupes", "small"])
def test_convex_hull_python_and_numpy_paths_agree(monkeypatch, cloud):
    monkeypatch.setattr(convex_hull, "_NUMPY_MIN_WORK", 10**12)
    python_only = _hull(cloud)
    monkeypatch.setattr(convex_hull, "_NUMPY_MIN_WORK", 0)
    numpy_only = _hull(cloud)
    assert python_only is not None
    assert python_only == numpy_only


def test_master_brush_instances_do_not_share_lists():
    a, b = MasterBrush(), MasterBrush()
    for name in ("m_Vertices", "m_Tris", "m_Normals", "m_UVs", "m_UVWs", "m_Colors", "m_Tangents"):
        assert getattr(a, name) is not getattr(b, name), name
        assert getattr(a, name) == getattr(b, name), name
    a.m_Vertices[0] = Vec3(1.0, 2.0, 3.0)
    assert b.m_Vertices[0] == Vec3.zero
    assert isinstance(a.m_Vertices, WriteTrackedList)


def test_write_tracked_list_reports_lowest_write():
    lst = WriteTrackedList([0] * 10)
    assert lst.take_min_written() == 0  # new lists count as fully written
    lst[7] = 1
    lst[3] = 1
    assert lst.take_min_written() == 3
    assert lst.take_min_written() > 10  # reset
    lst[-1] = 2  # anything but a non-negative int index counts as index 0
    assert lst.take_min_written() == 0
    lst.append(5)
    assert lst.take_min_written() == 0


def test_convex_hull_face_table_lazy_numpy():
    rng = np.random.default_rng(7)
    small_verts = []
    for p in rng.normal(size=(10, 3)):
        v = convex_hull.HullVertex()
        v.set_data(Vec3(*p))
        small_verts.append(v)
    small_table = convex_hull._FaceTable(small_verts)
    for i in range(4):
        small_table.add(i, (i, (i + 1) % 4, (i + 2) % 4), Vec3(0.0, 0.0, 1.0))
    assert small_table._np_ready is False
    small_table.farthest_face([0, 1, 2, 3], list(range(10)), 1e-6)
    small_table.farthest_point(0, list(range(10)), 1e-6)
    small_table.visible_from(0, 1e-6)
    assert small_table._np_ready is False

    large_verts = []
    for p in rng.normal(size=(400, 3)):
        v = convex_hull.HullVertex()
        v.set_data(Vec3(*p))
        large_verts.append(v)
    large_table = convex_hull._FaceTable(large_verts)
    for i in range(4):
        large_table.add(i, (i, (i + 1) % 4, (i + 2) % 4), Vec3(0.0, 0.0, 1.0))
    assert large_table._np_ready is False
    large_table.farthest_point(0, list(range(400)), 1e-6)
    assert large_table._np_ready is True
    assert large_table.points is not None and large_table.points.shape == (400, 3)


def test_quad_strip_distance_uv_avoids_write_tracked_list():
    from openbrush.brushes import create_brush_for_descriptor
    from openbrush.math3d import Color, TrTransform

    BrushCatalog.init()
    seen = set()
    for desc in BrushCatalog.manifest_brushes():
        cls = desc.prefab_class
        if cls in QUAD_STRIP_CLASSES and cls not in seen:
            seen.add(cls)
            brush = create_brush_for_descriptor(
                TrTransform.identity, desc, Color.blue, 1.0
            )
            if cls == "QuadStripBrushDistanceUV":
                assert type(brush.m_Geometry.m_Vertices) is list
            else:
                assert isinstance(brush.m_Geometry.m_Vertices, WriteTrackedList)
    assert seen == {
        "QuadStripBrushDistanceUV",
        "QuadStripBrushStretchUV",
        "QuadStripUnitizedUVBrush",
    }


def test_recreate_line_from_memory_matches_apply_then_finalize():
    from helpers import make_stroke
    from openbrush.canvas import Canvas, Pointer

    BrushCatalog.init()
    target_classes = {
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
    }
    by_class = {}
    for desc in BrushCatalog.manifest_brushes():
        if desc.prefab_class in target_classes and desc.prefab_class not in by_class:
            by_class[desc.prefab_class] = desc
    assert set(by_class) == target_classes

    cps = make_curve_control_points()
    for cls, desc in sorted(by_class.items()):
        c1 = Canvas()
        s1 = make_stroke(desc, c1, cps)
        m1 = Pointer(c1).RecreateLineFromMemory(s1)

        c2 = Canvas()
        s2 = make_stroke(desc, c2, cps)
        p2 = Pointer(c2)
        line = p2.BeginLineFromMemory(s2, c2)
        p2.UpdateLineFromStroke(s2)
        line.ApplyChangesToVisuals()
        m2 = line.FinalizeSolitaryBrush()

        assert mesh_checksum(m1) == mesh_checksum(m2), cls
