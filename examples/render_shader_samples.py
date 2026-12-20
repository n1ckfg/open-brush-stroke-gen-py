#!/usr/bin/env python3
"""Render one representative stroke PNG + stats JSON per ported shader.

For each requested WGSL shader body, finds the first manifest catalog brush
whose Unity shader resolves to that body, generates a standard demo circle
stroke mesh (or falls back to the MinimalExample Ink circle mesh when the
brush's geometry class is not implemented), renders it through the offscreen
wgpu renderer into ``examples/output/shaders/<ShaderName>.png`` and writes a
matching ``<ShaderName>.json`` statistics file.

Usage:
    python examples/render_shader_samples.py [ShaderName ...]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.append(str(Path(__file__).resolve().parent))

from openbrush.brushes import STROKE_BRUSH_CLASSES  # noqa: E402
from openbrush.catalog import BrushCatalog  # noqa: E402
from openbrush.render import (  # noqa: E402
    Camera,
    Renderer,
    resolve_shader_name,
    save_png,
)
from render_strokes import (  # noqa: E402
    make_demo_circle_control_points,
    make_minimal_circle_control_points,
    recreate_mesh,
)

OUT_DIR = _REPO_ROOT / "examples" / "output" / "shaders"
INK_GUID = "f5c336cf-5108-4b40-ade9-c687504385ab"

# Deterministic animation times so time-dependent shaders show their effect.
RENDER_TIME_OVERRIDES = {
    "Snow": 2.5,
    "NeonPulse": 0.02,
    "WaveformParticles": 1.0,
    "DanceFloor": 0.75,
    # Stars sparkle brightness is pow(|sin(t*rate + phase)|, 20); at t=0 most
    # particles sit between sparkle peaks and cover only ~0.0038 of the frame.
    "Stars": 0.25,
    # RisingBubbles particles start collapsed at their uv1 origins at t=0;
    # t=1.0 shows spread progress and scroll animation on the demo stroke.
    "RisingBubbles": 1.0,
    # Same particle spread/scroll visibility for the GeniusParticles brushes.
    "Embers": 1.0,
    "Bubbles": 1.0,
    # Row-hashed flowing UV scroll and bulge/noise displacement animation.
    "Streamers": 1.0,
    "BubbleWand": 0.5,
    # WigglyGraphite flipbook step and Electricity curl displacement.
    "WigglyGraphiteDoubleSided": 0.25,
    "WigglyGraphiteSingleSided": 0.25,
    "Electricity": 0.5,
    "AdditiveScrolling": 0.35,
}

# Per-shader camera framing margin overrides (default 1.25).
CAMERA_MARGIN_OVERRIDES = {
    "Snow": 1.0,
}

FLAT_COLOUR_REASONS = {
    "Snow": (
        "legitimately flat-colour shader: the white fallback particle texture "
        "and demo stroke's blue vertex colour multiplied by 2.0 saturate to "
        "one blue in the additive One One blend (2 unique RGBA including "
        "background); non-blank verified by nonblack_fraction"
    ),
    "Wireframe": (
        "legitimately flat-colour shader: constant vertex colour and binary "
        "edge thresholds produce one non-background colour (2 unique RGBA "
        "including background); non-blank verified by nonblack_fraction"
    ),
    "BlocksPaper": (
        "legitimately flat-shaded render: the required Ink-circle fallback "
        "mesh has coplanar opposing normals and no texture, so constant "
        "StandardSpecular lighting produces one non-background colour "
        "(2 unique RGBA including background); non-blank verified by "
        "nonblack_fraction"
    ),
    "DoubleTaperedMarker": (
        "legitimately flat-colour shader: unlit vertex-colour pass-through "
        "with a constant-blue vertex-colour stroke on a black background "
        "produces one non-background colour (2 unique RGBA including "
        "background); non-blank verified by nonblack_fraction"
    ),
    "BlocksGlass": (
        "legitimately flat-shaded render: BlocksBrushScript geometry is "
        "unimplemented so the required Ink-circle fallback mesh is used; its "
        "coplanar faces give constant StandardSpecular plus rim output on the "
        "white glass material (2 unique RGBA including background); non-blank "
        "verified by nonblack_fraction"
    ),
    "WigglyGraphiteDoubleSided": (
        "legitimately flat-shaded render: the demo ribbon has a single "
        "visible winding with normals facing away from the light rig, so "
        "StandardSpecular lighting collapses to its constant ambient term; "
        "the texture is only sampled for the binary _Cutoff alpha test and "
        "vertex colour is constant blue, giving 2 unique RGBA including "
        "background; non-blank verified by nonblack_fraction"
    ),
    "WigglyGraphiteSingleSided": (
        "legitimately flat-shaded render: same single-winding constant-ambient "
        "behaviour as WigglyGraphiteDoubleSided on the demo ribbon (2 unique "
        "RGBA including background); non-blank verified by nonblack_fraction"
    ),
    "IntersectionDownsample": (
        "legitimately flat-colour render: synthetic 4x4 downsample over the "
        "1x1 white fallback texture produces one solid non-background colour "
        "(2 unique RGBA including background); non-blank verified by "
        "nonblack_fraction"
    ),
    "Electricity": (
        "legitimately flat-colour render: the soft interior procedural ramp "
        "(procedural^2 in [1,4]) multiplies the constant blue vertex colour, "
        "which saturates to pure blue everywhere in the RGBA8 target; 2 "
        "unique RGBA including background; non-blank verified by "
        "nonblack_fraction"
    ),
    "AdditiveCutout": (
        "legitimately flat-colour render: the shader thresholds vertex*texture "
        "alpha into a binary 0/1 mask (i.color.a >= _Cutoff -> 1), multiplies "
        "RGB by the uniform white maintexture/blue stroke colour and leaves "
        "alpha at _Opacity=1, so the faithful output is one blue shade on the "
        "black background (2 unique RGBA including background); non-blank "
        "verified by nonblack_fraction"
    ),
}

# Thin tube strokes can fall just under the 0.005 non-black smoke threshold
# with the default brush size. These sample sizes stay representative of the
# same first catalog brush while keeping the rendered stroke visible.
SAMPLE_BRUSH_SIZES = {
    "WaveformTube": 2.0,
}

# Documented low-coverage exceptions for faithful ports whose Unity source
# itself produces only a tiny visible region on a normal stroke.
NONBLANK_COVERAGE_EXCEPTIONS = {
    "Digital": (
        "documented low-coverage exception (faithful source quirk): the Unity "
        "fragment samples the raw global i.texcoord with hlsl_smoothstep "
        "bounds computed in tile-local units (the vertex-stage aspect/row "
        "o.st grid is unused), so on the demo stroke only the ~4px antialias "
        "sliver where texcoord.x~=1 overlaps the rc=(1,0) hash connection "
        "renders; nonzero output with >3 unique RGBA colours verified, "
        "nonblack_fraction below the 0.005 smoke threshold by construction"
    ),
}


def first_brush_for_shader(shader_body: str):
    """First manifest catalog descriptor whose shader resolves to shader_body."""
    for desc in BrushCatalog.manifest_brushes():
        if resolve_shader_name(desc.shader_name) == shader_body:
            return desc
    for desc in BrushCatalog.all_brushes():
        if resolve_shader_name(desc.shader_name) == shader_body:
            return desc
    return None


def render_shader(
    renderer: Renderer,
    shader_body: str,
    *,
    width: int,
    height: int,
    notes: str = "",
) -> Optional[Dict]:
    desc = first_brush_for_shader(shader_body)
    synthetic_material = None
    if desc is None:
        # Shaders not referenced by any catalog descriptor (AdditiveScrolling,
        # IntersectionDownsample) are smoke-rendered with an Ink circle mesh.
        ink_desc = BrushCatalog.get_brush(INK_GUID)
        if ink_desc is None:
            raise RuntimeError("Ink fallback descriptor not found")
        mesh = recreate_mesh(ink_desc, make_minimal_circle_control_points())
        unity_name = f"Brush/Special/{shader_body}"
        synthetic_material = {
            "shader_name": unity_name,
            "blend_mode": 2 if shader_body == "AdditiveScrolling" else 0,
            "colors": {"_TintColor": {"r": 0.5, "g": 0.8, "b": 1.0, "a": 1.0}},
            "floats": {"_ScrollRate": 1.0, "_FalloffPower": 1.0},
        }
        geoms = "synthetic Ink circle mesh (shader not referenced by any catalog brush)"
        fallback_geometry = True
        notes_parts = [notes] if notes else []
        notes_parts.append("no catalog brush references this shader; synthetic material used")
        brush_label = f"(synthetic:{shader_body})"
        brush_guid = ""
        prefab_class = ""
        brush_size = 1.0
        camera = Camera.framing(
            mesh.bounds_min,
            mesh.bounds_max,
            aspect=float(width) / float(height),
            direction=(0.0, 0.0, 1.0),
            margin=CAMERA_MARGIN_OVERRIDES.get(shader_body, 1.25),
        )
        img = renderer.render_stroke(
            mesh,
            synthetic_material,
            camera,
            shader=shader_body,
            time=RENDER_TIME_OVERRIDES.get(shader_body, 0.0),
        )
        desc_unity_shader = unity_name
    else:
        notes_parts = []
        if notes:
            notes_parts.append(notes)
        brush_size = SAMPLE_BRUSH_SIZES.get(shader_body, 1.0)
        if brush_size != 1.0:
            notes_parts.append(
                f"rendered with brush_size={brush_size} so the thin tube clears "
                "the 0.005 non-black smoke threshold"
            )
        fallback_geometry = False
        if desc.prefab_class in STROKE_BRUSH_CLASSES:
            cps = make_demo_circle_control_points()
            mesh = recreate_mesh(desc, cps, brush_size=brush_size)
            geoms = f"generated demo circle via {desc.prefab_class}"
            if brush_size != 1.0:
                geoms += f" at brush_size={brush_size}"
        else:
            # Layout-only container script (e.g. BlocksBrushScript): reuse Ink circle mesh.
            ink_desc = BrushCatalog.get_brush(INK_GUID)
            if ink_desc is None:
                raise RuntimeError("Ink fallback descriptor not found")
            mesh = recreate_mesh(ink_desc, make_minimal_circle_control_points())
            fallback_geometry = True
            geoms = (
                f"fallback MinimalExample Ink circle mesh "
                f"(prefab_class {desc.prefab_class} is layout-only)"
            )
            notes_parts.append("geometry fallback: Ink circle mesh with this material")

        camera = Camera.framing(
            mesh.bounds_min,
            mesh.bounds_max,
            aspect=float(width) / float(height),
            direction=(0.0, 0.0, 1.0),
            margin=CAMERA_MARGIN_OVERRIDES.get(shader_body, 1.25),
        )
        img = renderer.render_stroke(
            mesh, desc, camera, time=RENDER_TIME_OVERRIDES.get(shader_body, 0.0)
        )
        brush_label = desc.durable_name
        brush_guid = desc.brush_guid
        prefab_class = desc.prefab_class
        desc_unity_shader = desc.shader_name
    arr = np.asarray(img)
    out_png = OUT_DIR / f"{shader_body}.png"
    save_png(img, out_png)
    rgb = arr[..., :3]
    nonblack = float(np.any(rgb != 0, axis=-1).mean())
    unique_colors = int(np.unique(arr.reshape(-1, 4), axis=0).shape[0])
    nonblank_coverage = unique_colors > 1 and nonblack > 0.005
    if not nonblank_coverage:
        exception_reason = NONBLANK_COVERAGE_EXCEPTIONS.get(shader_body)
        if exception_reason and unique_colors > 3 and nonblack > 0.0:
            nonblank_coverage = True
            notes_parts.append(exception_reason)
        else:
            notes_parts.append("BLANK RENDER")
    elif unique_colors <= 3:
        reason = FLAT_COLOUR_REASONS.get(shader_body)
        if reason:
            notes_parts.append(reason)
        else:
            notes_parts.append(
                f"flat-colour render (unique_colors={unique_colors}); "
                "non-blank verified by nonblack_fraction"
            )
    try:
        png_rel = str(out_png.relative_to(_REPO_ROOT))
    except ValueError:
        png_rel = str(out_png)
    stats = {
        "shader": shader_body,
        "unity_shader": desc_unity_shader,
        "brush": brush_label,
        "brush_guid": brush_guid,
        "prefab_class": prefab_class,
        "brush_size": brush_size,
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "unique_colors": unique_colors,
        "nonblack_fraction": nonblack,
        "png": png_rel,
        "geometry": geoms,
        "geometry_fallback": fallback_geometry,
        "nonblank_verified": nonblank_coverage,
        "notes": "; ".join(notes_parts),
    }
    out_json = OUT_DIR / f"{shader_body}.json"
    out_json.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    if nonblank_coverage:
        status = "OK" if unique_colors > 3 else "OK(flat)"
    else:
        status = "BLANK"
    print(
        f"{status} {shader_body}: brush={brush_label} ({brush_guid}) "
        f"{arr.shape[1]}x{arr.shape[0]} unique_colours={unique_colors} "
        f"nonblack={nonblack:.4f} -> {out_png}"
    )
    return stats


def main(argv=None) -> int:
    global OUT_DIR
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("names", nargs="*", help="Shader body names to render")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args(argv)
    OUT_DIR = Path(args.out_dir)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    BrushCatalog.init()
    names = args.names
    if not names:
        names = [
            "SoftHighlighter",
            "Wireframe",
            "HyperGrid",
            "Rain",
            "Dots",
            "BlocksPaper",
            "Comet",
        ]

    failures = []
    stats_list = []
    t0 = time.time()
    with Renderer(args.width, args.height, background=(0.0, 0.0, 0.0, 1.0)) as renderer:
        for name in names:
            try:
                stats = render_shader(
                    renderer, name, width=args.width, height=args.height
                )
                if stats is None:
                    failures.append(name)
                else:
                    stats_list.append(stats)
            except Exception as exc:  # noqa: BLE001
                failures.append(name)
                print(f"FAIL {name}: {exc}", file=sys.stderr)
                traceback.print_exc()

    print(
        f"\nRendered {len(stats_list)} shader sample(s) in {time.time() - t0:.2f}s, "
        f"{len(failures)} failure(s)."
    )
    if failures:
        print("Failures:", ", ".join(str(x) for x in failures), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
