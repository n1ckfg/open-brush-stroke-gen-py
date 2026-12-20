"""Fail-loud base class for unported brush prefab classes.

All catalog and reference C# brush prefab classes have been ported; this
module retains ``StubBrush`` for backwards compatibility and tests.
"""

from __future__ import annotations

from typing import Dict, Type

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
            f"not ported; cannot {operation}."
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


STUB_BRUSHES: Dict[str, Type[StubBrush]] = {}

__all__ = ["StubBrush", "STUB_BRUSHES"]
