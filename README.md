# open-brush-stroke-gen-py

Cross-platform Python + wgpu port of the Open Brush / Tilt Brush
stroke-generator: stroke geometry generation from control points, the brush
catalog extracted from the Unity assets, and a wgpu renderer driven by WGSL
ports of the Unity shaders.

## Layout

```text
src/openbrush/
  math3d.py            Vec3/Quat/Mat4/TrTransform/Color/HSLColor (Unity semantics)
  rng.py               StatelessRng (lowbias32 deterministic salted PRNG)
  convex_hull.py       Deterministic 3D Quickhull (used by Hull/ConcaveHull)
  geometry_pool.py     VertexLayout/Semantic/GeometryPool + MeshData
  catalog.py           BrushDescriptor + BrushCatalog over data/*.json
  canvas.py            Canvas/Pointer replay subset
  stroke.py            ControlPoint/StrokeData/Stroke (Recreate → MeshData)
  export.py            OBJ export
  _cy_accel.pyx        Optional Cython acceleration kernels (with *.pxd companions)
  brushes/             BaseBrushScript, MasterBrush, QuadStrip family,
                       GeometryBrush, Flat, Thick, Tube, Spray,
                       MidpointPlusLifetimeSpray, GeniusParticles,
                       Hull/ConcaveHull, Slice, Square/Square3DPrint/Printable,
                       Tetra/BubbleWand, layout-only Blocks/Environment/Pbr/Svg
  render/              wgpu offscreen renderer (camera, shaders, renderer)
    shaders/_common.wgsl   shared Frame/Material uniforms, textures, helpers
    shaders/<Name>.wgsl    one body per ported Unity shader + Fallback.wgsl
                           (vs_main/fs_main, plus multi-pass entry points)
    shaders/registry.json  ported shader registry
data/                  catalog.json, materials.json, shaders.json,
                       extraction_report.json, textures/
tools/                 extract_assets.py (Unity YAML → data/), validate_shaders.py
examples/              draw_circle, dump_brushes, render_strokes, render_shader_samples
tests/                 pytest suite (geometry, catalog, renderer, shaders)
setup.py               optional Cython extension build
ARCHITECTURE.md        system architecture and data flow
docs/PORT_STATUS.md    port status, coverage, gaps
docs/REPORT_OPTIMIZATION.md  profiling and Cython optimization report
```

## Install / test

Requires Python >= 3.10.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[render,test]"   # verified with wgpu==0.33.0
python -m pytest -q
```

Optional Cython acceleration (falls back to pure Python automatically if
unbuilt or when `OPENBRUSH_PURE_PYTHON=1`):

```bash
pip install -e ".[cython]"
python setup.py build_ext --inplace
```

## Examples

```bash
python examples/draw_circle.py                 # Ink circle → examples/output/draw_circle.obj
python examples/dump_brushes.py --all          # validate meshes for every stroke-generating manifest brush
python examples/render_strokes.py              # render curated brushes → PNGs
python examples/render_shader_samples.py       # PNG + stats JSON for 7 default shaders (or pass ShaderName ...)
python tools/validate_shaders.py               # naga + pipeline validation for all WGSL shaders
python tools/extract_assets.py --source ../open-brush-stroke-gen-only   # refresh data/ (requires Unity checkout)
```


