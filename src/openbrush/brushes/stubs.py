"""Clearly-marked stubs for brush prefab classes outside Phase 1b.

The catalog and C# brush directory contain prefab classes that are not part of
the ported GeometryBrush/QuadStrip families (hull, square/slice, script-driven
and experimental brushes).  These placeholders exist solely so that the
unported classes are explicit and fail loudly instead of silently generating
empty or partially-correct geometry.
"""

from __future__ import annotations

from .base import BaseBrushScript


class StubBrush(BaseBrushScript):
    """Base for unported prefab classes; every operation raises."""

    PREFAB_CLASS = "StubBrush"
    CSHARP_SOURCE = "unported"

    def __init__(self, *args, **kwargs):
        super().__init__(b_can_batch=False)

    def _unported(self, operation: str):
        raise NotImplementedError(
            f"{type(self).__name__} ({self.PREFAB_CLASS}, {self.CSHARP_SOURCE}) is "
            f"not ported in Phase 1b; cannot {operation}. "
            "Only the QuadStrip and GeometryBrush families are implemented."
        )

    def InitBrush(self, desc, localPointerXf):
        self._unported("InitBrush")

    def GetVertexLayout(self, desc):
        self._unported("GetVertexLayout")

    def ApplyChangesToVisuals(self):
        self._unported("ApplyChangesToVisuals")

    def GetNumUsedVerts(self):
        self._unported("GetNumUsedVerts")

    def GetSpawnInterval(self, pressure01):
        self._unported("GetSpawnInterval")

    def UpdatePositionImpl(self, vPos, ori, fPressure):
        self._unported("UpdatePositionImpl")

    def FinalizeSolitaryBrush(self):
        self._unported("FinalizeSolitaryBrush")

    def ShouldDiscard(self):
        self._unported("ShouldDiscard")

    def IsOutOfVerts(self):
        self._unported("IsOutOfVerts")


def _make_stub(name: str, csharp_source: str):
    return type(
        name,
        (StubBrush,),
        {"PREFAB_CLASS": name, "CSHARP_SOURCE": csharp_source},
    )


# Catalog prefab classes that remain unported after Phase 1b.
BlocksBrushScript = _make_stub("BlocksBrushScript", "Assets/Scripts/Brushes/BlocksBrushScript.cs")
ConcaveHullBrush = _make_stub("ConcaveHullBrush", "Assets/Scripts/Brushes/ConcaveHullBrush.cs")
EnvironmentBrushScript = _make_stub("EnvironmentBrushScript", "Assets/Scripts/Brushes/EnvironmentBrushScript.cs")
HullBrush = _make_stub("HullBrush", "Assets/Scripts/Brushes/HullBrush.cs")
PbrBrushScript = _make_stub("PbrBrushScript", "Assets/Scripts/Brushes/PbrBrushScript.cs")
SliceBrush = _make_stub("SliceBrush", "Assets/Scripts/Brushes/SliceBrush.cs")
Square3DPrintBrush = _make_stub("Square3DPrintBrush", "Assets/Scripts/Brushes/Square3DPrintBrush.cs")
SquareBrush = _make_stub("SquareBrush", "Assets/Scripts/Brushes/SquareBrush.cs")
SvgBrushScript = _make_stub("SvgBrushScript", "Assets/Scripts/Brushes/SvgBrushScript.cs")

# Additional C# prefab scripts present in the source tree / requested as
# explicit stubs (not currently referenced by a manifest descriptor).
PrintableBrush = _make_stub("PrintableBrush", "Assets/Scripts/Brushes/PrintableBrush.cs")
TetraBrush = _make_stub("TetraBrush", "Assets/Scripts/Brushes/TetraBrush.cs")
BubbleWandBrush = _make_stub("BubbleWandBrush", "Assets/Scripts/Brushes/BubbleWandBrush.cs")

STUB_BRUSHES = {
    cls.__name__: cls
    for cls in (
        BlocksBrushScript,
        BubbleWandBrush,
        ConcaveHullBrush,
        EnvironmentBrushScript,
        HullBrush,
        PbrBrushScript,
        PrintableBrush,
        SliceBrush,
        Square3DPrintBrush,
        SquareBrush,
        SvgBrushScript,
        TetraBrush,
    )
}

__all__ = ["StubBrush", "STUB_BRUSHES"] + sorted(STUB_BRUSHES)
