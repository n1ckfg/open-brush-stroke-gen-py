#!/usr/bin/env python3
"""Render finalized Open Brush stroke meshes to PNG with the offscreen wgpu renderer.

Default run renders the MinimalExample Ink circle plus a representative set of
implemented brushes (flat ribbon, flat geometry, thick ribbon, tube/comet,
spray, particles; covering stretch and distance quad-strip UV modes) into
``examples/output/``.

``--all`` renders every manifest descriptor whose prefab class is implemented
in Phase 1 (90 descriptors); descriptors whose shader is not ported yet use the
generic ``Fallback.wgsl`` shader so every geometry brush still renders.
"""

from __future__ import annotations

import argparse
import math
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Iterable, List, Tuple

import numpy as np

# Allow running directly from a source checkout without installation.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from openbrush.brushes import STROKE_BRUSH_CLASSES  # noqa: E402
from openbrush.canvas import Canvas, Pointer  # noqa: E402
from openbrush.catalog import BrushCatalog  # noqa: E402
from openbrush.math3d import Color, Quat, TrTransform, Vec3  # noqa: E402
from openbrush.render import (  # noqa: E402
    Camera,
    Renderer,
    is_shader_ported,
    resolve_shader_name,
    save_png,
)
from openbrush.stroke import ControlPoint, Stroke  # noqa: E402

DEFAULT_OUT_DIR = _REPO_ROOT / "examples" / "output"

DEFAULT_GUIDES: Tuple[Tuple[str, str, str], ...] = (
    ("Ink", "f5c336cf-5108-4b40-ade9-c687504385ab", "MinimalExample Ink circle (quad-strip stretch UV)"),
    ("Flat", "2d35bcf0-e4d8-452c-97b1-3311be063130", "Flat (quad-strip distance UV)"),
    ("DoubleTaperedFlat", "0d3889f3-3ede-470c-8af4-f44813306126", "FlatGeometryBrush (no-texture diffuse)"),
    ("ThickGeometry", "39ee7377-7a9e-47a7-a0f8-0c77712f75d3", "Thick ribbon (Standard single-sided)"),
    ("Comet", "1caa6d7d-f015-3f54-3a4b-8b5354d39f81", "Tube/comet modifier (fallback shader)"),
    ("Splatter", "8dc4a70c-d558-4efd-a5ed-d4e860f40dc3", "Spray quads (Diffuse double-sided)"),
    ("Embers", "02ffb866-7fb2-4d15-b761-1012cefb1360", "Genius particles geometry (fallback shader)"),
)


def make_minimal_circle_control_points(
    segments: int = 32, radius: float = 1.5
) -> List[ControlPoint]:
    """Exact MinimalExample.DrawCircle control point path."""
    path = []
    for i in range(segments):
        angle = i * 2.0 * math.pi / segments
        position = Vec3(math.cos(angle) * radius, math.sin(angle) * radius, 0.0)
        rotation = Quat.look_rotation(Vec3.forward, position)
        path.append(TrTransform.TRS(position, rotation, 1.0))
    control_points: List[ControlPoint] = []
    time_ms = 0
    for i in range(len(path) - 1):
        control_points.append(
            ControlPoint(
                m_Pos=path[i].translation,
                m_Orient=path[i].rotation,
                m_Pressure=path[i].scale,
                m_TimestampMs=time_ms,
            )
        )
        time_ms += 1
    return control_points


def make_demo_circle_control_points(
    segments: int = 32, radius: float = 1.5
) -> List[ControlPoint]:
    """Circle with varying pressure/timestamps (matches dump_brushes.py)."""
    cps: List[ControlPoint] = []
    for i in range(segments):
        angle = i * 2.0 * math.pi / segments
        position = Vec3(math.cos(angle) * radius, math.sin(angle) * radius, 0.0)
        rotation = Quat.look_rotation(Vec3.forward, position)
        pressure = 0.45 + 0.5 * (0.5 + 0.5 * math.sin(3.0 * angle + 0.4))
        cps.append(
            ControlPoint(
                m_Pos=position,
                m_Orient=rotation,
                m_Pressure=pressure,
                m_TimestampMs=i * 10,
            )
        )
    return cps


def recreate_mesh(desc, control_points, brush_size: float = 1.0):
    canvas = Canvas()
    pointer = Pointer(canvas)
    cps = list(control_points)
    stroke = Stroke()
    stroke.m_Type = Stroke.Type.NotCreated
    stroke.m_IntendedCanvas = canvas
    stroke.m_BrushGuid = desc.brush_guid
    stroke.m_BrushScale = 1.0
    stroke.m_BrushSize = brush_size
    stroke.m_Color = Color.blue
    stroke.m_Seed = 0
    stroke.m_ControlPoints = cps
    stroke.m_ControlPointsToDrop = [False] * len(cps)
    mesh = stroke.Recreate(pointer, TrTransform.identity, canvas)
    if mesh is None:
        raise RuntimeError(f"failed to generate mesh for {desc.durable_name}")
    return mesh


def _safe_filename(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(name)).strip("_")
    return s or "brush"


def render_one(
    renderer: Renderer,
    desc,
    mesh,
    out_path: Path,
    *,
    label: str = "",
    render_time: float = 0.0,
):
    aspect = float(renderer.width) / float(renderer.height)
    bmin = mesh.bounds_min if mesh.bounds_min is not None else np.zeros(3, dtype=np.float32)
    bmax = mesh.bounds_max if mesh.bounds_max is not None else np.ones(3, dtype=np.float32)
    camera = Camera.framing(bmin, bmax, aspect=aspect, direction=(0.0, 0.0, 1.0), margin=1.25)
    img = renderer.render_stroke(mesh, desc, camera, time=render_time)
    arr = np.asarray(img)
    save_png(img, out_path)
    rgb = arr[..., :3]
    bg = arr[0, 0, :3]
    nonblack = float(np.any(rgb != 0, axis=-1).mean())
    distinct_bg = float(np.any(rgb != bg, axis=-1).mean())
    unique_colors = int(np.unique(arr.reshape(-1, 4), axis=0).shape[0])
    body = resolve_shader_name(desc.shader_name)
    ported = is_shader_ported(desc.shader_name)
    stats = {
        "name": desc.durable_name,
        "file": str(out_path),
        "width": int(arr.shape[1]),
        "height": int(arr.shape[0]),
        "unique_colors": unique_colors,
        "nonblack_fraction": nonblack,
        "coverage_fraction": distinct_bg,
        "shader": body,
        "fallback": not ported,
    }
    tag = label or desc.durable_name
    print(
        f"{tag}: {arr.shape[1]}x{arr.shape[0]} verts={mesh.num_verts} tris={mesh.num_tris} "
        f"shader={body}{' (fallback)' if not ported else ''} "
        f"unique_colours={unique_colors} nonblack={nonblack:.3f} "
        f"coverage={distinct_bg:.3f} -> {out_path}"
    )
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--all", action="store_true", help="Render every implemented manifest descriptor")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--height", type=int, default=480)
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    ap.add_argument("--background", default="0,0,0,1", help="r,g,b[,a] clear colour")
    args = ap.parse_args(argv)

    bg_parts = [float(x) for x in args.background.split(",")]
    if len(bg_parts) == 3:
        bg_parts.append(1.0)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    BrushCatalog.init()

    jobs = []
    if args.all:
        for desc in BrushCatalog.manifest_brushes():
            if desc.prefab_class not in STROKE_BRUSH_CLASSES:
                continue
            # ConcaveHullBrush (QuillPen) is strictly coplanar on a 2D XY circle;
            # give it a slight 3D wave so it produces a valid 3D hull.
            if desc.prefab_class == "ConcaveHullBrush":
                cps = make_demo_circle_control_points()
                cps = [
                    ControlPoint(
                        m_Pos=Vec3(cp.m_Pos.x, cp.m_Pos.y, 0.35 * math.sin(i * 0.6)),
                        m_Orient=cp.m_Orient,
                        m_Pressure=cp.m_Pressure,
                        m_TimestampMs=cp.m_TimestampMs,
                    )
                    for i, cp in enumerate(cps)
                ]
            else:
                cps = make_demo_circle_control_points()
            jobs.append((desc, cps, out_dir / f"render_all_{_safe_filename(desc.durable_name)}.png"))
    else:
        for name, guid, label in DEFAULT_GUIDES:
            desc = BrushCatalog.get_brush(guid)
            if desc is None:
                print(f"warning: brush not found: {name} ({guid})", file=sys.stderr)
                continue
            cps = (
                make_minimal_circle_control_points()
                if name == "Ink"
                else make_demo_circle_control_points()
            )
            jobs.append((desc, cps, out_dir / f"render_{_safe_filename(name)}.png"))

    failures = []
    stats = []
    t0 = time.time()
    with Renderer(args.width, args.height, background=tuple(bg_parts)) as renderer:
        for desc, cps, path in jobs:
            try:
                mesh = recreate_mesh(desc, cps)
                render_time = 0.75 if resolve_shader_name(desc.shader_name) == "DanceFloor" else 0.0
                stats.append(render_one(renderer, desc, mesh, path, render_time=render_time))
            except Exception as exc:  # noqa: BLE001
                failures.append((desc.durable_name, exc))
                print(f"FAIL {desc.durable_name}: {exc}", file=sys.stderr)
                traceback.print_exc()

    print(
        f"\nRendered {len(stats)} PNG(s) in {time.time() - t0:.2f}s, "
        f"{len(failures)} failure(s)."
    )
    if stats:
        blank = [s for s in stats if s["unique_colors"] <= 1 or s["coverage_fraction"] <= 0.0]
        if blank:
            print("Blank renders:", ", ".join(s["name"] for s in blank), file=sys.stderr)
            return 1
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
