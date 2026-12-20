"""Adapter-dependent smoke tests for the offscreen wgpu renderer (Phase 2).

These tests exercise WGSL compilation/validation and actual rendering on
whatever wgpu adapter is available (Vulkan llvmpipe in CI/headless). They are
skipped cleanly when no wgpu adapter can be created.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from helpers import INK_GUID, get_desc, make_circle_control_points, recreate_mesh

from openbrush.geometry_pool import MeshData, VertexLayout
from openbrush.render import (
    Camera,
    Renderer,
    blend_mode_from_value,
    build_interleaved_vertices,
    material_property_names,
    request_adapter_sync,
    resolve_material,
    resolve_shader_name,
    shader_names,
    validate_and_report,
)
from openbrush.render import camera as camera_mod
from openbrush.render import renderer as renderer_mod
from openbrush.render import shaders as shaders_mod

BASE_SHADERS = (
    "Unlit",
    "Additive",
    "Multiplicative",
    "Bloom",
    "DiffuseSingleSided",
    "DiffuseDoubleSided",
    "DiffuseNoTextureDoubleSided",
    "DiffuseOpaqueSingleSided",
    "DiffuseOpaqueDoubleSided",
    "StandardSingleSided",
    "StandardDoubleSided",
    "StandardWireframe",
)


@pytest.fixture(scope="module")
def device():
    try:
        adapter = request_adapter_sync()
    except Exception as exc:  # pragma: no cover - platform without wgpu adapter
        pytest.skip(f"wgpu adapter unavailable: {exc}")
    if adapter is None:  # pragma: no cover
        pytest.skip("wgpu adapter unavailable")
    return adapter.request_device_sync()


@pytest.fixture(scope="module")
def ink_mesh():
    desc = get_desc(INK_GUID)
    mesh = recreate_mesh(desc, make_circle_control_points())
    return desc, mesh


@pytest.fixture(scope="module")
def small_renderer(device):
    try:
        r = Renderer(192, 192, background=(0.0, 0.0, 0.0, 1.0), device=device)
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"Failed to create offscreen renderer: {exc}")
    yield r
    r.close()


# ---------------------------------------------------------------------------
# Pure (non-adapter) contract tests
# ---------------------------------------------------------------------------
def test_frame_and_material_layout_contract():
    assert shaders_mod.FRAME_SIZE == 208
    assert shaders_mod.MATERIAL_SIZE == 53 * 16 == 848
    assert shaders_mod.VERTEX_STRIDE == 26 * 4 == 104
    common = shaders_mod.read_common_text()
    # Frame struct fields/layout are stable.
    for token in (
        "view_proj: mat4x4f",
        "model: mat4x4f",
        "inv_model: mat4x4f",
        "resolution: vec2f",
        "time: f32",
        "pad: f32",
    ):
        assert token in common
    # Every property from data/shaders.json exists in the Material struct in
    # sorted order matching the host packer.
    data_dir = Path(__file__).resolve().parents[1] / "data"
    shaders_json = json.loads((data_dir / "shaders.json").read_text(encoding="utf-8"))
    expected = sorted(
        {p["name"] for entry in shaders_json.values() for p in entry["properties"]}
    )
    assert len(expected) == 53
    assert material_property_names() == expected
    positions = [common.index(f"p_{name}: vec4f,") for name in expected]
    assert positions == sorted(positions)
    # Fixed texture bindings and fallback global noise slot are declared.
    for binding, name in (
        (0, "t_MainTex"),
        (1, "t_BumpMap"),
        (2, "t_Noise"),
        (3, "t_SecondaryTex"),
        (4, "t_AlphaMask"),
        (5, "t_SpecTex"),
        (6, "t_DisplaceTex"),
        (7, "s_linear"),
        (8, "t_GlobalNoiseTexture"),
    ):
        assert f"@group(2) @binding({binding}) var {name}" in common


def test_camera_look_at_and_projection():
    cam = Camera(position=(0.0, 0.0, 5.0), target=(0.0, 0.0, 0.0), fov_deg=45.0)
    m = cam.view_projection(1.0)
    # Origin projects to clip center; point at y=+1 projects above center.
    origin_clip = m @ np.array([0.0, 0.0, 0.0, 1.0])
    assert origin_clip[3] == pytest.approx(5.0)
    assert origin_clip[0] == pytest.approx(0.0)
    assert origin_clip[1] == pytest.approx(0.0)
    up_clip = m @ np.array([0.0, 1.0, 0.0, 1.0])
    assert up_clip[1] / up_clip[3] > 0.0
    # View-space near/far depth maps to wgpu clip range [0, 1].
    near_clip = cam.projection_matrix(1.0) @ np.array([0.0, 0.0, -cam.near, 1.0])
    far_clip = cam.projection_matrix(1.0) @ np.array([0.0, 0.0, -cam.far, 1.0])
    assert near_clip[2] / near_clip[3] == pytest.approx(0.0, abs=1e-6)
    assert far_clip[2] / far_clip[3] == pytest.approx(1.0, abs=1e-6)

    framing = Camera.framing((-1, -1, -1), (1, 1, 1), aspect=4.0 / 3.0)
    # All box corners should project inside the clip volume.
    w = framing.view_projection(4.0 / 3.0)
    for x in (-1, 1):
        for y in (-1, 1):
            for z in (-1, 1):
                p = w @ np.array([x, y, z, 1.0], dtype=np.float64)
                ndc = p[:3] / p[3]
                assert np.all(np.abs(ndc) <= 1.0 + 1e-6)


def test_material_packing_and_blend_mapping(ink_mesh):
    desc, _ = ink_mesh
    resolved = resolve_material(descriptor=desc)
    assert resolved.shader_body == "StandardDoubleSided"
    assert resolved.blend_mode == "alpha"
    assert resolved.uniform_bytes() == np.ascontiguousarray(
        resolved.props, dtype="<f4"
    ).tobytes()
    assert len(resolved.props) == 53
    assert resolved.texture_paths["_MainTex"] is not None
    assert resolved.texture_paths["_BumpMap"] is not None

    assert blend_mode_from_value(0) == "opaque"
    assert blend_mode_from_value(1) == "alpha"
    assert blend_mode_from_value(2) == "additive"
    assert blend_mode_from_value(3) == "multiply"
    assert blend_mode_from_value("Additive") == "additive"
    # Shader-name hints override opaque defaults.
    add = resolve_material(shader="Brush/Additive")
    assert add.blend_mode == "additive"
    mul = resolve_material(shader="Brush/Multiplicative")
    assert mul.blend_mode == "multiply"
    bloom = resolve_material(shader="Brush/Bloom")
    assert bloom.blend_mode == "additive"
    ported = {resolve_shader_name(name) for name in BASE_SHADERS}
    assert ported == set(BASE_SHADERS)
    assert "Fallback" in shader_names()


def test_vertex_packing_and_color_override(ink_mesh):
    _, mesh = ink_mesh
    verts = build_interleaved_vertices(mesh)
    assert verts.shape == (mesh.num_verts, 26)
    assert verts.dtype == np.float32
    assert np.allclose(verts[:, 0:3], mesh.vertices[:, :3])
    assert np.allclose(verts[:, 10:14], mesh.colors.astype(np.float32) / 255.0)

    tinted = build_interleaved_vertices(mesh, (1.0, 0.0, 0.0, 0.5))
    assert np.all(tinted[:, 10] == 1.0)
    assert np.all(tinted[:, 11] == 0.0)
    assert np.all(tinted[:, 12] == 0.0)
    assert np.allclose(tinted[:, 13], (mesh.colors[:, 3].astype(np.float32) / 255.0) * 0.5)
    # uv0 exists for Ink and occupies 4 floats.
    assert mesh.uv0 is not None
    w = min(mesh.uv0.shape[1], 4)
    assert np.allclose(verts[:, 14:14 + w], mesh.uv0[:, :w])


# ---------------------------------------------------------------------------
# Adapter-dependent tests
# ---------------------------------------------------------------------------
def test_all_base_shaders_validate_pass(device):
    results = validate_and_report(device, names=BASE_SHADERS, verbose=False)
    assert results == {name: "PASS" for name in BASE_SHADERS}
    # Fallback body (used by not-yet-ported brushes) compiles too.
    fb = validate_and_report(device, names=["Fallback"], verbose=False)
    assert fb == {"Fallback": "PASS"}


def test_ink_circle_render_is_non_blank(small_renderer, ink_mesh):
    desc, mesh = ink_mesh
    camera = Camera.framing(mesh.bounds_min, mesh.bounds_max, aspect=1.0)
    img = small_renderer.render_stroke(mesh, desc, camera)
    assert img.mode == "RGBA"
    assert img.size == (192, 192)
    arr = np.asarray(img)
    assert arr.shape == (192, 192, 4)
    assert arr.dtype == np.uint8

    # Non-zero stroke coverage against the black opaque background.
    coverage = np.any(arr[..., :3] > 0, axis=-1)
    assert float(coverage.mean()) > 0.005

    # Distinct colours > 3 (Ink is lit + textured, not a flat silhouette).
    unique_colors = np.unique(arr.reshape(-1, 4), axis=0)
    assert unique_colors.shape[0] > 3


def test_render_is_deterministic(small_renderer, ink_mesh):
    desc, mesh = ink_mesh
    camera = Camera.framing(mesh.bounds_min, mesh.bounds_max, aspect=1.0)
    a = small_renderer.render_stroke(mesh, desc, camera, return_array=True)
    b = small_renderer.render_stroke(mesh, desc, camera, return_array=True)
    assert a.shape == b.shape == (192, 192, 4)
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    assert int(diff.max()) <= 1
    assert float(diff.mean()) <= 0.01


def test_empty_stroke_list_handled(small_renderer):
    camera = Camera(position=(0.0, 0.0, 5.0), target=(0.0, 0.0, 0.0))
    arr = small_renderer.render_array([], camera, background=(0.1, 0.2, 0.3, 1.0))
    expected = np.array([round(0.1 * 255), round(0.2 * 255), round(0.3 * 255), 255], dtype=np.uint8)
    assert arr.shape == (192, 192, 4)
    # Allow ±1 LSB for GPU half-up vs Python banker's rounding (e.g. 0.3*255=76.5).
    assert np.all(np.abs(arr.astype(np.int16) - expected.astype(np.int16)) <= 1)
    # Default render() path also handles an empty list and returns a PIL image.
    img = small_renderer.render([], camera, background=(0.0, 0.0, 0.0, 1.0))
    assert img.size == (192, 192)
    black = np.asarray(img)
    assert np.all(black[..., :3] == 0)
    assert np.all(black[..., 3] == 255)


def test_render_upright_top_triangle(small_renderer):
    """A triangle in +Y appears in the top half of the image (wgpu y-up NDC
    maps row 0 to the top of the PNG, matching PIL's row order)."""
    mesh = MeshData(
        vertices=np.array(
            [[-0.5, 0.5, 0.0], [0.5, 0.5, 0.0], [0.0, 1.0, 0.0]], dtype=np.float32
        ),
        triangles=np.array([[0, 1, 2]], dtype=np.int32),
        layout=VertexLayout(bUseNormals=False, bUseColors=True),
        colors=np.array([[255, 255, 255, 255]] * 3, dtype=np.uint8),
    )
    material = {
        "shader_name": "Brush/Special/Unlit",
        "colors": {"_Color": {"r": 1.0, "g": 1.0, "b": 1.0, "a": 1.0}},
        "floats": {"_Cutoff": 0.0, "_Dissolve": 1.0},
    }
    camera = Camera(
        position=(0.0, 0.0, 5.0), target=(0.0, 0.0, 0.0), fov_deg=45.0, near=0.1, far=50.0
    )
    arr = small_renderer.render_stroke(
        mesh, material, camera, background=(0.0, 0.0, 0.0, 1.0), return_array=True
    )
    coverage = np.any(arr[..., :3] > 0, axis=-1)
    top = coverage[: 192 // 2]
    bottom = coverage[192 // 2 :]
    assert int(top.sum()) > 0
    assert int(bottom.sum()) == 0


def test_readback_non_aligned_width(device):
    """Readback strips 256-byte row padding for widths that are not multiples
    of 64 pixels."""
    with Renderer(101, 73, background=(0.2, 0.4, 0.6, 1.0), device=device) as r:
        arr = r.render_array([], Camera())
        expected = np.array(
            [round(0.2 * 255), round(0.4 * 255), round(0.6 * 255), 255],
            dtype=np.uint8,
        )
        assert arr.shape == (73, 101, 4)
        assert np.all(arr == expected)


def test_curated_geometry_and_fallback_render_smoke(small_renderer):
    """A geometry brush mesh still renders through the generic Fallback shader
    even after its dedicated Unity shader has its own WGSL port."""
    from helpers import make_curve_control_points

    desc = get_desc("1caa6d7d-f015-3f54-3a4b-8b5354d39f81")  # Comet (TubeBrush)
    mesh = recreate_mesh(desc, make_curve_control_points())
    camera = Camera.framing(mesh.bounds_min, mesh.bounds_max, aspect=1.0)
    resolved = resolve_material(
        descriptor=desc, shader=shaders_mod.FALLBACK_NAME
    )
    assert resolved.shader_body == shaders_mod.FALLBACK_NAME
    arr = small_renderer.render_stroke(
        mesh,
        desc,
        camera,
        shader=shaders_mod.FALLBACK_NAME,
        background=(0.0, 0.0, 0.0, 1.0),
        return_array=True,
    )
    coverage = np.any(arr[..., :3] > 0, axis=-1)
    assert float(coverage.mean()) > 0.001
    assert np.unique(arr.reshape(-1, 4), axis=0).shape[0] > 1


def test_multipass_cull_and_blend_contracts():
    assert "additive_min" in shaders_mod.BLEND_MODES
    blend, depth_write = shaders_mod._blend_state("additive_min")
    assert depth_write is False
    assert blend["alpha"]["operation"] == "min"
    assert blend["alpha"]["src_factor"] == "one"
    assert blend["alpha"]["dst_factor"] == "one"

    assert len(shaders_mod.passes_for_shader("Toon")) == 2
    assert len(shaders_mod.passes_for_shader("TubeToonInverted")) == 2
    assert len(shaders_mod.passes_for_shader("Electricity")) == 3
    assert shaders_mod.passes_for_shader("StandardSingleSided")[0].cull_mode == "back"
    assert shaders_mod.passes_for_shader("StandardDoubleSided")[0].cull_mode == "none"

    assert resolve_material(shader="BubbleWand").blend_mode == "additive"
    assert resolve_material(shader="WaveformTube").blend_mode == "additive_min"
    assert resolve_material(shader="Drafting").blend_mode == "additive_min"
    assert resolve_material(shader="Slice").blend_mode == "alpha"


def test_new_shaders_and_multipass_validate_and_render(device, small_renderer, ink_mesh):
    names = (
        "AdditiveScrolling",
        "HypercolorSingleSided",
        "WigglyGraphiteSingleSided",
        "IntersectionDownsample",
        "Toon",
        "TubeToonInverted",
        "Electricity",
    )
    results = validate_and_report(device, names=names, verbose=False)
    assert results == {name: "PASS" for name in names}

    desc, mesh = ink_mesh
    cam = Camera.framing(mesh.bounds_min, mesh.bounds_max, aspect=1.0)
    for name in ("AdditiveScrolling", "IntersectionDownsample"):
        arr = small_renderer.render_stroke(
            mesh,
            {
                "shader_name": f"Brush/Special/{name}",
                "colors": {"_TintColor": {"r": 0.5, "g": 0.8, "b": 1.0, "a": 1.0}},
                "floats": {"_ScrollRate": 1.0, "_FalloffPower": 1.0},
            },
            cam,
            shader=name,
            time=0.35,
            return_array=True,
        )
        assert float(np.any(arr[..., :3] > 0, axis=-1).mean()) > 0.001

    for brush_name, t in (
        ("Toon", 0.0),
        ("TubeToonInverted", 0.0),
        ("Electricity", 0.5),
    ):
        bdesc = get_desc(brush_name)
        bmesh = recreate_mesh(bdesc, make_circle_control_points())
        bcam = Camera.framing(bmesh.bounds_min, bmesh.bounds_max, aspect=1.0)
        arr = small_renderer.render_stroke(bmesh, bdesc, bcam, time=t, return_array=True)
        assert float(np.any(arr[..., :3] > 0, axis=-1).mean()) > 0.001
