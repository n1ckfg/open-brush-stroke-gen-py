"""Open Brush stroke geometry pipeline (Python port).

Phase 1a: core math, deterministic RNG, geometry pool, asset catalog,
and the QuadStrip brush family.
Phase 1b: GeometryBrush knot pipeline and the FlatGeometryBrush,
ThickGeometryBrush, TubeBrush, SprayBrush, MidpointPlusLifetimeSprayBrush and
GeniusParticlesBrush geometry builders.
Phase 2: offscreen wgpu renderer, shared WGSL shader contract, and ports of
the 12 shared base Unity shaders.
"""

from . import math3d, rng, geometry_pool, catalog, brushes, canvas, stroke, export, render
from .catalog import BrushCatalog, BrushDescriptor, load_catalog, load_materials, load_shaders
from .geometry_pool import GeometryPool, MeshData, Semantic, TexcoordInfo, VertexLayout
from .canvas import Canvas, Pointer
from .stroke import ControlPoint, Stroke, StrokeData, StrokeType

__all__ = [
    "math3d",
    "rng",
    "geometry_pool",
    "catalog",
    "brushes",
    "canvas",
    "stroke",
    "export",
    "render",
    "BrushCatalog",
    "BrushDescriptor",
    "load_catalog",
    "load_materials",
    "load_shaders",
    "GeometryPool",
    "MeshData",
    "Semantic",
    "TexcoordInfo",
    "VertexLayout",
    "Canvas",
    "Pointer",
    "ControlPoint",
    "Stroke",
    "StrokeData",
    "StrokeType",
]
__version__ = "0.1.0"
