# Meshing Optimization Report

This report documents the profiling findings, architecture decision, implemented optimizations, benchmarks, and verification results for the stroke meshing pipeline in `open-brush-stroke-gen-py`.

---

## 1. Overview & Baseline

- **Environment**: `aarch64` Linux (Raspberry Pi), Python `3.11.2`, NumPy `2.4.6`, GCC with `-O3` (`-ffp-contract=off`), Cython `3.3.2` (optional build dependency).
- **Benchmark workload**: All **100** manifest stroke-generating brushes replayed via `Pointer(Canvas()).RecreateLineFromMemory(stroke)` on a 500-control-point wavy path (`size=0.15`, `scale=1.0`, `seed=42`).
- **Determinism / correctness suite**: Exact SHA-256 checksums for vertex/index/attribute buffers and AABB bounds across all **113** stroke brushes (100 manifest + 13 hidden/compat) on both the 500-pt wavy path and a 300-pt helix path, plus the recorded `draw_circle` checksum (`c4a50bd2a2f10892da694edad4e1a19f1067a006e0fb4b8d1fb400963795d99d`).
- **Baseline total (100 manifest brushes, 500-pt wavy)**: **`21301.1 ms`**.
- **Final total (compiled Cython + `_cy_accel.pyx`)**: **`4333.5 ms`** (**4.92× faster**), with **0 checksum mismatches**.
- **Final total (pure-Python fallback, no `.so` files)**: **`14928.2 ms`** (**1.43× faster**), with **0 checksum mismatches**.

---

## 2. Identified Performance Bottlenecks

### Algorithmic & Structural Issues

1. **Eager NumPy arrays in `convex_hull._FaceTable`**: `_FaceTable.__init__` always converted `py_points` to a `float64` NumPy array and populated `normals`/`origins`/`alive` on every `add()`, even for tiny ~8–16 vertex `ConcaveHullBrush` windows that never reached `_NUMPY_MIN_WORK = 256`. `_order_horizon` also performed an $O(h^2)$ rescan (`next(e for e in edges if e in remaining)`).
2. **Duplicate `to_mesh_data()` and `recalculate_bounds()` during replay**: `Pointer.RecreateLineFromMemory()` called `ApplyChangesToVisuals()` immediately followed by `FinalizeSolitaryBrush()`, causing `GeometryBrush` to pack `MeshData` and compute bounds twice per stroke (and throw away the first `MeshData`).
3. **Per-element generator allocations in `GeometryPool.NumVerts`**: Growing pools allocated fresh `Vec3(0, 0, 0)` / `Color32(0, 0, 0, 0)` objects per vertex instead of repeating immutable constants.
4. **Unconditional `WriteTrackedList` overhead on `MasterBrush.m_Vertices`**: `QuadStripBrushDistanceUV` paid a Python `__setitem__` call on every vertex write even though only `QuadStripBrushStretchUV` and `QuadStripUnitizedUVBrush` call `take_min_written()`.
5. **Interactive quadratic paths (not altered for batch replay)**: When `ApplyChangesToVisuals()` is called incrementally per control point, `GeometryBrush` repacks the whole `MeshData`, stretch/silhouette/envelope passes rescan segments ($O(N^2)$), and `HullBrush` rebuilds the entire hull ($O(N^2 \log N)$).

### Python-Level Constant-Factor Bottlenecks

6. **Value-object allocation pressure**: Immutable `Vec2`/`Vec3`/`Vec4`/`Quat`/`Color32` arithmetic allocated heap objects in tight loops and re-ran `float()` / `clamp()` checks in `__init__`; several brushes constructed fresh `Color32(...)` objects per vertex; `QuadStripBrush.AppendLeadingQuad` recomputed `HSLColor` backface hue shifts on every quad.
7. **Slow `List[Vec*]` → NumPy packing**: `np.array([(v.x, v.y, v.z) for v in lst], dtype=np.float32)` materialized temporary tuple lists before unboxing into NumPy arrays.
8. **Hot-loop lookup & struct overhead**: `BrushDescriptor.__getattr__` handled most `m_*` tuning fields via dict fallback; `rng._f32()` and `brushes/base._f32()` called module-level `struct.pack`/`unpack`; `Pointer.UpdateLineFromStroke()` repeated attribute lookups and `TrTransform.TRS(...)` per control point.

---

## 3. Why Cython + Pure-Python Fallback Instead of SWIG

SWIG was rejected for this codebase for four reasons:

1. **No existing C/C++ library to wrap**: The reference is Unity C# and Python is the only target, so SWIG would require authoring and maintaining a second full C/C++ implementation plus `.i` interface files.
2. **Determinism drift risk**: Maintaining separate C++ and Python implementations of 18+ brush classes increases the risk of subtle float64/tie-breaking divergence against the recorded checksum invariants.
3. **Fine-grained wrapper overhead**: Wrapping `math3d` types in SWIG while leaving loops in Python adds proxy marshaling overhead on every arithmetic op.
4. **Packaging/NumPy ergonomics**: `numpy.i` typemaps and cross-platform `swig` + compiler toolchains are heavier than modern alternatives.

Using **Cython pure-Python mode (`.py` + `.pxd`) plus a focused `_cy_accel.pyx` kernel module** keeps a single source of truth for the brush classes, uses zero-copy typed memoryviews for NumPy arrays, preserves bit-exact IEEE-754 `float64` semantics, and falls back cleanly to pure Python when unbuilt or when `OPENBRUSH_PURE_PYTHON=1`.

---

## 4. Optimization Phases Implemented

### Step 1 — Pure-Python Optimizations (`21301.1 ms` → `14506.4 ms`, **1.47×**)

- **`src/openbrush/convex_hull.py`**: Made `_FaceTable` NumPy arrays lazy via `_ensure_np()`, inlined small-hull distance math, removed intermediate `Vec3` allocations in `_make_outward_face`, and replaced `_order_horizon`'s $O(h^2)$ start scan with an advancing index.
- **`src/openbrush/geometry_pool.py`**: Replaced generator allocations with `[Vec*.zero] * count` / `[Color32.clear] * count`, and added `_pack_attrs()` using `np.fromiter(chain.from_iterable(map(attrgetter(...), ...)))`.
- **`src/openbrush/brushes/geometry_brush.py` & `src/openbrush/canvas.py`**: Added `GeometryBrush._flush_pending_control_points()` called from `Pointer.RecreateLineFromMemory()` when `ApplyChangesToVisuals` is not overridden (direct `ApplyChangesToVisuals()` calls still build `mesh_data`); dropped duplicate `recalculate_bounds()` calls; inlined tangent orthogonalization in `SetTangent`; reused `Color32` when alpha is unchanged.
- **`src/openbrush/brushes/master_brush.py`, `quad_strip.py`, `quad_strip_variants.py`**: Added `MasterBrush(track_vertices=...)` (default `True` for backwards compatibility), setting `_track_vertices = False` on `QuadStripBrushDistanceUV` and `True` on `StretchUV`/`UnitizedUV`; cached backface hue-shifted `Color32` per stroke; reused `_pack_attrs()`; skipped unchanged alpha and cached per-triple `Color32` in `DistanceUV`.
- **`src/openbrush/catalog.py`, `rng.py`, `brushes/base.py`, `math3d.py`**: Populated `BrushDescriptor._DEFAULTS` directly on instances; precompiled `struct.Struct` helpers; inlined `Color32.__init__` clamping; added `object.__new__`-based fast constructors (`_vec2`/`_vec3`/`_vec4`/`_quat`) while keeping exact IEEE-754 `float64` op order.
- **`src/openbrush/brushes/hull.py`, `tube.py`, `slice.py`, `square.py`, `tetra.py`**: Reused immutable `Color32` / `_HALF_UV`, cached opaque colors, and avoided unused `Vec3`/`Vec4` allocations in `TubeBrush.AppendVert`.

### Step 2 — Cython Pure-Python Mode (`.py` + `.pxd`) (`21301.1 ms` → `10030.2 ms`, **2.12×**)

- **Build configuration**: Added `setup.py`, `cython = ["cython>=3.0"]` in `pyproject.toml`, and build-artifact ignores (`*.c`, `*.so`, `*.pyd`, `build/`, `*.egg-info/`) in `.gitignore`.
- **Core modules compiled (4)**: `math3d`, `rng`, `convex_hull`, `geometry_pool` with companion `.pxd` files (`cdef class` extension types for `Vec2`/`Vec3`/`Vec4`/`Quat`/`TrTransform`/`Color`/`Color32`/`StatelessRng`/`_FaceTable`, native C float32 rounding in `rng._f32`, memoryview loops in `convex_hull`).
- **Hot brush modules compiled (15)**: `master_brush`, `base`, `quad_strip`, `quad_strip_variants`, `geometry_brush`, `tube`, `hull`, `flat`, `thick`, `spray`, `midpoint_spray`, `particles`, `slice`, `square`, `tetra` (with `.pxd` companions for `base`, `quad_strip`, `quad_strip_variants`, `geometry_brush`, `tube`, `hull`).
- **Key Cython 3.3 compatibility fixes**:
  - `annotation_typing=False` in `setup.py` to support `from __future__ import annotations` alongside `.pxd` C types.
  - Removed module-level `cpdef lerp`/`lerp_unclamped`/`approximately` from `math3d.pxd` to avoid colliding with `@staticmethod` methods on `Vec2`/`Vec3`/`TrTransform`/`Color`.
  - Replaced `__rmul__ = __mul__` with explicit `def __rmul__` on `Vec2`/`Vec3`/`Vec4`, and bound class constants on `cdef class` types via `tp_dict` + `PyType_Modified` (`_set_class_const`).
  - Replaced `Seed = seed` property alias in `rng.py` with an explicit `@property def Seed`.
  - Guarded `geometry_pool` list-typed packers with `type(lst) is list` because Cython's `list` parameter check is `PyList_CheckExact` (later generalized in `_cy_accel.pyx`).

### Step 3 — C-Level Acceleration Kernels (`src/openbrush/_cy_accel.pyx`) (`21301.1 ms` → `4333.5 ms`, **4.92×**)

All imports from `_cy_accel` are wrapped in `try/except ImportError:` so pure-Python fallback remains seamless.

- **Typed attribute packers**: `pack_vec2_cy`, `pack_vec3_cy`, `pack_vec4_cy`, `pack_color32_cy` using `PyList_Check` + `PyList_GET_ITEM` + contiguous `float[:, ::1]` / `unsigned char[:, ::1]` memoryviews (supports both `list` and `WriteTrackedList`, clearing the 13 `geometry_pool` Cython performance hints).
- **Pure-C 3D Quickhull**: `convex_hull_3d_cy` with dynamic `malloc`/`realloc` arrays, open-addressed `uint64_t` edge-multiplicity hash table, $O(h)$ tail-linked horizon ordering preserving insertion order, strict `>` tie-breaking, left-to-right centroid sum, and `finally:` cleanup. `convex_hull.py` retains `_DEFAULT_NUMPY_MIN_WORK` and `_USE_CY_HULL` so monkeypatching `_NUMPY_MIN_WORK` continues to test `_FaceTable` directly.
- **`BaseBrushScript` / `QuadStrip*` kernels**: `compute_surface_frame_new_cy`, `mirror_quad_face_cy`, `mirror_tangents_cy`, `compute_tangent_space_for_quads_cy`, `quad_strip_append_leading_quad_cy`, `quad_strip_distance_uv_segment_cy`, `quad_strip_stretch_uv_flush_cy`, and `quad_strip_unitized_uv_cy`, using refcount-safe `Py_INCREF` + `PyList_SetItem` and single-commit `WriteTrackedList._min_written` tracking.
- **`TubeBrush` kernels**: `tube_make_cap_verts_cy`, `tube_make_closed_circle_soft_cy`, `tube_make_closed_circle_hard_cy`, `tube_stretch_uvs_segment_cy`, and `tube_modify_silhouette_segment_cy` (all 5 shape modifiers including `LoftedProfile`).
- **`Pointer.UpdateLineFromStroke` hoisting (`src/openbrush/canvas.py`)**: Hoisted loop-invariant checks/lookups and replaced `TrTransform.TRS(...)` with `TrTransform(...)`.
- **Strict IEEE-754 rounding (`-ffp-contract=off` / `/fp:precise`)**: Initial `aarch64` `-O3` compilation emitted 185 `fmadd`/`fmsub` instructions in `_cy_accel.so`, causing a 1-ULP (`8.6e-19`) rounding difference on a near-tie `ConcaveHull` window (call 486: `3.5823129631918846e-05` vs `3.582312963191971e-05`). Adding `-ffp-contract=off` in `setup.py` eliminated the mismatch completely (**0/113**). *(Note: only `_cy_accel.so` was rebuilt with `-ffp-contract=off` in this session; the other 19 `.so` files already passed 0/113, and any fresh `setup.py` build applies the flag to all 20 extensions.)*

---

## 5. Benchmark Progression

100 manifest stroke brushes, 500-control-point wavy stroke, `aarch64` Python 3.11.2 (ms, lower is better):

| Class | Original | Step 1 (Py) | Step 2 (`.py`/`.pxd`) | Step 3 (`_cy_accel.pyx`) | Total Speedup |
| --- | ---: | ---: | ---: | ---: | ---: |
| `QuadStripBrushDistanceUV` (20) | 5671.3 | 3385.2 | 2452.3 | **768.0** | **7.38×** |
| `HullBrush` (6) | 3989.9 | 3425.1 | 2189.6 | **575.2** | **6.94×** |
| `QuadStripUnitizedUVBrush` (1) | 257.4 | 200.3* | 139.2 | **40.8** | **6.31×** |
| `ConcaveHullBrush` (1) | 854.3 | 382.4 | 278.7 | **148.2** | **5.77×** |
| `TubeBrush` (25) | 4739.4 | 2713.5 | 1886.1 | **993.3** | **4.77×** |
| `QuadStripBrushStretchUV` (22) | 3791.0 | 3112.3 | 2095.5 | **974.9** | **3.89×** |
| `SprayBrush` (5) | 554.0 | 293.8 | 227.2 | **185.6** | **2.99×** |
| `MidpointPlusLifetimeSprayBrush` (3) | 333.2 | 188.0 | 133.7 | **116.3** | **2.87×** |
| `SquareBrush` (1) | 69.5 | 39.0 | 29.5 | **24.6** | **2.83×** |
| `ThickGeometryBrush` (1) | 79.5 | 49.9 | 35.7 | **29.8** | **2.66×** |
| `FlatGeometryBrush` (6) | 486.6 | 281.5 | 244.8 | **198.2** | **2.45×** |
| `SliceBrush` (1) | 45.3 | 30.4 | 25.0 | **23.4** | **1.94×** |
| `Square3DPrintBrush` (1) | 80.5 | 61.0 | 52.5 | **44.8** | **1.80×** |
| `GeniusParticlesBrush` (7) | 349.2 | 264.8 | 240.2 | **210.4** | **1.66×** |
| **Total (100 manifest brushes)** | **21301.1** | **14506.4** | **10030.2** | **4333.5** | **4.92×** |

\*5-run median for `Wireframe` in Step 1 (single-run sweep reading was 279.5 ms due to GC/timing jitter).

---

## 6. Build, Fallback & Verification

### Building & Disabling Extensions

```bash
# Optional Cython build (all 20 extensions, parallelized across 4 cores)
python3 setup.py build_ext --inplace -j 4

# Or install with optional Cython dependency
pip install -e ".[cython]"

# Skip Cython compilation in setup.py (pure-Python build)
OPENBRUSH_PURE_PYTHON=1 python3 setup.py --name
```

### Verification Results

- **New invariant tests added to `tests/test_performance_invariants.py`**:
  - `test_convex_hull_face_table_lazy_numpy`
  - `test_quad_strip_distance_uv_avoids_write_tracked_list`
  - `test_recreate_line_from_memory_matches_apply_then_finalize`
  - `test_math3d_cdef_class_compatibility`
  - `test_compiled_and_pure_python_fallback_agree`
  - `test_convex_hull_cy_matches_python_and_numpy` (5 parametrized clouds: `gauss`, `grid`, `sphere`, `dupes`, `small`)
- **Compiled mode (20 `.so` extensions loaded)**:
  - **212 passed, 0 failed** (non-render suite via offline pytest-compatible runner).
  - **0 mismatches** across all **113 stroke brushes** (500-pt wavy + 300-pt helix) and `draw_circle` (`c4a50bd2a2f10892da694edad4e1a19f1067a006e0fb4b8d1fb400963795d99d`).
- **Pure-Python fallback (all 20 `.so` files temporarily moved aside)**:
  - **212 passed, 0 failed** and **0 mismatches** across all **113 stroke brushes** and `draw_circle` (`14928.2 ms`).
- **Not run in this environment**: `tests/test_render.py` (`wgpu` and `pytest` are not installed in `/usr/bin/python3`, and there is no network access in the sandbox). Run `pytest` (including `test_render.py`) in an environment with `pytest` and `wgpu` installed.
