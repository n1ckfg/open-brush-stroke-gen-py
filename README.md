# open-brush-stroke-gen-py

Cross-platform Python + wgpu port of the Open Brush / Tilt Brush stroke-generator
Unity extraction (`open-brush-stroke-gen-only`): deterministic stroke geometry
generation from control points, the brush catalog extracted from the Unity
assets, and an offscreen wgpu renderer driven by WGSL ports of the Unity shaders.

The C# repository is the behavioral specification. `docs/PORT_STATUS.md` records
the C#-file → Python-module map, coverage tables, verification results and
deliberate omissions.

## Layout

```text
src/openbrush/
  math3d.py            Vec3/Quat/Mat4/TrTransform/Color/HSLColor (Unity semantics)
  rng.py               StatelessRng (lowbias32 deterministic salted PRNG)
  geometry_pool.py     VertexLayout/Semantic/GeometryPool + MeshData
  catalog.py           BrushDescriptor + BrushCatalog over data/*.json
  canvas.py            Canvas/Pointer replay subset
  stroke.py            ControlPoint/StrokeData/Stroke (Recreate → MeshData)
  export.py            OBJ export
  brushes/             BaseBrushScript, GeometryBrush, Flat, Thick, Tube, Spray,
                       MidpointPlusLifetimeSpray, GeniusParticles, QuadStrip family
  render/              wgpu offscreen renderer (camera, shaders, renderer)
    shaders/_common.wgsl   shared Frame/Material uniforms, textures, helpers
    shaders/<Name>.wgsl    one body per ported Unity shader (vs_main/fs_main)
    shaders/registry.json  ported shader registry
data/                  catalog.json, materials.json, shaders.json, textures/
tools/                 extract_assets.py (Unity YAML → data/), validate_shaders.py
examples/              draw_circle, dump_brushes, render_strokes, render_shader_samples
tests/                 pytest suite (geometry, catalog, renderer, shaders)
docs/PORT_STATUS.md    port status, coverage, gaps
```

## Install / test

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e . wgpu==0.33.0 numpy pillow pytest
python -m pytest -q
```

Rendering needs a working Vulkan/GL adapter (wgpu picks one); adapter-dependent
tests skip cleanly if none exists. Verified on Vulkan llvmpipe (Mesa 25.2) and
Raspberry Pi V3D 4.2 (Mesa 24.2).

## Examples

```bash
python examples/draw_circle.py                 # Ink circle → examples/output/draw_circle.obj
python examples/dump_brushes.py --all          # generate meshes for every implemented brush
python examples/render_strokes.py              # render curated brushes → PNGs
python examples/render_shader_samples.py       # one PNG + stats JSON per ported shader
python tools/validate_shaders.py               # naga + pipeline validation for all WGSL shaders
python tools/extract_assets.py --source ../open-brush-stroke-gen-only   # refresh data/
```

## Coverage summary

- Brush catalog: 121 descriptors (108 manifest + 13 hidden compat); 90 manifest
  descriptors generate geometry (all wired QuadStrip*, Flat, Thick, Tube, Spray,
  MidpointPlusLifetimeSpray, GeniusParticles classes).
- Shaders: 70 WGSL shaders validate PASS (12 shared base + 57 brush shaders +
  Fallback); 57 sample render stats in `examples/output/shaders/`.
- Stubs: Hull/ConcaveHull (needs MIConvexHull), Square/Slice/Square3DPrint/
  Printable/Tetra, and layout-only Blocks/Pbr/Svg/Environment scripts.

## Notes

- Renderer reuses per-draw-slot GPU buffers/bind groups and waits for submitted
  work before readback; freshly created resources/destroyed buffers caused
  intermittent blank frames on V3D.
- Shaders port the desktop/main branch of each Unity shader; audio-reactive and
  mobile-variant keywords are out of scope.
- Do not commit without explicit instruction.
