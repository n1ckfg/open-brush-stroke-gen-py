"""Offscreen wgpu renderer for finalized Open Brush stroke meshes.

No window or swapchain is involved: rendering goes to an offscreen RGBA8Unorm
target with a Depth32Float depth buffer, and pixels are read back through a
256-byte-row-padded copy buffer into a numpy RGBA8 array / PIL image.

Blend modes (``m_BlendMode`` / shader hints / explicit override):
    0 or "opaque"   -> no blending, depth write enabled
    1 or "alpha"    -> SrcAlpha / OneMinusSrcAlpha, depth test no depth write
    2 or "additive" -> One / One, depth test no depth write
    3 or "multiply" -> DstColor / Zero, depth test no depth write
Shader-name hints force additive for ``*Additive*`` / ``*Bloom*`` and multiply
for ``*Multiplicative*`` unless an explicit blend override is supplied.
Opaque draws always run before blended draws.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import numpy as np

from ..catalog import data_dir, load_materials, load_shaders
from ..math3d import Color, TrTransform
from . import shaders as _shaders
from .camera import Camera

try:  # Pillow is available in the target environment but keep import lazy-safe.
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None

# ---------------------------------------------------------------------------
# Adapter / device selection
# ---------------------------------------------------------------------------
_ADAPTER_INFO_PRINTED = False


def request_adapter_sync():
    """Create a wgpu adapter honoring the ``WGPU_ADAPTER`` environment hint.

    ``WGPU_ADAPTER`` values such as ``cpu``, ``software``, ``llvmpipe`` or
    ``fallback`` force the fallback adapter; anything else uses the normal
    high-performance selection (wgpu-native may also honor the variable itself).
    """
    import wgpu

    hint = (os.environ.get("WGPU_ADAPTER") or "").strip().lower()
    force_fallback = hint in {"cpu", "software", "fallback", "llvmpipe", "lavapipe"}
    power = "high-performance" if not force_fallback else "low-power"
    adapter = wgpu.gpu.request_adapter_sync(
        power_preference=power,
        force_fallback_adapter=force_fallback,
    )
    if adapter is None and not force_fallback:
        adapter = wgpu.gpu.request_adapter_sync(
            power_preference="low-power", force_fallback_adapter=True
        )
    if adapter is None:
        raise RuntimeError("No wgpu adapter available")
    return adapter


def _print_adapter_once(info) -> None:
    global _ADAPTER_INFO_PRINTED
    if not _ADAPTER_INFO_PRINTED:
        _ADAPTER_INFO_PRINTED = True
        try:
            print(f"wgpu adapter: {info}")
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Material packing helpers
# ---------------------------------------------------------------------------
_FALLBACK_DEFAULTS: Dict[str, Tuple[float, float, float, float]] = {
    "_Color": (1.0, 1.0, 1.0, 1.0),
    "_TintColor": (1.0, 1.0, 1.0, 1.0),
    "_MainTex": (1.0, 1.0, 0.0, 0.0),
    "_Cutoff": (0.0, 0.0, 0.0, 0.0),
    "_Dissolve": (1.0, 0.0, 0.0, 0.0),
    "_Opacity": (1.0, 0.0, 0.0, 0.0),
    "_ClipStart": (0.0, 0.0, 0.0, 0.0),
    "_ClipEnd": (-1.0, 0.0, 0.0, 0.0),
    "_TimeSpeed": (1.0, 0.0, 0.0, 0.0),
    "_VertOrder": (1.0, 0.0, 0.0, 0.0),
}


@dataclass
class _ShaderDefaults:
    props: Dict[str, Tuple[float, float, float, float]] = field(default_factory=dict)
    texture_props: set = field(default_factory=set)


def _parse_default_value(prop_type: str, default: Any) -> Tuple[float, float, float, float]:
    if prop_type == "2D":
        # Texture ST (scale.xy, offset.xy); Unity texture *contents* default to
        # the host's white/bump fallback textures, properties are scale/offset.
        return (1.0, 1.0, 0.0, 0.0)
    if isinstance(default, (tuple, list)):
        vals = [float(x) for x in default]
        return tuple((vals + [0.0, 0.0, 0.0, 0.0])[:4])
    text = str(default).strip()
    if text.startswith("("):
        nums = re.findall(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", text)
        vals = [float(x) for x in nums]
        if len(vals) == 3:
            vals.append(0.0)
        while len(vals) < 4:
            vals.append(0.0)
        return (vals[0], vals[1], vals[2], vals[3])
    try:
        return (float(text), 0.0, 0.0, 0.0)
    except (TypeError, ValueError):
        return (0.0, 0.0, 0.0, 0.0)


def material_property_names() -> List[str]:
    """Sorted union of all property names declared across repo shaders."""
    try:
        data = load_shaders()
    except Exception:
        data = {}
    names = {
        p["name"]
        for entry in data.values()
        for p in entry.get("properties", [])
        if "name" in p
    }
    if not names:
        names = set(_FALLBACK_DEFAULTS)
    return sorted(names)


_DEFAULTS_CACHE: Optional[Dict[str, _ShaderDefaults]] = None


def shader_defaults_map() -> Dict[str, _ShaderDefaults]:
    global _DEFAULTS_CACHE
    if _DEFAULTS_CACHE is not None:
        return _DEFAULTS_CACHE
    try:
        data = load_shaders()
    except Exception:
        data = {}
    out: Dict[str, _ShaderDefaults] = {}
    for key, entry in data.items():
        sd = _ShaderDefaults()
        for p in entry.get("properties", []):
            pname = p.get("name")
            if not pname:
                continue
            ptype = p.get("type_spec") or p.get("type") or ""
            base_type = str(p.get("type") or "")
            if base_type == "2D":
                sd.texture_props.add(pname)
                ptype = "2D"
            sd.props[pname] = _parse_default_value(ptype, p.get("default"))
        for tp in entry.get("texture_properties", []):
            sd.texture_props.add(tp)
        out[key] = sd
        if entry.get("name") and entry["name"] not in out:
            out[entry["name"]] = sd
        path = entry.get("path")
        if path:
            stem = Path(path).stem
            if stem not in out:
                out[stem] = sd
    _DEFAULTS_CACHE = out
    return out


def _resolve_texture_path(path_like: Optional[str]) -> Optional[Path]:
    if not path_like:
        return None
    p = Path(str(path_like))
    candidates = []
    if p.is_absolute():
        candidates.append(p)
    else:
        try:
            d = data_dir()
            candidates.append(d.parent / p)
            candidates.append(d / p)
        except Exception:
            pass
        candidates.append(Path.cwd() / p)
        candidates.append(p)
    for c in candidates:
        try:
            if c.is_file():
                return c.resolve()
        except OSError:
            continue
    return None


def blend_mode_from_value(value: Any) -> str:
    if isinstance(value, str):
        s = value.strip().lower()
        if s in _shaders.BLEND_MODES:
            return s
        if s in {"multiplicative", "mult"}:
            return "multiply"
        if s in {"transparent", "alphablend"}:
            return "alpha"
        if s.isdigit():
            value = int(s)
        else:
            return "opaque"
    try:
        iv = int(value)
    except (TypeError, ValueError):
        return "opaque"
    return {0: "opaque", 1: "alpha", 2: "additive", 3: "multiply"}.get(iv, "opaque")


# Blend overrides matching Unity shader Blend/BlendOp where the catalog
# descriptor's m_BlendMode disagrees with the shader source.
SHADER_BLEND_OVERRIDES: Dict[str, str] = {
    "BubbleWand": "additive",
    "WaveformTube": "additive_min",
    "Drafting": "additive_min",
    "Slice": "alpha",
    "Electricity": "additive_min",
}


def _resolve_blend_mode(
    shader_unity_name: str,
    material: Optional[dict],
    descriptor: Any,
    explicit: Optional[str],
    shader_body: Optional[str] = None,
) -> str:
    if explicit is not None:
        return blend_mode_from_value(explicit)
    if shader_body and shader_body in SHADER_BLEND_OVERRIDES:
        return SHADER_BLEND_OVERRIDES[shader_body]
    hint = (shader_unity_name or "").lower()
    if "additive" in hint or "bloom" in hint:
        return "additive"
    if "multiplicative" in hint:
        return "multiply"
    val = None
    if material:
        if "blend_mode" in material:
            val = material.get("blend_mode")
        elif "m_BlendMode" in material:
            val = material.get("m_BlendMode")
    if val is None and descriptor is not None:
        val = getattr(descriptor, "m_BlendMode", None)
    if val is None:
        return "opaque"
    return blend_mode_from_value(val)


@dataclass
class ResolvedMaterial:
    shader_unity_name: str
    shader_body: str
    property_names: List[str]
    props: np.ndarray  # shape (N, 4) float32
    texture_paths: Dict[str, Optional[Path]]
    blend_mode: str

    def uniform_bytes(self) -> bytes:
        return np.ascontiguousarray(self.props, dtype="<f4").tobytes()


def _material_fields(material: Optional[dict]):
    if not material:
        return {}, {}, {}, {}, {}
    # Allow passing a material entry or an object with as_dict().
    if not isinstance(material, dict) and hasattr(material, "as_dict"):
        try:
            material = material.as_dict()
        except Exception:
            material = {}
    if not isinstance(material, dict):
        return {}, {}, {}, {}, {}
    if "materials" in material and isinstance(material["materials"], dict):
        material = material["materials"]
    colors = material.get("colors") or {}
    floats = material.get("floats") or {}
    vectors = material.get("vectors") or {}
    tex_envs = material.get("tex_envs") or {}
    textures = material.get("textures") or {}
    return colors, floats, vectors, tex_envs, textures


def resolve_material(
    material: Any = None,
    *,
    shader: Optional[str] = None,
    descriptor: Any = None,
    blend_mode: Optional[str] = None,
    material_data: Optional[dict] = None,
) -> ResolvedMaterial:
    """Resolve descriptor / material dict / shader name into packed uniforms."""
    mat_dict: Optional[dict] = None
    unity_shader: Optional[str] = None

    # Allow a BrushDescriptor-like object passed as ``material`` (e.g. through
    # DrawItem(mesh, material=descriptor)).
    if (
        material is not None
        and not isinstance(material, (dict, str))
        and descriptor is None
        and hasattr(material, "shader_name")
        and hasattr(material, "material_guid")
    ):
        descriptor = material
        material = None

    if descriptor is not None:
        unity_shader = getattr(descriptor, "shader_name", None)
        mat_guid = getattr(descriptor, "material_guid", None)
        if material is None and mat_guid:
            if material_data is None:
                try:
                    material_data = load_materials().get("materials", {})
                except Exception:
                    material_data = {}
            mat_dict = material_data.get(str(mat_guid)) or material_data.get(str(mat_guid).lower())
    if isinstance(material, str):
        # Could be a shader name/body name or a material GUID.
        if material in shader_defaults_map() or _shaders.resolve_shader_name(material) != _shaders.FALLBACK_NAME:
            unity_shader = unity_shader or material
        else:
            if material_data is None:
                try:
                    material_data = load_materials().get("materials", {})
                except Exception:
                    material_data = {}
            found = material_data.get(material) or material_data.get(material.lower())
            if found is not None:
                mat_dict = found
                unity_shader = unity_shader or found.get("shader_name")
            else:
                unity_shader = unity_shader or material
    elif isinstance(material, dict):
        mat_dict = material
        unity_shader = unity_shader or material.get("shader_name") or material.get("shader")
    elif material is not None:
        mat_dict = material

    if mat_dict is not None and not unity_shader:
        unity_shader = mat_dict.get("shader_name") or mat_dict.get("shader")

    if shader:
        # Explicit shader argument may be a body stem or Unity shader name.
        if shader in shader_defaults_map() or "/" in str(shader):
            unity_shader = shader
        else:
            unity_shader = shader
    if not unity_shader:
        unity_shader = "Fallback"

    shader_body = _shaders.resolve_shader_name(unity_shader)
    if shader and _shaders.resolve_shader_name(shader) != _shaders.FALLBACK_NAME:
        shader_body = _shaders.resolve_shader_name(shader)

    all_defaults = shader_defaults_map()
    primary = all_defaults.get(unity_shader) or all_defaults.get(
        str(unity_shader).split("/")[-1]
    ) or all_defaults.get(shader_body)
    defaults: Dict[str, Tuple[float, float, float, float]] = {}
    texture_props: set = set()
    if primary is not None:
        defaults.update(primary.props)
        texture_props.update(primary.texture_props)
    if shader_body == _shaders.FALLBACK_NAME:
        for k, v in _FALLBACK_DEFAULTS.items():
            defaults.setdefault(k, v)

    colors, floats, vectors, tex_envs, textures = _material_fields(mat_dict)
    prop_names = material_property_names()

    props = np.zeros((len(prop_names), 4), dtype=np.float32)
    texture_paths: Dict[str, Optional[Path]] = {prop: None for prop, _ in _shaders.TEXTURE_SLOTS}

    for i, prop in enumerate(prop_names):
        val: Optional[Tuple[float, float, float, float]] = None
        is_tex_prop = prop in texture_props or prop in tex_envs or prop in textures
        if prop in colors:
            c = colors[prop]
            if isinstance(c, dict):
                val = (float(c.get("r", 0.0)), float(c.get("g", 0.0)),
                       float(c.get("b", 0.0)), float(c.get("a", 1.0)))
            elif isinstance(c, (list, tuple)):
                nums = [float(x) for x in c] + [0.0, 0.0, 0.0, 1.0]
                val = tuple(nums[:4])
        elif prop in vectors:
            v = vectors[prop]
            if isinstance(v, dict):
                val = (float(v.get("x", 0.0)), float(v.get("y", 0.0)),
                       float(v.get("z", 0.0)), float(v.get("w", 0.0)))
            else:
                nums = [float(x) for x in v] + [0.0, 0.0, 0.0, 0.0]
                val = tuple(nums[:4])
        elif prop in floats:
            try:
                val = (float(floats[prop]), 0.0, 0.0, 0.0)
            except (TypeError, ValueError):
                val = None
        if val is None and prop in tex_envs:
            env = tex_envs[prop] or {}
            scale = env.get("scale") or {}
            offset = env.get("offset") or {}
            sx = float(scale.get("x", 1.0)) if isinstance(scale, dict) else 1.0
            sy = float(scale.get("y", 1.0)) if isinstance(scale, dict) else 1.0
            ox = float(offset.get("x", 0.0)) if isinstance(offset, dict) else 0.0
            oy = float(offset.get("y", 0.0)) if isinstance(offset, dict) else 0.0
            val = (sx, sy, ox, oy)
        if val is None and is_tex_prop:
            val = (1.0, 1.0, 0.0, 0.0)
        if val is None and prop in defaults:
            val = defaults[prop]
        if val is None:
            val = (0.0, 0.0, 0.0, 0.0)
        props[i] = val

    # Texture paths for the fixed slots.
    for prop, _ in _shaders.TEXTURE_SLOTS:
        path_like = None
        if prop in textures:
            tv = textures[prop]
            if isinstance(tv, str):
                path_like = tv
            elif isinstance(tv, dict):
                path_like = tv.get("texture_path") or tv.get("path")
        if path_like is None and prop in tex_envs:
            env = tex_envs[prop] or {}
            path_like = env.get("texture_path") or env.get("path")
        texture_paths[prop] = _resolve_texture_path(path_like)

    blend = _resolve_blend_mode(
        unity_shader, mat_dict, descriptor, blend_mode, shader_body=shader_body
    )
    return ResolvedMaterial(
        shader_unity_name=unity_shader,
        shader_body=shader_body,
        property_names=prop_names,
        props=props,
        texture_paths=texture_paths,
        blend_mode=blend,
    )


# ---------------------------------------------------------------------------
# Draw items
# ---------------------------------------------------------------------------
@dataclass
class DrawItem:
    mesh: Any
    material: Any = None
    shader: Optional[str] = None
    transform: Any = None  # TrTransform / Mat4 / 4x4 array; canvas xf_CS
    color_override: Any = None
    blend_mode: Optional[str] = None
    descriptor: Any = None


def _normalize_draw_items(items) -> List[DrawItem]:
    if items is None:
        return []
    if isinstance(items, DrawItem):
        return [items]
    if isinstance(items, dict):
        return [_dict_to_draw_item(items)]
    if hasattr(items, "num_verts") and hasattr(items, "triangles"):
        return [DrawItem(mesh=items)]
    out: List[DrawItem] = []
    for item in items:
        if isinstance(item, DrawItem):
            out.append(item)
        elif isinstance(item, dict):
            out.append(_dict_to_draw_item(item))
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            mesh = item[0]
            mat = item[1]
            extra = item[2] if len(item) > 2 else None
            out.append(DrawItem(mesh=mesh, material=mat, transform=extra))
        else:
            out.append(DrawItem(mesh=item))
    return out


def _dict_to_draw_item(d: dict) -> DrawItem:
    return DrawItem(
        mesh=d.get("mesh") or d.get("mesh_data"),
        material=d.get("material") or d.get("material_dict"),
        shader=d.get("shader") or d.get("shader_name"),
        transform=d.get("transform") or d.get("canvas_transform") or d.get("world_transform"),
        color_override=d.get("color_override") or d.get("stroke_color") or d.get("color"),
        blend_mode=d.get("blend_mode") or d.get("m_BlendMode"),
        descriptor=d.get("descriptor") or d.get("brush_descriptor"),
    )


# ---------------------------------------------------------------------------
# Matrix / geometry helpers
# ---------------------------------------------------------------------------
def _transform_to_matrix4(transform: Any) -> np.ndarray:
    if transform is None:
        return np.eye(4, dtype=np.float64)
    if isinstance(transform, TrTransform):
        return np.asarray(transform.to_matrix4x4().m, dtype=np.float64).reshape(4, 4)
    if hasattr(transform, "m") and len(getattr(transform, "m")) == 16:
        return np.asarray(transform.m, dtype=np.float64).reshape(4, 4)
    arr = np.asarray(transform, dtype=np.float64)
    if arr.shape == (4, 4):
        return arr
    if arr.size == 16:
        return arr.reshape(4, 4)
    raise ValueError(f"Unsupported transform {transform!r}")


def _pack_frame_bytes(
    view_proj: np.ndarray,
    model: np.ndarray,
    resolution: Tuple[int, int],
    time: float,
) -> bytes:
    """Pack Frame uniformly in WGSL column-major memory order (208 bytes)."""
    try:
        inv_model = np.linalg.inv(model)
    except np.linalg.LinAlgError:
        inv_model = np.eye(4, dtype=np.float64)
    parts = [
        np.asarray(view_proj, dtype="<f4").T.tobytes(),
        np.asarray(model, dtype="<f4").T.tobytes(),
        np.asarray(inv_model, dtype="<f4").T.tobytes(),
        np.asarray([resolution[0], resolution[1]], dtype="<f4").tobytes(),
        np.asarray([time], dtype="<f4").tobytes(),
        np.asarray([0.0], dtype="<f4").tobytes(),
    ]
    data = b"".join(parts)
    assert len(data) == _shaders.FRAME_SIZE
    return data


def _color_to_rgba(color: Any) -> Tuple[float, float, float, float]:
    if color is None:
        return (1.0, 1.0, 1.0, 1.0)
    if isinstance(color, Color):
        return (float(color.r), float(color.g), float(color.b), float(color.a))
    if hasattr(color, "r") and hasattr(color, "g") and hasattr(color, "b"):
        a = getattr(color, "a", 255)
        # Color32-like 0..255 support.
        vals = [color.r, color.g, color.b, a]
        if any(float(v) > 1.0 for v in vals):
            return tuple(float(v) / 255.0 for v in vals)
        return tuple(float(v) for v in vals)
    if isinstance(color, dict):
        return (float(color.get("r", 1.0)), float(color.get("g", 1.0)),
                float(color.get("b", 1.0)), float(color.get("a", 1.0)))
    vals = list(color)
    if len(vals) == 3:
        vals.append(1.0)
    return tuple(float(v) for v in vals[:4])


def build_interleaved_vertices(mesh, color_override: Any = None) -> np.ndarray:
    """Build the 26-float interleaved VIn vertex buffer for ``MeshData``."""
    n = int(getattr(mesh, "num_verts", 0))
    out = np.zeros((n, 26), dtype=np.float32)
    if n == 0:
        return out
    verts = np.asarray(mesh.vertices, dtype=np.float32)
    out[:, 0:3] = verts[:, :3]
    if getattr(mesh, "normals", None) is not None:
        normals = np.asarray(mesh.normals, dtype=np.float32)
        out[:, 3:6] = normals[:, :3]
    if getattr(mesh, "tangents", None) is not None:
        tangents = np.asarray(mesh.tangents, dtype=np.float32)
        out[:, 6:10] = tangents[:, :4]

    colors_arr = getattr(mesh, "colors", None)
    if colors_arr is not None:
        c = np.asarray(colors_arr)
        if c.dtype == np.uint8:
            cf = c.astype(np.float32) / 255.0
        else:
            cf = c.astype(np.float32)
        out[:, 10:14] = cf[:, :4]
    else:
        cf = None

    if color_override is not None:
        r, g, b, a = _color_to_rgba(color_override)
        if cf is not None:
            base_a = cf[:, 3]
            out[:, 10] = r
            out[:, 11] = g
            out[:, 12] = b
            out[:, 13] = base_a * a
        else:
            out[:, 10] = r
            out[:, 11] = g
            out[:, 12] = b
            out[:, 13] = a

    for attr, start in (("uv0", 14), ("uv1", 18), ("uv2", 22)):
        arr = getattr(mesh, attr, None)
        if arr is not None:
            a = np.asarray(arr, dtype=np.float32)
            if a.ndim == 1:
                a = a.reshape(n, -1)
            k = min(a.shape[1], 4)
            out[:, start:start + k] = a[:, :k]
    return out


def read_back(device, texture, width: int, height: int) -> np.ndarray:
    """Copy an RGBA8Unorm texture to a numpy RGBA8 array (row-major, top row 0).

    Accounts for WebGPU's 256-byte ``bytes_per_row`` alignment by copying into a
    padded staging buffer and stripping the row padding.
    """
    import wgpu

    unpadded_bpr = width * 4
    padded_bpr = ((unpadded_bpr + 255) // 256) * 256
    size = padded_bpr * height
    staging = device.create_buffer(
        size=size,
        usage=wgpu.BufferUsage.COPY_DST | wgpu.BufferUsage.MAP_READ,
        label="openbrush.readback",
    )
    encoder = device.create_command_encoder()
    encoder.copy_texture_to_buffer(
        {
            "texture": texture,
            "mip_level": 0,
            "origin": (0, 0, 0),
        },
        {
            "buffer": staging,
            "offset": 0,
            "bytes_per_row": padded_bpr,
            "rows_per_image": height,
        },
        (width, height, 1),
    )
    device.queue.submit([encoder.finish()])
    staging.map_sync(wgpu.MapMode.READ)
    raw = staging.read_mapped()
    arr = np.frombuffer(raw, dtype=np.uint8, count=size).reshape(height, padded_bpr)
    out = arr[:, :unpadded_bpr].reshape(height, width, 4).copy()
    staging.unmap()
    try:
        staging.destroy()
    except Exception:
        pass
    return out


def save_png(image, path: Union[str, os.PathLike]) -> Path:
    """Save a PIL image or numpy RGBA array as PNG using Pillow."""
    if Image is None:  # pragma: no cover
        raise RuntimeError("Pillow is required to save PNGs")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(image, np.ndarray):
        img = Image.fromarray(np.ascontiguousarray(image, dtype=np.uint8), "RGBA")
    else:
        img = image
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    img.save(p, format="PNG")
    return p


# ---------------------------------------------------------------------------
# Renderer
# ---------------------------------------------------------------------------
class Renderer:
    """Offscreen wgpu renderer context manager.

    Example::

        with Renderer(640, 480, background=(0, 0, 0, 0)) as r:
            img = r.render_stroke(mesh, descriptor, camera)
            img.save("out.png")
    """

    def __init__(
        self,
        width: int = 1280,
        height: int = 720,
        background: Sequence[float] = (0.0, 0.0, 0.0, 1.0),
        *,
        device=None,
        adapter=None,
    ):
        if width <= 0 or height <= 0:
            raise ValueError("Renderer width/height must be positive")
        self.width = int(width)
        self.height = int(height)
        bg = tuple(float(v) for v in background)
        if len(bg) == 3:
            bg = bg + (1.0,)
        if len(bg) != 4:
            raise ValueError("background must be (r, g, b) or (r, g, b, a)")
        self.background = bg

        import wgpu

        self._wgpu = wgpu
        self._owns_device = device is None
        if device is None:
            if adapter is None:
                adapter = request_adapter_sync()
            info = getattr(adapter, "info", None)
            if info is not None:
                _print_adapter_once(info)
            device = adapter.request_device_sync()
        else:
            info = getattr(getattr(device, "adapter", None), "info", None)
            if info is not None:
                _print_adapter_once(info)
        self.device = device
        self.adapter = adapter or getattr(device, "adapter", None)

        self._sampler = device.create_sampler(
            label="openbrush.default_linear",
            address_mode_u="repeat",
            address_mode_v="repeat",
            address_mode_w="repeat",
            mag_filter="linear",
            min_filter="linear",
            mipmap_filter="linear",
        )

        # Fixed 1x1 fallback textures (white; _BumpMap uses neutral flat normal).
        self._fallback_textures: Dict[str, Any] = {}
        self._fallback_views: Dict[str, Any] = {}
        self._white_tex, self._white_view = self._make_solid_texture(
            (255, 255, 255, 255), "openbrush.fallback_white"
        )
        self._neutral_normal_tex, self._neutral_normal_view = self._make_solid_texture(
            (128, 128, 255, 255), "openbrush.fallback_normal"
        )

        (
            self._frame_bgl,
            self._material_bgl,
            self._texture_bgl,
        ) = _shaders.create_bind_group_layouts(device)
        self._pipeline_layout = _shaders.create_pipeline_layout(
            device,
            [self._frame_bgl, self._material_bgl, self._texture_bgl],
        )

        self._modules: Dict[str, Any] = {}
        self._pipelines: Dict[Tuple[str, str], Any] = {}
        self._warmup_pending: set = set()
        self._texture_cache: Dict[str, Tuple[Any, Any]] = {}
        self._draw_slots = []
        self._texture_bind_groups: Dict[Tuple[Any, ...], Any] = {}

        self._frame_buffer = device.create_buffer(
            size=_shaders.FRAME_SIZE,
            usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST,
            label="openbrush.frame_uniform",
        )
        self._frame_bind_group = device.create_bind_group(
            layout=self._frame_bgl,
            entries=[
                {
                    "binding": 0,
                    "resource": {
                        "buffer": self._frame_buffer,
                        "offset": 0,
                        "size": _shaders.FRAME_SIZE,
                    },
                }
            ],
            label="openbrush.frame_bind_group",
        )

        # Offscreen targets.
        self._color_texture = device.create_texture(
            size=(self.width, self.height, 1),
            format="rgba8unorm",
            usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.COPY_SRC,
            label="openbrush.color_target",
        )
        self._color_view = self._color_texture.create_view()
        self._depth_texture = device.create_texture(
            size=(self.width, self.height, 1),
            format="depth32float",
            usage=wgpu.TextureUsage.RENDER_ATTACHMENT,
            label="openbrush.depth_target",
        )
        self._depth_view = self._depth_texture.create_view()

    # Context manager -----------------------------------------------------
    def __enter__(self) -> "Renderer":
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def close(self):
        # Resources are released when Python drops references/device exits.
        pass

    # Fallback / texture helpers -----------------------------------------
    def _make_solid_texture(self, rgba: Tuple[int, int, int, int], label: str):
        import wgpu

        tex = self.device.create_texture(
            size=(1, 1, 1),
            format="rgba8unorm",
            usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST,
            label=label,
        )
        data = bytes(rgba)
        self.device.queue.write_texture(
            {"texture": tex, "mip_level": 0, "origin": (0, 0, 0)},
            data,
            {"offset": 0, "bytes_per_row": 4, "rows_per_image": 1},
            (1, 1, 1),
        )
        view = tex.create_view()
        return tex, view

    def _load_texture(self, path: Path) -> Tuple[Any, Any]:
        key = str(path)
        cached = self._texture_cache.get(key)
        if cached is not None:
            return cached
        if Image is None:  # pragma: no cover
            raise RuntimeError("Pillow is required to load textures")
        import wgpu

        img = Image.open(path).convert("RGBA")
        arr = np.asarray(img, dtype=np.uint8)
        # Flip vertically on upload: wgpu v=0 is top row, Unity v=0 is bottom.
        arr = np.ascontiguousarray(arr[::-1, :, :])
        h, w = arr.shape[0], arr.shape[1]
        tex = self.device.create_texture(
            size=(w, h, 1),
            format="rgba8unorm",
            usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST,
            label=f"openbrush.tex.{path.name}",
        )
        self.device.queue.write_texture(
            {"texture": tex, "mip_level": 0, "origin": (0, 0, 0)},
            arr.tobytes(),
            {"offset": 0, "bytes_per_row": w * 4, "rows_per_image": h},
            (w, h, 1),
        )
        view = tex.create_view()
        result = (tex, view)
        self._texture_cache[key] = result
        return result

    def _texture_view_for(self, prop: str, path: Optional[Path]):
        if path is not None:
            try:
                return self._load_texture(path)[1]
            except Exception:
                pass
        if prop == "_BumpMap":
            return self._neutral_normal_view
        return self._white_view

    def _get_texture_bind_group(self, resolved: ResolvedMaterial):
        key_parts = []
        views = []
        for prop, _binding in _shaders.TEXTURE_SLOTS:
            path = resolved.texture_paths.get(prop)
            key_parts.append(str(path) if path is not None else None)
            views.append(self._texture_view_for(prop, path))
        key = tuple(key_parts)
        cached = self._texture_bind_groups.get(key)
        if cached is not None:
            return cached
        entries = []
        for (prop, binding), view in zip(_shaders.TEXTURE_SLOTS, views):
            entries.append({"binding": binding, "resource": view})
        entries.append({"binding": _shaders.SAMPLER_BINDING, "resource": self._sampler})
        entries.append(
            {"binding": _shaders.GLOBAL_NOISE_BINDING, "resource": self._white_view}
        )
        bg = self.device.create_bind_group(
            layout=self._texture_bgl,
            entries=entries,
            label="openbrush.texture_bind_group",
        )
        self._texture_bind_groups[key] = bg
        return bg

    # Pipeline helpers ----------------------------------------------------
    def _get_module(self, shader_body: str):
        module = self._modules.get(shader_body)
        if module is None:
            module = _shaders.load_module(self.device, shader_body)
            self._modules[shader_body] = module
        return module

    def _get_pipeline(
        self,
        shader_body: str,
        blend_mode: str,
        cull_mode: str = "none",
        vertex_entry: str = "vs_main",
        fragment_entry: str = "fs_main",
    ):
        key = (shader_body, blend_mode, cull_mode, vertex_entry, fragment_entry)
        pipe = self._pipelines.get(key)
        if pipe is None:
            module = self._get_module(shader_body)
            pipe = _shaders.create_render_pipeline(
                self.device,
                module,
                self._pipeline_layout,
                blend_mode=blend_mode,
                cull_mode=cull_mode,
                vertex_entry=vertex_entry,
                fragment_entry=fragment_entry,
                label=(
                    f"openbrush.pipeline.{shader_body}.{blend_mode}."
                    f"{cull_mode}.{vertex_entry}.{fragment_entry}"
                ),
            )
            self._pipelines[key] = pipe
            # V3D (Mesa 24.x) draws nothing on the first 1-2 frames that use a
            # freshly created pipeline; renderer warms such frames up below.
            self._warmup_pending.add(key)
        return pipe

    # Rendering -----------------------------------------------------------
    def _get_draw_slot(self, index: int, vbytes: int, ibytes: int):
        """Return (creating if needed) per-draw-index GPU buffers + bind groups.

        Buffers and bind groups are reused across frames and grown only when a
        draw needs more room. Recreating them on every frame is legal WebGPU but
        destabilises V3D (blank/partial frames after the first render).
        """
        import wgpu

        while len(self._draw_slots) <= index:
            self._draw_slots.append(None)
        slot = self._draw_slots[index]
        if slot is None:
            frame_buf = self.device.create_buffer(
                size=_shaders.FRAME_SIZE,
                usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST,
                label="openbrush.frame_uniform_draw",
            )
            frame_bg = self.device.create_bind_group(
                layout=self._frame_bgl,
                entries=[{
                    "binding": 0,
                    "resource": {"buffer": frame_buf, "offset": 0, "size": _shaders.FRAME_SIZE},
                }],
            )
            mat_buf = self.device.create_buffer(
                size=_shaders.MATERIAL_SIZE,
                usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST,
                label="openbrush.material_uniform",
            )
            mat_bg = self.device.create_bind_group(
                layout=self._material_bgl,
                entries=[{
                    "binding": 0,
                    "resource": {"buffer": mat_buf, "offset": 0, "size": _shaders.MATERIAL_SIZE},
                }],
            )
            vertex_buffer = self.device.create_buffer(
                size=max(4, vbytes),
                usage=wgpu.BufferUsage.VERTEX | wgpu.BufferUsage.COPY_DST,
                label="openbrush.vertices",
            )
            index_buffer = self.device.create_buffer(
                size=max(4, ibytes),
                usage=wgpu.BufferUsage.INDEX | wgpu.BufferUsage.COPY_DST,
                label="openbrush.indices",
            )
            slot = {
                "frame_buf": frame_buf,
                "frame_bg": frame_bg,
                "mat_buf": mat_buf,
                "mat_bg": mat_bg,
                "vertex_buffer": vertex_buffer,
                "vertex_cap": max(4, vbytes),
                "index_buffer": index_buffer,
                "index_cap": max(4, ibytes),
            }
            self._draw_slots[index] = slot
        if vbytes > slot["vertex_cap"]:
            slot["vertex_buffer"].destroy()
            slot["vertex_buffer"] = self.device.create_buffer(
                size=vbytes,
                usage=wgpu.BufferUsage.VERTEX | wgpu.BufferUsage.COPY_DST,
                label="openbrush.vertices",
            )
            slot["vertex_cap"] = vbytes
        if ibytes > slot["index_cap"]:
            slot["index_buffer"].destroy()
            slot["index_buffer"] = self.device.create_buffer(
                size=ibytes,
                usage=wgpu.BufferUsage.INDEX | wgpu.BufferUsage.COPY_DST,
                label="openbrush.indices",
            )
            slot["index_cap"] = ibytes
        return slot

    def _render_to_array(
        self,
        items,
        camera: Camera,
        *,
        time: float = 0.0,
        background: Optional[Sequence[float]] = None,
    ) -> np.ndarray:
        import wgpu

        if camera is None:
            raise ValueError("camera is required")
        draw_items = _normalize_draw_items(items)
        bg = self.background if background is None else tuple(float(v) for v in background)
        if len(bg) == 3:
            bg = bg + (1.0,)
        view_proj = camera.view_projection_for_size(self.width, self.height)

        prepared = []
        for order, item in enumerate(draw_items):
            mesh = item.mesh
            if mesh is None or int(getattr(mesh, "num_verts", 0)) == 0:
                continue
            triangles = np.asarray(mesh.triangles, dtype=np.int32)
            if triangles.size == 0 or triangles.ndim != 2 or triangles.shape[0] == 0:
                continue
            descriptor = item.descriptor
            material_arg = item.material
            resolved = resolve_material(
                material_arg,
                shader=item.shader,
                descriptor=descriptor,
                blend_mode=item.blend_mode,
            )
            model = _transform_to_matrix4(item.transform)
            verts = build_interleaved_vertices(mesh, item.color_override)
            indices = triangles.reshape(-1).astype(np.uint32, copy=False)
            prepared.append((order, resolved, model, verts, indices))

        # Opaque items first, then blended items in input order.
        prepared.sort(key=lambda row: (0 if row[1].blend_mode == "opaque" else 1, row[0]))

        # Phase A: prepare everything before opening the render pass. Buffers and
        # bind groups are reused per draw slot (see _get_draw_slot).
        draw_resources = []
        for slot_index, (_order, resolved, model, verts, indices) in enumerate(prepared):
            pass_pipelines = [
                self._get_pipeline(
                    resolved.shader_body,
                    sp.blend_mode or resolved.blend_mode,
                    sp.cull_mode or "none",
                    sp.vertex_entry,
                    sp.fragment_entry,
                )
                for sp in _shaders.passes_for_shader(resolved.shader_body)
            ]
            vb_bytes = np.ascontiguousarray(verts, dtype="<f4").tobytes()
            idx_bytes = np.ascontiguousarray(indices, dtype="<u4").tobytes()
            slot = self._get_draw_slot(slot_index, len(vb_bytes), len(idx_bytes))
            frame_data = _pack_frame_bytes(
                view_proj, model, (self.width, self.height), float(time)
            )
            self.device.queue.write_buffer(slot["frame_buf"], 0, frame_data)
            self.device.queue.write_buffer(slot["mat_buf"], 0, resolved.uniform_bytes())
            self.device.queue.write_buffer(slot["vertex_buffer"], 0, vb_bytes)
            self.device.queue.write_buffer(slot["index_buffer"], 0, idx_bytes)
            tex_bg = self._get_texture_bind_group(resolved)
            draw_resources.append(
                (pass_pipelines, slot, tex_bg, int(indices.shape[0]))
            )
        pending_warmup = bool(self._warmup_pending)
        self._warmup_pending.clear()

        def _render_once() -> np.ndarray:
            encoder = self.device.create_command_encoder()
            color_attachment = {
                "view": self._color_view,
                "clear_value": bg,
                "load_op": "clear",
                "store_op": "store",
            }
            depth_attachment = {
                "view": self._depth_view,
                "depth_clear_value": 1.0,
                "depth_load_op": "clear",
                "depth_store_op": "store",
            }
            render_pass = encoder.begin_render_pass(
                color_attachments=[color_attachment],
                depth_stencil_attachment=depth_attachment,
            )
            render_pass.set_viewport(0, 0, self.width, self.height, 0.0, 1.0)
            for pass_pipelines, slot, tex_bg, nidx in draw_resources:
                render_pass.set_bind_group(0, slot["frame_bg"])
                render_pass.set_bind_group(1, slot["mat_bg"])
                render_pass.set_bind_group(2, tex_bg)
                render_pass.set_vertex_buffer(0, slot["vertex_buffer"])
                render_pass.set_index_buffer(slot["index_buffer"], "uint32", 0, nidx * 4)
                for pipeline in pass_pipelines:
                    render_pass.set_pipeline(pipeline)
                    render_pass.draw_indexed(nidx, 1, 0, 0, 0)
            render_pass.end()
            self.device.queue.submit([encoder.finish()])
            self.device.queue.on_submitted_work_done_sync()
            return read_back(self.device, self._color_texture, self.width, self.height)

        if pending_warmup:
            _render_once()
            _render_once()
        return _render_once()

    def render(
        self,
        items,
        camera: Camera,
        *,
        time: float = 0.0,
        background: Optional[Sequence[float]] = None,
    ):
        """Render draw items and return a PIL RGBA Image."""
        if Image is None:  # pragma: no cover
            raise RuntimeError("Pillow is required for Renderer.render")
        arr = self._render_to_array(items, camera, time=time, background=background)
        return Image.fromarray(arr, "RGBA")

    def render_array(
        self,
        items,
        camera: Camera,
        *,
        time: float = 0.0,
        background: Optional[Sequence[float]] = None,
    ) -> np.ndarray:
        """Render draw items and return a numpy (H, W, 4) uint8 RGBA array."""
        return self._render_to_array(items, camera, time=time, background=background)

    # Convenience aliases
    render_numpy = render_array
    render_to_numpy = render_array

    def render_stroke(
        self,
        mesh,
        descriptor_or_material=None,
        camera: Optional[Camera] = None,
        *,
        transform=None,
        color_override=None,
        stroke_color=None,
        shader: Optional[str] = None,
        blend_mode: Optional[str] = None,
        time: float = 0.0,
        background: Optional[Sequence[float]] = None,
        return_array: bool = False,
    ):
        """Render a single finalized mesh (PIL Image by default)."""
        if camera is None:
            if mesh is not None and mesh.bounds_min is not None and mesh.bounds_max is not None:
                camera = Camera.framing(
                    mesh.bounds_min,
                    mesh.bounds_max,
                    aspect=float(self.width) / float(self.height),
                )
            else:
                camera = Camera()
        if stroke_color is not None and color_override is None:
            color_override = stroke_color
        material = descriptor_or_material
        descriptor = None
        if descriptor_or_material is not None and not isinstance(descriptor_or_material, (dict, str)):
            # Treat catalog BrushDescriptor-like objects as descriptors.
            if hasattr(descriptor_or_material, "shader_name"):
                descriptor = descriptor_or_material
                material = None
        item = DrawItem(
            mesh=mesh,
            material=material,
            shader=shader,
            transform=transform,
            color_override=color_override,
            blend_mode=blend_mode,
            descriptor=descriptor,
        )
        if return_array:
            return self.render_array([item], camera, time=time, background=background)
        return self.render([item], camera, time=time, background=background)

    def read_back(self) -> np.ndarray:
        """Read back the current offscreen color target as RGBA8 numpy."""
        return read_back(self.device, self._color_texture, self.width, self.height)

    def save_png(self, image, path) -> Path:
        return save_png(image, path)


__all__ = [
    "Renderer",
    "DrawItem",
    "ResolvedMaterial",
    "SHADER_BLEND_OVERRIDES",
    "resolve_material",
    "material_property_names",
    "shader_defaults_map",
    "blend_mode_from_value",
    "build_interleaved_vertices",
    "read_back",
    "save_png",
    "request_adapter_sync",
]
