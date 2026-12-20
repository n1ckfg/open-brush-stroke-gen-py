# Open Brush Stroke Generator — Python Port Status (Phase 1a + 1b + 2 + 3 + 4)

This repository is a cross-platform Python port of the deterministic stroke
geometry portion of the Unity Open Brush C# codebase. The C# repository
(`../open-brush-stroke-gen-only`, override via `OPENBRUSH_SOURCE`) is treated
as a read-only behavioral specification. Phase 1a ported the core
math/RNG/geometry pipeline and the QuadStrip brush family. Phase 1b ported the
core GeometryBrush family (Flat, Thick, Tube, Spray, MidpointPlusLifetimeSpray,
and GeniusParticles). Phase 2 added an offscreen wgpu renderer, the shared WGSL
shader contract (`_common.wgsl`), desktop-branch ports of the 12 shared base
Unity shaders plus a generic fallback shader, a shader validation CLI, example
PNG renders, and adapter-dependent smoke tests. Phase 3 ported 57 brush
shaders. Phase 4 completes all remaining catalog brush classes (108 / 108
manifest descriptors, 121 / 121 total, 0 stubs), adds
`Stroke.SetParentKeepWorldPosition` and
`GeniusParticlesBrush.unpack_particle_quads`, ports the 4 remaining portable
WGSL shaders (73 / 74 Unity shaders, 74 WGSL bodies incl. `Fallback`), and
fixes renderer/shader fidelity limitations (multi-pass pipelines, per-shader
`cull_mode`, `additive_min` blending, descriptor blend overrides, and
bottom-left dissolve dither origin).

- Python: 3.12 (`python3`), NumPy, Pillow, wgpu, pytest.
- Determinism: formulas and operation order follow the C# source, evaluated in
  Python float64 and packed to `float32` (`uint8` for colors) only when copying
  into `MeshData`, matching Unity's `Mesh` data types. Outputs are bit-identical
  across repeated runs of this implementation; they are not bit-identical to
  C# float32 intermediate arithmetic.

## C# file → Python module map

| C# source (Unity repo) | Python module | Status / notes |
| --- | --- | --- |
| `Assets/Scripts/Util/StatelessRng.cs` | `src/openbrush/rng.py` | Ported: lowbias32, float32 `In01`/`InRange`/`InIntRange`, circle/sphere/rotation, exact salts and quirks. |
| `Assets/Scripts/Util/TrTransform.cs` | `src/openbrush/math3d.py` | Ported: `TrTransform` (`*`, `Inverse`, `InvMul`, `MultiplyPoint`/`Vector`/`Bivector`/`Normal`, `TransformBy`, `Lerp`, `Approximately`). |
| `Assets/Scripts/Util/QuaternionExtensions.cs` | `src/openbrush/math3d.py` | Ported: `Quat` (`Log`, `Exp` including the original `vLen < 1e-4` quirk, `AngleAxis`, `FromRotationMatrix`, `LookRotation`, `Slerp`, `FromToRotation`, `Angle`). |
| `Assets/Scripts/Util/MathUtils.cs` | `src/openbrush/math3d.py` | Relevant helpers ported: `DecomposeMatrix4x4`, lerps, `inverse_lerp` (zero-division guarded), color helpers. Other unrelated math utilities omitted. |
| `Assets/Scripts/Util/Coords.cs` | `src/openbrush/math3d.py` (`Mat4`) | Matrix conventions / `Mat4.TRS` and helpers; no coordinate-space globals. |
| `Assets/Scripts/HSLColor.cs` | `src/openbrush/math3d.py` | Ported `HSLColor` (HSL↔Color/Color32, `HueDegrees`, `Hue01`, `FromHSV`/`ToHSV`). |
| `Assets/Scripts/Brushes/GeometryPool.cs` | `src/openbrush/geometry_pool.py` | Ported core: `Semantic`, `TexcoordInfo`, `VertexLayout`, `TexcoordData`, `GeometryPool` (`Layout`, `NumVerts`, `NumTriIndices`, `Reset`, `ShiftForward`, `Append`, `ApplyTransform`, `CopyToMesh`-style `to_mesh_data`, `CopyRangeToMesh`), plus `MeshData` with NumPy arrays and bounds. File-backed residency/FBX/vertex-id export omitted. |
| `Assets/Scripts/Brushes/BrushDescriptor.cs` | `src/openbrush/catalog.py` | `BrushDescriptor` view over extracted JSON with Unity field names and Pythonic aliases, including prefab-script tuning fields. |
| `Assets/Scripts/BrushCatalog.cs` | `src/openbrush/catalog.py`, `tools/extract_assets.py` | Catalog extraction + `BrushCatalog` facade (GUID/name lookup, manifest/GUI/all lists). |
| `Assets/Scripts/TiltBrushManifest.cs` | `tools/extract_assets.py` | Parses `Manifest.asset` and `Manifest_Experimental.asset`, resolving asset GUIDs via `.meta` files, plus `m_Supersedes` hidden compatibility descriptors. |
| `Assets/Scripts/ControlPoint.cs`, `StrokeData.cs`, `Stroke.cs` | `src/openbrush/stroke.py` | Ported `ControlPoint`, `StrokeData`, `Stroke` lifecycle (`Recreate`, `Uncreate`, `SetParent`, `SetParentKeepWorldPosition`, `LeftTransformControlPoints`, `m_ControlPointsToDrop`). |
| `Assets/Scripts/PointerScript.cs` | `src/openbrush/canvas.py` | Ported replay subset: `GetTransformForLine`, `BeginLineFromMemory`, `UpdateLineFromStroke`, `ApplyChangesToVisuals`, `FinalizeSolitaryBrush`, `RecreateLineFromMemory`, deterministic replay clock wiring. |
| `Assets/Scripts/CanvasScript.cs` | `src/openbrush/canvas.py` | Minimal `Canvas` stand-in holding a `pose` TrTransform; no scene graph/rendering. |
| `Assets/Scripts/Brushes/BaseBrushScript.cs` | `src/openbrush/brushes/base.py` | Ported: `Create`, `InitBrush`, `UpdatePosition_LS`, `PressuredSize`, `PressuredRandomSize`, `PressuredOpacity`, `GetSpawnInterval`, `ComputeSurfaceFrameNew`, `ComputeST` (including explicit index offsets), `ComputeS`, `ComputeTangentSpaceForQuads`, `MirrorQuadFace`, `MirrorTangents`, `HashFloat01`, `FinalizeSolitaryBrush`. |
| `Assets/Scripts/Brushes/MasterBrush.cs` | `src/openbrush/brushes/master_brush.py` | Ported vertex buffer defaults/layout selection and reset used by QuadStrip brushes (6000 verts / 1000 quads). |
| `Assets/Scripts/Brushes/QuadStripBrush.cs` | `src/openbrush/brushes/quad_strip.py` | Ported core ribbon state machine: spawn intervals, simple/leading quads, sharp-bend handling, `FuseQuads`, pressure smoothing, break/finalize, backfaces and hue shift, UV hook. |
| `Assets/Scripts/Brushes/QuadStripBrushDistanceUV.cs` | `src/openbrush/brushes/quad_strip_variants.py` | Ported distance-based UV mode, fade distance, reverse-opacity pass, lazy tangent/UV requests. |
| `Assets/Scripts/Brushes/QuadStripBrushStretchUV.cs` | `src/openbrush/brushes/quad_strip_variants.py` | Ported stretch/atlas UV mode, pending UV union/flush, quad lengths, optional `UVW.z` width, mirroring. |
| `Assets/Scripts/Brushes/QuadStripUnitizedUVBrush.cs` | `src/openbrush/brushes/quad_strip_variants.py` | Ported unitized per-quad UVs + tangents + backface mirror. |
| `Assets/Scripts/Brushes/GeometryBrush.cs` | `src/openbrush/brushes/geometry_brush.py` | Ported knot-based deferred geometry builder: value-copy `Knot` semantics, position/pressure smoothing (`.25/.5/.25` kernel + M11 pressure window), `m_FirstChangedControlPoint` deferred rebuild, `RemoveInitialKnots`, double-sided setter pairing (`NS`), `ResizeGeometry`, runtime-checked `CheckKnotInvariants`, `FinalizeSolitaryBrush`, timestamps and settable deterministic clock. |
| `Assets/Scripts/Brushes/FlatGeometryBrush.cs` | `src/openbrush/brushes/flat.py` | Ported flat ribbon: distance/stretch UV styles, atlas selection, `bOffsetInTexcoord1`, M11 compatibility, short-tail trim after break, double-sided backs. |
| `Assets/Scripts/Brushes/ThickGeometryBrush.cs` | `src/openbrush/brushes/thick.py` | Ported thick tube-ribbon: 12-vertex/8-triangle knots, custom UV layout with `m_TextureEdgeChop`, distance/stretch UV styles. |
| `Assets/Scripts/Brushes/TubeBrush.cs` | `src/openbrush/brushes/tube.py` | Ported cross-sections, soft/hard edges, end caps, `LoftedProfile` and shape modifiers (`DoubleSidedTaper`, `Sin`, `Comet`, `Taper`, `Petal`), uv0 radius-in-Z layout, preview reset clearing displacements. |
| `Assets/Scripts/Brushes/SprayBrush.cs` | `src/openbrush/brushes/spray.py` | Ported spray quads, atlas V selection, spawn interval, salts, preview decay timers and `m_DecayedKnots` accounting, preview reset. |
| `Assets/Scripts/Brushes/MidpointPlusLifetimeSprayBrush.cs` | `src/openbrush/brushes/midpoint_spray.py` | Ported midpoint quads, uv0/uv1 layout with lifetime creation time in `uv1.w`, deterministic birth-time switch. |
| `Assets/Scripts/Brushes/GeniusParticlesBrush.cs` | `src/openbrush/brushes/particles.py` | Ported geometry side: particle quads, rotation/alpha/atlas salts, uv0 time/rotation, uv1 position, normals-as-position, preview decay, single-particle fallback finalize, plus `ParticleQuadData` and `unpack_particle_quads()` vertex-data unpack helper. |
| `Assets/Scripts/Brushes/HullBrush.cs`, `ConcaveHullBrush.cs` | `src/openbrush/brushes/hull.py`, `src/openbrush/convex_hull.py` | Ported with zero-dependency deterministic 3D Quickhull (`convex_hull_3d`), all `KnotConversion` modes, faceted/smooth angle-weighted normals, interior tracking, and simplify modes. |
| `Assets/Scripts/Brushes/SliceBrush.cs` | `src/openbrush/brushes/slice.py` | Ported parallel-transport quad slice brush with length-in-meters `uv0.z`. |
| `Assets/Scripts/Brushes/SquareBrush.cs`, `Square3DPrintBrush.cs`, `PrintableBrush.cs` | `src/openbrush/brushes/square.py` | Ported rectangular, beveled 3D-print (all 6 start/end/flip cases), and envelope-tapered printable brushes. |
| `Assets/Scripts/Brushes/TetraBrush.cs`, `BubbleWandBrush.cs` | `src/openbrush/brushes/tetra.py` | Ported non-manifest C# brush classes; `BubbleWandBrush` captures `_Radius`, `_BubbleCenter`, `_ReleaseTime` deterministically using `m_CurrentSketchTimeSeconds`. |
| `Assets/Scripts/Brushes/{Blocks,Environment,Pbr,Svg}BrushScript.cs` | `src/openbrush/brushes/layout_only.py` | Ported faithfully as layout-only container scripts (`LayoutOnlyBrushScript`) returning exact `VertexLayout` and empty `MeshData`. |
| `src/openbrush/brushes/stubs.py` | `src/openbrush/brushes/stubs.py` | Retains `StubBrush` fail-loud base class for backwards compatibility; `STUB_BRUSHES` is empty (`{}`). |
| `Assets/Scenes/MinimalExample.cs` (`DrawCircle`) | `examples/draw_circle.py` | Ported example: 32-segment circle, radius 1.5, blue, Ink default; prints stats/layout; writes OBJ; `--brush`, `--out`. |
| — | `examples/dump_brushes.py` | Phase 1b example: curated default manifest brush GUIDs (one per implemented prefab class plus Comet) run on circle and wavy varying-pressure paths with verts/tris/bounds/layout; `--all` runs every implemented manifest descriptor (90) and reports failures. |
| `Assets/Scripts/ExportUtils.cs` (OBJ subset) | `src/openbrush/export.py` | Minimal Wavefront OBJ writer (`v`/`vn`/`vt`/`f`) from `MeshData`; no material/MTL export. |
| `Assets/Resources/Brushes/Shared/Shaders/*.shader` (12 base shaders) + `Assets/Shaders/Include/*.cginc` | `src/openbrush/render/shaders/` | Ported desktop/main branches: `Unlit`, `Additive`, `Multiplicative`, `Bloom`, `DiffuseSingleSided`, `DiffuseDoubleSided`, `DiffuseNoTextureDoubleSided`, `DiffuseOpaqueSingleSided`, `DiffuseOpaqueDoubleSided`, `StandardSingleSided`, `StandardDoubleSided`, `StandardWireframe`, plus generic `Fallback` and shared `_common.wgsl` contract/helpers. |
| — (camera/renderer host) | `src/openbrush/render/camera.py`, `renderer.py`, `shaders.py` | Right-handed y-up look-at `Camera` with WebGPU `[0,1]` depth; offscreen wgpu `Renderer` (`Renderer(width=1280, height=720, background=(0,0,0,1))`), fixed bind groups (Frame 208 B, Material 53×vec4 = 848 B, 7 textures + sampler + global noise), 26-float/104 B interleaved vertex stream, Depth32Float target, RGBA8Unorm output, 256-byte-padded readback, opaque/alpha/additive/multiply blends, fallback texture upload with vertical flip. |
| — (tooling/examples/tests) | `tools/validate_shaders.py`, `examples/render_strokes.py`, `tests/test_render.py` | WGSL module+pipeline validation CLI (`PASS`/`FAIL` per shader, exit 1 on failure); PNG render example (curated circle/brushes + `--all` sweep with fallback); adapter-dependent renderer smoke tests. |

Asset extraction lives in `tools/extract_assets.py` and emits:

- `data/catalog.json` — 121 descriptors total, including prefab-script tuning
  fields (`m_M11Compatibility`, `m_RenderBackfaces`, `m_TubeStoreRadiusInTexcoord0Z`,
  `m_CapAspect`, `m_PointsInClosedCircle`, `m_EndCaps`, `m_HardEdges`, `m_uvStyle`,
  `m_ShapeModifier`, `m_TaperScalar`, `m_PetalDisplacementAmt`,
  `m_PetalDisplacementExp`, `m_BreakAngleMultiplier`, `m_bOffsetInTexcoord1`,
  `m_TextureEdgeChop`, `m_StoreWidthInTexcoord0Z`) needed by the Phase 1b
  geometry brushes.
- `data/materials.json` — 130 materials, parsed `m_TexEnvs`, floats, colors,
  keywords, custom render queue, and reference texture map.
- `data/shaders.json` — 74 unique shader names → source path, declared
  properties (type/default/name), texture property order.
- `data/textures/*.png` — 86 textures referenced by extracted materials
  (85 PNG copied, 1 JPG converted); 13 referenced texture GUIDs have no source
  asset and are listed in `data/extraction_report.json`.
- `data/extraction_report.json` — counts and unresolved references.

## Asset/catalog coverage

The two Unity manifests contain 117 declarations resolving to 112 unique
descriptor GUIDs; 108 of those have an existing `.asset` descriptor with a
`.meta` file (the 4 missing ones are listed in `extraction_report.json`).
`m_Supersedes` traversal adds 13 hidden compatibility descriptors not present
in the manifests, for **121 total catalog entries** (108 manifest descriptors
including 11 compat-only hidden ones + 13 superseded hidden additions; 96
non-hidden GUI entries). Superseded descriptors (including `TaperedMarker_Flat`
already in the manifest) are marked hidden, mirroring `BrushCatalog.Init`.

All 121 descriptors resolve a `prefab_class` (`unresolved_prefab_class: []`).
Three descriptors reference material GUIDs with no `.mat`/`.meta` in the source
tree (`PbrTemplate`, `PbrTransparentTemplate`, `SvgTemplate`); these are left
unresolved and reported in `extraction_report.json`.

## Brush coverage by `prefab_class`

Counts are for the 108 manifest descriptors, with total catalog entries
(including superseded hidden compatibility entries) in parentheses.

| `prefab_class` | Manifest | Total | Status |
| --- | ---: | ---: | --- |
| `QuadStripBrushStretchUV` | 22 | 28 | **Ported** (`QuadStripBrushStretchUV`); includes Ink, OilPaint, DoubleFlat, Hypercolor, SingleSided. |
| `QuadStripBrushDistanceUV` | 20 | 25 | **Ported** (`QuadStripBrushDistanceUV`); includes Marker, Flat, Highlighter, ThickPaint, WigglyGraphite. |
| `QuadStripUnitizedUVBrush` | 1 | 1 | **Ported** (`QuadStripUnitizedUVBrush`); Wireframe. |
| `QuadStripBrush` | 0 | 0 | **Ported** base class (`QuadStripBrush`), no manifest prefab uses it directly. |
| `TubeBrush` | 25 | 25 | **Ported** (`TubeBrush`); includes NeonPulse, Comet, Petal, Spikes, Lofted, Rain, Muscle, TaperedWire. |
| `FlatGeometryBrush` | 6 | 6 | **Ported** (`FlatGeometryBrush`); DoubleTaperedMarker/Flat, Electricity, TaperedMarker_Flat, DuctTapeGeometry, InkGeometry. |
| `ThickGeometryBrush` | 1 | 1 | **Ported** (`ThickGeometryBrush`); ThickGeometry. |
| `SprayBrush` | 5 | 7 | **Ported** (`SprayBrush`); Splatter, CoarseBristles, DotMarker, Leaves2, Leaves. |
| `MidpointPlusLifetimeSprayBrush` | 3 | 3 | **Ported** (`MidpointPlusLifetimeSprayBrush`); HyperGrid, WaveformParticles, DanceFloor. |
| `GeniusParticlesBrush` | 7 | 7 | **Ported** (`GeniusParticlesBrush` geometry); Embers, Smoke, Snow, Stars, Bubbles, Dots, Rising Bubbles. |
| `HullBrush` | 6 | 6 | **Ported** (`HullBrush`); ShinyHull, MatteHull, UnlitHull, DiamondHull, SmoothHull, PassthroughHull. |
| `BlocksBrushScript` | 3 | 3 | **Ported** layout-only (`BlocksBrushScript`); BlocksGem, BlocksGlass, BlocksBasic. |
| `EnvironmentBrushScript` | 2 | 2 | **Ported** layout-only (`EnvironmentBrushScript`); EnvironmentDiffuse, EnvironmentDiffuseLightMap. |
| `PbrBrushScript` | 2 | 2 | **Ported** layout-only (`PbrBrushScript`); PbrTemplate, PbrTransparentTemplate. |
| `ConcaveHullBrush` | 1 | 1 | **Ported** (`ConcaveHullBrush`); ConcaveHull. |
| `SliceBrush` | 1 | 1 | **Ported** (`SliceBrush`); Slice. |
| `Square3DPrintBrush` | 1 | 1 | **Ported** (`Square3DPrintBrush`); 3D Printing Brush. |
| `SquareBrush` | 1 | 1 | **Ported** (`SquareBrush`); SquarePaper. |
| `SvgBrushScript` | 1 | 1 | **Ported** layout-only (`SvgBrushScript`); SvgTemplate. |
| **Total** | **108** | **121** | **108 / 108 manifest (100%), 121 / 121 total (100%); 0 stubs (100 stroke-generating + 8 layout-only manifest).** |

Coverage summary by family:

- **100 stroke-generating manifest descriptors**: 57 GeometryBrush-family
  descriptors (25 TubeBrush + 7 GeniusParticlesBrush + 6 FlatGeometryBrush +
  6 HullBrush + 5 SprayBrush + 3 MidpointPlusLifetimeSprayBrush +
  1 ThickGeometryBrush + 1 ConcaveHullBrush + 1 SliceBrush + 1 SquareBrush +
  1 Square3DPrintBrush) plus 43 quad-strip manifest entries
  (22 `QuadStripBrushStretchUV` + 20 `QuadStripBrushDistanceUV` +
  1 `QuadStripUnitizedUVBrush`). Non-manifest C# classes `PrintableBrush`,
  `TetraBrush`, and `BubbleWandBrush` are also ported.
- **8 layout-only container manifest descriptors**: 3 `BlocksBrushScript`,
  2 `EnvironmentBrushScript`, 2 `PbrBrushScript`, 1 `SvgBrushScript`. These
  exist in Unity solely to declare a `VertexLayout` and return empty `MeshData`.
- **0 remaining stubs**: `STUB_BRUSHES` is empty; `StubBrush` is retained as
  a fail-loud base class for backwards compatibility.

### Manifest brushes now generating geometry (90)

- **TubeBrush (25)**: NeonPulse, LightWire, ChromaticWave, Petal, Icing, Toon,
  Wire, Spikes, Lofted, Disco, Comet, MylarTube, Rain, Sparks, TaperedWire,
  Muscle, Guts, TubeToonInverted, FacetedTube, BubbleWand, WaveformTube,
  TubeAdditive, KeijiroTube, Lofted (Hue Shift), Wire (Lit).
- **FlatGeometryBrush (6)**: DoubleTaperedMarker, DoubleTaperedFlat,
  Electricity, TaperedMarker_Flat, DuctTapeGeometry, InkGeometry.
- **ThickGeometryBrush (1)**: ThickGeometry.
- **SprayBrush (5)**: Splatter, CoarseBristles, DotMarker, Leaves2, Leaves.
- **MidpointPlusLifetimeSprayBrush (3)**: HyperGrid, WaveformParticles,
  DanceFloor.
- **GeniusParticlesBrush (7)**: Embers, Smoke, Snow, Stars, Bubbles, Dots,
  Rising Bubbles.
- **QuadStripBrushStretchUV (22)**: OilPaint, Ink, WetPaint, TaperedMarker,
  TaperedFlat, SoftHighlighter, Light, Fire, VelvetInk, Waveform, Hypercolor,
  CelVinyl, Gouache, DryBrush, Fire2, Drafting, SingleSided, DoubleFlat,
  Feather, TaperedHueShift, WaveformFFT, Taffy.
- **QuadStripBrushDistanceUV (20)**: ThickPaint, Marker, Highlighter, Flat,
  Rainbow, DuctTape, Paper, WigglyGraphite, Streamers, LeakyPen, Wind, Plasma,
  Lacewing, Marbled Rainbow, Charcoal, Fairy, Space, Digital, Race,
  FlatDeprecated.
- **QuadStripUnitizedUVBrush (1)**: Wireframe.

### Remaining stubs (0 manifest descriptors)

All 108 manifest descriptors (and all 121 total catalog entries) are ported:

- **Newly ported stroke-generating (10 manifest)**: `HullBrush` (6: ShinyHull,
  MatteHull, UnlitHull, DiamondHull, SmoothHull, PassthroughHull),
  `ConcaveHullBrush` (1: ConcaveHull), `SliceBrush` (1: Slice), `SquareBrush`
  (1: SquarePaper), `Square3DPrintBrush` (1: 3D Printing Brush).
- **Ported layout-only container scripts (8 manifest)**: `BlocksBrushScript`
  (3: BlocksGem, BlocksGlass, BlocksBasic), `EnvironmentBrushScript` (2:
  EnvironmentDiffuse, EnvironmentDiffuseLightMap), `PbrBrushScript` (2:
  PbrTemplate, PbrTransparentTemplate), `SvgBrushScript` (1: SvgTemplate).
- **Ported non-manifest C# classes (3)**: `PrintableBrush`, `TetraBrush`,
  `BubbleWandBrush`.

## Verification

- `examples/draw_circle.py` (Ink regression preserved from Phase 1a):
  - 360 vertices, 120 triangles.
  - Bounds min `(-1.956986, -1.956986, 0)`, max `(1.9975923, 1.956983, 0)`.
  - Layout: `POSITION, NORMAL(Unspecified), COLOR(RGBA8), TANGENT(float4), TEXCOORD0(2:XyIsUv)`.
  - Recorded regression checksum (SHA-256 over float32/uint8 arrays + layout,
    see `tests/helpers.py::mesh_checksum`):
    `c4a50bd2a2f10892da694edad4e1a19f1067a006e0fb4b8d1fb400963795d99d`.
- Phase 1b sweep: all 47 GeometryBrush-family manifest descriptors validated on
  circle and wavy paths (non-empty meshes, finite arrays, valid indices/bounds,
  UV channels matching `GetVertexLayout`, double-sided pairing matching actual
  `NS`/`m_bDoubleSided`, knot invariants, spawn-interval/pressure-size sanity,
  bit-identical deterministic recreation).
- `examples/dump_brushes.py` default run generates 10 representative brushes
  (2 paths each); `examples/dump_brushes.py --all` generates 180 meshes across
  90 implemented manifest descriptors with 0 failures.
- Phase 2 shader validation (`/root/venv/bin/python tools/validate_shaders.py`):
  all **13/13 PASS** on Vulkan llvmpipe — the 12 shared base shaders
  (`Unlit`, `Additive`, `Multiplicative`, `Bloom`, `DiffuseSingleSided`,
  `DiffuseDoubleSided`, `DiffuseNoTextureDoubleSided`,
  `DiffuseOpaqueSingleSided`, `DiffuseOpaqueDoubleSided`,
  `StandardSingleSided`, `StandardDoubleSided`, `StandardWireframe`) and
  `Fallback`.
- Phase 2 example renders
  (`/root/venv/bin/python examples/render_strokes.py`, 640x480 PNGs in
  `examples/output/`):
  - `render_Ink.png`: Ink circle, StandardDoubleSided (alpha), 360 verts /
    120 tris, 26 unique RGBA colours, 0.145 non-black coverage.
  - `render_Flat.png`: Flat distance-UV ribbon, DiffuseOpaqueDoubleSided,
    372 verts / 124 tris, 2 unique colours, 0.273 coverage.
  - `render_DoubleTaperedFlat.png`: FlatGeometryBrush, no-texture diffuse
    double-sided, 128 verts / 124 tris, 2 unique colours, 0.144 coverage.
  - `render_ThickGeometry.png`: Thick ribbon, StandardSingleSided, 192 verts /
    248 tris, 135 unique colours, 0.266 coverage.
  - `render_Comet.png`: Tube/comet modifier with generic Fallback shader,
    304 verts / 512 tris, 3368 unique colours, 0.162 coverage.
  - `render_Splatter.png`: Spray quads, DiffuseDoubleSided, 224 verts /
    112 tris, 2 unique colours, 0.121 coverage.
  - `render_Embers.png`: Particles geometry with generic Fallback shader,
    512 verts / 256 tris, 42 unique colours, 0.035 coverage.
  - `--all` sweep (90 implemented manifest descriptors at 128x128) rendered
    90 PNGs with 0 failures and 0 blank renders.
- Phase 2 tests: `/root/venv/bin/python -m pytest -q` → **112 passed**
  (101 Phase 1 tests preserved + 11 renderer/shader/camera tests, including
  adapter-dependent Ink non-blank/determinism/empty-list/validation smoke
  tests and a 101x73 readback row-padding test).
- Run examples:
  - `/root/venv/bin/python examples/draw_circle.py [--brush <guid|asset guid|name>] [--out <path>]`
  - `/root/venv/bin/python examples/dump_brushes.py [--all]`
  - `/root/venv/bin/python examples/render_strokes.py [--all] [--width W --height H]`
  - `/root/venv/bin/python tools/validate_shaders.py [shader names...]`

## Phase 3 — WGSL brush-shader ports (batch 1)

Seven additional Unity brush shaders were ported desktop/main-branch-only as
WGSL bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). Shared
helpers come from `_common.wgsl` (no new common helper was required);
`src/openbrush/render/shaders/registry.json` records all 20 currently ported
bodies (13 base/fallback + these 7).

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Special/SoftHighlighter` | `SoftHighlighter.wgsl` | PASS | OK: 129 unique colours, 0.1797 non-black (SoftHighlighter) | 2 (SoftHighlighter, Feather) |
| `Brush/Special/Wireframe` | `Wireframe.wgsl` | PASS | OK (legitimately flat): 2 unique colours, 0.0434 non-black (Wireframe) | 1 (Wireframe) |
| `Brush/Special/HyperGrid` | `HyperGrid.wgsl` | PASS | OK: 65 unique colours, 0.0216 non-black (HyperGrid) | 1 (HyperGrid) |
| `Brush/Special/Rain` | `Rain.wgsl` | PASS | OK: 255 unique colours, 0.0874 non-black (Rain, TubeBrush) | 1 (Rain) |
| `Brush/Visualizer/Dots` | `Dots.wgsl` | PASS | OK: 244 unique colours, 0.1536 non-black (Dots, GeniusParticles) | 1 (Dots) |
| `Blocks/Basic` (BlocksPaper) | `BlocksPaper.wgsl` | PASS | OK (legitimately flat; geometry fallback Ink circle): 2 unique colours, 0.2641 non-black (BlocksBasic) | 1 (BlocksBasic) |
| `Brush/Special/Comet` | `Comet.wgsl` | PASS | OK: 256 unique colours, 0.1539 non-black (Comet, TubeBrush) | 1 (Comet) |

Phase 3 verification:

- `/root/venv/bin/python tools/validate_shaders.py` → **20/20 PASS** (the 12
  base shaders, `Fallback`, and the 7 new bodies) on Vulkan llvmpipe.
- `/root/venv/bin/python examples/render_shader_samples.py` → all 7 PNGs and
  JSON stats written; 0 blank renders (all have non-black fraction > 0.005).
  `Wireframe` and `BlocksPaper` have 2 unique RGBA colours (background + one
  flat stroke colour) rather than > 3: both are legitimately constant-colour
  outputs (Wireframe binary edge threshold on a constant stroke colour;
  BlocksPaper required Ink-circle fallback mesh with coplanar opposing normals
  and constant StandardSpecular shading). Documented in their JSON `notes` and
  registry entries.
- `/root/venv/bin/python -m pytest -q` → **112 passed** (the fallback render
  smoke test now explicitly requests `Fallback` rather than relying on Comet
  being unported).

Phase 3 port notes / limitations:

- Only the desktop/main-branch, NOTOOLKIT, non-audio variants are ported.
  `AUDIO_REACTIVE` branches are omitted with deterministic defaults:
  HyperGrid `_BeatOutput.x` = 0 and no audio y-displacement; Dots
  waveform `_FFTTex`/`_WaveFormTex` = 0; Comet/Rain/SoftHighlighter/Wireframe
  audio branches absent. ODS, HDR_EMULATED/HDR_SIMPLE, SELECTION_ON and mobile
  selection variants are also omitted.
- SoftHighlighter uses Unity `Blend SrcAlpha One`; the host maps descriptor
  `m_BlendMode=2` to additive One One, so the WGSL fragment premultiplies RGB
  by alpha to preserve the source blending contribution.
- Rain's vertex stage overwrites `_Bulge = 2.25` exactly as the Unity source,
  ignoring the material property.
- BlocksPaper's Unity shader is `Blocks/Basic` (StandardSpecular surface, no
  `_MainTex`/clip/dissolve properties). Its brush class `BlocksBrushScript` is
  not implemented, so the smoke render uses the MinimalExample Ink circle mesh
  with the BlocksBasic material as required (JSON `geometry_fallback: true`).

## Phase 3 — WGSL brush-shader ports (visualizer / specialty batch)

Seven more Unity brush shaders were ported desktop/main-branch-only as WGSL
bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). All seven
use the existing `_common.wgsl` helpers; no new shared helper was required.
Each has an entry in `src/openbrush/render/shaders/registry.json`.

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Disco` | `Disco.wgsl` | PASS | OK: 86 unique colours, 0.0268 non-black (Disco, TubeBrush) | 1 (Disco) |
| `Brush/Visualizer/WaveformTube` | `WaveformTube.wgsl` | PASS | OK: 126 unique colours, 0.0065 non-black (WaveformTube, TubeBrush, brush_size=2.0) | 1 (WaveformTube) |
| `Brush/Special/TaperedHueShift` | `TaperedHueShift.wgsl` | PASS | OK: 245 unique colours, 0.1487 non-black (TaperedHueShift) | 1 (TaperedHueShift) |
| `Brush/Special/DoubleTaperedMarker` | `DoubleTaperedMarker.wgsl` | PASS | OK (legitimately flat): 2 unique colours, 0.1440 non-black (DoubleTaperedMarker) | 1 (DoubleTaperedMarker) |
| `Brush/Special/Lacewing` | `Lacewing.wgsl` | PASS | OK: 117 unique colours, 0.1988 non-black (Lacewing) | 1 (Lacewing) |
| `Brush/Special/Toon` | `Toon.wgsl` | PASS | OK (colour pass only): 150 unique colours, 0.1925 non-black (Toon, TubeBrush) | 1 (Toon) |
| `Brush/Special/Sparks` | `Sparks.wgsl` | PASS | OK (additive): 179 unique colours, 0.0432 non-black (Sparks, TubeBrush) | 1 (Sparks) |

Verification for this batch:

- `/root/venv/bin/python tools/validate_shaders.py` → the seven batch bodies
  PASS (full directory at the time of writing: **34/34 PASS** on Vulkan
  llvmpipe).
- `/root/venv/bin/python examples/render_shader_samples.py Disco WaveformTube TaperedHueShift DoubleTaperedMarker Lacewing Toon Sparks`
  → all 7 PNGs and JSON stats written; 0 blank renders, all non-black
  fractions > 0.005. `DoubleTaperedMarker` has 2 unique RGBA colours
  (background + one flat blue stroke colour) because it is a legitimately
  flat unlit vertex-colour shader on a constant-blue stroke; documented in
  its JSON `notes` and registry entry. `WaveformTube` is rendered at
  representative brush size 2.0 because the default size 1.0 thin tube gives
  0.00489 non-black (just below the 0.005 threshold).

Batch port notes / limitations:

- Only desktop/main, NOTOOLKIT, non-audio variants are ported. `AUDIO_REACTIVE`
  branches are omitted with deterministic defaults: WaveformTube
  `_BeatOutputAccum.x = 0` and `_WaveFormTex.r = 0.5` (`wav = 0`); Disco
  non-audio `GetTime().z` waveform; Lacewing non-audio `_SpecTex` scroll;
  Toon `bulge = 0`. ODS, selection, mobile LOD variants and Unity fog macros
  (no-op in this repo) are omitted.
- Disco's surface shader derives a geometric world face normal from screen
  derivatives (`cross(ddy, ddx)`), then applies Unity's tangent-space
  `-cross(cross((0,0,1), worldNormal), worldNormal)` hack; this port keeps
  both, transforming the hack normal through the mesh TBN, and uses the
  derivative normal for the `fakeLight` emission hot spot.
- WaveformTube's Unity category is `Blend One One`, while the extracted
  descriptor has `m_BlendMode=0` (opaque); the host follows the descriptor,
  which is identical on the black smoke background for the alpha-1
  `encodeHdr` output.
- TaperedHueShift keeps HLSL scalar-truncation semantics for `shift +=
  i.color`, `hue06_to_base_rgb(i.color * shift)` and the `float huevignette`
  initializer, so the hue vignette depends on U only.
- DoubleTaperedMarker is unlit and ignores `_MainTex`/`_Color`, returning the
  native vertex colour with alpha forced to 1, so the constant-blue demo
  stroke can only produce two unique RGBA colours.
- Lacewing uses bump-mapped StandardSpecular lighting, animated `_SpecTex`
  RGB and `alphatest:_Cutoff`; Disco uses StandardSpecular with black material
  albedo plus the emission hot spot.
- Toon is a two-pass Unity shader (Cull Back colour pass + Cull Front inflated
  black outline pass). The renderer contract has one pipeline and fixed
  `vs_main`/`fs_main` entry points with `cull_mode="none"`, so only the
  complete colour pass is drawn; the full `vertInflate` outline math
  (including `_OutlineMax` NDC clamping) is ported in `toon_compute_pos()`
  but the black outline pass is not issued. Colour pass world-normal.y tint
  and clipping/dissolve are faithful.
- Sparks implements the non-audio additive streak shader (descriptor
  `m_BlendMode=2`): vertex normal displacement, `_MainTex_ST` in vertex,
  `GetTime().w` scrolling via `_Speed`, HLSL-truncated row ID
  `rand_1_05` stagger, U clamp outside `[0,1]`, emission bloom falloff and
  `encodeHdr` alpha premultiply.

## Phase 3 — WGSL brush-shader ports (specialty / particle / visualizer batch)

Seven additional Unity brush shaders were ported desktop/main-branch-only as
WGSL bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). All seven use
the existing `_common.wgsl` helpers plus two backwards-compatible additions for
Race (`noise_random` from Noise.cginc and `hlsl_smoothstep` preserving reversed
HLSL smoothstep edges); all 34 shader bodies validate PASS. Each has an entry
in `src/openbrush/render/shaders/registry.json`.

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Special/Plasma` | `Plasma.wgsl` | PASS | OK: 125 unique colours, 0.1315 non-black (Plasma) | 1 (Plasma) |
| `Brush/Visualizer/WaveformPulse` | `NeonPulse.wgsl` | PASS | OK (time=0.02): 666 unique colours, 0.1913 non-black (NeonPulse, TubeBrush) | 1 (NeonPulse) |
| `Brush/Special/LightWire` | `LightWire.wgsl` | PASS | OK: 516 unique colours, 0.2106 non-black (LightWire, TubeBrush) | 1 (LightWire) |
| `Brush/Particle/Snow` | `Snow.wgsl` | PASS | OK (legitimately flat, time=2.5, margin=1.0): 2 unique colours, 0.0062 non-black (Snow, GeniusParticles) | 1 (Snow) |
| `Brush/Special/TubeToonInverted` | `TubeToonInverted.wgsl` | PASS | OK (coloured edge pass only): 104 unique colours, 0.2358 non-black (TubeToonInverted, TubeBrush) | 1 (TubeToonInverted) |
| `Brush/Special/Race` | `Race.wgsl` | PASS | OK: 303 unique colours, 0.0209 non-black (Race) | 1 (Race) |
| `Brush/Visualizer/RainbowTube` | `ChromaticWave.wgsl` | PASS | OK: 177 unique colours, 0.0364 non-black (ChromaticWave, TubeBrush) | 1 (ChromaticWave) |

Verification for this batch:

- `/root/venv/bin/python tools/validate_shaders.py` → **34/34 PASS** on Vulkan
  llvmpipe (12 base shaders + `Fallback` + 14 prior Phase 3 bodies + these 7).
- `/root/venv/bin/python examples/render_shader_samples.py Plasma NeonPulse LightWire Snow TubeToonInverted Race ChromaticWave`
  → all 7 PNGs and JSON stats written; 0 blank renders, all non-black fractions
  > 0.005. `Snow` has 2 unique RGBA colours (background + saturated blue)
  because the shader multiplies the constant-blue demo vertex colour by 2.0 in
  the additive blend; documented in its JSON `notes` and registry entry.
- `/root/venv/bin/python -m pytest -q` → **112 passed**.

Batch port notes / limitations:

- Only desktop/main, NOTOOLKIT, non-audio variants are ported. `AUDIO_REACTIVE`
  branches are omitted with deterministic defaults: Plasma/NeonPulse use
  `GetTime()` non-audio scrolling, LightWire `GetTime().w` blink timeline,
  Snow uses `GetTime().y` scroll/jitter without waveform modulation,
  ChromaticWave waveforms use unbloomed colour + `GetTime().w` with
  `_BeatOutputAccum.b = 0`, Race has no audio uniforms. ODS, selection/mobile
  variants, HDR_EMULATED/HDR_SIMPLE (base Hdr.cginc encode pass-through) are
  omitted.
- Snow is rendered at `time=2.5` so particle spread (`spread_progress` from
  `uv1` origins) is visible instead of the initial collapsed cluster, and with
  `margin=1.0` because the 128 small particle quads cover only ~0.004 of the
  frame at default margin 1.25. NeonPulse is rendered at `time=0.02` (a
  representative animation phase where the `GetTime().x*15` neon band is
  visible on the tube UV range).
- TubeToonInverted is a two-pass Unity shader (Cull Back black fill + Cull
  Front inflated coloured edge). The renderer contract has one pipeline with
  `cull_mode="none"` and fixed entry points, so the port fully implements the
  coloured edge pass (`vertEdge` inflation from `xf_I_CS`, alpha=1,
  `normal.y*0.2`, `Cull Front` emulated with `front_facing` discard) and omits
  the black front-fill pass, analogous to the existing Toon port.
- Race adds `noise_random` and `hlsl_smoothstep` to `_common.wgsl`; the latter
  matches HLSL smoothstep when `edge0 > edge1`, used for the antialias feather
  on the rectangle max bounds.
- Plasma samples `_MainTex` at raw procedural UVs while the vertex stage writes
  `TRANSFORM_TEX` UV (unused in the fragment stage, matching the Unity source).

## Phase 3 — WGSL brush-shader ports (ink / fire / glass / particle batch)

Seven additional Unity brush shaders were ported desktop/main-branch-only as
WGSL bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). The seven
also added the `Noise.cginc` simplex/curl helpers (`noise_mod289_v2/v3`,
`noise_permute_v3`, `snoise2d`, `snoise3d`, `curl_x/curl_y/curl_z`) to
`_common.wgsl` for `WaveformParticles`; all existing shaders remain valid.
Each of the seven has an entry in
`src/openbrush/render/shaders/registry.json`.

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Special/VelvetInk` | `VelvetInk.wgsl` | PASS | OK: 127 unique colours, 0.1265 non-black (VelvetInk) | 1 (VelvetInk) |
| `Brush/Special/HypercolorDoubleSided` | `HypercolorDoubleSided.wgsl` | PASS | OK: 759 unique colours, 0.1490 non-black (Hypercolor) | 1 (Hypercolor) |
| `Brush/Special/Fire2` | `Fire2.wgsl` | PASS | OK: 257 unique colours, 0.1532 non-black (Fire2) | 1 (Fire2) |
| `Blocks/BlocksGlass` | `BlocksGlass.wgsl` | PASS | OK (legitimately flat; Ink-circle geometry fallback): 2 unique colours, 0.2641 non-black (BlocksGlass) | 1 (BlocksGlass) |
| `Brush/Visualizer/WaveformParticles` | `WaveformParticles.wgsl` | PASS | OK (time=1.0): 254 unique colours, 0.1785 non-black (WaveformParticles, MidpointPlusLifetimeSpray) | 1 (WaveformParticles) |
| `Brush/Special/DanceFloor` | `DanceFloor.wgsl` | PASS | OK (time=0.75): 179 unique colours, 0.1381 non-black (DanceFloor, MidpointPlusLifetimeSpray) | 1 (DanceFloor) |
| `Brush/LoftedHueShift` | `LoftedHueShift.wgsl` | PASS | OK: 5144 unique colours, 0.1787 non-black (Lofted (Hue Shift), TubeBrush) | 1 (Lofted (Hue Shift)) |

Verification for this batch:

- `/root/venv/bin/python tools/validate_shaders.py VelvetInk HypercolorDoubleSided Fire2 BlocksGlass WaveformParticles DanceFloor LoftedHueShift`
  → **7/7 PASS** on Vulkan llvmpipe; a full-directory run immediately after
  writing reported **55/55 PASS**.
- `/root/venv/bin/python examples/render_shader_samples.py VelvetInk HypercolorDoubleSided Fire2 BlocksGlass WaveformParticles DanceFloor LoftedHueShift`
  → all 7 PNGs and JSON stats written; 0 blank renders, all non-black
  fractions > 0.005. `BlocksGlass` has 2 unique RGBA colours (background + one
  flat stroke colour) because the required Ink-circle fallback mesh has
  coplanar faces with constant StandardSpecular + rim output; documented in
  its JSON `notes` and registry entry as a legitimately flat exception.
- `/root/venv/bin/python -m pytest -q` → **112 passed**.

Batch port notes / limitations:

- Only desktop/main, NOTOOLKIT, non-audio variants are ported. `AUDIO_REACTIVE`
  branches are omitted with deterministic defaults: DanceFloor
  `_BeatOutput.x = 0`; WaveformParticles uses non-audio
  `lifetime = GetTime().y - uv1.w` and curl noise; HypercolorDoubleSided uses
  non-audio `scroll = GetTime().z`; Fire2 keeps `flame_fade_mix = 0` so
  `flame_fade = _FlameFadeMin`; VelvetInk is unlit. ODS, SELECTION_ON /
  HIGHLIGHT_ON, mobile selection and HDR_EMULATED/HDR_SIMPLE variants are also
  omitted (base `Hdr.cginc` `encodeHdr` pass-through is used).
- VelvetInk uses Unity `Blend SrcAlpha One` + `ColorMask RGB` + AlphaTest
  Greater .01; the host maps descriptor `m_BlendMode=2` to additive One One,
  so the WGSL fragment discards `alpha <= 0.01` and premultiplies RGB by
  alpha. Fire2 and WaveformParticles approximate Unity's `BlendOp Add, Min`
  with the renderer's additive One One blend. BlocksGlass `Blend One SrcAlpha`
  with default surface alpha 1 matches additive One One on the black
  background; DanceFloor's Unity category has its blend lines commented out
  and runs opaque (`m_BlendMode=0`).
- BlocksGlass's brush class `BlocksBrushScript` is unimplemented, so its smoke
  render uses the MinimalExample Ink circle mesh with the BlocksGlass material
  (`geometry_fallback: true`). The shader's faithful rim quirk is preserved:
  Unity `viewDir` is dotted with tangent-space `(0,0,vface)`, with backface
  dimming 0.25, emission rim, zero albedo, specular `_Color*backfaceDimming`
  and `_Shininess` smoothness; `_Noise` is declared but unused.
- WaveformParticles and DanceFloor are rendered at representative animation
  times (`time=1.0` and `time=0.75`) so the non-zero `fmod(lifetime,1)` phase
  is visible (at `time=0` the phase is zero and output is black). DanceFloor
  uses inline truncation-based remainder matching HLSL `fmod`, not floor mod.
- HypercolorDoubleSided preserves the sequential HLSL `tex.rgb = ...;
  tex.rgb += ...; tex.rgb += ...` quirk where the green/blue terms read the
  already-overwritten red channel, applies the `_Cutoff` alpha test, flips
  normal-map `z` by `VFACE`, and uses the shared StandardSpecular rig.
  `_Color` is declared but unused by `surf()`.
- Fire2 preserves `TRANSFORM_TEX` on the main vertex UV, samples `_DisplaceTex`
  and `_MainTex` at that transformed UV, applies `GetTime().x` `_Scroll1` /
  `_Scroll2` flame offsets, `bloomColor`, the `_FlameFadeMin` flame fade,
  `encodeHdr`, and final `* _Dissolve`.
- LoftedHueShift preserves HLSL scalar-truncation semantics (`shift +=
  color.x`, `hue06_to_base_rgb(color.x*shift)`, and scalar `huevignette` from
  the U coordinate only), applies `TRANSFORM_TEX` once to its main UV, mixes
  texture and `hue06_to_base_rgb` by saturated vignette, and uses the shared
  StandardSpecular rig. `_Color` is declared but unused; the source has no
  `AUDIO_REACTIVE` block.

## Phase 3 — WGSL brush-shader ports (faceted / tube / smoke / stars / drafting / slice / rainbow batch)

Seven additional Unity brush shaders were ported desktop/main-branch-only as
WGSL bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). The batch
reuses the shared `_common.wgsl` helpers (including the Noise.cginc
simplex/curl helpers for Smoke and the particle orientation/spread helpers);
the shared `snoise2d` gradient selects were corrected to match Noise.cginc
(`g.yz = a0.yz * x12.xz + h.yz * x12.yw`). Each of the seven has an entry in
`src/openbrush/render/shaders/registry.json`.

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Special/Faceted` | `Faceted.wgsl` | PASS | OK: 187 unique colours, 0.2237 non-black (FacetedTube, TubeBrush) | 1 (FacetedTube) |
| `Brush/Special/KeijiroTube` | `KeijiroTube.wgsl` | PASS | OK: 69 unique colours, 0.0246 non-black (KeijiroTube, TubeBrush) | 1 (KeijiroTube) |
| `Brush/Particle/Smoke` | `Smoke.wgsl` | PASS | OK: 193 unique colours, 0.1340 non-black (Smoke, GeniusParticlesBrush) | 1 (Smoke) |
| `Brush/Particle/Stars` | `Stars.wgsl` | PASS | OK (time=0.25): 95 unique colours, 0.0089 non-black (Stars, GeniusParticlesBrush) | 1 (Stars) |
| `Brush/Special/Drafting` | `Drafting.wgsl` | PASS | OK: 256 unique colours, 0.1434 non-black (Drafting, QuadStripBrushStretchUV) | 1 (Drafting) |
| `Brush/Special/Slice` | `Slice.wgsl` | PASS | OK (Ink-circle geometry fallback): 5379 unique colours, 0.2627 non-black (Slice, SliceBrush) | 1 (Slice) |
| `Brush/Special/Rainbow` | `Rainbow.wgsl` | PASS | OK: 123 unique colours, 0.0233 non-black (Rainbow, QuadStripBrushDistanceUV) | 1 (Rainbow) |

Verification for this batch:

- `/root/venv/bin/python tools/validate_shaders.py Faceted KeijiroTube Smoke Stars Drafting Slice Rainbow`
  → **7/7 PASS**; a full-directory validation run reported **55/55 PASS** on
  Vulkan llvmpipe. Re-running validation after the shared `snoise2d` gradient
  fix also passed all 55 bodies.
- `/root/venv/bin/python examples/render_shader_samples.py Faceted KeijiroTube Smoke Stars Drafting Slice Rainbow`
  → all 7 PNGs and JSON stats written; 0 blank renders, all non-black
  fractions > 0.005. `Stars` is rendered at `time=0.25` because at `time=0`
  most particle sparkle phases sit between peaks and cover only 0.0038 of the
  frame; at `time=0.25` it reaches 0.0089 with 95 unique RGBA colours.
- `/root/venv/bin/python -m pytest -q` → **112 passed**.

Batch port notes / limitations:

- Only desktop/main, NOTOOLKIT, non-audio variants are ported.
  `AUDIO_REACTIVE` branches are omitted: Rainbow uses the non-audio
  `GetRainbowColor` branch with `GetTime().z`; Stars uses the non-audio
  sparkle `GetTime().y`; Smoke, Stars, Rainbow and KeijiroTube use the
  TimeOverride helper; ODS/SELECTION_ON/mobile variants and
  HDR_EMULATED/HDR_SIMPLE (base Hdr.cginc `encodeHdr` pass-through) are not
  ported.
- Blend-mode mapping versus Unity categories: Smoke is `Blend SrcAlpha One`
  with `ColorMask RGB` + `AlphaTest Greater .01` while descriptor
  `m_BlendMode=2` selects host additive One One; the fragment discards
  `alpha <= 0.01` after `_Opacity` and premultiplies RGB by alpha to preserve
  the SrcAlpha One contribution. Slice is `Blend SrcAlpha OneMinusSrcAlpha`
  with `AlphaTest Greater .01` while descriptor `m_BlendMode=2` selects
  additive One One; the fragment discards `alpha <= 0.01` and premultiplies
  RGB by `saturate(_Opacity)` (identical on the black smoke background at the
  material's `_Opacity=1`, but destination attenuation differs off-black).
  Drafting's Unity category is `Blend One One` / `BlendOp Add, Min` while
  descriptor `m_BlendMode=1` selects host alpha blending; its alpha is
  `_Opacity` (1.0), so the black-background smoke render matches, while
  overlapping strokes or non-black backgrounds differ. Stars and Rainbow use
  host additive One One, matching RGB of Unity's `BlendOp Add, Min` (the Min
  alpha blend op is not expressible in the fixed renderer pipeline). Faceted
  and KeijiroTube are opaque (`m_BlendMode=0`).
- Faceted derives the geometric face normal from
  `normalize(cross(dpdy(world_pos), dpdx(world_pos)))` and maps it onto
  `_ColorX/_ColorY/_ColorZ` RGB, preserving vertex alpha. Unity declares and
  transforms `_MainTex` in the vertex stage but never samples it in the
  fragment; the port does the same. `Cull Back` is not enforced because the
  renderer forces `cull_mode="none"` globally.
- KeijiroTube displaces tube vertices along the normal by
  `pulse * radius * normal` with `radius = uv0.z`, `wave = sin(uv0.x -
  GetTime().z)`, `pulse = smoothstep(.45, .5, saturate(wave))`, then uses the
  StandardSpecular lighting rig with albedo `_Color.rgb * color.rgb`,
  specular `_SpecColor.rgb * color.rgb` and smoothness `_Shininess`. The
  Unity surface leaves `o.Alpha` unset; the port uses the deterministic
  default 1.0 (so the material's `_Cutoff=0.5` passes and cutoff > 1 would
  discard). `Cull Back` is not enforced by the host.
- Smoke evaluates world-space curl displacement from Noise.cginc (`freq=0.1`,
  `d=30`, scaled by `5 * kDecimetersToWorldUnits = 5.0`) at the model-space
  particle center, applies `xf_CS` (`frame.model`) to the displacement, and
  billboards with `OrientParticle_WS`. The source's `t` variable and
  `dist_from_*` helper functions are unused. The source sets `v.color.a = 1`
  after copying `v.color` to the output, so the original vertex alpha is
  preserved; the fragment multiplies texture, vertex colour and `_TintColor`,
  applies `_Opacity`, alpha test, and the additive premultiply.
- Stars uses `GetParticleHalfSize`, `SpreadProgress` (with `_SpreadRate`),
  `SpreadParticle` (uv1.xyz origin to NORMAL center), phase =
  `color.a * 2*PI`, non-audio brightness
  `800 * pow(abs(sin(GetTime().y * _SparkleRate + phase)), 20)`, alpha forced
  to 1 before the texture multiply, object-space `OrientParticle`, then
  `encodeHdr(color.rgb * color.a)` and final `* _Dissolve`, with the
  `AlphaTest Greater .01` check on the final alpha.
- Drafting has an undeclared `_DraftingVisibility01` uniform (not in the
  shader Properties block, absent from the 53-property Material uniform; the
  material stores `_Visibility01: 1.0`). The port fixes it to the
  deterministic default 1.0. Vertex colour is multiplied by it, `_MainTex`
  ST is applied to uv0, and the fragment computes
  `encodeHdr(c.rgb * c.a * _Opacity) * _Opacity` with the final-alpha
  `AlphaTest Greater .01` check.
- Slice passes `uv0.xyz` raw/untransformed as the procedural
  (chroma, luma, hue) triplet, computes `hue06_to_base_rgb(hlsl_fmod(hue, 6))`
  and `cy_to_rgb`, sets alpha to `saturate(_Opacity)` and saturates RGB;
  `_MainTex`/`_EmissionGain` are declared but never used. Its geometry class
  `SliceBrush` is an unimplemented stub, so the smoke render uses the
  required MinimalExample Ink circle mesh fallback (`geometry_fallback: true`
  in JSON) with the Slice material; the fallback still exercises the
  procedural hue/chroma/luma path and produces 5379 unique colours.
- Rainbow implements the PC LOD 201 branch (not the mobile LOD 150 Max
  variant). Vertex transforms uv0 by `_MainTex_ST` although the fragment
  never samples `_MainTex`; the procedural rainbow saturates UV, selects one
  of five rows with a `frac(GetTime().z * 0.2) * 5` offset, applies the
  time pulse and thin-line mask, forces vertex alpha to 1, scales by
  `exp(_EmissionGain * 3.0)`, encodes `tex.rgb * tex.a` (alpha carries the
  emission gain), and multiplies by `_Dissolve`.

## Phase 3 — WGSL brush-shader ports (cel vinyl / wind / waveform / digital / FFT / bubbles / fairy batch)

Seven additional Unity brush shaders were ported desktop/main-branch-only as
WGSL bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). The batch
added two backwards-compatible helpers to `_common.wgsl` for these sources:
`hlsl_fmod` (HLSL fmod truncates toward zero, used by RisingBubbles) and
`noise_random2` (Noise.cginc `random2(st)` lane-wise hash, used by Fairy).
Each of the seven has an entry in
`src/openbrush/render/shaders/registry.json` (55 entries total after merge).

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Special/CelVinyl` | `CelVinyl.wgsl` | PASS | OK: 255 unique colours, 0.1395 non-black (CelVinyl) | 1 (CelVinyl) |
| `Brush/Special/Wind` | `Wind.wgsl` | PASS | OK: 129 unique colours, 0.2718 non-black (Wind) | 1 (Wind) |
| `Brush/Visualizer/Waveform` | `Waveform.wgsl` | PASS | OK: 156 unique colours, 0.0179 non-black (Waveform) | 1 (Waveform) |
| `Brush/Special/Digital` | `Digital.wgsl` | PASS | OK (documented low-coverage exception): 56 unique colours, 0.0002 non-black (Digital) | 1 (Digital) |
| `Brush/Visualizer/WaveformFFT` | `WaveformFFT.wgsl` | PASS | OK: 20 unique colours, 0.0266 non-black (WaveformFFT) | 1 (WaveformFFT) |
| `Brush/Particle/RisingBubbles` | `RisingBubbles.wgsl` | PASS | OK (time=1.0): 1721 unique colours, 0.2872 non-black (Rising Bubbles, GeniusParticles) | 1 (Rising Bubbles) |
| `Brush/Special/Fairy` | `Fairy.wgsl` | PASS | OK: 256 unique colours, 0.0468 non-black (Fairy) | 1 (Fairy) |

Verification for this batch:

- `/root/venv/bin/python tools/validate_shaders.py CelVinyl Wind Waveform Digital WaveformFFT RisingBubbles Fairy`
  → **7/7 PASS** on Vulkan llvmpipe; a full-directory run reported
  **55/55 PASS**.
- `/root/venv/bin/python examples/render_shader_samples.py CelVinyl Wind Waveform Digital WaveformFFT RisingBubbles Fairy`
  → all 7 PNGs and JSON stats written; 0 failures. Six shaders clear the
  >0.005 non-black threshold with >3 unique colours. `Digital` has 56 unique
  colours but 0.00024 non-black; it is a documented low-coverage exception
  (see notes below) because the faithful Unity source itself renders only a
  tiny sliver on a normal stroke.
- `/root/venv/bin/python -m pytest -q` → **112 passed**.

Batch port notes / limitations:

- Only desktop/main, NOTOOLKIT, non-audio variants are ported. `AUDIO_REACTIVE`
  branches are omitted with deterministic defaults: Waveform uses the
  non-audio three-channel sine waveform from unbloomed vertex colour and
  `GetTime().w` (no `_WaveFormTex`), WaveformFFT uses the same deterministic
  sine branch with `envelope = 1` (no `_FFTTex`), Wind is a pure UV scroll,
  and CelVinyl/RisingBubbles/Fairy have no audio waveform branch in use.
  ODS, selection/mobile variants, and HDR_EMULATED/HDR_SIMPLE (base
  `Hdr.cginc` `encodeHdr` pass-through is used) are omitted.
- Digital is a faithful port of a source quirk: the fragment samples the raw
  global `i.texcoord`, while the `o.st` aspect-ratio/5-row grid written by
  the vertex stage is never read. The neighbour-connection rectangles are
  bounded in tile-local coordinates via `smoothstep` (reversed max-edge
  antialias handled by `hlsl_smoothstep`), so only the ~4px feather sliver
  where `texcoord.x` crosses 1 and the `rc=(1,0)` hash connection overlaps a
  small cross-section of the demo stroke can light up. The shader's vertex
  stage, hash, and bloom math are ported fully; this low coverage is not a
  port omission. `examples/render_shader_samples.py` records a documented
  `NONBLANK_COVERAGE_EXCEPTIONS` entry for Digital in its JSON notes.
- Wind's Unity `Blend One One` with `BlendOp Add, Min` is approximated by the
  host additive One One blend, as with other additive/min ports; the fragment
  premultiplies `encodeHdr(tex.rgb * color.rgb * color.a) * _Opacity`.
  `_AlphaMask` is declared but unused.
- RisingBubbles is rendered at `time=1.0` so `SpreadProgress` from `uv1`
  origins and the scroll/jitter displacement are visible (at `time=0` the
  particles are collapsed at their origins). It uses the shared GeniusParticles
  helpers, applies the `kDecimetersToWorldUnits == 1.0` displacement through
  `frame.model` with `w=0` (source passes a `float3 disp` to `mul(xf_CS, disp)`),
  and preserves the source's double `_Opacity` multiply (alpha becomes
  `_Opacity^2`, RGB scaled once). `_TintColor` is declared but unused.
- CelVinyl has no `Blend` command in its pass (AlphaTest cutout; descriptor
  `m_BlendMode=1`), samples `_MainTex` at raw UV0 with no `_MainTex_ST`, and
  discards below `_Cutoff` before forcing alpha to 1; `_Color` is declared but
  unused. Waveform applies `TbVertToSrgb`/`SrgbToNative` (identity under
  NOTOOLKIT) and `bloomColor`; WaveformFFT intentionally has no
  `TbVertToSrgb` call in the source. Fairy uses `random()`/`random2()` with
  two randomized tile-scaling passes and a `GetTime().z` fade timeline.

## Phase 3 — WGSL brush-shader ports (marbled / hull / space / gem / fire / mylar / cutout batch)

Seven additional Unity brush shaders were ported desktop/main-branch-only as
WGSL bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). The batch
added backwards-compatible Noise.cginc helpers to `_common.wgsl`
(`noise_mod289_v4`, `noise_permute_v4`, `noise_snoise3f`/`snoise3f` true 3D
simplex, and `fbm1`/`fbm2`/`fbm3`) used by Space's fractional Brownian motion.
Each of the seven has an entry in
`src/openbrush/render/shaders/registry.json`.

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Special/MarbledRainbow` | `MarbledRainbow.wgsl` | PASS | OK: 80 unique colours, 0.1937 non-black (Marbled Rainbow, QuadStripBrushDistanceUV) | 1 (Marbled Rainbow) |
| `Brush/Special/DiamondHull` | `DiamondHull.wgsl` | PASS | OK (flat-shaded fallback documented): 3 unique colours, 0.2641 non-black (DiamondHull, HullBrush) | 1 (DiamondHull) |
| `Brush/Special/Space` | `Space.wgsl` | PASS | OK: 144 unique colours, 0.2336 non-black (Space, QuadStripBrushDistanceUV) | 1 (Space) |
| `Blocks/BlocksGem` | `BlocksGem.wgsl` | PASS | OK: 8 unique colours, 0.2641 non-black (BlocksGem, BlocksBrushScript) | 1 (BlocksGem) |
| `Brush/Special/Fire` | `Fire.wgsl` | PASS | OK: 141 unique colours, 0.0660 non-black (Fire, QuadStripBrushStretchUV) | 1 (Fire) |
| `Brush/Special/MylarTube` | `MylarTube.wgsl` | PASS | OK: 1114 unique colours, 0.0996 non-black (MylarTube, TubeBrush) | 1 (MylarTube) |
| `Brush/Special/AdditiveCutout` | `AdditiveCutout.wgsl` | PASS | OK (flat-colour documented): 2 unique colours, 0.2201 non-black (Highlighter, QuadStripBrushDistanceUV) | 1 (Highlighter) |

Verification for this batch:

- `/root/venv/bin/python tools/validate_shaders.py MarbledRainbow DiamondHull Space BlocksGem Fire MylarTube AdditiveCutout`
  → **7/7 PASS**; a full-directory validation run reported **64/64 PASS**
  on Vulkan llvmpipe at the time of the batch (other batches continued adding
  bodies concurrently).
- `/root/venv/bin/python examples/render_shader_samples.py MarbledRainbow DiamondHull Space BlocksGem Fire MylarTube AdditiveCutout`
  → all 7 PNGs and JSON stats written; 0 failures, all non-black fractions
  > 0.005. `DiamondHull` (3 unique colours) and `AdditiveCutout` (2 unique
  colours) are documented flat-render exceptions in the stats JSON: the former
  uses the required Ink-circle fallback mesh (HullBrush unimplemented), whose
  coplanar faces under uniform vertex colour produce two stroke shades; the
  latter thresholds vertex*texture alpha into a binary mask and outputs one
  blue shade at `_Opacity=1`.

Batch port notes / limitations:

- Only desktop/main, NOTOOLKIT, non-audio variants are ported. `AUDIO_REACTIVE`
  branches are omitted: DiamondHull/MylarTube/Fire/Space have no live audio
  waveform contribution (Fire uses the non-audio `_Scroll1`/`_Scroll2` path
  without `_WaveFormTex`, DiamondHull/MylarTube/Space use deterministic
  `GetTime().x` through the TimeOverride helper). ODS/SELECTION_ON/mobile and
  HDR_EMULATED/HDR_SIMPLE variants are not ported (base `Hdr.cginc` `encodeHdr`
  pass-through is used).
- Surface shaders (MarbledRainbow, DiamondHull, BlocksGem, MylarTube) reuse the
  shared StandardSpecular lighting rig in `_common.wgsl`; `Cull Back` is not
  enforced because the renderer forces `cull_mode="none"`.
- MarbledRainbow: `_Color` is declared but unused in surf(); albedo is
  `SrgbToNative(_MainTex * vertexColor)` (identity under NOTOOLKIT), specular
  `SrgbToNative(_SpecColor * _SpecTex)`, BumpMap unpacked through the TBN,
  `_Shininess`, and `alphatest:_Cutoff` discard on `tex.a * color.a`.
- DiamondHull: full morpho thin-film interference math is ported
  (`rs/rp/ts/tp/thinFilmReflectance/GetDiffraction`, thickness 250..400, indices
  1/1.3/1); o.Normal is unset so the diffraction UV uses `(rim + time*.3, rim)`
  and lighting uses the mesh world normal. `_Opacity` scales albedo, specular
  and emission; Blend One One matches the host additive mode.
- Space: Noise.cginc `fbm(float2)` plus true 3D simplex `fbm(float3)` drive the
  primary/analog hue contributions; `clampedRemap` keeps its source-reversed
  `clamp(x1,x2,x)` helper quirk, and the reversed-edge `smoothstep(rfbm,
  rfbm-.2, r)` uses `hlsl_smoothstep`; bloomColor + encodeHdr pass-through;
  ClipStart/ClipEnd/dither ported.
- BlocksGem: Voronoi fBm K=1/7, Ko=3/7 with `_Frequency`/`_Jitter`; normal
  perturbs via `ddy/ddx(gem)`, `WorldReflectionVector` colorRamp drives
  specular, rim emission dots world-space viewDir with the raw tangent-space
  normal (faithful quirk). `_Color` is used for specular (material white) not
  albedo. Geometry fallback to Ink circle because BlocksBrushScript is a stub.
- Fire: BloomColor vertex colour, displacement sample uses `_Scroll1` alpha
  broadcast to half2, final sample scrolls with `_Scroll2` and offsets by
  displacement*_DisplacementIntensity, RGB is zeroed below 0.01 per channel,
  encodeHdr/SrgbToNative, final `_Dissolve` scalar multiply. No audio waveform
  lines.
- MylarTube: vertex squeeze radius from uv0.z with `sin(uv0.x*3.14159)` and
  normal perturbation; material `_Color` is black so albedo is zero and the
  non-black output comes from specular + rim diffraction emission; `_MainTex`
  diffraction UV is `(rim + GetTime().x, rim)` (o.Normal.y == 0).
- AdditiveCutout: binary alpha cutoff mask, RGB = vertex colour * texture RGB,
  alpha *= `_Opacity`, AlphaTest Greater .01 discard, and SrcAlpha One
  premultiplied RGB under the host's additive One One pipeline. The main
  texture is uniform white RGB, so visible pixels are the single blue stroke
  colour (flat-colour exception documented in JSON).

## Phase 3 — WGSL brush-shader ports (leaky pen / petal / bubble wand / wiggly graphite / embers / bubbles / streamers / electricity batch)

Eight additional Unity brush shaders were ported desktop/main-branch-only as
WGSL bodies in `src/openbrush/render/shaders/`, validated through naga +
render-pipeline creation, and smoke-rendered to
`examples/output/shaders/<ShaderName>.png` with per-shader stats JSON
(`examples/render_shader_samples.py`, 640x480, black background). The batch
reuses the shared `_common.wgsl` particle/orientation/spread, Noise.cginc
simplex/curl, TimeOverride and StandardSpecular lighting helpers without
modifying `_common.wgsl`. Each of the eight has an entry in
`src/openbrush/render/shaders/registry.json` (70 entries total after merge).
Representative render times and documented flat-colour reasons were added to
`examples/render_shader_samples.py`.

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Manifest brushes using it |
| --- | --- | --- | --- | ---: |
| `Brush/Special/LeakyPen` | `LeakyPen.wgsl` | PASS | OK: 118 unique colours, 0.1648 non-black (LeakyPen, QuadStripBrushDistanceUV) | 1 (LeakyPen) |
| `Brush/Special/Petal` | `Petal.wgsl` | PASS | OK: 104 unique colours, 0.1509 non-black (Petal, TubeBrush) | 1 (Petal) |
| `Brush/Special/BubbleWand` | `BubbleWand.wgsl` | PASS | OK (time=0.5): 1757 unique colours, 0.3496 non-black (BubbleWand, TubeBrush) | 1 (BubbleWand) |
| `Brush/Special/WigglyGraphiteDoubleSided` | `WigglyGraphiteDoubleSided.wgsl` | PASS | OK (time=0.25, flat-colour documented): 2 unique colours, 0.1137 non-black (WigglyGraphite, QuadStripBrushDistanceUV) | 1 (WigglyGraphite) |
| `Brush/Particle/Embers` | `Embers.wgsl` | PASS | OK (time=1.0): 256 unique colours, 0.3060 non-black (Embers, GeniusParticlesBrush) | 1 (Embers) |
| `Brush/Particle/Bubbles` | `Bubbles.wgsl` | PASS | OK (time=1.0): 455 unique colours, 0.0233 non-black (Bubbles, GeniusParticlesBrush) | 1 (Bubbles) |
| `Brush/Special/Streamers` | `Streamers.wgsl` | PASS | OK (time=1.0): 72 unique colours, 0.0102 non-black (Streamers, QuadStripBrushDistanceUV) | 1 (Streamers) |
| `Brush/Special/Electricity` | `Electricity.wgsl` | PASS | OK (time=0.5, flat-colour documented): 2 unique colours, 0.2497 non-black (Electricity, FlatGeometryBrush) | 1 (Electricity) |

Verification for this batch:

- `/root/venv/bin/python tools/validate_shaders.py LeakyPen Petal BubbleWand WigglyGraphiteDoubleSided Embers Bubbles Streamers Electricity`
  → **8/8 PASS**; a full-directory validation run reported **70/70 PASS**
  on Vulkan llvmpipe.
- `/root/venv/bin/python examples/render_shader_samples.py LeakyPen Petal BubbleWand WigglyGraphiteDoubleSided Embers Bubbles Streamers Electricity`
  → all 8 PNGs and JSON stats written; 0 failures, all non-black fractions
  > 0.005 (smallest: Streamers 0.0102 and Bubbles 0.0233 at their
  representative times). Every brush uses its implemented prefab geometry
  class (no Ink-circle fallback). `WigglyGraphiteDoubleSided` and `Electricity`
  are legitimately flat-colour renders (2 unique RGBA including background)
  documented in the stats JSON and `FLAT_COLOUR_REASONS`.

Batch port notes / limitations:

- Only desktop/main, NOTOOLKIT, non-audio variants are ported. `AUDIO_REACTIVE`
  branches are omitted (Streamers uses the deterministic non-audio
  `GetTime().y` scroll; Embers omits `_FFTTex`; Electricity omits waveform/beat
  modulation; Wiggly uses `anim = ceil(fmod(GetTime().y * 12, 6))`).
  ODS/SELECTION_ON/mobile variants and HDR_EMULATED/HDR_SIMPLE are not ported
  (base Hdr.cginc `encodeHdr` pass-through). `kDecimetersToWorldUnits == 1.0`.
  `GetTime()` uses the TimeOverride helper; Particles.cginc birth/spread
  helpers use `_Time.y` (`frame.time`) as in the shared contract.
- LeakyPen: surface StandardSpecular branch with two faithful source quirks:
  `secondary_tex` samples `_MainTex` (not `_SecondaryTex`) at the
  `_SecondaryTex` ST UV, and `primary_tex` reads `_MainTex .w`; the float3
  `tex * primary_tex` assignment to scalar `o.Alpha` truncates to `.x` per
  HLSL. `o.Specular=0`, smoothness defaults to 0, albedo is vertex color, and
  `alphatest:_Cutoff` discards below 0.5. Descriptor `m_BlendMode=1` uses the
  host alpha pipeline (Unity Category has no Blend line). `Cull Back` is not
  enforced because the renderer forces `cull_mode="none"`.
- Petal: surface StandardSpecular Cull Off, opaque (`m_BlendMode=0`). Vertex
  color is converted with identity `TbVertToNative`; surf uses
  `finalColor=lerp(color, color*0.6, 1-uv_MainTex.x)` and backface
  `fAO=0.5*uv_MainTex.x` via `@builtin(front_facing)`. `_Shininess` (material
  0.01) drives smoothness, `_SpecColor*fAO` drives specular; `_MainTex` is
  declared/ST-transformed but never sampled.
- BubbleWand: surface StandardSpecular, Unity `Blend One One`, but descriptor
  `m_BlendMode=0` means the host issues the opaque pipeline; output is
  lit StandardSpecular + emission. Vertex bulges by
  `radius*normal*sin(uv0.x*3.14159)` then adds Noise.cginc jitter/curl
  displacement from `_ScrollRate=-0.54`, `_ScrollJitterIntensity=3`,
  `_ScrollJitterFrequency=1` using `GetTime()` (material `_TintColor` etc. are
  declared but unused). Surf sets smoothness 0.9, specular
  `0.6*color*_Opacity`, zero albedo, rim `1-|dot(view,n)|` scaled by
  `1-rim^5`, `_MainTex` diffraction lookup at `(rim+GetTime().x, rim)`, and
  emission `rim*(0.25*diffraction*rim + 0.75*diffraction*IN.color)*_Opacity`.
  The source's `o.color = TbVertToSrgb(o.color)` before
  `UNITY_INITIALIZE_OUTPUT(Input, o)` is preserved as the identity vertex
  color (surface Input auto-population assumed).
- WigglyGraphiteDoubleSided: surface StandardSpecular Cull Off, AlphaTest
  `_Cutoff`; flipbook scroll `(uv.x+anim)*1.1`, alpha `_MainTex.w*vertex.a`
  discarded below `_Cutoff`, zero specular/smoothness, albedo vertex color,
  and `o.Normal.z *= vface` flips the default tangent normal for back faces.
  Legitimately flat 2-colour smoke render: the demo ribbon normals face away
  from the light rig (constant ambient) and the texture is only used for the
  binary alpha test; documented flat-colour exception.
- Embers: GeniusParticles pass, additive `m_BlendMode=2`; particle spread and
  camera-facing billboard via shared helpers, `seed=vertex alpha`,
  `t01=fmod(GetTime().y*_ScrollRate+seed*10,1)`, bright->dim color ramp with
  sparkle and lifetime multiply (`incolor`, `(1-t01)^2*5`), scroll-vector +
  jitter displacement in scene space (`frame.model`), then
  `2*i.color*_TintColor*texCol`, `encodeHdr(rgb*a)`, `*_Dissolve`.
- Bubbles: GeniusParticles pass, additive `m_BlendMode=2`, AlphaTest Greater
  .01 via output-alpha discard; spread/billboard in object space with
  `orient_particle`, canvas-space (`frame.model`/`frame.inv_model`) scroll/
  jitter+curl displacement, `o.color.a=1`; fragment RGB is
  `vertexColor*tex.rgb + tex.a` (fake highlight broadcast; texture alpha not
  tinted), identity `SrgbToNative`, `*_Opacity`.
- Streamers: additive `m_BlendMode=2`, AlphaTest Greater .01; vertex applies
  `_MainTex` ST, fragment computes row hash `floor(uv.y*5)` through HLSL
  scalar-to-float2 `rand_1_05`, per-row sinusoidal V perturbation, non-audio
  U scroll with row-dependent rate, `_MainTex` sample with hot-spot boost
  `tex += tex^2*55`, border cleanup `fmod(uv.y,1)` twice and
  `1-fmod(uv.y,1)` twice, `color*exp(_EmissionGain*5)`,
  `encodeHdr(rgb*a)*_Dissolve`. `_Scroll1`/`_Scroll2` are declared but unused.
- Electricity: non-D3D11 branch (`SHARP_AND_BLOOMY == 0`, widthScale 1.6, soft
  `lerp(2,1,edginess)` interior line, unbloomed vertex color). FlatGeometryBrush
  `uv1.xyz` edge offset drives envelope^10 taper plus two-octave Noise.cginc
  curl displacement (`_DisplacementIntensity=2`) using `GetTime().w`. Multi-pass
  limitation: the Unity SubShader has three passes (`vert_1`/`vert_2`/`vert_3`
  with mod 1/1.333/1.77); the single-pipeline host renders `vert_1` (mod=1)
  only. Flat 2-colour smoke render: `procedural^2` in [1,4] multiplies the
  constant blue vertex color and saturates to pure blue in RGBA8; documented
  flat-colour exception. `_EmissionGain`/`_MainTex` are declared but unused on
  this branch.
- Descriptor blend mapping: LeakyPen and WigglyGraphite are `m_BlendMode=1`
  alpha; Petal and BubbleWand are `m_BlendMode=0` opaque (BubbleWand's Unity
  `Blend One One` is not selected by its descriptor); Embers, Bubbles, Streamers
  and Electricity are `m_BlendMode=2` additive matching Unity `Blend One One` /
  `BlendOp Add, Min` except the Min alpha blend op and ColorMask details are not
  expressible in the fixed renderer pipeline. `AlphaTest Greater .01` is
  emulated with fragment discard on final alpha. Dissolve dither uses WGSL
  framebuffer pixel coordinates (vertical mirror of Unity screen y).

## Deterministic environment stand-ins

- `GeometryBrush` exposes settable `m_CurrentSketchTimeSeconds` (default 0.0)
  and `m_SketchStartTimeSeconds` (default 0.0) plus `SetSketchTime`,
  `SketchTimeToLevelLoadTime`, `GetKnotCreationTimeSinceLevelLoad` to replace
  Unity `Time.frameCount` / `App.Instance.CurrentSketchTime`. Without an
  explicit `SetSketchTime()`, `Pointer.UpdateLineFromStroke` replays each
  control point's `m_TimestampMs`.
- `m_DecayDeltaTime` defaults to `1/60` for deterministic preview decay.
- `m_ForceDeterministicBirthTimeForExport` defaults True, matching export
  semantics (`GetKnotCreationTimeSinceLevelLoad` returns 0.0); disabling it
  fills Midpoint `uv1.w` and Particles `uv0` time from knot timestamps.
- Zero-division guards were added where C# divides directly (Flat/Thick tangent
  and UV length, Thick size UV, Spray/Midpoint spawn interval, Particles spawn
  interval/size scale) yielding deterministic 0/inf/nan results.
- C# `FlatGeometryBrush` and `SprayBrush` call `SetDoubleSided(desc)`; Thick,
  Tube, MidpointSpray and GeniusParticles stay single-sided (`NS=1`) even when
  a manifest descriptor sets `m_RenderBackfaces=True`, matching the C# port.

## Phase 4 — Remaining brushes, portable shaders & renderer fidelity fixes

### 4.1 Remaining 4 portable WGSL shaders (73 / 74 Unity shaders, 74 WGSL bodies)

| Shader (Unity name) | WGSL body | Validated | Render smoke (640x480) | Notes |
| --- | --- | --- | --- | --- |
| `Brush/Special/AdditiveScrolling` | `AdditiveScrolling.wgsl` | PASS | OK (flat, synthetic Ink circle, t=0.35): 2 unique colours, 0.3345 non-black | No catalog brush; omits clip/dissolve (absent in Unity source). |
| `Brush/Special/HypercolorSingleSided` | `HypercolorSingleSided.wgsl` | PASS | OK (Hypercolor compat): 764 unique colours, 0.1491 non-black | `Cull Back` via `SHADER_CULL_MODES`; omits clip/dissolve. |
| `Brush/Special/WigglyGraphiteSingleSided` | `WigglyGraphiteSingleSided.wgsl` | PASS | OK (flat, WigglyGraphite compat, t=0.25): 2 unique colours, 0.1134 non-black | `Cull Back`; preserves `_MainTex`-at-`uv_SecondaryTex` quirk; omits clip/dissolve. |
| `Brush/Special/IntersectionDownsample` | `IntersectionDownsample.wgsl` | PASS | OK (flat, synthetic Ink circle): 2 unique colours, 0.2641 non-black | 4×4 first-valid downsample via `textureSampleLevel`; omits clip/dissolve. |

Only `Brush/Special/Intersection` (Unity GPU-picking shader requiring
`#pragma geometry geom` and `SV_PrimitiveID`, unsupported in WebGPU) remains
unported.

### 4.2 Renderer & shader fidelity fixes

- **Multi-pass pipelines (`SHADER_PASSES` / `passes_for_shader`)**: `Toon`
  (Pass 1 `cull="back"` colour + Pass 2 `cull="front"` inflated black outline),
  `TubeToonInverted` (Pass 1 `cull="back"` black front fill + Pass 2
  `cull="front"` inflated coloured edge), and `Electricity` (all 3 passes:
  `mod = 1.0, 1.333, 1.77`).
- **Per-shader culling (`SHADER_CULL_MODES`)**: 15 single-sided Unity
  `Cull Back` shaders now enforce hardware `cull_mode="back"`.
- **Blend fidelity (`additive_min` & `SHADER_BLEND_OVERRIDES`)**: Added WebGPU
  `additive_min` (`color: One+One Add`, `alpha: One+One Min`) and descriptor
  overrides for `BubbleWand` (`additive`), `WaveformTube` (`additive_min`),
  `Drafting` (`additive_min`), `Slice` (`alpha`, with manual premultiply
  removed from `Slice.wgsl`), and `Electricity` (`additive_min`).
- **Dissolve dither origin**: `dissolve_dither()` in `_common.wgsl` converts
  WGSL top-left `frag_px.y` to Unity's bottom-left screen origin.
- **Bare-stem shader defaults lookup**: `shader_defaults_map()` now indexes
  entries by `.shader` path stem so `resolve_material(..., shader="<Stem>")`
  preserves Unity property defaults (including `_TimeSpeed = 1.0`).
- **Real-geometry sample renders**: `DiamondHull` (70 unique colours, 0.3188
  non-black) and `Slice` (4185 unique colours, 0.0138 non-black) now render
  with their ported `HullBrush` and `SliceBrush` geometry (`geometry_fallback:
  false`).

## Known gaps / deliberate omissions

- **Unportable shader (1 / 74)**: `Brush/Special/Intersection` uses a Unity
  geometry shader (`#pragma geometry geom` + `SV_PrimitiveID`) for GPU
  collision picking, which WebGPU/WGSL does not support; it resolves to
  `Fallback.wgsl`.
- **Desktop/main, non-audio, NOTOOLKIT shader variants**: mobile shader LOD
  variants, HDR emulated/simple encoding, ODS/selection/audio-reactive keyword
  variants, and Unity SH9 exact ambient evaluation are not ported. Standard*
  shaders use the documented lighting rig in `_common.wgsl`.
- **Layout-only container scripts**: `BlocksBrushScript`,
  `EnvironmentBrushScript`, `PbrBrushScript`, and `SvgBrushScript` exist in
  Unity solely to declare a `VertexLayout` and do not generate stroke geometry
  from control points.
- **Coplanar 2D input for `ConcaveHullBrush` (`QuillPen`)**: Strictly planar XY
  circles produce coplanar points and faithfully return an empty hull from
  `convex_hull_3d`; 3D paths generate full convex-hull geometry.
- **No particle simulation / scene object graph**: `Canvas` is a pose holder;
  strokes generate canvas-local geometry directly. `GeniusParticlesBrush`
  provides geometry and `unpack_particle_quads()` without live animation/sim.
- **`_BumpMap` missing-texture fallback**: neutral flat-normal 1×1 texel
  `(128,128,255)`; all other missing texture slots and `_GlobalNoiseTexture`
  use a white 1×1 fallback.
- **`GeometryPool` omissions**: file-backed/non-resident storage, Unity `Mesh`
  interop, vertex-id streams, FBX export fields behavior, and C++
  `TiltBrushCpp` acceleration.
- **`Stroke` omissions**: batching, selection/copy/undo plumbing (`Recreate`
  returns `MeshData`; `SetParentKeepWorldPosition` is ported).
- **Source tree missing assets**: 3 descriptors reference materials absent from
  the source tree and 13 referenced texture GUIDs are absent (reported in
  `data/extraction_report.json`; 86 textures copied).
- **Duplicate shader name**: `Brush/Special/Intersection` occurs at multiple
  paths (`shaders.json` records primary path + `duplicate_paths`).
- **Arithmetic precision**: Python uses `float64` intermediates packed to
  `float32`/`uint8` in `MeshData`; deterministic within this port, not
  guaranteed bit-identical to Unity C# `float32` builds.
- **Data packaging**: `data/` is resolved relative to the repo root (or
  `OPENBRUSH_DATA_DIR`) and is not bundled inside wheels unless packaged
  separately.

## Verification (local macOS, Apple M2 Max, Metal)

- `pytest -q` (Metal enabled): **122 passed** (0 failed, 0 skipped) across 11
  test modules, including Ink regression checksum
  `c4a50bd2a2f10892da694edad4e1a19f1067a006e0fb4b8d1fb400963795d99d` and
  multi-pass/cull/blend/new-shader smoke tests.
- `python3 examples/dump_brushes.py --all`: **199 meshes** generated across
  100 stroke-generating manifest descriptors, **0 failures** (`ConcaveHull`
  2D XY circle skipped as strictly coplanar `QuillPen`).
- `python3 tools/validate_shaders.py`: **74/74 PASS, 0 FAIL** on Metal
  (including all multi-pass pipelines for `Toon`, `TubeToonInverted`, and
  `Electricity`).
- `python3 examples/render_shader_samples.py`: all updated/new samples
  rendered cleanly with 0 failures (`DiamondHull`: 70 colours / 0.3188;
  `Slice`: 4185 colours / 0.0138; `BubbleWand`: 18728 colours / 0.3499;
  `HypercolorSingleSided`: 764 colours / 0.1491; `AdditiveScrolling`: 0.3345;
  `IntersectionDownsample`: 0.2641; `WigglyGraphiteSingleSided`: 0.1134).
- `python3 examples/render_strokes.py --all --width 128 --height 128`:
  **100/100 PNGs rendered, 0 failures, 0 blank renders** (`DanceFloor` at
  representative `time=0.75`; `ConcaveHull` on slight 3D wave).
- Earlier portability baselines also verified on Vulkan llvmpipe (Mesa 25.2.8)
  and Raspberry Pi 4B V3D 4.2 (Mesa 24.2.8) with `renderer.py` per-draw-slot
  buffer reuse and `on_submitted_work_done_sync()` readback synchronization.
