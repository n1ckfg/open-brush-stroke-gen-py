"""Brush implementations and prefab-class dispatch.

Phase 1a ports the QuadStrip family (Line / LineWithWidth / Line-DistanceUV /
Line-UnitizedUV prefabs).  Phase 1b adds the GeometryBrush family:
FlatGeometryBrush, ThickGeometryBrush, TubeBrush, SprayBrush,
MidpointPlusLifetimeSprayBrush and GeniusParticlesBrush.  Remaining prefab
classes are explicit stubs that raise NotImplementedError.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Type

from ..math3d import TrTransform
from .base import BaseBrushScript, METERS_TO_UNITS, UNITS_TO_METERS, _ensure_color32
from .flat import FlatGeometryBrush
from .geometry_brush import GeometryBrush
from .master_brush import MasterBrush
from .midpoint_spray import MidpointPlusLifetimeSprayBrush
from .particles import GeniusParticlesBrush
from .quad_strip import QuadStripBrush
from .quad_strip_variants import (
    QuadStripBrushDistanceUV,
    QuadStripBrushStretchUV,
    QuadStripUnitizedUVBrush,
)
from .spray import SprayBrush
from .stubs import STUB_BRUSHES, StubBrush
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
}

# Prefab classes that are still unported after Phase 1b.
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
                f"Brush {name!r} uses prefab_class {prefab_class!r}, which is not "
                "ported in Phase 1b (only the QuadStrip and GeometryBrush "
                "families are implemented)."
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
    "FlatGeometryBrush",
    "ThickGeometryBrush",
    "TubeBrush",
    "SprayBrush",
    "MidpointPlusLifetimeSprayBrush",
    "GeniusParticlesBrush",
    "QuadStripBrush",
    "QuadStripBrushDistanceUV",
    "QuadStripBrushStretchUV",
    "QuadStripUnitizedUVBrush",
    "BRUSH_CLASSES",
    "STUB_PREFAB_CLASSES",
    "STUB_BRUSHES",
    "StubBrush",
    "brush_class_for_descriptor",
    "create_brush_for_descriptor",
    "create_brush",
    "METERS_TO_UNITS",
    "UNITS_TO_METERS",
] + sorted(STUB_BRUSHES)
