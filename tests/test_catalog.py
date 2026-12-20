"""Tests for the extracted asset catalog and BrushCatalog facade."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from helpers import INK_GUID, repo_root
from openbrush.catalog import (
    BrushCatalog,
    BrushDescriptor,
    load_catalog,
    load_materials,
    load_shaders,
)

DATA = repo_root() / "data"


@pytest.fixture(scope="module")
def report():
    return json.loads((DATA / "extraction_report.json").read_text(encoding="utf-8"))


def test_data_files_exist():
    for name in ("catalog.json", "materials.json", "shaders.json", "extraction_report.json"):
        assert (DATA / name).is_file(), f"missing {name}"
    assert (DATA / "textures").is_dir()


def test_manifest_and_catalog_counts(report):
    raw = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    assert report["manifest_entries"] == 108
    manifest = [e for e in raw if e.get("in_manifest")]
    assert len(manifest) == 108
    # 13 hidden compatibility descriptors were added from m_Supersedes pointers.
    assert report["superseded_compatibility_added"] == 13
    assert len(raw) == 108 + 13 == report["catalog_total"] == 121
    assert len({e["brush_guid"] for e in raw}) == len(raw)


def test_ink_descriptor():
    catalog = load_catalog()
    ink = [d for d in catalog if d.brush_guid == INK_GUID]
    assert len(ink) == 1
    ink = ink[0]
    assert ink.durable_name == "Ink"
    assert ink.prefab_class == "QuadStripBrushStretchUV"
    assert ink.shader_name == "Brush/StandardDoubleSided"
    assert ink.m_RenderBackfaces is True or ink.m_RenderBackfaces == 1
    assert ink.material_guid
    assert "mat" in (ink.material_path or "")
    assert ink.in_manifest and not ink.hidden_in_gui

    BrushCatalog.init()
    got = BrushCatalog.GetBrush(INK_GUID)
    assert got is not None and got.durable_name == "Ink"
    # Case-insensitive lookup.
    assert BrushCatalog.get_brush(INK_GUID.upper()).durable_name == "Ink"
    assert BrushCatalog.get_brush("00000000-0000-0000-0000-000000000000") is None
    assert BrushCatalog.get_brush_by_name("Ink").brush_guid == INK_GUID


def test_all_descriptors_resolve_prefab_class_and_material(report):
    raw = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
    unresolved_prefab = [e for e in raw if not e.get("prefab_class")]
    assert unresolved_prefab == []
    assert report["unresolved_prefab_class"] == []

    unresolved_material = [
        e for e in raw if e.get("material_guid") and not e.get("material_path")
    ]
    reported = {(u["brush_guid"], u["material_guid"]) for u in report["unresolved_material"]}
    assert len(unresolved_material) == len(reported) == 3
    for e in unresolved_material:
        assert (e["brush_guid"], e["material_guid"]) in reported
    assert all(e.get("material_guid") for e in raw)


def test_manifest_class_coverage_matches_report(report):
    manifest_counts = report["prefab_class_counts_manifest"]
    assert sum(manifest_counts.values()) == 108
    quad_classes = {
        "QuadStripBrush",
        "QuadStripBrushStretchUV",
        "QuadStripBrushDistanceUV",
        "QuadStripUnitizedUVBrush",
    }
    assert sum(v for k, v in manifest_counts.items() if k in quad_classes) == 43
    assert manifest_counts["QuadStripBrushStretchUV"] == 22
    assert manifest_counts["QuadStripBrushDistanceUV"] == 20
    assert manifest_counts["QuadStripUnitizedUVBrush"] == 1

    BrushCatalog.init()
    manifest = BrushCatalog.manifest_brushes()
    assert len(manifest) == 108
    assert len(BrushCatalog.all_brushes()) == 121
    assert len(BrushCatalog.gui_brushes()) < len(BrushCatalog.all_brushes())
    # GUI list excludes hidden/compat-only descriptors.
    assert all(not b.hidden_in_gui for b in BrushCatalog.gui_brushes())
    assert any(b.hidden_in_gui for b in BrushCatalog.all_brushes())


def test_superseded_links_and_hidden_compat(report):
    BrushCatalog.init()
    all_brushes = BrushCatalog.all_brushes()
    superseded = [b for b in all_brushes if b.superseded_by]
    added = [b for b in superseded if not b.in_manifest]
    assert len(superseded) == 15
    assert len(added) == report["superseded_compatibility_added"] == 13
    by_guid = {b.brush_guid: b for b in all_brushes}
    for old in superseded:
        new = by_guid[old.superseded_by]
        assert old.hidden_in_gui
        assert new is not None
        assert new.supersedes == old.asset_guid or new.supersedes == old.brush_guid
    for old in added:
        assert not old.in_manifest and old.hidden_in_gui


def test_descriptor_field_defaults_and_helpers():
    d = BrushDescriptor({"brush_guid": "x", "durable_name": "Test"})
    assert d.m_RenderBackfaces is False
    assert d.m_PressureSizeRange.x == 0.1 and d.m_PressureSizeRange.y == 1.0
    assert d.PressureSizeMin(False) == 0.1
    assert d.PressureSizeMin(True) == 0.001
    assert d.Description == "Test"
    assert d.m_TextureAtlasV == 1
    assert d.m_BlendMode == 0

    ink = BrushCatalog.get_brush(INK_GUID)
    for field in (
        "m_TextureAtlasV",
        "m_TileRate",
        "m_BrushSizeRange",
        "m_PressureSizeRange",
        "m_SizeVariance",
        "m_Opacity",
        "m_PressureOpacityRange",
        "m_ColorLuminanceMin",
        "m_ColorSaturationMax",
        "m_M11Compatibility",
        "m_SolidMinLengthMeters_PS",
        "m_TubeStoreRadiusInTexcoord0Z",
        "m_RenderBackfaces",
        "m_BackIsInvisible",
        "m_BackfaceHueShift",
        "m_BoundsPadding",
        "m_BlendMode",
        "m_EmissiveFactor",
    ):
        assert hasattr(ink, field), f"missing descriptor field {field}"


def test_materials_and_shaders_extraction():
    mats = load_materials()
    assert len(mats["materials"]) == 130
    assert len(mats["textures"]) == 86
    assert len(mats["missing_textures"]) == 13
    # All extracted texture files exist on disk.
    textures_dir = DATA / "textures"
    for guid, rel_path in mats["textures"].items():
        p = Path(rel_path)
        if not p.is_absolute():
            p = repo_root() / p
        assert p.is_file(), f"missing extracted texture {guid}"
        assert p.suffix == ".png"

    # Find Ink's material and verify parsed texture env/float/color structure.
    ink = BrushCatalog.get_brush(INK_GUID)
    mat = mats["materials"][ink.material_guid]
    assert mat["guid"] == ink.material_guid
    assert mat["shader_name"] == "Brush/StandardDoubleSided"
    assert isinstance(mat["tex_envs"], dict)
    assert isinstance(mat["floats"], dict)
    assert isinstance(mat["colors"], dict)
    assert "shader_keywords" in mat and "custom_render_queue" in mat
    if mat["tex_envs"]:
        env = next(iter(mat["tex_envs"].values()))
        assert "texture_guid" in env or "m_Texture" in env or isinstance(env, dict)

    shaders = load_shaders()
    assert len(shaders) == 74
    std = shaders["Brush/StandardDoubleSided"]
    assert std["path"].endswith("StandardDoubleSided.shader")
    prop_names = [p["name"] for p in std["properties"]]
    assert prop_names[0] == "_Color"
    assert "_MainTex" in prop_names
    assert all("type" in p and "default" in p for p in std["properties"])
    assert "texture_properties" in std or "textures" in std or prop_names
