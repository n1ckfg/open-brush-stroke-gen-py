"""Camera model and view/projection matrices for the offscreen wgpu renderer.

Standard right-handed look-at with y-up and a right-handed perspective
projection mapping view-space z into WGSL/WebGPU clip depth [0, 1]:

    x_clip = (f / aspect) * x_view
    y_clip = f * y_view
    z_clip = A * z_view + B        (z_view negative in front of camera)
    w_clip = -z_view

where f = 1 / tan(fov_y / 2), A = far / (near - far), B = near * far / (near - far).

Matrices returned here are mathematical row-major numpy arrays (as in
``math3d.Mat4``) with column-vector convention ``clip = M @ vec4``. The
renderer transposes them when packing the column-major WGSL uniform buffer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Union

import numpy as np

from ..math3d import Vec3

Vec3Like = Union[Vec3, Iterable[float], np.ndarray]


def _as_vec3(value: Vec3Like, default=(0.0, 0.0, 0.0)) -> np.ndarray:
    if value is None:
        return np.array(default, dtype=np.float64)
    if isinstance(value, Vec3):
        return np.array([value.x, value.y, value.z], dtype=np.float64)
    arr = np.asarray(list(value), dtype=np.float64).reshape(-1)
    if arr.shape[0] != 3:
        raise ValueError(f"expected 3 components, got {arr.shape[0]}")
    return arr


def _normalize(v: np.ndarray, fallback: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-12:
        return fallback.astype(np.float64)
    return v / n


@dataclass
class Camera:
    position: Vec3Like = (0.0, 0.0, 5.0)
    target: Vec3Like = (0.0, 0.0, 0.0)
    up: Vec3Like = (0.0, 1.0, 0.0)
    fov_deg: float = 45.0
    near: float = 0.05
    far: float = 500.0

    def __post_init__(self):
        self.position = _as_vec3(self.position)
        self.target = _as_vec3(self.target)
        self.up = _as_vec3(self.up, (0.0, 1.0, 0.0))
        self.fov_deg = float(self.fov_deg)
        self.near = float(self.near)
        self.far = float(self.far)
        if not (0.0 < self.near < self.far):
            raise ValueError("Camera requires 0 < near < far")
        if not (0.0 < self.fov_deg < 180.0):
            raise ValueError("Camera requires 0 < fov_deg < 180")

    @property
    def forward(self) -> np.ndarray:
        return _normalize(self.target - self.position, np.array([0.0, 0.0, -1.0]))

    @property
    def right(self) -> np.ndarray:
        f = self.forward
        up = _as_vec3(self.up, (0.0, 1.0, 0.0))
        r = np.cross(f, up)
        if np.linalg.norm(r) < 1e-12:
            # Degenerate up vector: choose any stable orthogonal axis.
            alt = np.array([1.0, 0.0, 0.0]) if abs(f[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
            r = np.cross(f, alt)
        return _normalize(r, np.array([1.0, 0.0, 0.0]))

    @property
    def true_up(self) -> np.ndarray:
        return np.cross(self.right, self.forward)

    def view_matrix(self) -> np.ndarray:
        """Right-handed world-to-view matrix (row-major, column vectors)."""
        f = self.forward
        s = self.right
        u = np.cross(s, f)
        m = np.eye(4, dtype=np.float64)
        m[0, 0:3] = s
        m[1, 0:3] = u
        m[2, 0:3] = -f
        m[0, 3] = -float(np.dot(s, self.position))
        m[1, 3] = -float(np.dot(u, self.position))
        m[2, 3] = float(np.dot(f, self.position))
        return m

    def projection_matrix(self, aspect: float) -> np.ndarray:
        """Right-handed perspective projection with WebGPU depth range [0, 1]."""
        aspect = float(aspect)
        if aspect <= 0.0:
            raise ValueError("aspect must be > 0")
        fy = 1.0 / math.tan(math.radians(self.fov_deg) * 0.5)
        fx = fy / aspect
        n, f = self.near, self.far
        a = f / (n - f)
        b = (n * f) / (n - f)
        m = np.zeros((4, 4), dtype=np.float64)
        m[0, 0] = fx
        m[1, 1] = fy
        m[2, 2] = a
        m[2, 3] = b
        m[3, 2] = -1.0
        return m

    def view_projection(self, aspect: float) -> np.ndarray:
        return self.projection_matrix(aspect) @ self.view_matrix()

    def view_projection_for_size(self, width: int, height: int) -> np.ndarray:
        if height <= 0:
            raise ValueError("height must be > 0")
        return self.view_projection(float(width) / float(height))

    @classmethod
    def framing(
        cls,
        bounds_min: Iterable[float],
        bounds_max: Iterable[float],
        *,
        aspect: float = 16.0 / 9.0,
        fov_deg: float = 35.0,
        direction: Iterable[float] = (0.0, 0.0, 1.0),
        margin: float = 1.25,
    ) -> "Camera":
        """Create a camera that frames an axis-aligned box from ``direction``."""
        bmin = np.asarray(list(bounds_min), dtype=np.float64)
        bmax = np.asarray(list(bounds_max), dtype=np.float64)
        center = (bmin + bmax) * 0.5
        radius = max(0.25, float(np.linalg.norm(bmax - bmin)) * 0.5)
        d = _normalize(_as_vec3(direction, (0.0, 0.0, 1.0)), np.array([0.0, 0.0, 1.0]))
        # Camera looks along -d (from center + d*dist toward center).
        forward = -d
        up_hint = np.array([0.0, 1.0, 0.0], dtype=np.float64)
        if abs(float(np.dot(forward, up_hint))) > 0.999:
            up_hint = np.array([0.0, 0.0, 1.0], dtype=np.float64)
        right = _normalize(np.cross(forward, up_hint), np.array([1.0, 0.0, 0.0]))
        true_up = np.cross(right, forward)
        tan_y = math.tan(math.radians(fov_deg) * 0.5)
        tan_x = tan_y * max(float(aspect), 1e-6)
        # Fit the eight corners of the box: for each corner relative to the
        # center, its depth in front of the camera is dist + dot(rel, forward).
        # Require |x| <= depth * tan_x and |y| <= depth * tan_y.
        required = 0.0
        for cx in (bmin[0], bmax[0]):
            for cy in (bmin[1], bmax[1]):
                for cz in (bmin[2], bmax[2]):
                    rel = np.array([cx, cy, cz], dtype=np.float64) - center
                    x = float(np.dot(rel, right))
                    y = float(np.dot(rel, true_up))
                    z = float(np.dot(rel, forward))
                    required = max(
                        required,
                        abs(x) / max(tan_x, 1e-4) - z,
                        abs(y) / max(tan_y, 1e-4) - z,
                    )
        required = max(required, radius * 0.5, 0.05)
        dist = required * max(float(margin), 1.0)
        return cls(
            position=center + d * dist,
            target=center,
            up=up_hint.tolist(),
            fov_deg=fov_deg,
            near=max(0.01, min(dist * 0.01, max(0.01, dist - radius) * 0.5)),
            far=max(100.0, dist * 100.0 + radius),
        )

    def to_frame_matrices(self, width: int, height: int):
        """Return (view_proj, aspect) for the given target size."""
        aspect = float(width) / float(height)
        return self.view_projection(aspect), aspect


__all__ = ["Camera"]
