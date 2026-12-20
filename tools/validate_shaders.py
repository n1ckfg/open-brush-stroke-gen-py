#!/usr/bin/env python3
"""Validate all WGSL shader bodies in src/openbrush/render/shaders/.

Each ``*.wgsl`` body (excluding ``_common.wgsl``) is assembled with the
verbatim ``_common.wgsl`` preamble and compiled through wgpu/naga by creating
a shader module and a render pipeline bound to the fixed layouts used by the
renderer. Prints one ``PASS <name>`` / ``FAIL <name>: ...`` line per shader and
exits 1 if any shader fails.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from openbrush.render import renderer as _renderer  # noqa: E402
from openbrush.render import shaders as _shaders  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "names",
        nargs="*",
        help="Optional shader names to validate (default: all bodies).",
    )
    args = ap.parse_args(argv)

    names = args.names if args.names else _shaders.shader_names()
    if not names:
        print("No shaders found", file=sys.stderr)
        return 1

    adapter = _renderer.request_adapter_sync()
    info = getattr(adapter, "info", None)
    if info is not None:
        print(f"wgpu adapter: {info}")
    device = adapter.request_device_sync()
    results = _shaders.validate_and_report(device, names=names, verbose=True)
    failed = [n for n, status in results.items() if status != "PASS"]
    print(
        f"\nValidated {len(results)} shader(s): "
        f"{len(results) - len(failed)} PASS, {len(failed)} FAIL"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
