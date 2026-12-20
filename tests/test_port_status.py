"""Documentation/coverage sanity checks for docs/PORT_STATUS.md."""

from __future__ import annotations

from helpers import repo_root


def test_port_status_document_exists_and_lists_coverage():
    doc = repo_root() / "docs" / "PORT_STATUS.md"
    assert doc.is_file()
    text = doc.read_text(encoding="utf-8")
    assert "QuadStripBrushStretchUV" in text
    assert "QuadStripBrushDistanceUV" in text
    assert "QuadStripUnitizedUVBrush" in text
    assert "TubeBrush" in text
    assert "108" in text and "121" in text
