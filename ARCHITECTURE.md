# Architecture

`open-brush-stroke-gen-py` is a cross-platform Python + `wgpu` port of the deterministic stroke geometry pipeline, brush catalog, and offscreen shader renderer extracted from Unity Open Brush / Tilt Brush (`open-brush-stroke-gen-only`). The Unity C# repository serves as the read-only behavioral specification.

For the detailed C#-file → Python-module mapping, per-brush coverage lists, and per-shader port notes, see [`docs/PORT_STATUS.md`](docs/PORT_STATUS.md).

---

## 1. Overview & Design Goals

- **Deterministic geometry generation**: Stroke meshes are reproducible across runs via a stateless O(1) salted PRNG (`StatelessRng`), explicit deterministic clock/decay/birth-time stand-ins on `GeometryBrush`, and fixed operation order mirroring the C# source.
- **Pure-Python scalar math, NumPy at the boundary**: Hot geometry paths use immutable value objects (`Vec2`, `Vec3`, `Vec4`, `Quat`, `Mat4`, `TrTransform`, `Color`, `Color32`, `HSLColor`) evaluated in `float64` and packed to `float32` / `int32` / `uint8` only when constructing `MeshData`. Core modules and hot brush modules also have optional Cython pure-Python-mode `.pxd` companions (`setup.py`) that compile to C extensions with automatic fallback to pure Python when unbuilt or when `OPENBRUSH_PURE_PYTHON=1`.
- **Three decoupled stages**: Offline asset extraction (`tools/extract_assets.py` → `data/`), runtime stroke geometry generation (`src/openbrush/` + `brushes/`), and offscreen WebGPU rendering / OBJ export (`render/`, `export.py`).
- **Fail-loud boundaries**: `StubBrush` raises `NotImplementedError` for any unknown/unported `prefab_class` (all 121 catalog entries are now ported). Unportable shaders (currently only `Brush/Special/Intersection`) resolve cleanly to `Fallback.wgsl`.
- **Cross-driver offscreen rendering**: The `wgpu` renderer targets headless/offscreen execution (`rgba8unorm` + `depth32float`) with resource reuse and synchronization verified on Vulkan llvmpipe (Mesa 25.2) and Raspberry Pi V3D 4.2 (Mesa 24.2).

---

## 2. System Architecture & End-to-End Data Flow

```mermaid
flowchart TD
    subgraph S1["1. Offline Asset Extraction"]
        U["Unity Project\n(Manifests, .asset, .prefab,\n.mat, .shader, .meta, textures)"]
        EX["tools/extract_assets.py"]
        DATA["data/\ncatalog.json, materials.json,\nshaders.json, textures/*.png,\nextraction_report.json"]
        U --> EX --> DATA
    end

    subgraph S2["2. Stroke Geometry Generation"]
        CP["ControlPoint[] + Stroke\n(guid, color, size, scale, seed)"]
        CV["Canvas (pose) + Pointer"]
        CAT["BrushCatalog / BrushDescriptor"]
        DISP["create_brush_for_descriptor()\n(BRUSH_CLASSES dispatch)"]
        QS["QuadStrip* Family\n(MasterBrush: 1000 quads / 6000 verts)"]
        GB["GeometryBrush Family\n(GeometryPool + Knot[])"]
        MESH["MeshData\n(NumPy arrays + VertexLayout + AABB)"]

        DATA --> CAT
        CP --> CV
        CAT --> DISP
        CV --> DISP
        DISP --> QS
        DISP --> GB
        QS -->|"FinalizeSolitaryBrush()"| MESH
        GB -->|"FinalizeSolitaryBrush()"| MESH
    end

    subgraph S3["3. Output & Offscreen Rendering"]
        OBJ["export.write_obj()\nWavefront .obj"]
        MAT["resolve_material()\nMaterial UBO (848 B) + textures"]
        SH["assemble_shader()\n_common.wgsl + ShaderName.wgsl"]
        CAM["Camera\nview_proj (WebGPU depth 0..1)"]
        REN["Renderer (wgpu)\nrgba8unorm + depth32float"]
        RB["read_back()\n256-byte row-padded staging"]
        OUT["NumPy RGBA8 / PIL Image / PNG"]

        MESH --> OBJ
        MESH --> REN
        DATA --> MAT
        DATA --> SH
        MAT --> REN
        SH --> REN
        CAM --> REN
        REN --> RB --> OUT
    end
```

---

## 3. Repository Layout & Module Map

| Path | Responsibility |
| --- | --- |
| `src/openbrush/__init__.py` | Top-level public re-exports (`math3d`, `rng`, `geometry_pool`, `catalog`, `brushes`, `canvas`, `stroke`, `export`, `render`, plus key types/loaders). |
| `src/openbrush/math3d.py` | Pure-Python Unity-semantics math primitives (`Vec2`, `Vec3`, `Vec4`, `Quat`, `Mat4`, `TrTransform`, `Color`, `Color32`, `HSLColor`, `compute_minimal_rotation_frame`, `decompose_matrix4x4`). |
| `src/openbrush/rng.py` | `StatelessRng`: deterministic O(1) `lowbias32` salted PRNG with float32 `in01` rounding. |
| `src/openbrush/geometry_pool.py` | `Semantic`, `TexcoordInfo`, `VertexLayout`, `TexcoordData`, mutable `GeometryPool`, and immutable-array `MeshData` with AABB bounds. |
| `src/openbrush/catalog.py` | `BrushDescriptor`, `BrushCatalog` static facade, `data_dir()`, and JSON loaders (`load_catalog`, `load_materials`, `load_shaders`). |
| `src/openbrush/canvas.py` | Minimal `Canvas` pose holder and `Pointer` deterministic replay subset (`RecreateLineFromMemory`). |
| `src/openbrush/convex_hull.py` | Deterministic 3D Quickhull (`HullVertex`, `HullFace`, `ConvexHull3D`, `convex_hull_3d`). Point-to-face distances use plain Python for small inputs and NumPy for large ones, with the same float operations, so results are bit-identical either way. |
| `src/openbrush/stroke.py` | `ControlPoint`, `StrokeData`, `Stroke` lifecycle (`NotCreated`, `BrushStroke`, `BatchedBrushStroke`), `Recreate`, `Uncreate`, `SetParentKeepWorldPosition`, `LeftTransformControlPoints`. |
| `src/openbrush/export.py` | Wavefront OBJ exporter (`mesh_to_obj_string`, `write_obj`); no MTL output. |
| `src/openbrush/brushes/__init__.py` | `BRUSH_CLASSES` (22 classes: 18 stroke-generating + 4 layout-only), `STROKE_BRUSH_CLASSES`, `LAYOUT_ONLY_BRUSH_CLASSES`, `STUB_PREFAB_CLASSES` (empty), `brush_class_for_descriptor()`, `create_brush_for_descriptor()`. |
| `src/openbrush/brushes/base.py` | `BaseBrushScript`, unit constants (`METERS_TO_UNITS = 10.0`, `UNITS_TO_METERS = 0.1`), pressure/size/frame/tangent/mirroring helpers. |
| `src/openbrush/brushes/master_brush.py` | Fixed 1000-quad / 6000-vertex scratch buffer used by `QuadStrip*` brushes. |
| `src/openbrush/brushes/quad_strip.py` | `QuadStripBrush` ribbon state machine (spawn intervals, sharp-bend breaks, `FuseQuads`, backfaces, hue shift). |
| `src/openbrush/brushes/quad_strip_variants.py` | `QuadStripBrushDistanceUV`, `QuadStripBrushStretchUV`, and `QuadStripUnitizedUVBrush`. |
| `src/openbrush/brushes/geometry_brush.py` | `Knot` value type and `GeometryBrush` deferred knot-based builder, smoothing, invariants, and deterministic clock stand-ins. |
| `src/openbrush/brushes/flat.py` | `FlatGeometryBrush` (distance/stretch UV styles, optional edge offset in `uv1`). |
| `src/openbrush/brushes/thick.py` | `ThickGeometryBrush` (12-vert / 8-tri ribbon knots, `m_TextureEdgeChop`). |
| `src/openbrush/brushes/tube.py` | `TubeBrush` + `LoftedProfile` (closed cross-sections, end caps, hard/soft edges, 5 shape modifiers). |
| `src/openbrush/brushes/spray.py` | `SprayBrush` (salted spray quads, atlas selection, preview decay). |
| `src/openbrush/brushes/midpoint_spray.py` | `MidpointPlusLifetimeSprayBrush` (midpoint quads, `uv1.w` birth time). |
| `src/openbrush/brushes/particles.py` | `GeniusParticlesBrush` geometry builder + `ParticleQuadData` / `unpack_particle_quads()` vertex-data unpack helper (no particle simulation). |
| `src/openbrush/brushes/hull.py` | `HullBrush` and `ConcaveHullBrush` (faceted/smooth angle-weighted normals, all `KnotConversion` modes, simplify modes). |
| `src/openbrush/brushes/slice.py` | `SliceBrush` (parallel-transport slice quads with stroke length in `uv0.z`). |
| `src/openbrush/brushes/square.py` | `SquareBrush`, `Square3DPrintBrush` (beveled 6-case start/end/flip), and `PrintableBrush` (envelope taper). |
| `src/openbrush/brushes/tetra.py` | `TetraBrush` and `BubbleWandBrush` (non-manifest C# brush classes; deterministic material uniform capture). |
| `src/openbrush/brushes/layout_only.py` | `LayoutOnlyBrushScript` + `BlocksBrushScript`, `EnvironmentBrushScript`, `PbrBrushScript`, `SvgBrushScript`. |
| `src/openbrush/brushes/stubs.py` | Retains `StubBrush` fail-loud base class; `STUB_BRUSHES` is empty (`{}`). |
| `src/openbrush/render/__init__.py` | Public renderer re-exports. |
| `src/openbrush/render/camera.py` | Right-handed y-up `Camera`, WebGPU `[0, 1]` depth projection, `Camera.framing()` AABB fitter. |
| `src/openbrush/render/shaders.py` | `_common.wgsl` assembly, Unity-name → WGSL resolution, explicit bind group / vertex layouts, pipeline factory, `validate_and_report()`. |
| `src/openbrush/render/renderer.py` | `Renderer`, `DrawItem`, `ResolvedMaterial`, material packing, draw sorting, V3D-safe buffer reuse/warmup, staging `read_back()`, `save_png()`. |
| `src/openbrush/render/shaders/_common.wgsl` | Authoritative shared WGSL contract (uniform structs, bindings, vertex inputs, math/color/lighting/noise/particle helpers). |
| `src/openbrush/render/shaders/*.wgsl` | 74 WGSL shader bodies (`vs_main` / `fs_main` plus multi-pass entry points): 12 shared base + 61 brush shaders + `Fallback`. |
| `src/openbrush/render/shaders/registry.json` | JSON manifest of all 74 ported WGSL bodies, Unity sources, validation status, and port notes. |
| `data/` | Extracted `catalog.json`, `materials.json`, `shaders.json`, `extraction_report.json`, and `textures/*.png`. |
| `tools/extract_assets.py` | Offline Unity YAML/meta/texture extractor generating `data/`. |
| `tools/validate_shaders.py` | CLI compiling every WGSL body (and all multi-pass pipelines) through `wgpu`/naga (`PASS`/`FAIL`). |
| `examples/` | `draw_circle.py`, `dump_brushes.py`, `render_strokes.py`, `render_shader_samples.py`. |
| `tests/` | 11 `pytest` modules (122 tests) covering math, RNG, catalog, pool/export, QuadStrip, GeometryBrush, Hull/Slice/Square/Tetra/LayoutOnly, draw_circle regression, port status, and renderer/shaders. |
| `docs/PORT_STATUS.md` | Detailed C#→Python status matrix, coverage breakdown, verification logs, and per-shader port notes. |

---

## 4. Core Subsystems

### 4.1 Math Primitives & Deterministic PRNG (`math3d.py`, `rng.py`)

- **`math3d.py`** implements immutable pure-Python value objects matching Unity struct semantics: `Vec2`, `Vec3`, `Vec4`, `Quat`, `Mat4`, `TrTransform`, `Color`, `Color32`, and `HSLColor`, plus helpers (`clamp`, `clamp01`, `lerp`, `lerp_unclamped`, `inverse_lerp`, `sign`, `approximately`, `compute_minimal_rotation_frame`, `decompose_matrix4x4`).
  - Specific Unity quirks are preserved (e.g., `Quat.Exp` small-vector threshold `vLen < 1e-4`; `inverse_lerp(a, b, v)` returning `0.0` when `a == b`).
  - Intermediate calculations run in Python `float64` and pack to `float32` (`uint8` for `Color32`) only when copying into `MeshData`. Outputs are bit-identical across runs of this port, though not guaranteed bit-identical to Unity C# `float32` intermediates.
- **`rng.py`** ports `StatelessRng.cs`:
  - Computes `lowbias32((seed ^ salt) & 0xFFFFFFFF)` with 32-bit unsigned wraparound.
  - Converts integers to `[0, 1)` via IEEE-754 binary32 rounding (`_f32`), clamping at `K_LARGEST_FLOAT_LESS_THAN_ONE` (`1 - 2^-24`).
  - Exposes `in01`, `in_range`, `in_int_range`, `on_unit_circle`, `in_unit_circle`, `on_unit_sphere`, `in_unit_sphere`, and `rotation` (both snake_case and PascalCase aliases).

### 4.2 Asset Extraction & Brush Catalog (`tools/extract_assets.py`, `catalog.py`, `data/`)

`tools/extract_assets.py` reads a Unity checkout (defaulting to `OPENBRUSH_SOURCE` or `../open-brush-stroke-gen-only`) without modifying it:

1. Indexes `.meta` files to map Unity asset GUIDs to relative paths.
2. Parses `Manifest.asset` and `Manifest_Experimental.asset` (117 declarations → 112 unique descriptor GUIDs; 108 resolved `.asset` descriptors) and follows `m_Supersedes` chains to add 13 hidden compatibility descriptors.
3. Flattens `BrushDescriptor` serialized fields and overlays prefab `MonoBehaviour` script tuning fields (`m_uvStyle`, `m_ShapeModifier`, `m_PointsInClosedCircle`, `m_HardEdges`, `m_EndCaps`, `m_CapAspect`, `m_TaperScalar`, `m_PetalDisplacementAmt`, `m_PetalDisplacementExp`, `m_BreakAngleMultiplier`, `m_bOffsetInTexcoord1`, `m_TextureEdgeChop`, `m_StoreWidthInTexcoord0Z`, etc.).
4. Parses `.mat` materials (`tex_envs`, floats, colors, vectors, keywords) and `.shader` `Properties` blocks.
5. Copies referenced PNG textures (and converts JPG to RGBA PNG via Pillow) into `data/textures/<guid>.png`.

Verified counts from `data/extraction_report.json`:

- **Catalog entries**: `121` total (`108` manifest + `13` superseded hidden compat; `96` non-hidden GUI entries).
- **Materials**: `130` parsed (`3` descriptors have unresolved material GUIDs in the source tree).
- **Shaders**: `74` unique Unity shader names (one duplicate path recorded for `Brush/Special/Intersection`).
- **Textures**: `86` PNGs extracted (`13` referenced GUIDs absent from the source tree).
- **Missing manifest assets**: `4` GUIDs listed in `missing_descriptor_assets`; `unresolved_prefab_class` is empty (`[]`).

At runtime, `catalog.data_dir()` resolves extracted data in order:

1. `OPENBRUSH_DATA_DIR` environment variable
2. Package-local `src/openbrush/data/` (if `catalog.json` exists)
3. Repository-root `data/`

`BrushDescriptor` wraps each JSON entry as a read-only view exposing both Unity `m_*` attributes (with C# `_DEFAULTS`) and Pythonic aliases. `BrushCatalog` provides the static lookup facade (`init`, `get_brush`, `get_brush_by_name`, `all_brushes`, `gui_brushes`, `manifest_brushes`).

### 4.3 Stroke Lifecycle, Canvas & Replay (`stroke.py`, `canvas.py`)

- **`ControlPoint`**: `m_Pos`, `m_Orient`, `m_Pressure`, `m_TimestampMs`.
- **`StrokeData` / `Stroke`**: carries brush GUID, color, brush size, brush scale, RNG seed, control points, and `m_ControlPointsToDrop`. State transitions use `Stroke.Type` (`NotCreated`, `BrushStroke`, `BatchedBrushStroke`) with `Uncreate()`, `SetParent()`, `LeftTransformControlPoints()`, and `Recreate()`.
- **`Canvas`**: minimal pose holder (`TrTransform`, default identity) replacing Unity's scene graph; stroke geometry is generated directly in canvas-local space.
- **`Pointer`**: deterministic replay driver. `RecreateLineFromMemory()` executes:
  1. `BeginLineFromMemory()` — looks up `BrushCatalog.GetBrush(stroke.m_BrushGuid)`, computes `xf_CS = TRS(cp0.m_Pos, cp0.m_Orient, stroke.m_BrushScale)`, instantiates the brush via `create_brush_for_descriptor()`, calls `SetIsLoading()`, and applies `RandomSeed = stroke.m_Seed`.
  2. `UpdateLineFromStroke()` — iterates non-dropped control points; for `GeometryBrush` instances where `SetSketchTime()` was not explicitly called, sets `m_CurrentSketchTimeSeconds = cp.m_TimestampMs * 0.001` before calling `UpdatePosition_LS()`.
  3. `ApplyChangesToVisuals()` — triggers deferred geometry updates.
  4. `FinalizeSolitaryBrush()` — trims/finalizes and returns `MeshData`, attaching it to `stroke.mesh_data` / `stroke.m_Mesh`.
- **Unit convention** (`brushes/base.py`): `METERS_TO_UNITS = 10.0`, `UNITS_TO_METERS = 0.1`, `BaseSize_LS = BaseSize_PS * POINTER_TO_LOCAL`.

### 4.4 Geometry Buffers, Vertex Layouts & Export (`geometry_pool.py`, `export.py`)

- **`Semantic`** (`IntEnum`, order locked to C#): `Unspecified`, `Position`, `Vector`, `XyIsUvZIsDistance`, `UnitlessVector`, `XyIsUv`, `Timestamp`. Controls how `GeometryPool.apply_transform()` transforms normals and 3D/4D texcoord channels.
- **`VertexLayout`**: describes 3 texcoord channels (`TexcoordInfo(size, semantic)`), `bUseNormals`, `normalSemantic`, `bUseColors`, `bUseTangents`, `bUseVertexIds`, and `bFbxExportNormalAsTexcoord1`. `__eq__` mirrors C# by comparing texcoords and normal/color/tangent flags while ignoring `normalSemantic`, `bUseVertexIds`, and `bFbxExportNormalAsTexcoord1`.
- **`GeometryPool`**: mutable Structure-of-Arrays Python lists (`m_Vertices`, `m_Tris`, `m_Normals`, `m_Colors`, `m_Tangents`, `m_Texcoord0..2`) supporting `NumVerts`, `NumTriIndices`, `ShiftForward`, `append_pool`, `apply_transform`, `verify_sizes`, `to_mesh_data`, `from_mesh_data`, and a lightweight free-list (`allocate` / `free`).
- **`MeshData`**: finalized NumPy buffer container (`vertices` float32 Nx3, `triangles` int32 Mx3, optional `normals`, `colors` uint8 Nx4, `tangents` float32 Nx4, `uv0..2`, plus `bounds_min` / `bounds_max` / `bounds_center` / `bounds_size`).
- **`export.py`**: minimal Wavefront OBJ serializer (`mesh_to_obj_string`, `write_obj`) emitting `v`, optional `vt` (2D or 3D), optional `vn`, and 1-indexed `f` faces.

### 4.5 Brush Hierarchy & Generation Pipelines (`brushes/`)

```mermaid
classDiagram
    class BaseBrushScript {
        +InitBrush(desc, localPointerXf)
        +UpdatePosition_LS(xf, pressure)
        +ApplyChangesToVisuals()
        +FinalizeSolitaryBrush() MeshData
    }
    BaseBrushScript <|-- QuadStripBrush
    QuadStripBrush <|-- QuadStripBrushStretchUV
    QuadStripBrush <|-- QuadStripBrushDistanceUV
    QuadStripBrush <|-- QuadStripUnitizedUVBrush

    BaseBrushScript <|-- GeometryBrush
    GeometryBrush <|-- FlatGeometryBrush
    GeometryBrush <|-- ThickGeometryBrush
    GeometryBrush <|-- TubeBrush
    GeometryBrush <|-- SprayBrush
    GeometryBrush <|-- MidpointPlusLifetimeSprayBrush
    GeometryBrush <|-- GeniusParticlesBrush

    BaseBrushScript <|-- StubBrush
```

**Coverage**: `BRUSH_CLASSES` maps **22 implemented classes** (18 stroke-generating + 4 layout-only container scripts) covering **108 / 108 manifest descriptors (100%)** and **121 / 121 total catalog entries (100%)**, with **0 remaining stubs** (`STUB_BRUSHES = {}`). Of the 108 manifest descriptors, **100** generate stroke geometry (43 QuadStrip + 57 GeometryBrush-family) and **8** are layout-only container scripts (`BlocksBrushScript` 3, `EnvironmentBrushScript` 2, `PbrBrushScript` 2, `SvgBrushScript` 1). Non-manifest C# classes `PrintableBrush`, `TetraBrush`, and `BubbleWandBrush` are also ported.

#### QuadStrip Family (`master_brush.py`, `quad_strip.py`, `quad_strip_variants.py`) — 43 manifest / 54 total

- Backed by **`MasterBrush`**, a fixed-capacity 1000-quad (6000-vertex) scratch buffer. Its lists are shallow-copied from a template built once (vectors are immutable), instead of being rebuilt per stroke.
- `MasterBrush.m_Vertices` is a **`WriteTrackedList`** that records the lowest index written since it was last asked. Unity's `UpdateUVs` reprocesses every quad from the segment start on each new point (quadratic in stroke length); `QuadStripBrushStretchUV` (quad lengths) and `QuadStripUnitizedUVBrush` (UVs and tangents, also tracking `m_Normals`) resume at the first quad whose inputs changed. Output is identical; `tests/test_performance_invariants.py` checks every QuadStrip brush against a forced full recompute.
- **`QuadStripBrush`** implements the ribbon state machine: spawn intervals, leading/simple quad creation, sharp-bend detection and breaks, `FuseQuads`, pressure smoothing (`kPressureSmoothWindowMeters_PS = 0.20`), interleaved front/back quads (`Stride = 6 * (2 if m_EnableBackfaces else 1)`), and backface hue shift.
- Three concrete UV variants:
  - `QuadStripBrushStretchUV` (22 manifest / 28 total): atlas/stretch UVs with pending UV union/flush, optional width in `uv0.z`.
  - `QuadStripBrushDistanceUV` (20 manifest / 25 total): distance-based UVs, fade distance (`0.025 m`), reverse-opacity pass, lazy tangent requests.
  - `QuadStripUnitizedUVBrush` (1 manifest / 1 total): unitized per-quad UVs, tangents, and backface mirroring (`Wireframe`).

#### GeometryBrush Family (`geometry_brush.py` + subclasses) — 47 manifest / 49 total

- Backed by **`GeometryPool`** and value-copied **`Knot`** records (`point`, `smoothedPos`, `smoothedPressure`, `length`, `qFrame`, `nRight`, `nSurface`, `iTri`/`iVert`/`nTri`/`nVert`, `startsGeometry`/`endsGeometry`).
- Uses `.25 / .5 / .25` position smoothing and M11-compatible pressure smoothing.
- Edits set `m_FirstChangedControlPoint` for deferred rebuild via `ControlPointsChanged(iKnot0)` → `ResizeGeometry()` → `CheckKnotInvariants`.
- Deterministic environment stand-ins: `m_CurrentSketchTimeSeconds` (default `0.0`, settable via `SetSketchTime()`), `m_DecayDeltaTime = 1/60`, and `m_ForceDeterministicBirthTimeForExport = True` (returns `0.0` birth time unless disabled).
- Double-sided `NS` rule: matching C#, only `FlatGeometryBrush` and `SprayBrush` call `SetDoubleSided(desc)`; `ThickGeometryBrush`, `TubeBrush`, `MidpointPlusLifetimeSprayBrush`, and `GeniusParticlesBrush` stay single-sided (`NS = 1`).

| Subclass | Manifest | Total | Key Geometry / Vertex Layout Details |
| --- | ---: | ---: | --- |
| `FlatGeometryBrush` | 6 | 6 | 4-vert / 2-tri ribbon knots, distance/stretch UV styles, optional `uv1` (`float3 Vector`) edge offset, short-tail trim, `SetDoubleSided`. |
| `ThickGeometryBrush` | 1 | 1 | 12-vert / 8-tri thick ribbon knots, `m_TextureEdgeChop`, distance/stretch UV styles, `uv0` (`float2 Unspecified`). |
| `TubeBrush` | 25 | 25 | Closed cross-sections (`m_PointsInClosedCircle`), soft/hard edges, end caps, optional radius in `uv0.z`, `LoftedProfile` + 5 shape modifiers (`DoubleSidedTaper`, `Sin`, `Comet`, `Taper`, `Petal`). |
| `SprayBrush` | 5 | 7 | Salted spray quads, atlas V selection, preview decay timers & `m_DecayedKnots` accounting, `SetDoubleSided`. |
| `MidpointPlusLifetimeSprayBrush` | 3 | 3 | Midpoint quads with `uv0` (`float2 XyIsUv`) and `uv1` (`float4 Vector`, birth time in `uv1.w`). |
| `GeniusParticlesBrush` | 7 | 7 | Particle quad geometry (rotation/alpha/atlas salts, `uv0` time/rotation, `uv1` origin position, normals-as-center, preview decay, single-particle fallback). No live simulation/animation. |

---

## 5. Offscreen WebGPU Rendering Subsystem (`render/`)

### 5.1 Camera (`render/camera.py`)

- Standard right-handed y-up look-at view matrix and perspective projection mapping view-space depth into WebGPU clip depth `[0, 1]`.
- Computes row-major `float64` matrices internally (`clip = M @ vec4`); the renderer transposes and casts to `float32` when packing column-major WGSL uniforms.
- `Camera.framing(bounds_min, bounds_max, ...)` fits all 8 AABB corners against the view frustum with configurable `direction`, `fov_deg`, `aspect`, and `margin`.

### 5.2 Shared WGSL Shader Contract (`render/shaders/_common.wgsl`, `render/shaders.py`)

Each shader file `<ShaderName>.wgsl` is a body providing `vs_main` and `fs_main`. `assemble_shader(name)` prepends `_common.wgsl` verbatim to form the full WGSL module.

#### Interleaved Vertex Buffer (`VIn`, stride = 104 bytes / 26 floats)

| Location | Field | WGSL Type | Format | Byte Offset | Notes |
| ---: | --- | --- | --- | ---: | --- |
| 0 | `pos` | `vec3f` | `float32x3` | 0 | Local/canvas-space position |
| 1 | `normal` | `vec3f` | `float32x3` | 12 | Zero-filled if absent |
| 2 | `tangent` | `vec4f` | `float32x4` | 24 | Zero-filled if absent |
| 3 | `color` | `vec4f` | `float32x4` | 40 | `Color32 / 255` (`0..1`), with optional `color_override` |
| 4 | `uv0` | `vec4f` | `float32x4` | 56 | Channels 0..3 zero-padded |
| 5 | `uv1` | `vec4f` | `float32x4` | 72 | Channels 0..3 zero-padded |
| 6 | `uv2` | `vec4f` | `float32x4` | 88 | Channels 0..3 zero-padded |

`@builtin(vertex_index)` is also available to every `vs_main` (used for clip start/end, wireframe barycentrics, and particle corners).

#### Bind Groups

- **Bind Group 0 — `Frame` uniform (`208` bytes, 16-byte aligned, vertex + fragment)**

  | Byte Offset | Field | Type | Size | Description |
  | ---: | --- | --- | ---: | --- |
  | 0 | `view_proj` | `mat4x4f` | 64 | Column-major view-projection matrix |
  | 64 | `model` | `mat4x4f` | 64 | Column-major canvas transform (`xf_CS`) |
  | 128 | `inv_model` | `mat4x4f` | 64 | Column-major inverse `model` |
  | 192 | `resolution` | `vec2f` | 8 | Target `(width, height)` in pixels |
  | 200 | `time` | `f32` | 4 | Seconds (`_Time.y`) |
  | 204 | `pad` | `f32` | 4 | Padding |

- **Bind Group 1 — `Material` uniform (`848` bytes = `53 × vec4f`, vertex + fragment)**
  - Contains `p_<PropertyName>` for the sorted union of every property declared across all shaders in `data/shaders.json`.
  - Host packing: `Float`/`Int`/`Range` → `(v, 0, 0, 0)`; `Color`/`Vector` → `(x, y, z, w)`; `2D` texture ST → `(scale.x, scale.y, offset.x, offset.y)`; missing properties → Unity shader default (or `0`).

- **Bind Group 2 — Fixed Texture Slate (9 bindings, fragment)**

  | Binding | Resource | WGSL Name | Missing Fallback |
  | ---: | --- | --- | --- |
  | 0 | `texture_2d<f32>` | `t_MainTex` (`_MainTex`) | 1×1 white `(255, 255, 255, 255)` |
  | 1 | `texture_2d<f32>` | `t_BumpMap` (`_BumpMap`) | 1×1 flat normal `(128, 128, 255, 255)` |
  | 2 | `texture_2d<f32>` | `t_Noise` (`_Noise`) | 1×1 white |
  | 3 | `texture_2d<f32>` | `t_SecondaryTex` (`_SecondaryTex`) | 1×1 white |
  | 4 | `texture_2d<f32>` | `t_AlphaMask` (`_AlphaMask`) | 1×1 white |
  | 5 | `texture_2d<f32>` | `t_SpecTex` (`_SpecTex`) | 1×1 white |
  | 6 | `texture_2d<f32>` | `t_DisplaceTex` (`_DisplaceTex`) | 1×1 white |
  | 7 | `sampler` | `s_linear` | Repeat, linear mag/min/mipmap |
  | 8 | `texture_2d<f32>` | `t_GlobalNoiseTexture` | 1×1 white |

  Textures are vertically flipped (`arr[::-1]`) on upload so `v=0` addresses the bottom row, matching Unity UV conventions.

#### Shared Helpers in `_common.wgsl`

- **Math & HLSL compatibility**: `saturate*`, `fmodf`, `hlsl_fmod` (truncating toward zero), `fracf`, `hlsl_smoothstep` (supports reversed edges), `remap`, `clamped_remap`, `xy_to_polar`.
- **Color space**: `srgb_to_linear*`, `linear_to_srgb`, NOTOOLKIT identity wrappers (`tb_vert_to_srgb`, `srgb_to_native`, `native_to_srgb`, `tb_vert_to_native`), plus `hue06_to_base_rgb`, `hue33_to_base_rgb`, `sl_to_rgb`, `sv_to_rgb`, `cl_to_rgb`, `cy_to_rgb`, `hsv_to_rgb`, `rgb_to_hsv`.
- **HDR / Clip / Dissolve / Time**: `bloom_color`, `encode_hdr`, `decode_hdr`, `get_time_override`, `dither8x8`, `clip_by_vertex_index`, `dissolve_dither`.
- **Transforms, Camera & Lighting**: `model_point`, `model_normal`, analytic `camera_basis_ws` / `camera_pos_ws` recovered from `frame.view_proj`, `ambient_sh`, `lambert_light`, `half_lambert_term`, `standard_specular_light` (single directional light `normalize(0.4, 0.6, -0.7)` + hemisphere ambient + Blinn-Phong specular), `tangent_basis_ws`, `apply_normal_map`.
- **Noise (`Noise.cginc` ports)**: `noise_random`, `noise_random2`, `snoise2d`, `snoise3d`, `noise_snoise3f` / `snoise3f`, `fbm1`–`fbm3`, `curl_x` / `curl_y` / `curl_z`.
- **Particles (`Particles.cginc` ports)**: `rotated_quad_corner`, `orient_particle`, `orient_particle_ws`, `particle_size_adjust`, `get_particle_half_size`, `spread_progress`, `spread_particle`.

#### Shader Registry & Resolution

`resolve_shader_name()` accepts a WGSL stem or Unity shader name (mapped through `data/shaders.json` paths) and falls back to `Fallback`. `src/openbrush/render/shaders/registry.json` tracks **74 ported WGSL bodies** (12 shared base + 61 brush shaders + `Fallback`), covering **73 / 74** extracted Unity shaders. The **1 unportable shader** that resolves to `Fallback.wgsl` is:

- `Brush/Special/Intersection` (Unity GPU-picking shader using `#pragma geometry geom` and `SV_PrimitiveID`, unsupported in WebGPU/WGSL)

### 5.3 Offscreen Renderer (`render/renderer.py`)

- **`Renderer`** is a context manager rendering to `rgba8unorm` color + `depth32float` depth targets.
- **Adapter selection**: `request_adapter_sync()` honors `WGPU_ADAPTER` (`cpu`/`software`/`fallback`/`llvmpipe`/`lavapipe` forces fallback adapter).
- **Blend mode resolution, multi-pass & sorting**:
  - Maps `0`/`"opaque"`, `1`/`"alpha"`, `2`/`"additive"`, `3`/`"multiply"`, plus `"additive_min"` (`color: One+One Add`, `alpha: One+One Min`), with `SHADER_BLEND_OVERRIDES` matching Unity shader source where descriptors disagree (`BubbleWand`, `WaveformTube`, `Drafting`, `Slice`, `Electricity`) and shader-name hints for `*Additive*`/`*Bloom*`/`*Multiplicative*`.
  - Sorts opaque draws first (depth write enabled), followed by blended draws in input order (depth test on, depth write off).
  - Supports multi-pass shaders via `SHADER_PASSES` / `passes_for_shader()` (`Toon`: colour + inflated black outline; `TubeToonInverted`: black front fill + inflated coloured edge; `Electricity`: all 3 curl-noise passes) and per-shader `cull_mode` via `SHADER_CULL_MODES` (15 single-sided `Cull Back` shaders).
- **Cross-driver resource lifecycle & readback**:
  - Caches compiled shader modules, `(shader_body, blend_mode, cull_mode, vertex_entry, fragment_entry)` pipelines, uploaded GPU textures, and texture bind groups.
  - Reuses per-draw-slot GPU buffers and bind groups (`_get_draw_slot`), growing buffers only when capacity is exceeded; freshly created resources / destroyed buffers caused intermittent blank/partial frames on Mesa V3D.
  - Tracks newly created pipelines in `_warmup_pending` and performs a 2-frame warmup pass before the returned render (Mesa 24.x V3D workaround).
  - Sets an explicit viewport, calls `device.queue.on_submitted_work_done_sync()` before staging readback, and strips WebGPU's 256-byte `bytes_per_row` alignment padding in `read_back()`.

---

## 6. Setup, Tooling, Examples & Verification

### Installation & Testing

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e . wgpu==0.33.0 numpy pillow pytest
python -m pytest -q
```

Rendering requires a working Vulkan/GL (or Metal) adapter selected automatically by `wgpu`; adapter-dependent tests skip cleanly if no adapter is available (verified on Vulkan llvmpipe / Mesa 25.2 and Raspberry Pi V3D 4.2 / Mesa 24.2).

### Common CLI Commands

```bash
python examples/draw_circle.py                                        # Ink circle → examples/output/draw_circle.obj
python examples/dump_brushes.py --all                                 # generate meshes for all implemented brushes
python examples/render_strokes.py                                     # render curated brushes → PNGs
python examples/render_shader_samples.py                              # one PNG + stats JSON per ported shader
python tools/validate_shaders.py                                      # naga + pipeline validation for all WGSL shaders
python tools/extract_assets.py --source ../open-brush-stroke-gen-only # refresh data/
```

- **Optional Cython build (`setup.py`)**:
  - `python3 setup.py build_ext --inplace -j 4` (or `pip install -e ".[cython]"`) compiles the 4 core modules (`math3d`, `rng`, `convex_hull`, `geometry_pool`), C-level acceleration kernels (`_cy_accel.pyx`: Quickhull, attribute packers, `BaseBrushScript`/`QuadStrip*`, and `TubeBrush` inner loops), and 15 hot brush modules using `-ffp-contract=off` (strict IEEE-754 rounding matching pure Python bit-for-bit).
  - Pure-Python installs need neither Cython nor a C compiler; set `OPENBRUSH_PURE_PYTHON=1` to skip compilation in `setup.py`.
- **Tools (`tools/`)**:
  - `extract_assets.py` — regenerates `data/` from a Unity project checkout (`--source`, `--out`, `OPENBRUSH_SOURCE`).
  - `validate_shaders.py` — compiles every WGSL body (and all multi-pass pipelines) with `_common.wgsl` on the active `wgpu` adapter (`74/74 PASS` recorded on Apple M2 Max Metal).
- **Examples (`examples/`)**:
  - `draw_circle.py` — port of `MinimalExample.DrawCircle` (32-segment blue circle, radius 1.5, default Ink brush: 360 verts / 120 tris → `examples/output/draw_circle.obj`).
  - `dump_brushes.py` — generates circle and wavy 3D paths for representative brushes (or `--all` for all 100 stroke-generating manifest descriptors).
  - `render_strokes.py` — renders curated brushes (or `--all` 100-brush sweep) to PNGs.
  - `render_shader_samples.py` — renders one PNG + stats JSON per ported shader in `examples/output/shaders/`, with deterministic `RENDER_TIME_OVERRIDES`, `CAMERA_MARGIN_OVERRIDES`, synthetic Ink-circle rendering for catalog-less shaders (`AdditiveScrolling`, `IntersectionDownsample`), and documented `FLAT_COLOUR_REASONS` / coverage exceptions.
- **Test suite (`tests/`, 12 modules, 215 tests total)**:
  - Core unit tests: `test_math.py`, `test_rng.py`, `test_catalog.py`, `test_geometry_pool.py`, `test_port_status.py`.
  - Brush & regression tests: `test_quad_strip.py`, `test_geometry_brush_base.py`, `test_geometry_brushes.py`, `test_new_brushes_and_fixes.py`, `test_draw_circle.py` (verifies SHA-256 mesh checksum `c4a50bd2a2f10892da694edad4e1a19f1067a006e0fb4b8d1fb400963795d99d`).
  - Performance invariants: `test_performance_invariants.py` (skipped-quad UV/tangent passes vs a forced full recompute for every QuadStrip brush, Python vs NumPy hull paths, `MasterBrush` template isolation).
  - Renderer tests: `test_render.py` (includes multi-pass/cull/blend contract tests, 101×73 row-padding readback test, and adapter-dependent smoke tests).

---

## 7. Architectural Boundaries, Trade-offs & Extending the Codebase

### Deliberate Omissions & Constraints

- **Unportable geometry shader**: `Brush/Special/Intersection` uses Unity's `#pragma geometry geom` + `SV_PrimitiveID` for GPU collision picking, which WebGPU/WGSL does not support; it resolves to `Fallback.wgsl`.
- **Desktop/main, non-audio, NOTOOLKIT shader variants**: `AUDIO_REACTIVE`, `ODS`, `SELECTION_ON` / `HIGHLIGHT_ON`, mobile LOD variants, and `HDR_EMULATED`/`HDR_SIMPLE` branches are omitted with deterministic defaults.
- **Arbitrary `ColorMask` directives**: WebGPU pipeline blend states emulate `BlendOp Add, Min` via `additive_min`, while arbitrary per-channel `ColorMask` overrides are not modeled.
- **Arithmetic precision**: Python uses `float64` intermediates packed to `float32`/`uint8` in `MeshData`; deterministic within this port, not guaranteed bit-identical to C# `float32` builds.
- **Unported features**: No Unity scene graph, stroke batching, undo/copy plumbing, or live particle simulation/animation. `BlocksBrushScript`, `EnvironmentBrushScript`, `PbrBrushScript`, and `SvgBrushScript` are layout-only container scripts by design.
- **Data packaging**: `data/` is resolved relative to the repo root (or `OPENBRUSH_DATA_DIR`) and is not bundled into wheels unless packaged separately.

### Extending the Codebase

#### Adding a new brush `prefab_class`

1. Implement the brush class under `src/openbrush/brushes/` inheriting from `BaseBrushScript`, `QuadStripBrush`, or `GeometryBrush`.
2. Register the class name in `BRUSH_CLASSES` in `src/openbrush/brushes/__init__.py` and remove it from `STUB_BRUSHES` in `src/openbrush/brushes/stubs.py`.
3. Add deterministic geometry, layout, and invariant tests under `tests/`.
4. Update coverage notes in `docs/PORT_STATUS.md`.

#### Porting a new WGSL shader

1. Add `src/openbrush/render/shaders/<ShaderName>.wgsl` implementing `vs_main` and `fs_main` against the fixed contract in `_common.wgsl` (do not reorder existing uniform struct fields or bind group slots).
2. Add an entry to `src/openbrush/render/shaders/registry.json`.
3. Validate compilation and pipeline creation: `python tools/validate_shaders.py <ShaderName>`.
4. Generate a sample render and stats JSON: `python examples/render_shader_samples.py <ShaderName>`.
5. Record port notes, deterministic defaults, and any multi-pass/blend caveats in `docs/PORT_STATUS.md`.

### Workflow Note

- **Do not commit without explicit instruction.**
