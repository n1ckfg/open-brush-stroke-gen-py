"""Brush implementations and prefab-class dispatch.

Ports all Unity Open Brush prefab script classes:
- QuadStrip family (QuadStripBrush, DistanceUV, StretchUV, UnitizedUV)
- GeometryBrush family (Flat, Thick, Tube, Spray, MidpointPlusLifetimeSpray,
  GeniusParticles, Hull, ConcaveHull, Slice, Square, Square3DPrint, Printable,
  Tetra, BubbleWand)
- Layout-only container scripts (Blocks, Environment, PBR, SVG)
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Type

from ..math3d import TrTransform
from .base import BaseBrushScript, METERS_TO_UNITS, UNITS_TO_METERS, _ensure_color32
from .flat import FlatGeometryBrush
from .geometry_brush import GeometryBrush
from .hull import ConcaveHullBrush, HullBrush
from .layout_only import (
    BlocksBrushScript,
    EnvironmentBrushScript,
    LayoutOnlyBrushScript,
    PbrBrushScript,
    SvgBrushScript,
)
from .master_brush import MasterBrush
from .midpoint_spray import MidpointPlusLifetimeSprayBrush
from .particles import GeniusParticlesBrush, ParticleQuadData
from .quad_strip import QuadStripBrush
from .quad_strip_variants import (
    QuadStripBrushDistanceUV,
    QuadStripBrushStretchUV,
    QuadStripUnitizedUVBrush,
)
from .slice import SliceBrush
from .spray import SprayBrush
from .square import PrintableBrush, Square3DPrintBrush, SquareBrush
from .stubs import STUB_BRUSHES, StubBrush
from .tetra import BubbleWandBrush, TetraBrush
from .thick import ThickGeometryBrush
from .tube import TubeBrush

# Prefab script class names resolved by tools/extract_assets.py.
BRUSH_CLASSES: Dict[str, Type[BaseBrushScript]] = {
    "QuadStripBrush": QuadStripBrush,
    "QuadStripBrushStretchUV": QuadStripBrushStretchUV,
    "QuadStripBrushDistanceUV": QuadStripBrushDistanceUV,
    "QuadStripUnitizedUVBrush": QuadStripUnitizedUVBrush,
    "FlatGeometryBrush": FlatGeometryBrush,
    "ThickGeometryBrush": ThickGeometryBrush,
    "TubeBrush": TubeBrush,
    "SprayBrush": SprayBrush,
    "MidpointPlusLifetimeSprayBrush": MidpointPlusLifetimeSprayBrush,
    "GeniusParticlesBrush": GeniusParticlesBrush,
    "HullBrush": HullBrush,
    "ConcaveHullBrush": ConcaveHullBrush,
    "SliceBrush": SliceBrush,
    "SquareBrush": SquareBrush,
    "Square3DPrintBrush": Square3DPrintBrush,
    "PrintableBrush": PrintableBrush,
    "TetraBrush": TetraBrush,
    "BubbleWandBrush": BubbleWandBrush,
    "BlocksBrushScript": BlocksBrushScript,
    "EnvironmentBrushScript": EnvironmentBrushScript,
    "PbrBrushScript": PbrBrushScript,
    "SvgBrushScript": SvgBrushScript,
}

# Unity scripts that exist purely to declare a VertexLayout (no stroke geometry).
LAYOUT_ONLY_BRUSH_CLASSES = frozenset(
    {
        "BlocksBrushScript",
        "EnvironmentBrushScript",
        "PbrBrushScript",
        "SvgBrushScript",
    }
)

# Prefab classes that generate stroke geometry from control points.
STROKE_BRUSH_CLASSES = frozenset(BRUSH_CLASSES) - LAYOUT_ONLY_BRUSH_CLASSES

# All catalog prefab classes are now ported; no stubs remain.
STUB_PREFAB_CLASSES = frozenset(STUB_BRUSHES)


def brush_class_for_descriptor(desc: Any) -> Optional[Type[BaseBrushScript]]:
    prefab_class = getattr(desc, "prefab_class", None)
    return BRUSH_CLASSES.get(prefab_class)


def create_brush_for_descriptor(
    xf: TrTransform,
    desc: Any,
    color: Any,
    size_PS: float,
    parent: Any = None,
) -> BaseBrushScript:
    cls = brush_class_for_descriptor(desc)
    if cls is None:
        prefab_class = getattr(desc, "prefab_class", None)
        name = getattr(desc, "durable_name", "?")
        if prefab_class in STUB_PREFAB_CLASSES:
            raise NotImplementedError(
                f"Brush {name!r} uses prefab_class {prefab_class!r}, which is "
                "not implemented."
            )
        raise NotImplementedError(
            f"Unknown or unsupported brush prefab_class {prefab_class!r} for {name!r}"
        )
    brush = cls()
    brush.m_Color = _ensure_color32(color)
    brush.m_BaseSize_PS = float(size_PS)
    brush.InitBrush(desc, xf)
    return brush


def create_brush(
    xf: TrTransform,
    desc: Any,
    color: Any,
    size_PS: float,
    parent: Any = None,
) -> BaseBrushScript:
    """Convenience wrapper around BaseBrushScript.Create without parent arg."""
    return create_brush_for_descriptor(xf, desc, color, size_PS, parent=parent)


__all__ = [
    "BaseBrushScript",
    "MasterBrush",
    "GeometryBrush",
    "LayoutOnlyBrushScript",
    "FlatGeometryBrush",
    "ThickGeometryBrush",
    "TubeBrush",
    "SprayBrush",
    "MidpointPlusLifetimeSprayBrush",
    "GeniusParticlesBrush",
    "ParticleQuadData",
    "HullBrush",
    "ConcaveHullBrush",
    "SliceBrush",
    "SquareBrush",
    "Square3DPrintBrush",
    "PrintableBrush",
    "TetraBrush",
    "BubbleWandBrush",
    "BlocksBrushScript",
    "EnvironmentBrushScript",
    "PbrBrushScript",
    "SvgBrushScript",
    "QuadStripBrush",
    "QuadStripBrushDistanceUV",
    "QuadStripBrushStretchUV",
    "QuadStripUnitizedUVBrush",
    "BRUSH_CLASSES",
    "LAYOUT_ONLY_BRUSH_CLASSES",
    "STROKE_BRUSH_CLASSES",
    "STUB_PREFAB_CLASSES",
    "STUB_BRUSHES",
    "StubBrush",
    "brush_class_for_descriptor",
    "create_brush_for_descriptor",
    "create_brush",
    "METERS_TO_UNITS",
    "UNITS_TO_METERS",
]
