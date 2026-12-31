"""Optional Cython build for openbrush core and brush modules.

Build in-place with::

    python3 setup.py build_ext --inplace

If Cython or NumPy is unavailable, or ``OPENBRUSH_PURE_PYTHON=1`` is set,
the package falls back cleanly to pure Python with zero build dependencies.
"""

from __future__ import annotations

import os

from setuptools import Extension, setup

CORE_MODULES = [
    "openbrush._cy_accel",
    "openbrush.math3d",
    "openbrush.rng",
    "openbrush.convex_hull",
    "openbrush.geometry_pool",
]

BRUSH_MODULES = [
    "openbrush.brushes.master_brush",
    "openbrush.brushes.base",
    "openbrush.brushes.quad_strip",
    "openbrush.brushes.quad_strip_variants",
    "openbrush.brushes.geometry_brush",
    "openbrush.brushes.tube",
    "openbrush.brushes.hull",
    "openbrush.brushes.flat",
    "openbrush.brushes.thick",
    "openbrush.brushes.spray",
    "openbrush.brushes.midpoint_spray",
    "openbrush.brushes.particles",
    "openbrush.brushes.slice",
    "openbrush.brushes.square",
    "openbrush.brushes.tetra",
]


def _build_ext_modules():
    if os.environ.get("OPENBRUSH_PURE_PYTHON") == "1":
        return []
    try:
        import numpy as np
        from Cython.Build import cythonize
    except ImportError:
        return []

    extra_args = (
        ["-O3", "-ffp-contract=off"] if os.name != "nt" else ["/O2", "/fp:precise"]
    )
    include_dirs = [np.get_include()]
    exts = []
    for mod in CORE_MODULES + BRUSH_MODULES:
        base_path = os.path.join("src", *mod.split("."))
        pyx_path = base_path + ".pyx"
        rel_path = pyx_path if os.path.exists(pyx_path) else (base_path + ".py")
        exts.append(
            Extension(
                mod,
                [rel_path],
                include_dirs=include_dirs,
                extra_compile_args=extra_args,
            )
        )
    return cythonize(
        exts,
        compiler_directives={
            "language_level": "3",
            "binding": True,
            "annotation_typing": False,
        },
        quiet=True,
    )


setup(ext_modules=_build_ext_modules())
