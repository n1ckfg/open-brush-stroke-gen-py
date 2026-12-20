"""Deterministic pure-Python 3D convex hull (Quickhull) for HullBrush / ConcaveHullBrush.

Matches the subset of MIConvexHull used by Tilt Brush / Open Brush without
adding external dependencies beyond the standard library.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .math3d import Vec3


@dataclass
class HullVertex:
    """Vertex record corresponding to ``HullBrush.Vertex`` / ``ConcaveHullBrush.Vertex``."""

    position: Vec3 = field(default_factory=lambda: Vec3.zero)
    definitely_interior: bool = False
    temp_index: int = 0
    temp_normal: Vec3 = field(default_factory=lambda: Vec3.zero)

    def set_data(self, v: Vec3) -> None:
        self.position = Vec3(v.x, v.y, v.z)
        self.definitely_interior = False


@dataclass
class HullFace:
    """Triangular convex hull face with outward unit normal.

    Winding invariant: ``Vec3.dot(Vec3.cross(v1 - v0, v2 - v0), normal) > 0``.
    """

    vertices: Tuple[HullVertex, HullVertex, HullVertex]
    normal: Vec3


@dataclass
class ConvexHull3D:
    """Result of :func:`convex_hull_3d`."""

    points: List[HullVertex]
    faces: List[HullFace]


def _signed_distance(normal: Vec3, v0: Vec3, p: Vec3) -> float:
    return Vec3.dot(normal, p - v0)


def _point_to_line_dist_sq(p: Vec3, a: Vec3, b: Vec3) -> float:
    ab = b - a
    ab_sq = ab.sqr_magnitude
    if ab_sq <= 0.0:
        return (p - a).sqr_magnitude
    ap = p - a
    return Vec3.cross(ap, ab).sqr_magnitude / ab_sq


def _make_outward_face(
    verts: Sequence[HullVertex],
    i0: int,
    i1: int,
    i2: int,
    interior_centroid: Vec3,
) -> Optional[Tuple[Tuple[int, int, int], Vec3]]:
    p0 = verts[i0].position
    p1 = verts[i1].position
    p2 = verts[i2].position
    cross = Vec3.cross(p1 - p0, p2 - p0)
    length = cross.magnitude
    if length <= 1e-18:
        return None
    normal = cross / length
    if _signed_distance(normal, p0, interior_centroid) > 0.0:
        i1, i2 = i2, i1
        normal = -normal
    return (i0, i1, i2), normal


def _assign_outside_points(
    verts: Sequence[HullVertex],
    face_indices: Sequence[int],
    faces: Dict[int, Tuple[Tuple[int, int, int], Vec3]],
    outside: Dict[int, List[int]],
    candidate_ids: Sequence[int],
    tol: float,
) -> None:
    for vi in candidate_ids:
        p = verts[vi].position
        best_fid: Optional[int] = None
        best_dist = tol
        for fid in face_indices:
            tri, normal = faces[fid]
            d = _signed_distance(normal, verts[tri[0]].position, p)
            if d > best_dist:
                best_dist = d
                best_fid = fid
        if best_fid is not None:
            outside[best_fid].append(vi)


def _order_horizon(edges: Sequence[Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Order directed horizon ridge edges into a loop when possible."""
    if not edges:
        return []
    adj: Dict[int, List[Tuple[int, int]]] = {}
    for e in edges:
        adj.setdefault(e[0], []).append(e)
    ordered: List[Tuple[int, int]] = []
    remaining = set(edges)
    while remaining:
        start = next(e for e in edges if e in remaining)
        cur = start
        while cur in remaining:
            remaining.remove(cur)
            ordered.append(cur)
            nxt_list = [e for e in adj.get(cur[1], ()) if e in remaining]
            if not nxt_list:
                break
            cur = nxt_list[0]
    return ordered


def convex_hull_3d(
    vertices: Sequence[HullVertex],
    plane_distance_tolerance: float = 1e-6,
) -> Optional[ConvexHull3D]:
    """Compute a deterministic 3D convex hull using Quickhull.

    Returns ``None`` if fewer than 4 vertices are provided or the input is
    coincident, collinear, or coplanar within ``plane_distance_tolerance``.
    """
    n = len(vertices)
    if n < 4:
        return None
    tol = max(float(plane_distance_tolerance), 1e-12)

    # Deduplicate exact-coincident positions deterministically (keep first index).
    unique_indices: List[int] = []
    seen_pos: Set[Tuple[float, float, float]] = set()
    for i, v in enumerate(vertices):
        p = v.position
        key = (p.x, p.y, p.z)
        if key not in seen_pos:
            seen_pos.add(key)
            unique_indices.append(i)
    if len(unique_indices) < 4:
        return None

    # 1. Pick extreme pair along X (tie-break along Y, Z via tuple comparison,
    #    keeping earliest index on exact equality).
    i_min = unique_indices[0]
    i_max = unique_indices[0]
    min_key = (vertices[i_min].position.x, vertices[i_min].position.y, vertices[i_min].position.z)
    max_key = min_key
    for i in unique_indices[1:]:
        p = vertices[i].position
        key = (p.x, p.y, p.z)
        if key < min_key:
            min_key = key
            i_min = i
        if key > max_key:
            max_key = key
            i_max = i
    if i_min == i_max or (vertices[i_max].position - vertices[i_min].position).magnitude <= tol:
        return None

    # 2. Pick vertex farthest from line (i_min, i_max).
    p_min = vertices[i_min].position
    p_max = vertices[i_max].position
    i_third = -1
    best_line_dist_sq = tol * tol
    for i in unique_indices:
        if i == i_min or i == i_max:
            continue
        d_sq = _point_to_line_dist_sq(vertices[i].position, p_min, p_max)
        if d_sq > best_line_dist_sq:
            best_line_dist_sq = d_sq
            i_third = i
    if i_third < 0:
        return None

    # 3. Pick vertex farthest from plane (i_min, i_max, i_third).
    p_third = vertices[i_third].position
    plane_cross = Vec3.cross(p_max - p_min, p_third - p_min)
    plane_len = plane_cross.magnitude
    if plane_len <= 1e-18:
        return None
    plane_normal = plane_cross / plane_len
    i_fourth = -1
    best_plane_dist = tol
    for i in unique_indices:
        if i in (i_min, i_max, i_third):
            continue
        d = abs(_signed_distance(plane_normal, p_min, vertices[i].position))
        if d > best_plane_dist:
            best_plane_dist = d
            i_fourth = i
    if i_fourth < 0:
        return None

    # 4. Build initial tetrahedron with outward-facing winding.
    tet = (i_min, i_max, i_third, i_fourth)
    centroid = (
        vertices[i_min].position
        + vertices[i_max].position
        + vertices[i_third].position
        + vertices[i_fourth].position
    ) * 0.25

    faces: Dict[int, Tuple[Tuple[int, int, int], Vec3]] = {}
    outside: Dict[int, List[int]] = {}
    next_fid = 0
    tet_tris = (
        (i_min, i_max, i_third),
        (i_min, i_third, i_fourth),
        (i_min, i_fourth, i_max),
        (i_max, i_fourth, i_third),
    )
    for a, b, c in tet_tris:
        res = _make_outward_face(vertices, a, b, c, centroid)
        if res is None:
            return None
        faces[next_fid] = res
        outside[next_fid] = []
        next_fid += 1

    # Assign remaining unique vertices to outside sets.
    tet_set = set(tet)
    initial_candidates = [i for i in unique_indices if i not in tet_set]
    initial_fids = list(faces.keys())
    _assign_outside_points(vertices, initial_fids, faces, outside, initial_candidates, tol)

    used_apices: Set[int] = set(tet)
    max_iterations = max(len(unique_indices) * 4, 64)
    iterations = 0

    # 5. Iterative Quickhull expansion.
    while iterations < max_iterations:
        # Pick the lowest face id with a non-empty outside set (deterministic).
        active_fid: Optional[int] = None
        for fid in sorted(outside):
            if outside[fid]:
                active_fid = fid
                break
        if active_fid is None:
            break
        iterations += 1

        tri, normal = faces[active_fid]
        v0_pos = vertices[tri[0]].position
        apex = -1
        best_dist = tol
        for vi in outside[active_fid]:
            if vi in used_apices:
                continue
            d = _signed_distance(normal, v0_pos, vertices[vi].position)
            if d > best_dist:
                best_dist = d
                apex = vi

        if apex < 0:
            outside[active_fid].clear()
            continue

        used_apices.add(apex)
        apex_pos = vertices[apex].position

        # Collect all visible faces from apex.
        visible_fids: List[int] = []
        for fid, (ftri, fnorm) in faces.items():
            if _signed_distance(fnorm, vertices[ftri[0]].position, apex_pos) > tol:
                visible_fids.append(fid)
        if not visible_fids:
            outside[active_fid].clear()
            continue

        # Collect directed edges of all visible faces.
        # An internal edge shared by two visible faces appears once as (u, v)
        # and once as (v, u); the horizon ridge consists of edges whose reverse
        # does not appear among visible faces.
        edge_counts: Counter[Tuple[int, int]] = Counter()
        for fid in visible_fids:
            a, b, c = faces[fid][0]
            edge_counts[(a, b)] += 1
            edge_counts[(b, c)] += 1
            edge_counts[(c, a)] += 1

        horizon_edges = [
            (u, v)
            for (u, v), count in edge_counts.items()
            if count == 1 and edge_counts.get((v, u), 0) == 0
        ]
        if not horizon_edges:
            # Degenerate visibility set (e.g., all faces visible due to tolerance).
            outside[active_fid].clear()
            continue

        ordered_horizon = _order_horizon(horizon_edges)

        # Gather orphaned outside vertices from visible faces.
        orphans: List[int] = []
        visible_set = set(visible_fids)
        for fid in visible_fids:
            for vi in outside[fid]:
                if vi != apex and vi not in used_apices:
                    orphans.append(vi)
            del faces[fid]
            del outside[fid]

        # Build new cone faces connecting horizon edges to apex.
        # Keeping (u, v, apex) preserves the outward winding of the removed face.
        new_fids: List[int] = []
        for u, v in ordered_horizon:
            res = _make_outward_face(vertices, u, v, apex, centroid)
            if res is None:
                continue
            fid = next_fid
            next_fid += 1
            faces[fid] = res
            outside[fid] = []
            new_fids.append(fid)

        if not new_fids:
            # Should not occur on valid geometry; stop cleanly rather than loop.
            break

        if orphans:
            _assign_outside_points(vertices, new_fids, faces, outside, orphans, tol)

        # Safety check: if all faces were removed unexpectedly, abort.
        if not faces:
            return None

    if not faces:
        return None

    # Build output in deterministic face/vertex order.
    used_vert_indices: List[int] = []
    seen_vert_indices: Set[int] = set()
    out_faces: List[HullFace] = []
    for fid in sorted(faces):
        (i0, i1, i2), normal = faces[fid]
        for idx in (i0, i1, i2):
            if idx not in seen_vert_indices:
                seen_vert_indices.add(idx)
                used_vert_indices.append(idx)
        out_faces.append(
            HullFace(
                vertices=(vertices[i0], vertices[i1], vertices[i2]),
                normal=normal,
            )
        )

    out_points = [vertices[idx] for idx in used_vert_indices]
    return ConvexHull3D(points=out_points, faces=out_faces)


__all__ = ["HullVertex", "HullFace", "ConvexHull3D", "convex_hull_3d"]
