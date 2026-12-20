#!/usr/bin/env python3
"""Extract the brush catalog, materials, shaders and referenced textures from
the Open Brush Unity project into ``data/``.

Usage:
    python tools/extract_assets.py [--source /path/to/open-brush-stroke-gen-only]
                                   [--out /path/to/open-brush-stroke-gen-py/data]

This intentionally uses only the standard library (plus Pillow, if present,
for the single .jpg texture referenced by materials, which is converted to PNG)
and does not modify the Unity source tree.
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

DEFAULT_SOURCE = os.environ.get(
    "OPENBRUSH_SOURCE",
    str(Path(__file__).resolve().parents[2] / "open-brush-stroke-gen-only"),
)
DEFAULT_OUT = str(Path(__file__).resolve().parents[1] / "data")

# Names used in catalog.json entries. In addition to these identity fields,
# all BrushDescriptor tuning fields are flattened into the entry under their
# Unity field names (m_TextureAtlasV, m_TileRate, ...).
STRUCTURAL_KEYS = {
    "m_ObjectHideFlags",
    "m_CorrespondingSourceObject",
    "m_PrefabInstance",
    "m_PrefabAsset",
    "m_GameObject",
    "m_Enabled",
    "m_EditorHideFlags",
    "m_Script",
    "m_Name",
    "m_EditorClassIdentifier",
    "m_Guid",
    "m_LocalizedDescription",
    "m_ButtonTexture",
    "m_BrushAudioLayers",
    "m_ButtonAudio",
    "m_BrushPrefab",
    "m_Material",
    "m_Supersedes",
    "m_Tags",
    "references",
}

BOOL_FIELDS = {
    "m_Nondeterministic",
    "m_LooksIdentical",
    "m_RandomizeAlpha",
    "m_M11Compatibility",
    "m_TubeStoreRadiusInTexcoord0Z",
    "m_RenderBackfaces",
    "m_BackIsInvisible",
    "m_PlayBackAtStrokeGranularity",
    "m_AllowExport",
    "m_SupportsSimplification",
    "m_UseBloomSwatchOnColorPicker",
    "m_AudioReactive",
}

INT_FIELDS = {
    "m_TextureAtlasV",
    "m_BlendMode",
    "m_HeadMinPoints",
    "m_HeadPointStep",
    "m_TailMinPoints",
    "m_TailPointStep",
    "m_MiddlePointStep",
}

STRING_FIELDS = {
    "m_DurableName",
    "m_CreationVersion",
    "m_ShaderVersion",
    "m_DescriptionExtra",
    "m_Description",
}

VECTOR_FIELDS = {
    "m_BrushSizeRange",
    "m_PressureSizeRange",
    "m_PressureOpacityRange",
    "m_SizeRatio",
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def parse_number(token: str) -> Any:
    token = token.strip()
    if token == "":
        return None
    # Strip matching quotes
    if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
        return token[1:-1]
    try:
        if re.fullmatch(r"[+-]?\d+", token):
            return int(token)
        return float(token)
    except ValueError:
        return token


def split_top_level_commas(text: str, *, respect_parens: bool = True) -> List[str]:
    parts: List[str] = []
    depth = 0
    quote: Optional[str] = None
    cur: List[str] = []
    for ch in text:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
            continue
        if respect_parens and ch in "([{":
            depth += 1
        elif respect_parens and ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur).strip())
    return parts


def parse_inline_map(text: str) -> Any:
    """Parse simple Unity flow YAML mappings like {x: 1, y: 2}."""
    s = text.strip()
    if not (s.startswith("{") and s.endswith("}")):
        return parse_number(s)
    inner = s[1:-1].strip()
    if not inner:
        return {}
    out: Dict[str, Any] = {}
    for part in split_top_level_commas(inner):
        if not part:
            continue
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        k = k.strip().strip("'\"")
        v = v.strip()
        if v.startswith("{") and v.endswith("}"):
            out[k] = parse_inline_map(v)
        elif v.startswith("[") and v.endswith("]"):
            out[k] = parse_inline_list(v)
        else:
            out[k] = parse_number(v)
    return out


def parse_inline_list(text: str) -> List[Any]:
    s = text.strip()
    if s == "[]":
        return []
    if not (s.startswith("[") and s.endswith("]")):
        return [parse_number(s)]
    inner = s[1:-1].strip()
    if not inner:
        return []
    out = []
    for part in split_top_level_commas(inner):
        part = part.strip()
        if not part:
            continue
        if part.startswith("{") and part.endswith("}"):
            out.append(parse_inline_map(part))
        else:
            out.append(parse_number(part))
    return out


def parse_list_block(block_lines: List[str]) -> List[Any]:
    items: List[Any] = []
    cur: Optional[str] = None
    for line in block_lines:
        stripped = line.strip()
        if stripped.startswith("- "):
            if cur is not None:
                items.append(parse_list_item(cur))
            cur = stripped[2:].strip()
        elif stripped == "-":
            if cur is not None:
                items.append(parse_list_item(cur))
            cur = ""
        elif cur is not None:
            # continuation (not expected for manifest/tags, but be safe)
            cur += " " + stripped
    if cur is not None:
        items.append(parse_list_item(cur))
    return items


def parse_list_item(text: str) -> Any:
    text = text.strip()
    if text.startswith("{") and text.endswith("}"):
        return parse_inline_map(text)
    if text.startswith("[") and text.endswith("]"):
        return parse_inline_list(text)
    return parse_number(text)


def _flow_balanced(text: str, open_ch: str, close_ch: str) -> bool:
    depth = 0
    quote: Optional[str] = None
    for ch in text:
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            continue
        if ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
    return depth <= 0 and bool(text.rstrip().endswith(close_ch))


def parse_yaml_fields(text: str) -> Dict[str, Any]:
    """Parse the top-level 2-space-indented fields of a Unity YAML document."""
    lines = text.splitlines()
    fields: Dict[str, Any] = {}
    key_re = re.compile(r"^  ([A-Za-z_][A-Za-z0-9_]*):(?:[ \t]*(.*))?$")
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        m = key_re.match(line)
        if not m:
            i += 1
            continue
        key = m.group(1)
        rest = (m.group(2) or "").strip()
        if rest.startswith(("{", "[")) and not (
            (rest.startswith("{") and _flow_balanced(rest, "{", "}"))
            or (rest.startswith("[") and _flow_balanced(rest, "[", "]"))
        ):
            # Unity wraps long flow mappings/lists across continuation lines,
            # e.g. m_BrushPrefab: {fileID: ..., guid: ...,
            #       type: 3}
            open_ch, close_ch = ("{", "}") if rest.startswith("{") else ("[", "]")
            cont = [rest]
            i += 1
            while i < n and not _flow_balanced(" ".join(cont), open_ch, close_ch):
                cont.append(lines[i].strip())
                i += 1
            rest = " ".join(cont)
            # Do not advance past the continuation lines again.
            i -= 1
        if rest:
            if rest.startswith("{") and rest.endswith("}"):
                fields[key] = parse_inline_map(rest)
            elif rest.startswith("[") and rest.endswith("]"):
                fields[key] = parse_inline_list(rest)
            else:
                fields[key] = parse_number(rest)
            i += 1
            continue
        # Block value: collect indented or "  - " lines until next top-level key.
        j = i + 1
        block: List[str] = []
        while j < n:
            nxt = lines[j]
            if key_re.match(nxt):
                break
            if nxt.startswith("---") or nxt.startswith("%"):
                break
            block.append(nxt)
            j += 1
        # Trim trailing blank lines
        while block and not block[-1].strip():
            block.pop()
        if not block:
            fields[key] = None
        elif any(l.strip().startswith("- ") or l.strip() == "-" for l in block):
            # Could be a nested mapping containing a list (e.g. m_SavedProperties).
            first_indent = len(block[0]) - len(block[0].lstrip())
            if first_indent <= 2 and block[0].lstrip().startswith("-"):
                fields[key] = parse_list_block(block)
            else:
                # Nested document such as m_Guid: { m_storage: ... }
                sub: Dict[str, Any] = {}
                for bl in block:
                    sm = re.match(r"^\s+([A-Za-z_][\w]*):(?:[ \t]*(.*))?$", bl)
                    if sm and len(bl) - len(bl.lstrip()) <= first_indent + 2:
                        val = (sm.group(2) or "").strip()
                        sub[sm.group(1)] = parse_inline_map(val) if val.startswith("{") else parse_number(val)
                fields[key] = sub
        else:
            sub: Dict[str, Any] = {}
            first_indent = len(block[0]) - len(block[0].lstrip())
            for bl in block:
                sm = re.match(r"^(\s+)([A-Za-z_][\w]*):(?:[ \t]*(.*))?$", bl)
                if sm and len(sm.group(1)) == first_indent:
                    val = (sm.group(3) or "").strip()
                    if val.startswith("{"):
                        val = parse_inline_map(val)
                    elif val.startswith("["):
                        val = parse_inline_list(val)
                    else:
                        val = parse_number(val)
                    sub[sm.group(2)] = val
            fields[key] = sub
        i = j
    return fields


def parse_manifest(path: Path) -> Tuple[List[str], List[str]]:
    text = read_text(path)
    fields = parse_yaml_fields(text)
    brushes = []
    compat = []
    for item in (fields.get("Brushes") or []):
        if isinstance(item, dict) and "guid" in item:
            brushes.append(str(item["guid"]))
    for item in (fields.get("CompatibilityBrushes") or []):
        if isinstance(item, dict) and "guid" in item:
            compat.append(str(item["guid"]))
    return brushes, compat


def build_meta_map(source: Path) -> Dict[str, str]:
    """guid -> asset path (relative to source root, posix style)."""
    out: Dict[str, str] = {}
    assets = source / "Assets"
    for root, dirs, files in os.walk(assets):
        dirs.sort()
        for fn in sorted(files):
            if not fn.endswith(".meta"):
                continue
            meta_path = Path(root) / fn
            try:
                text = read_text(meta_path)
            except OSError:
                continue
            m = re.search(r"^guid:\s*([0-9a-fA-F]+)\s*$", text, re.M)
            if not m:
                continue
            asset_rel = meta_path.relative_to(source).as_posix()[:-5]
            out[m.group(1).lower()] = asset_rel
    return out


def parse_guid_field(value: Any) -> Optional[str]:
    if isinstance(value, dict):
        guid = value.get("guid")
        if guid:
            return str(guid)
    return None


def parse_descriptor(
    source: Path,
    meta: Dict[str, str],
    asset_guid: str,
    asset_rel: str,
) -> Dict[str, Any]:
    path = source / asset_rel
    text = read_text(path)
    fields = parse_yaml_fields(text)
    guid_obj = fields.get("m_Guid")
    brush_guid = None
    if isinstance(guid_obj, dict):
        brush_guid = guid_obj.get("m_storage")
    if not brush_guid:
        m = re.search(r"m_Guid:\s*\n\s+m_storage:\s*([\w-]+)", text)
        if m:
            brush_guid = m.group(1)

    def get_str(key: str) -> Optional[str]:
        val = fields.get(key)
        if val is None:
            return ""
        return str(val)

    tags_val = fields.get("m_Tags")
    if isinstance(tags_val, list):
        tags = [str(x) for x in tags_val if x is not None]
    else:
        tags = []

    prefab_guid = parse_guid_field(fields.get("m_BrushPrefab"))
    material_guid = parse_guid_field(fields.get("m_Material"))
    supersedes_guid = parse_guid_field(fields.get("m_Supersedes"))

    prefab_path = meta.get(prefab_guid.lower()) if prefab_guid else None
    prefab_class = None
    prefab_script_path = None
    prefab_props: Dict[str, Any] = {}
    if prefab_path and prefab_path.endswith(".prefab"):
        prefab_text = read_text(source / prefab_path)
        pfields = parse_yaml_fields(prefab_text)
        script_guid = parse_guid_field(pfields.get("m_Script"))
        # A prefab contains multiple MonoBehaviours; find the BaseBrushScript one.
        script_guids = re.findall(r"m_Script:\s*\{[^}]*guid:\s*([0-9a-fA-F]+)", prefab_text)
        chosen = None
        chosen_guid = None
        if script_guid:
            script_guids = [script_guid] + [g for g in script_guids if g != script_guid]
        for sg in script_guids:
            sp = meta.get(sg.lower())
            if sp and sp.endswith(".cs") and "Brush" in sp:
                chosen = sp
                chosen_guid = sg.lower()
                break
        if chosen is None:
            for sg in script_guids:
                sp = meta.get(sg.lower())
                if sp and sp.endswith(".cs"):
                    chosen = sp
                    chosen_guid = sg.lower()
                    break
        if chosen:
            prefab_script_path = chosen
            prefab_class = Path(chosen).stem
        sw = pfields.get("m_StoreWidthInTexcoord0Z")
        if sw is not None:
            prefab_props["m_StoreWidthInTexcoord0Z"] = bool(int(sw)) if isinstance(sw, (int, float)) else bool(sw)
        # Parse the brush script's MonoBehaviour component block for serialized
        # tuning fields (prefab files contain several components/doc blocks).
        if chosen_guid:
            for doc in re.split(r"(?m)^--- !u!", prefab_text):
                if not doc.strip():
                    continue
                if chosen_guid not in doc.lower():
                    continue
                doc_fields = parse_yaml_fields(doc)
                dguid = parse_guid_field(doc_fields.get("m_Script"))
                if not dguid or dguid.lower() != chosen_guid:
                    continue
                for key, val in doc_fields.items():
                    if key in STRUCTURAL_KEYS or not key.startswith("m_"):
                        continue
                    if val is None:
                        continue
                    if key in ("m_EndCaps", "m_HardEdges", "m_bOffsetInTexcoord1",
                               "m_StoreWidthInTexcoord0Z"):
                        if isinstance(val, bool):
                            parsed_val = val
                        elif isinstance(val, (int, float)):
                            parsed_val = bool(int(val))
                        else:
                            parsed_val = str(val).strip().lower() in ("1", "true", "yes")
                    elif key in ("m_PointsInClosedCircle", "m_uvStyle", "m_ShapeModifier"):
                        parsed_val = int(val)
                    elif key in ("m_CapAspect", "m_TaperScalar", "m_PetalDisplacementAmt",
                                 "m_PetalDisplacementExp", "m_BreakAngleMultiplier",
                                 "m_TextureEdgeChop"):
                        parsed_val = float(val)
                    else:
                        parsed_val = val
                    prefab_props[key] = parsed_val
                break

    material_path = meta.get(material_guid.lower()) if material_guid else None
    shader_name = None
    shader_path = None
    if material_path and material_path.endswith(".mat"):
        mat_text = read_text(source / material_path)
        shader_guid = None
        ms = re.search(r"m_Shader:\s*\{[^}]*guid:\s*([0-9a-fA-F]+)", mat_text)
        if ms:
            shader_guid = ms.group(1).lower()
        if shader_guid:
            sp = meta.get(shader_guid)
            if sp and sp.endswith(".shader"):
                shader_path = sp
                shader_name = parse_shader_name(read_text(source / sp))

    entry: Dict[str, Any] = {
        "asset_guid": asset_guid,
        "brush_guid": brush_guid,
        "durable_name": get_str("m_DurableName"),
        "asset_path": asset_rel,
        "prefab_guid": prefab_guid,
        "prefab_path": prefab_path,
        "prefab_class": prefab_class,
        "prefab_script_path": prefab_script_path,
        "material_guid": material_guid,
        "material_path": material_path,
        "shader_name": shader_name,
        "shader_path": shader_path,
        "tags": tags,
        "hidden_in_gui": False,
        "in_manifest": False,
        "supersedes": supersedes_guid,
        "superseded_by": None,
        "store_width_in_texcoord0z": bool(prefab_props.get("m_StoreWidthInTexcoord0Z", False)),
    }
    if get_str("m_Description"):
        entry["description"] = get_str("m_Description")
    else:
        entry["description"] = get_str("m_DurableName")

    # Prefab-serialized tuning fields live on the brush script component.
    for key, val in prefab_props.items():
        if key != "m_StoreWidthInTexcoord0Z" or "m_StoreWidthInTexcoord0Z" not in entry:
            entry[key] = val

    # Flatten BrushDescriptor tuning fields using their Unity names.
    for key, val in fields.items():
        if key in STRUCTURAL_KEYS:
            continue
        if key.startswith("m_"):
            if key in BOOL_FIELDS:
                if isinstance(val, bool):
                    parsed = val
                elif isinstance(val, (int, float)):
                    parsed = bool(int(val))
                else:
                    parsed = str(val).strip().lower() in ("1", "true", "yes")
                entry[key] = parsed
            elif key in INT_FIELDS:
                try:
                    entry[key] = int(val)
                except (TypeError, ValueError):
                    entry[key] = val
            elif key in STRING_FIELDS:
                entry[key] = "" if val is None else str(val)
            elif key in VECTOR_FIELDS:
                entry[key] = val if isinstance(val, dict) else {}
            else:
                entry[key] = val
        elif key not in ("references",):
            entry[key] = val
    return entry


def parse_shader_name(text: str) -> Optional[str]:
    m = re.search(r'Shader\s+"([^"]+)"', text)
    return m.group(1) if m else None


def parse_shader_properties(body: str) -> List[Dict[str, Any]]:
    """Parse the body inside Properties { ... }."""
    # Strip /* ... */ block comments, preserving newlines.
    body = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), body, flags=re.S)
    # Join logical continuation lines? In these shaders each property is one line.
    props: List[Dict[str, Any]] = []
    for raw_line in body.splitlines():
        # Remove // comments that are not inside a quoted string.
        line_chars: List[str] = []
        in_quote = False
        quote_ch = ""
        i = 0
        while i < len(raw_line):
            ch = raw_line[i]
            if in_quote:
                line_chars.append(ch)
                if ch == quote_ch:
                    in_quote = False
                i += 1
                continue
            if ch in ('"', "'"):
                in_quote = True
                quote_ch = ch
                line_chars.append(ch)
                i += 1
                continue
            if ch == "/" and i + 1 < len(raw_line) and raw_line[i + 1] == "/":
                break
            line_chars.append(ch)
            i += 1
        line = "".join(line_chars).strip()
        if not line:
            continue
        m = re.match(r"^(_[A-Za-z0-9_]+)\s*\(", line)
        if not m:
            # Not a property line (e.g. stray preprocessor); ignore only if blank-ish.
            continue
        name = m.group(1)
        # Find the matching close paren for the outer paren after the name.
        open_idx = line.find("(", m.start(1) + len(name))
        depth = 0
        in_quote = False
        quote_ch = ""
        close_idx = -1
        for idx in range(open_idx, len(line)):
            ch = line[idx]
            if in_quote:
                if ch == quote_ch:
                    in_quote = False
                continue
            if ch in ('"', "'"):
                in_quote = True
                quote_ch = ch
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    close_idx = idx
                    break
        if close_idx < 0:
            continue
        inside = line[open_idx + 1 : close_idx]
        rest = line[close_idx + 1 :].strip()
        default = None
        if rest.startswith("="):
            default = rest[1:].strip()
        parts = split_top_level_commas(inside)
        description = ""
        type_spec = ""
        if len(parts) >= 2:
            description = parts[0].strip().strip('"')
            type_spec = ",".join(parts[1:]).strip()
        elif parts:
            type_spec = parts[0].strip()
        type_name = "Unknown"
        mt = re.match(r"([A-Za-z0-9_]+)", type_spec)
        if mt:
            type_name = mt.group(1)
        props.append(
            {
                "name": name,
                "description": description,
                "type": type_name,
                "type_spec": type_spec,
                "default": default,
            }
        )
    return props


def parse_shader_file(path: Path) -> Dict[str, Any]:
    text = read_text(path)
    name = parse_shader_name(text)
    mprops = re.search(r"\bProperties\s*\{(.*?)\n\s*\}", text, re.S)
    if mprops:
        body = mprops.group(1)
    else:
        m2 = re.search(r"\bProperties\s*\{\s*\}", text)
        body = ""
    props = parse_shader_properties(body) if body.strip() else []
    tags: Dict[str, str] = {}
    for tm in re.finditer(r"Tags\s*\{([^}]*)\}", text):
        for k, v in re.findall(r'"([^"]+)"\s*=\s*"([^"]*)"', tm.group(1)):
            tags.setdefault(k, v)
    tex_props = [p["name"] for p in props if p["type"] in ("2D", "3D", "Cube", "2DArray", "CubeArray")]
    return {
        "name": name,
        "path": None,  # filled in by caller
        "properties": props,
        "texture_properties": tex_props,
        "tags": tags,
    }


def parse_material_file(path: Path) -> Dict[str, Any]:
    text = read_text(path)
    fields = parse_yaml_fields(text)
    name = fields.get("m_Name")
    shader_guid = parse_guid_field(fields.get("m_Shader"))
    keywords_raw = fields.get("m_ShaderKeywords") or ""
    keywords = str(keywords_raw).split() if keywords_raw else []
    custom_q = fields.get("m_CustomRenderQueue")
    try:
        custom_q = int(custom_q) if custom_q is not None else -1
    except (TypeError, ValueError):
        custom_q = -1

    saved = fields.get("m_SavedProperties")
    tex_envs: Dict[str, Any] = {}
    floats: Dict[str, float] = {}
    colors: Dict[str, Dict[str, float]] = {}
    # Parse m_SavedProperties directly with a line scanner; parse_yaml_fields does
    # not recursively handle list-of-maps inside nested mappings.
    m = re.search(r"  m_SavedProperties:\s*\n(.*)", text, re.S)
    if m:
        block_lines = m.group(1).splitlines()
        section: Optional[str] = None
        cur_tex: Optional[str] = None
        for line in block_lines:
            if re.match(r"^    m_TexEnvs:\s*(.*)$", line):
                rest = line.split(":", 1)[1].strip()
                section = "tex" if not rest else None
                cur_tex = None
                continue
            if re.match(r"^    m_Floats:\s*(.*)$", line):
                rest = line.split(":", 1)[1].strip()
                section = "floats" if not rest else None
                cur_tex = None
                continue
            if re.match(r"^    m_Colors:\s*(.*)$", line):
                rest = line.split(":", 1)[1].strip()
                section = "colors" if not rest else None
                cur_tex = None
                continue
            if line.startswith("    ") and not line.startswith("     ") and ":" in line:
                # A new top-level saved-property key (not expected after m_Colors).
                if not line.lstrip().startswith("-"):
                    key = line.strip().split(":", 1)[0]
                    if key in ("serializedVersion",):
                        continue
            if section == "tex":
                tm = re.match(r"^    - (.+):\s*$", line)
                if tm:
                    cur_tex = tm.group(1).strip()
                    tex_envs.setdefault(
                        cur_tex,
                        {
                            "texture_guid": None,
                            "texture": None,
                            "scale": {"x": 1.0, "y": 1.0},
                            "offset": {"x": 0.0, "y": 0.0},
                        },
                    )
                    continue
                if cur_tex is not None:
                    st = line.strip()
                    if st.startswith("m_Texture:"):
                        val = st.split(":", 1)[1].strip()
                        tex_guid = parse_guid_field(parse_inline_map(val)) if val.startswith("{") else None
                        tex_envs[cur_tex]["texture_guid"] = tex_guid
                    elif st.startswith("m_Scale:"):
                        val = st.split(":", 1)[1].strip()
                        sc = parse_inline_map(val)
                        tex_envs[cur_tex]["scale"] = {"x": float(sc.get("x", 1.0)), "y": float(sc.get("y", 1.0))}
                    elif st.startswith("m_Offset:"):
                        val = st.split(":", 1)[1].strip()
                        off = parse_inline_map(val)
                        tex_envs[cur_tex]["offset"] = {"x": float(off.get("x", 0.0)), "y": float(off.get("y", 0.0))}
            elif section == "floats":
                fm = re.match(r"^    - ([^:]+):\s*(.*)$", line)
                if fm:
                    key = fm.group(1).strip()
                    val = parse_number(fm.group(2).strip())
                    try:
                        floats[key] = float(val)
                    except (TypeError, ValueError):
                        floats[key] = 0.0
            elif section == "colors":
                cm = re.match(r"^    - ([^:]+):\s*\{(.*)\}\s*$", line)
                if cm:
                    key = cm.group(1).strip()
                    inner = parse_inline_map("{" + cm.group(2) + "}")
                    colors[key] = {k: float(v) for k, v in inner.items()}
                else:
                    cm2 = re.match(r"^    - ([^:]+):\s*$", line)
                    if cm2:
                        colors.setdefault(cm2.group(1).strip(), {})

    return {
        "name": str(name) if name is not None else "",
        "guid": None,  # filled by caller
        "path": None,
        "shader_guid": shader_guid,
        "shader_name": None,
        "shader_path": None,
        "shader_keywords": keywords,
        "shader_keywords_raw": str(keywords_raw) if keywords_raw else "",
        "custom_render_queue": custom_q,
        "tex_envs": tex_envs,
        "floats": floats,
        "colors": colors,
    }


def extract(source: Path, out: Path) -> Dict[str, Any]:
    meta = build_meta_map(source)
    # Reverse map for resolving .cs / .shader names.
    manifest_std = parse_manifest(source / "Assets" / "Manifest.asset")
    experimental_path = source / "Assets" / "Manifest_Experimental.asset"
    manifest_exp = parse_manifest(experimental_path) if experimental_path.exists() else ([], [])

    brush_order: List[str] = []
    for g in manifest_std[0] + manifest_exp[0]:
        if g not in brush_order:
            brush_order.append(g)
    compat_order: List[str] = []
    for g in manifest_std[1] + manifest_exp[1]:
        if g not in compat_order:
            compat_order.append(g)
    # Mirror LoadBrushesInManifest: compatibility brushes except brushes.
    brush_set = set(brush_order)
    manifest_order: List[str] = list(brush_order)
    for g in compat_order:
        if g not in brush_set and g not in manifest_order:
            manifest_order.append(g)
    compat_only = set(compat_order) - brush_set

    report: Dict[str, Any] = {
        "source": str(source),
        "manifest_refs": {
            "standard_brushes": len(manifest_std[0]),
            "standard_compat": len(manifest_std[1]),
            "experimental_brushes": len(manifest_exp[0]),
            "experimental_compat": len(manifest_exp[1]),
            "total_declarations": sum(len(x) for x in manifest_std) + sum(len(x) for x in manifest_exp) + 0,
        },
        "manifest_missing_meta": [],
    }
    report["manifest_refs"]["total_declarations"] = (
        len(manifest_std[0]) + len(manifest_std[1]) + len(manifest_exp[0]) + len(manifest_exp[1])
    )
    report["unique_manifest_guids"] = len(brush_order) + len(
        [g for g in compat_order if g not in brush_set]
    )

    catalog_by_asset_guid: Dict[str, Dict[str, Any]] = {}
    catalog_entries: List[Dict[str, Any]] = []
    missing_descriptors: List[Dict[str, str]] = []
    for asset_guid in manifest_order:
        asset_rel = meta.get(asset_guid)
        if not asset_rel or not asset_rel.endswith(".asset"):
            report["manifest_missing_meta"].append(asset_guid)
            missing_descriptors.append({"asset_guid": asset_guid, "reason": "missing .meta or not .asset"})
            continue
        try:
            entry = parse_descriptor(source, meta, asset_guid, asset_rel)
        except Exception as exc:  # pragma: no cover - reported in extraction report
            missing_descriptors.append({"asset_guid": asset_guid, "reason": f"parse error: {exc}"})
            continue
        entry["in_manifest"] = True
        entry["hidden_in_gui"] = asset_guid in compat_only
        catalog_by_asset_guid[asset_guid] = entry
        catalog_entries.append(entry)

    manifest_count = len(catalog_entries)

    # Add m_Supersedes targets that are not already in the manifest as hidden
    # compatibility entries, mirroring BrushCatalog.Init.
    superseded_added: List[str] = []
    for entry in list(catalog_entries):
        sup_guid = entry.get("supersedes")
        if not sup_guid:
            continue
        sup_guid_l = str(sup_guid).lower()
        if sup_guid_l in catalog_by_asset_guid:
            old = catalog_by_asset_guid[sup_guid_l]
            # BrushCatalog.Init marks superseded older descriptors hidden.
            old["hidden_in_gui"] = True
            if old.get("superseded_by") is None:
                old["superseded_by"] = entry["brush_guid"]
            continue
        asset_rel = meta.get(sup_guid_l)
        if not asset_rel or not asset_rel.endswith(".asset"):
            continue
        try:
            old = parse_descriptor(source, meta, sup_guid_l, asset_rel)
        except Exception:
            continue
        old["in_manifest"] = False
        old["hidden_in_gui"] = True
        old["superseded_by"] = entry["brush_guid"]
        catalog_by_asset_guid[sup_guid_l] = old
        catalog_entries.append(old)
        superseded_added.append(sup_guid_l)

    # Fill reverse links for brushes whose m_Supersedes points to an entry that
    # was added after them, etc.
    for entry in catalog_entries:
        sup = entry.get("supersedes")
        if sup and str(sup).lower() in catalog_by_asset_guid:
            old = catalog_by_asset_guid[str(sup).lower()]
            if old.get("superseded_by") is None:
                old["superseded_by"] = entry["brush_guid"]

    # ---- Materials and shaders -------------------------------------------
    shaders: Dict[str, Dict[str, Any]] = {}
    shader_files = sorted(source.glob("Assets/**/*.shader"))
    for sp in shader_files:
        try:
            shader_info = parse_shader_file(sp)
        except Exception:
            continue
        if not shader_info["name"]:
            continue
        rel = sp.relative_to(source).as_posix()
        shader_info["path"] = rel
        name = shader_info["name"]
        if name in shaders:
            shaders[name].setdefault("duplicate_paths", []).append(rel)
        else:
            shaders[name] = shader_info

    mat_files = sorted(source.glob("Assets/**/*.mat"))
    # path -> guid map from meta
    meta_by_path: Dict[str, str] = {v: k for k, v in meta.items()}
    materials: Dict[str, Dict[str, Any]] = {}
    referenced_texture_guids: set = set()
    for mp in mat_files:
        rel = mp.relative_to(source).as_posix()
        guid = meta_by_path.get(rel)
        if guid is None:
            continue
        try:
            minfo = parse_material_file(mp)
        except Exception:
            continue
        minfo["guid"] = guid
        minfo["path"] = rel
        sg = minfo.get("shader_guid")
        if sg:
            srel = meta.get(sg.lower())
            if srel and srel.endswith(".shader"):
                minfo["shader_path"] = srel
                try:
                    minfo["shader_name"] = parse_shader_name(read_text(source / srel))
                except OSError:
                    pass
        for prop, env in minfo["tex_envs"].items():
            tg = env.get("texture_guid")
            if tg:
                tg = str(tg).lower()
                env["texture_guid"] = tg
                referenced_texture_guids.add(tg)
        materials[guid] = minfo

    # ---- Textures ---------------------------------------------------------
    tex_dir = out / "textures"
    if tex_dir.exists():
        # Remove stale extracted textures so extraction is reproducible.
        for old in tex_dir.glob("*.png"):
            old.unlink()
    tex_dir.mkdir(parents=True, exist_ok=True)
    textures: Dict[str, str] = {}
    texture_sources: Dict[str, str] = {}
    missing_textures: List[Dict[str, Any]] = []
    unresolved_mats = []
    for tg in sorted(referenced_texture_guids):
        src_rel = meta.get(tg)
        if not src_rel or not (source / src_rel).exists():
            missing_textures.append({"texture_guid": tg, "source_path": src_rel})
            continue
        src = source / src_rel
        dst = tex_dir / f"{tg}.png"
        ext = src.suffix.lower()
        if ext == ".png":
            shutil.copyfile(src, dst)
            textures[tg] = f"data/textures/{tg}.png"
            texture_sources[tg] = src_rel
        elif ext in (".jpg", ".jpeg"):
            try:
                from PIL import Image  # type: ignore

                with Image.open(src) as im:
                    im.convert("RGBA").save(dst, format="PNG")
                textures[tg] = f"data/textures/{tg}.png"
                texture_sources[tg] = src_rel
            except Exception as exc:
                missing_textures.append(
                    {"texture_guid": tg, "source_path": src_rel, "reason": f"jpg convert failed: {exc}"}
                )
        else:
            missing_textures.append(
                {"texture_guid": tg, "source_path": src_rel, "reason": f"unsupported texture extension {ext}"}
            )
    # Resolve texture paths in each material's tex_envs.
    for guid, minfo in materials.items():
        for prop, env in minfo["tex_envs"].items():
            tg = env.get("texture_guid")
            if tg:
                env["texture_path"] = textures.get(tg)
                env["source_path"] = texture_sources.get(tg)
            else:
                env["texture_path"] = None
                env["source_path"] = None
    # Fill shader info in catalog entries from the material map (catalog entry
    # already resolved shader via its material; keep consistent for missing ones).
    unresolved_prefab = []
    unresolved_material = []
    for entry in catalog_entries:
        if not entry.get("prefab_class"):
            unresolved_prefab.append(
                {"asset_guid": entry["asset_guid"], "brush_guid": entry.get("brush_guid"),
                 "prefab_path": entry.get("prefab_path")}
            )
        mg = entry.get("material_guid")
        if mg:
            mat = materials.get(str(mg).lower())
            if mat is None:
                unresolved_material.append(
                    {"asset_guid": entry["asset_guid"], "brush_guid": entry.get("brush_guid"),
                     "material_guid": mg}
                )
            else:
                entry["material_path"] = mat["path"]
                entry["shader_name"] = mat.get("shader_name")
                entry["shader_path"] = mat.get("shader_path")
        else:
            unresolved_material.append(
                {"asset_guid": entry["asset_guid"], "brush_guid": entry.get("brush_guid"),
                 "material_guid": None}
            )

    counts_by_class = collections.Counter(e["prefab_class"] or "<unresolved>" for e in catalog_entries)
    counts_by_class_manifest = collections.Counter(
        e["prefab_class"] or "<unresolved>" for e in catalog_entries if e["in_manifest"]
    )
    report.update(
        {
            "manifest_entries": manifest_count,
            "superseded_compatibility_added": len(superseded_added),
            "superseded_added_asset_guids": superseded_added,
            "catalog_total": len(catalog_entries),
            "missing_descriptor_assets": missing_descriptors,
            "unresolved_prefab_class": unresolved_prefab,
            "unresolved_material": unresolved_material,
            "prefab_class_counts_total": dict(sorted(counts_by_class.items())),
            "prefab_class_counts_manifest": dict(sorted(counts_by_class_manifest.items())),
            "materials_count": len(materials),
            "shaders_count": len(shaders),
            "textures_extracted": len(textures),
            "missing_textures": missing_textures,
        }
    )

    out.mkdir(parents=True, exist_ok=True)
    catalog_out = []
    for e in catalog_entries:
        # Order keys deterministically, keeping identity keys first.
        catalog_out.append(e)
    with open(out / "catalog.json", "w", encoding="utf-8") as f:
        json.dump(catalog_out, f, indent=2, sort_keys=True)
        f.write("\n")
    materials_doc = {
        "materials": materials,
        "textures": textures,
        "texture_sources": texture_sources,
        "missing_textures": missing_textures,
    }
    with open(out / "materials.json", "w", encoding="utf-8") as f:
        json.dump(materials_doc, f, indent=2, sort_keys=True)
        f.write("\n")
    shaders_doc = {name: info for name, info in sorted(shaders.items())}
    with open(out / "shaders.json", "w", encoding="utf-8") as f:
        json.dump(shaders_doc, f, indent=2, sort_keys=True)
        f.write("\n")
    with open(out / "extraction_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write("\n")
    return report


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", default=os.environ.get("OPENBRUSH_SOURCE", DEFAULT_SOURCE))
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    source = Path(args.source).resolve()
    out = Path(args.out).resolve()
    if not (source / "Assets").is_dir():
        print(f"error: Unity project Assets/ not found under {source}", file=sys.stderr)
        return 2
    report = extract(source, out)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
