"""Tests for examples/draw_circle.py and the recorded Ink mesh checksum."""

from __future__ import annotations

import hashlib
import importlib.util
import subprocess
import sys

import numpy as np

from helpers import INK_GUID, get_desc, make_circle_control_points, mesh_checksum, recreate_mesh, repo_root

# Recorded from the Phase 1a Python port (float64 geometry, float32 mesh
# output). Any change to QuadStrip generation/UV/tangent logic or math order
# will change this value and should be reviewed deliberately.
INK_DRAW_CIRCLE_SHA256 = "c4a50bd2a2f10892da694edad4e1a19f1067a006e0fb4b8d1fb400963795d99d"


def test_ink_draw_circle_recorded_checksum():
    mesh = recreate_mesh(get_desc(INK_GUID), make_circle_control_points())
    assert mesh.num_verts == 360
    assert mesh.num_tris == 120
    assert mesh.layout.describe() == (
        "POSITION, NORMAL(Unspecified), COLOR(RGBA8), TANGENT(float4), "
        "TEXCOORD0(2:XyIsUv)"
    )
    assert mesh_checksum(mesh) == INK_DRAW_CIRCLE_SHA256


def test_ink_draw_circle_bounds_and_uvs():
    mesh = recreate_mesh(get_desc(INK_GUID), make_circle_control_points())
    assert tuple(round(float(x), 5) for x in mesh.bounds_min) == (-1.95699, -1.95699, 0.0)
    assert tuple(round(float(x), 5) for x in mesh.bounds_max) == (1.99759, 1.95698, 0.0)
    assert mesh.colors.shape == (360, 4)
    assert np.all(mesh.colors == np.array([0, 0, 255, 255], dtype=np.uint8))
    # UV y increases in 1/atlasV=1/4 steps.
    assert mesh.uv0.min(axis=0).tolist() == [0.0, 0.0]
    assert mesh.uv0.max(axis=0).tolist() == [1.0, 0.25]
    # Tangents are unit length in xy (z=0); backface tangents carry w=-1.
    assert np.allclose(np.linalg.norm(mesh.tangents[:, :3], axis=1), 1.0, atol=1e-5)
    assert np.allclose(np.abs(mesh.tangents[:, 3]), 1.0)
    # Double-sided blocks: front 6 verts w=+1, back 6 verts w=-1.
    for block in range(mesh.num_verts // 12):
        base = block * 12
        assert np.all(mesh.tangents[base:base + 6, 3] == 1.0)
        assert np.all(mesh.tangents[base + 6:base + 12, 3] == -1.0)


def test_draw_circle_example_function(tmp_path):
    root = repo_root()
    spec = importlib.util.spec_from_file_location(
        "openbrush_example_draw_circle", root / "examples" / "draw_circle.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    draw_circle = mod.draw_circle

    out = tmp_path / "circle.obj"
    mesh = draw_circle(out=out)
    assert out.is_file()
    text = out.read_text(encoding="utf-8")
    assert sum(1 for l in text.splitlines() if l.startswith("v ")) == 360
    assert sum(1 for l in text.splitlines() if l.startswith("vt ")) == 360
    assert sum(1 for l in text.splitlines() if l.startswith("vn ")) == 360
    assert sum(1 for l in text.splitlines() if l.startswith("f ")) == 120
    assert "o draw_circle_Ink" in text
    assert mesh_checksum(mesh) == INK_DRAW_CIRCLE_SHA256


def test_draw_circle_cli_with_brush_and_out(tmp_path):
    root = repo_root()
    out = tmp_path / "marker.obj"
    cmd = [
        sys.executable,
        str(root / "examples" / "draw_circle.py"),
        "--brush",
        "429ed64a-4e97-4466-84d3-145a861ef684",
        "--out",
        str(out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(root))
    assert proc.returncode == 0, proc.stderr
    assert "Brush: Marker" in proc.stdout
    assert "Vertices: 360" in proc.stdout
    assert "Triangles: 120" in proc.stdout
    assert "Layout:" in proc.stdout
    assert out.is_file()
    assert sum(1 for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("f ")) == 120
