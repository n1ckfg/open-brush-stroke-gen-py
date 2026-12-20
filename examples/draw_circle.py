#!/usr/bin/env python3
"""Port of MinimalExample.DrawCircle (Assets/Scenes/MinimalExample.cs).

Draws a 32-segment blue circle of radius 1.5 on the XY plane with the default
Ink brush, prints mesh statistics, and writes an OBJ file.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

# Allow running directly from a source checkout without installation.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from openbrush.canvas import Canvas, Pointer  # noqa: E402
from openbrush.catalog import BrushCatalog  # noqa: E402
from openbrush.export import write_obj  # noqa: E402
from openbrush.math3d import Color, Quat, TrTransform, Vec3  # noqa: E402
from openbrush.stroke import ControlPoint, Stroke  # noqa: E402

INK_GUID = "f5c336cf-5108-4b40-ade9-c687504385ab"
DEFAULT_OUT = _REPO_ROOT / "examples" / "output" / "draw_circle.obj"


def make_circle_control_points(
    segments: int = 32, radius: float = 1.5
) -> list[ControlPoint]:
    path = []
    for i in range(segments):
        angle = i * 2.0 * math.pi / segments
        position = Vec3(math.cos(angle) * radius, math.sin(angle) * radius, 0.0)
        rotation = Quat.look_rotation(Vec3.forward, position)
        path.append(TrTransform.TRS(position, rotation, 1.0))

    control_points: list[ControlPoint] = []
    time = 0
    for vertex_index in range(len(path) - 1):
        position = path[vertex_index].translation
        orientation = path[vertex_index].rotation
        pressure = path[vertex_index].scale
        control_points.append(
            ControlPoint(
                m_Pos=position,
                m_Orient=orientation,
                m_Pressure=pressure,
                m_TimestampMs=time,
            )
        )
        time += 1
    return control_points


def resolve_brush(brush_guid: str):
    desc = BrushCatalog.GetBrush(brush_guid)
    if desc is None:
        # Be forgiving if the caller passes an asset guid or durable name.
        for candidate in BrushCatalog.all_brushes():
            if (
                (candidate.asset_guid or "").lower() == brush_guid.lower()
                or candidate.durable_name == brush_guid
            ) and not candidate.hidden_in_gui:
                desc = candidate
                break
            if candidate.durable_name == brush_guid and desc is None:
                desc = candidate
    if desc is None:
        raise SystemExit(f"error: brush not found: {brush_guid}")
    return desc


def draw_circle(
    brush_guid: str = INK_GUID,
    out: str | Path = DEFAULT_OUT,
    segments: int = 32,
    radius: float = 1.5,
):
    BrushCatalog.init()
    desc = resolve_brush(brush_guid)
    canvas = Canvas()
    pointer = Pointer(canvas)

    control_points = make_circle_control_points(segments=segments, radius=radius)
    stroke = Stroke()
    stroke.m_Type = Stroke.Type.NotCreated
    stroke.m_IntendedCanvas = canvas
    stroke.m_BrushGuid = desc.brush_guid
    stroke.m_BrushScale = 1.0
    stroke.m_BrushSize = 1.0
    stroke.m_Color = Color.blue
    stroke.m_Seed = 0
    stroke.m_ControlPoints = control_points
    stroke.m_ControlPointsToDrop = [False] * len(control_points)

    mesh = stroke.Recreate(pointer, TrTransform.identity, canvas)
    if mesh is None:
        raise SystemExit(f"error: failed to generate geometry for {desc.durable_name}")

    out_path = Path(out)
    write_obj(mesh, out_path, object_name=f"draw_circle_{desc.durable_name}")

    print(f"Brush: {desc.durable_name} ({desc.brush_guid}) [{desc.prefab_class}]")
    print(f"Vertices: {mesh.num_verts}")
    print(f"Triangles: {mesh.num_tris} ({mesh.indices.shape[0]} indices)")
    if mesh.bounds_min is not None:
        bmin = mesh.bounds_min
        bmax = mesh.bounds_max
        ctr = mesh.bounds_center
        size = mesh.bounds_size
        print(
            "Bounds min: ({:.6g}, {:.6g}, {:.6g})".format(
                float(bmin[0]), float(bmin[1]), float(bmin[2])
            )
        )
        print(
            "Bounds max: ({:.6g}, {:.6g}, {:.6g})".format(
                float(bmax[0]), float(bmax[1]), float(bmax[2])
            )
        )
        print(
            "Bounds center: ({:.6g}, {:.6g}, {:.6g})  size: ({:.6g}, {:.6g}, {:.6g})".format(
                float(ctr[0]),
                float(ctr[1]),
                float(ctr[2]),
                float(size[0]),
                float(size[1]),
                float(size[2]),
            )
        )
    print(f"Layout: {mesh.layout.describe()}")
    print(f"Wrote OBJ: {out_path}")
    return mesh


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--brush",
        default=INK_GUID,
        help="Brush GUID (m_Guid storage guid; asset guid or durable name also accepted)",
    )
    ap.add_argument(
        "--out",
        default=str(DEFAULT_OUT),
        help="Output OBJ path (default: examples/output/draw_circle.obj)",
    )
    args = ap.parse_args(argv)
    draw_circle(brush_guid=args.brush, out=args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
