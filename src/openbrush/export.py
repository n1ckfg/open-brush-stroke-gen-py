"""Wavefront OBJ export for MeshData."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Optional, Union

import numpy as np

from .geometry_pool import MeshData

_FMT = "{:.9g}"


def _f(x: Any) -> str:
    v = float(x)
    if v == 0.0:
        v = 0.0  # avoid "-0"
    return _FMT.format(v)


def mesh_to_obj_string(
    mesh: MeshData,
    object_name: str = "openbrush_stroke",
    *,
    include_normals: bool = True,
    include_uvs: bool = True,
) -> str:
    verts = np.asarray(mesh.vertices)
    tris = np.asarray(mesh.triangles).reshape(-1, 3)
    normals = mesh.normals if include_normals else None
    uvs = mesh.uv0 if include_uvs else None
    if normals is not None and len(normals) != len(verts):
        normals = None
    if uvs is not None and len(uvs) != len(verts):
        uvs = None

    has_vn = normals is not None
    has_vt = uvs is not None
    out = io.StringIO()
    out.write("# Open Brush Python OBJ export\n")
    out.write(f"o {object_name}\n")
    for p in verts:
        out.write(f"v {_f(p[0])} {_f(p[1])} {_f(p[2])}\n")
    if has_vt:
        for uv in uvs:
            if len(uv) >= 3:
                out.write(f"vt {_f(uv[0])} {_f(uv[1])} {_f(uv[2])}\n")
            else:
                out.write(f"vt {_f(uv[0])} {_f(uv[1])}\n")
    if has_vn:
        for n in normals:
            out.write(f"vn {_f(n[0])} {_f(n[1])} {_f(n[2])}\n")

    if has_vt and has_vn:
        for tri in tris:
            a, b, c = (int(i) + 1 for i in tri)
            out.write(
                f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}\n"
            )
    elif has_vn:
        for tri in tris:
            a, b, c = (int(i) + 1 for i in tri)
            out.write(f"f {a}//{a} {b}//{b} {c}//{c}\n")
    elif has_vt:
        for tri in tris:
            a, b, c = (int(i) + 1 for i in tri)
            out.write(f"f {a}/{a} {b}/{b} {c}/{c}\n")
    else:
        for tri in tris:
            a, b, c = (int(i) + 1 for i in tri)
            out.write(f"f {a} {b} {c}\n")
    return out.getvalue()


def write_obj(
    mesh: MeshData,
    path: Union[str, Path, Any],
    *,
    object_name: str = "openbrush_stroke",
    include_normals: bool = True,
    include_uvs: bool = True,
) -> str:
    """Write ``mesh`` as an OBJ file and return the generated text.

    ``path`` may be a filesystem path or an open text file object.
    """
    text = mesh_to_obj_string(
        mesh,
        object_name=object_name,
        include_normals=include_normals,
        include_uvs=include_uvs,
    )
    if hasattr(path, "write"):
        path.write(text)
        return text
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return text


export_obj = write_obj
to_obj_string = mesh_to_obj_string

__all__ = ["write_obj", "export_obj", "mesh_to_obj_string", "to_obj_string"]
