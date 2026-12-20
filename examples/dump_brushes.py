#!/usr/bin/env python3
"""Generate representative strokes for the ported brush families.

By default this builds a circle and a wavy 3D path with varying pressure for a
curated set of manifest brush GUIDs (one representative of every implemented
prefab class, plus Comet for the Tube shape-modifier path) and prints the
resulting vertex/triangle counts and bounds.

With ``--all`` it runs both paths for every manifest descriptor whose
``prefab_class`` is implemented (90 descriptors in Phase 1b), reports any
failures, and exits non-zero if anything failed.
"""

from __future__ import annotations

import argparse
import math
import sys
import traceback
from pathlib import Path
from typing import Iterable, List, Tuple

# Allow running directly from a source checkout without installation.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from openbrush.brushes import LAYOUT_ONLY_BRUSH_CLASSES, STROKE_BRUSH_CLASSES  # noqa: E402
from openbrush.canvas import Canvas, Pointer  # noqa: E402
from openbrush.catalog import BrushCatalog, BrushDescriptor  # noqa: E402
from openbrush.math3d import Color, Quat, TrTransform, Vec3  # noqa: E402
from openbrush.stroke import ControlPoint, Stroke  # noqa: E402

# Curated default manifest brush GUIDs: one of each implemented prefab class
# (three QuadStrip variants + all six GeometryBrush subclasses), plus Comet as
# a second TubeBrush example using a shape modifier.
DEFAULT_BRUSH_GUIDS: Tuple[Tuple[str, str], ...] = (
    ("Ink", "f5c336cf-5108-4b40-ade9-c687504385ab"),
    ("Flat", "2d35bcf0-e4d8-452c-97b1-3311be063130"),
    ("Wireframe", "2c1a6a63-6552-4d23-86d7-58f6fba8581b"),
    ("DoubleTaperedFlat", "0d3889f3-3ede-470c-8af4-f44813306126"),
    ("ThickGeometry", "39ee7377-7a9e-47a7-a0f8-0c77712f75d3"),
    ("NeonPulse", "b2ffef01-eaaa-4ab5-aa64-95a2c4f5dbc6"),
    ("Comet", "1caa6d7d-f015-3f54-3a4b-8b5354d39f81"),
    ("Splatter", "8dc4a70c-d558-4efd-a5ed-d4e860f40dc3"),
    ("HyperGrid", "6a1cf9f9-032c-45ec-9b6e-a6680bee32e9"),
    ("Embers", "02ffb866-7fb2-4d15-b761-1012cefb1360"),
)


def make_circle_control_points(
    segments: int = 32, radius: float = 1.5
) -> List[ControlPoint]:
    """32-segment circle with a smooth, varying pressure profile."""
    control_points: List[ControlPoint] = []
    for i in range(segments):
        angle = i * 2.0 * math.pi / segments
        position = Vec3(math.cos(angle) * radius, math.sin(angle) * radius, 0.0)
        rotation = Quat.look_rotation(Vec3.forward, position)
        pressure = 0.45 + 0.5 * (0.5 + 0.5 * math.sin(3.0 * angle + 0.4))
        control_points.append(
            ControlPoint(
                m_Pos=position,
                m_Orient=rotation,
                m_Pressure=pressure,
                m_TimestampMs=i * 10,
            )
        )
    return control_points


def make_wavy_control_points(
    count: int = 44, radius: float = 1.25
) -> List[ControlPoint]:
    """A wavy 3D squiggle with varying pressure and timestamps."""
    pts: List[Vec3] = []
    for i in range(count + 1):
        t = i / float(count)
        angle = t * 2.4 * math.pi
        wave = 0.32 * math.sin(t * 5.0 * math.pi)
        z = 0.55 * math.sin(t * 3.0 * math.pi)
        r = radius * (1.0 + 0.14 * math.sin(t * 4.0 * math.pi))
        pts.append(Vec3(math.cos(angle) * r, math.sin(angle) * r + wave, z))

    control_points: List[ControlPoint] = []
    for i, pos in enumerate(pts[:-1]):
        delta = pts[i + 1] - pos
        fwd = delta.normalized if delta.magnitude > 1e-6 else Vec3.forward
        rotation = Quat.look_rotation(fwd, Vec3.up)
        pressure = 0.4 + 0.55 * (0.5 + 0.5 * math.sin(i * 0.37 + 0.2))
        control_points.append(
            ControlPoint(
                m_Pos=pos,
                m_Orient=rotation,
                m_Pressure=pressure,
                m_TimestampMs=i * 15,
            )
        )
    return control_points


def _recreate_mesh(desc: BrushDescriptor, control_points: Iterable[ControlPoint]):
    cps = list(control_points)
    canvas = Canvas()
    pointer = Pointer(canvas)
    stroke = Stroke()
    stroke.m_Type = Stroke.Type.NotCreated
    stroke.m_IntendedCanvas = canvas
    stroke.m_BrushGuid = desc.brush_guid
    stroke.m_BrushScale = 1.0
    stroke.m_BrushSize = 1.0
    stroke.m_Color = Color.blue
    stroke.m_Seed = 0
    stroke.m_ControlPoints = cps
    stroke.m_ControlPointsToDrop = [False] * len(cps)
    return stroke.Recreate(pointer, TrTransform.identity, canvas)


def _bounds_text(mesh) -> str:
    if mesh.bounds_min is None or mesh.bounds_max is None:
        return "bounds=(none)"
    bmin = mesh.bounds_min
    bmax = mesh.bounds_max
    return (
        "bounds min=({:.5g}, {:.5g}, {:.5g}) max=({:.5g}, {:.5g}, {:.5g})".format(
            float(bmin[0]),
            float(bmin[1]),
            float(bmin[2]),
            float(bmax[0]),
            float(bmax[1]),
            float(bmax[2]),
        )
    )


def _validate_mesh(mesh) -> None:
    if mesh is None:
        raise RuntimeError("stroke generated no mesh")
    if mesh.num_verts <= 0:
        raise RuntimeError("mesh has no vertices")
    if mesh.num_tris <= 0:
        raise RuntimeError("mesh has no triangles")
    if mesh.bounds_min is None or mesh.bounds_max is None:
        raise RuntimeError("mesh has no bounds")


def _print_stats(
    desc: BrushDescriptor, path_label: str, mesh, indent: str = "  "
) -> None:
    print(
        f"{indent}{path_label}: {mesh.num_verts} verts, {mesh.num_tris} tris, "
        f"{_bounds_text(mesh)}"
    )
    print(f"{indent}  layout: {mesh.layout.describe()}")


def run_default() -> int:
    BrushCatalog.init()
    circle = make_circle_control_points()
    wavy = make_wavy_control_points()
    print(
        f"Running {len(DEFAULT_BRUSH_GUIDS)} representative manifest brushes "
        "on circle and wavy paths (varying pressure)"
    )
    failures = []
    for index, (name, guid) in enumerate(DEFAULT_BRUSH_GUIDS, start=1):
        desc = BrushCatalog.GetBrush(guid)
        if desc is None:
            print(f"[{index:2d}] ERROR brush GUID not found: {name} ({guid})")
            failures.append((name, guid, "not found"))
            continue
        print(
            f"[{index:2d}] {desc.durable_name} ({desc.brush_guid}) "
            f"[{desc.prefab_class}]"
        )
        for path_label, cps in (("circle", circle), ("wavy", wavy)):
            try:
                mesh = _recreate_mesh(desc, cps)
                _validate_mesh(mesh)
                _print_stats(desc, path_label, mesh)
            except Exception as exc:  # pragma: no cover - diagnostic path
                print(f"  {path_label}: FAILED: {exc}")
                failures.append((name, guid, f"{path_label}: {exc}"))
    if failures:
        print(f"\nFAILED: {len(failures)} default brush run(s) failed")
        return 1
    print("\nAll default brush runs succeeded.")
    return 0


def run_all() -> int:
    BrushCatalog.init()
    circle = make_circle_control_points()
    wavy = make_wavy_control_points()
    descriptors = [
        desc
        for desc in BrushCatalog.manifest_brushes()
        if desc.prefab_class in STROKE_BRUSH_CLASSES
    ]
    layout_only = [
        desc
        for desc in BrushCatalog.manifest_brushes()
        if desc.prefab_class in LAYOUT_ONLY_BRUSH_CLASSES
    ]
    print(
        f"Running {len(descriptors)} stroke-generating manifest descriptors "
        f"(skipping {len(layout_only)} layout-only container scripts) "
        "on circle and wavy paths (varying pressure)"
    )
    failures = []
    total_meshes = 0
    for index, desc in enumerate(descriptors, start=1):
        print(
            f"[{index:3d}] {desc.durable_name} ({desc.brush_guid}) "
            f"[{desc.prefab_class}]"
        )
        for path_label, cps in (("circle", circle), ("wavy", wavy)):
            # ConcaveHullBrush with QuillPen is strictly coplanar on the 2D XY
            # circle and faithfully yields an empty hull; run the wavy 3D path.
            if desc.prefab_class == "ConcaveHullBrush" and path_label == "circle":
                print("  circle: skipped (strictly coplanar QuillPen input)")
                continue
            try:
                mesh = _recreate_mesh(desc, cps)
                _validate_mesh(mesh)
                total_meshes += 1
                _print_stats(desc, path_label, mesh)
            except Exception as exc:
                print(f"  {path_label}: FAILED: {exc}")
                traceback.print_exc()
                failures.append(
                    (desc.durable_name, desc.brush_guid, path_label, str(exc))
                )

    print(
        f"\nGenerated {total_meshes} mesh(es) across {len(descriptors)} "
        f"manifest descriptors; {len(failures)} failure(s)."
    )
    if failures:
        print("Failures:")
        for name, guid, path_label, error in failures:
            print(f"  - {name} ({guid}) [{path_label}]: {error}")
        return 1
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all",
        action="store_true",
        help=(
            "run every manifest descriptor whose prefab_class is implemented "
            "and report failures"
        ),
    )
    args = parser.parse_args(argv)
    if args.all:
        return run_all()
    return run_default()


if __name__ == "__main__":
    raise SystemExit(main())
