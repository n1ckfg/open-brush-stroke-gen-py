"""WGSL shader assembly, pipeline creation, and validation helpers.

Every ``render/shaders/<ShaderName>.wgsl`` file is a *body* (``vs_main`` /
``fs_main`` plus helpers). The host prepends ``_common.wgsl`` verbatim to build
the full module text. ``_common.wgsl`` is the authoritative shared contract for
uniform/vertex layouts and bind groups.

Shader body files currently ported:
    Unlit, Additive, Multiplicative, Bloom, DiffuseSingleSided,
    DiffuseDoubleSided, DiffuseNoTextureDoubleSided, DiffuseOpaqueSingleSided,
    DiffuseOpaqueDoubleSided, StandardSingleSided, StandardDoubleSided,
    StandardWireframe, plus generic Fallback.
"""

from __future__ import annotations

from dataclasses import dataclass
import functools
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

SHADERS_DIR = Path(__file__).resolve().parent / "shaders"
COMMON_NAME = "_common.wgsl"
FALLBACK_NAME = "Fallback"

# Blend mode names used by the renderer pipeline cache.
BLEND_MODES = ("opaque", "alpha", "additive", "multiply", "additive_min")


@dataclass(frozen=True)
class ShaderPass:
    """One render pass within a WGSL shader module."""

    vertex_entry: str = "vs_main"
    fragment_entry: str = "fs_main"
    cull_mode: Optional[str] = None
    blend_mode: Optional[str] = None


# Per-shader cull modes matching Unity Cull Back single-sided shaders.
SHADER_CULL_MODES: Dict[str, str] = {
    "DiffuseSingleSided": "back",
    "DiffuseOpaqueSingleSided": "back",
    "StandardSingleSided": "back",
    "Faceted": "back",
    "KeijiroTube": "back",
    "Lacewing": "back",
    "LeakyPen": "back",
    "LoftedHueShift": "back",
    "HypercolorSingleSided": "back",
    "WigglyGraphiteSingleSided": "back",
    "DiamondHull": "back",
    "MylarTube": "back",
    "MarbledRainbow": "back",
    "BlocksPaper": "back",
    "BlocksGem": "back",
}

# Multi-pass Unity shaders mapped to their WGSL entry points.
SHADER_PASSES: Dict[str, Tuple[ShaderPass, ...]] = {
    "Toon": (
        ShaderPass("vs_main", "fs_main", cull_mode="back"),
        ShaderPass("vs_outline", "fs_outline", cull_mode="front"),
    ),
    "TubeToonInverted": (
        ShaderPass("vs_fill", "fs_fill", cull_mode="back"),
        ShaderPass("vs_main", "fs_main", cull_mode="front"),
    ),
    "Electricity": (
        ShaderPass("vs_main", "fs_main", cull_mode="none"),
        ShaderPass("vs_pass2", "fs_main", cull_mode="none"),
        ShaderPass("vs_pass3", "fs_main", cull_mode="none"),
    ),
}


def passes_for_shader(shader_body: str) -> Tuple[ShaderPass, ...]:
    """Return the ordered list of render passes for ``shader_body``."""
    passes = SHADER_PASSES.get(shader_body)
    if passes is not None:
        return passes
    return (
        ShaderPass(
            "vs_main",
            "fs_main",
            cull_mode=SHADER_CULL_MODES.get(shader_body, "none"),
        ),
    )


def shader_names() -> List[str]:
    """All shader body names (file stems) except ``_common``."""
    if not SHADERS_DIR.is_dir():
        return []
    return sorted(
        p.stem for p in SHADERS_DIR.glob("*.wgsl") if p.name != COMMON_NAME
    )


def read_common_text() -> str:
    return (SHADERS_DIR / COMMON_NAME).read_text(encoding="utf-8")


def read_body_text(name: str) -> str:
    path = SHADERS_DIR / f"{name}.wgsl"
    if not path.is_file():
        raise FileNotFoundError(f"shader body not found: {path}")
    return path.read_text(encoding="utf-8")


def assemble_shader(name: str) -> str:
    """Full WGSL module text = ``_common.wgsl`` verbatim + body for ``name``."""
    return read_common_text() + "\n\n" + read_body_text(name)


# ---------------------------------------------------------------------------
# Unity shader-name -> WGSL body name resolution
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _unity_shader_to_stem() -> Dict[str, str]:
    """Map Unity shader property keys/names (e.g. ``Brush/Standard Wireframe``)
    to their .shader basename stem (``StandardWireframe``)."""
    mapping: Dict[str, str] = {}
    try:
        from ..catalog import load_shaders

        data = load_shaders()
    except Exception:
        data = {}
    for key, entry in data.items():
        candidates = [key]
        if isinstance(entry, dict):
            if entry.get("name"):
                candidates.append(entry["name"])
            path = entry.get("path")
            if path:
                stem = Path(path).stem
                mapping[key] = stem
                if entry.get("name"):
                    mapping[entry["name"]] = stem
                continue
        # Fallback: derive from key.
        stem = key.split("/")[-1].replace(" ", "")
        for c in candidates:
            mapping[c] = stem
    return mapping


def resolve_shader_name(name: Optional[str]) -> str:
    """Resolve a file stem or Unity shader name to a ported WGSL body name.

    Returns ``"Fallback"`` when the Unity shader has not been ported yet.
    """
    if not name:
        return FALLBACK_NAME
    name = str(name)
    available = set(shader_names())
    # Direct body stem.
    if name in available:
        return name
    if name.endswith(".wgsl"):
        stem = Path(name).stem
        if stem in available:
            return stem
    # Exact Unity key lookup.
    mapping = _unity_shader_to_stem()
    stem = mapping.get(name)
    if stem is None:
        # Try basename / strip spaces as a last resort.
        tail = name.split("/")[-1]
        stem = mapping.get(tail) or tail.replace(" ", "")
    if stem in available:
        return stem
    return FALLBACK_NAME


def is_shader_ported(name: Optional[str]) -> bool:
    return resolve_shader_name(name) != FALLBACK_NAME


# ---------------------------------------------------------------------------
# wgpu layout helpers (shared by validation and renderer)
# ---------------------------------------------------------------------------
FRAME_SIZE = 208  # 3 * 64 + 8 + 4 + 4 bytes
MATERIAL_SIZE = 848  # 53 * vec4f

TEXTURE_SLOTS: Tuple[Tuple[str, int], ...] = (
    ("_MainTex", 0),
    ("_BumpMap", 1),
    ("_Noise", 2),
    ("_SecondaryTex", 3),
    ("_AlphaMask", 4),
    ("_SpecTex", 5),
    ("_DisplaceTex", 6),
)
SAMPLER_BINDING = 7
GLOBAL_NOISE_BINDING = 8
TEXTURE_BINDING_COUNT = 9

VERTEX_STRIDE = 26 * 4  # 104 bytes
VERTEX_ATTRIBUTES = (
    # (shader_location, format, offset)
    (0, "float32x3", 0),
    (1, "float32x3", 12),
    (2, "float32x4", 24),
    (3, "float32x4", 40),
    (4, "float32x4", 56),
    (5, "float32x4", 72),
    (6, "float32x4", 88),
)


def create_bind_group_layouts(device):
    """Create the fixed explicit bind group layouts (frame, material, texture)."""
    frame_bgl = device.create_bind_group_layout(
        label="openbrush.frame",
        entries=[
            {
                "binding": 0,
                "visibility": _visibility(),
                "buffer": {"type": "uniform"},
            }
        ],
    )
    material_bgl = device.create_bind_group_layout(
        label="openbrush.material",
        entries=[
            {
                "binding": 0,
                "visibility": _visibility(),
                "buffer": {"type": "uniform"},
            }
        ],
    )
    entries = []
    for _prop, binding in TEXTURE_SLOTS:
        entries.append(
            {
                "binding": binding,
                "visibility": _fragment_visibility(),
                "texture": {"sample_type": "float", "view_dimension": "2d"},
            }
        )
    entries.append(
        {
            "binding": SAMPLER_BINDING,
            "visibility": _fragment_visibility(),
            "sampler": {"type": "filtering"},
        }
    )
    entries.append(
        {
            "binding": GLOBAL_NOISE_BINDING,
            "visibility": _fragment_visibility(),
            "texture": {"sample_type": "float", "view_dimension": "2d"},
        }
    )
    texture_bgl = device.create_bind_group_layout(
        label="openbrush.textures", entries=entries
    )
    return frame_bgl, material_bgl, texture_bgl


def _visibility():
    import wgpu

    return wgpu.ShaderStage.VERTEX | wgpu.ShaderStage.FRAGMENT


def _fragment_visibility():
    import wgpu

    return wgpu.ShaderStage.FRAGMENT


def create_vertex_buffer_layout():
    return {
        "array_stride": VERTEX_STRIDE,
        "step_mode": "vertex",
        "attributes": [
            {
                "shader_location": loc,
                "format": fmt,
                "offset": offset,
            }
            for loc, fmt, offset in VERTEX_ATTRIBUTES
        ],
    }


def create_pipeline_layout(device, bind_group_layouts=None):
    if bind_group_layouts is None:
        bind_group_layouts = create_bind_group_layouts(device)
    return device.create_pipeline_layout(
        label="openbrush.pipeline_layout",
        bind_group_layouts=list(bind_group_layouts),
    )


def load_module(device, name: str):
    """Compile a shader body (assembled with ``_common.wgsl``) on ``device``."""
    code = assemble_shader(name)
    return device.create_shader_module(label=f"openbrush.{name}", code=code)


def _blend_state(blend_mode: str) -> Tuple[Optional[dict], bool]:
    """Return (target_blend_dict_or_None, depth_write_enabled)."""
    mode = (blend_mode or "opaque").lower()
    if mode == "additive_min":
        return {
            "color": {
                "src_factor": "one",
                "dst_factor": "one",
                "operation": "add",
            },
            "alpha": {
                "src_factor": "one",
                "dst_factor": "one",
                "operation": "min",
            },
        }, False
    if mode == "additive":
        comp = {
            "src_factor": "one",
            "dst_factor": "one",
            "operation": "add",
        }
        return {"color": comp, "alpha": comp}, False
    if mode == "multiply":
        return {
            "color": {
                "src_factor": "dst",
                "dst_factor": "zero",
                "operation": "add",
            },
            "alpha": {
                "src_factor": "dst-alpha",
                "dst_factor": "zero",
                "operation": "add",
            },
        }, False
    if mode == "alpha":
        comp = {
            "src_factor": "src-alpha",
            "dst_factor": "one-minus-src-alpha",
            "operation": "add",
        }
        return {"color": comp, "alpha": comp}, False
    # opaque
    return None, True


def create_render_pipeline(
    device,
    module,
    pipeline_layout=None,
    *,
    blend_mode: str = "opaque",
    cull_mode: str = "none",
    vertex_entry: str = "vs_main",
    fragment_entry: str = "fs_main",
    color_format: str = "rgba8unorm",
    depth_format: str = "depth32float",
    label: str = "",
):
    """Create one render pipeline for ``module`` with fixed vertex/bind layout."""
    if pipeline_layout is None:
        pipeline_layout = create_pipeline_layout(device)
    blend, depth_write = _blend_state(blend_mode)
    target = {"format": color_format}
    if blend is not None:
        target["blend"] = blend
    depth_stencil = None
    if depth_format:
        depth_stencil = {
            "format": depth_format,
            "depth_write_enabled": depth_write,
            "depth_compare": "less",
        }
    return device.create_render_pipeline(
        label=label or "openbrush.pipeline",
        layout=pipeline_layout,
        vertex={
            "module": module,
            "entry_point": vertex_entry,
            "buffers": [create_vertex_buffer_layout()],
        },
        fragment={
            "module": module,
            "entry_point": fragment_entry,
            "targets": [target],
        },
        primitive={
            "topology": "triangle-list",
            "cull_mode": cull_mode or "none",
            "front_face": "ccw",
        },
        depth_stencil=depth_stencil,
        multisample={"count": 1},
    )


# Convenience alias for callers using the shorter name.
create_pipeline = create_render_pipeline


def validate_and_report(
    device,
    names: Optional[Iterable[str]] = None,
    *,
    verbose: bool = True,
) -> Dict[str, str]:
    """Validate shaders by creating module + render pipeline for each.

    Prints one ``PASS <name>`` / ``FAIL <name>: <reason>`` line per shader
    and returns ``{name: "PASS" | "FAIL"}``.
    """
    if names is None:
        names = shader_names()
    names = list(names)
    layouts = create_bind_group_layouts(device)
    pipeline_layout = create_pipeline_layout(device, layouts)
    results: Dict[str, str] = {}
    for name in names:
        try:
            module = load_module(device, name)
            for idx, sp in enumerate(passes_for_shader(name)):
                create_render_pipeline(
                    device,
                    module,
                    pipeline_layout,
                    blend_mode=sp.blend_mode or "opaque",
                    cull_mode=sp.cull_mode or "none",
                    vertex_entry=sp.vertex_entry,
                    fragment_entry=sp.fragment_entry,
                    label=f"validate.{name}.p{idx}",
                )
            results[name] = "PASS"
            if verbose:
                print(f"PASS {name}")
        except Exception as exc:  # noqa: BLE001 - report naga/wgpu errors
            results[name] = "FAIL"
            if verbose:
                first_line = str(exc).strip().splitlines()
                reason = first_line[0] if first_line else repr(exc)
                print(f"FAIL {name}: {reason}")
    return results


__all__ = [
    "SHADERS_DIR",
    "COMMON_NAME",
    "FALLBACK_NAME",
    "BLEND_MODES",
    "ShaderPass",
    "SHADER_CULL_MODES",
    "SHADER_PASSES",
    "passes_for_shader",
    "shader_names",
    "read_common_text",
    "read_body_text",
    "assemble_shader",
    "resolve_shader_name",
    "is_shader_ported",
    "create_bind_group_layouts",
    "create_vertex_buffer_layout",
    "create_pipeline_layout",
    "load_module",
    "create_render_pipeline",
    "create_pipeline",
    "validate_and_report",
]
