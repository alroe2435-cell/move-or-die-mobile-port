#!/usr/bin/env python3
"""Restore the real TouchOverlay module when the decompiler emitted a no-op stub."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def module_is_complete(source: str) -> bool:
    """Require all methods called by GameSetup and a returned module table."""
    for method in ("render", "update", "endUpdate"):
        patterns = (
            rf"\\bfunction\\s+TouchOverlay\\s*[:.]\\s*{method}\\s*\\(",
            rf"\\bTouchOverlay\\s*[:.]\\s*{method}\\s*=\\s*function\\b",
        )
        if not any(re.search(pattern, source) for pattern in patterns):
            return False
    return re.search(r"\\breturn\\s+TouchOverlay\\b", source) is not None


def compile_source(path: Path) -> subprocess.CompletedProcess[str]:
    """Compile source with the same LuaJIT toolchain used by the Android build."""
    with tempfile.NamedTemporaryFile(suffix=".luac") as output:
        return subprocess.run(
            ["luajit", "-b", str(path), output.name],
            capture_output=True,
            text=True,
            check=False,
        )


def recover(root: Path) -> str:
    lua_path = root / "Engine" / "TouchOverlay.lua"
    sibling_path = root / "Engine" / "TouchOverlay.luac"
    if not lua_path.is_file() or not sibling_path.is_file():
        raise RuntimeError("TouchOverlay.lua/.luac source pair is missing; refusing to package.")

    current_bytes = lua_path.read_bytes()
    current_text = current_bytes.decode("utf-8", errors="replace")
    if module_is_complete(current_text):
        check = compile_source(lua_path)
        if check.returncode == 0:
            return "TouchOverlay.lua already contains the complete, compile-valid module."

    sibling_bytes = sibling_path.read_bytes()
    if sibling_bytes.startswith(b"\\x1bLJ"):
        raise RuntimeError("TouchOverlay.luac is binary LuaJIT bytecode, not recoverable source.")
    try:
        sibling_text = sibling_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise RuntimeError("TouchOverlay.luac is not readable UTF-8 Lua source.") from exc

    if not module_is_complete(sibling_text):
        raise RuntimeError(
            "TouchOverlay.luac does not expose render/update/endUpdate and return TouchOverlay; "
            "refusing an unsafe replacement."
        )
    sibling_check = compile_source(sibling_path)
    if sibling_check.returncode != 0:
        raise RuntimeError(
            "TouchOverlay.luac failed LuaJIT 2.1 compilation: "
            + sibling_check.stdout[-1200:]
            + sibling_check.stderr[-1200:]
        )

    lua_path.write_bytes(sibling_bytes)
    promoted_check = compile_source(lua_path)
    if promoted_check.returncode != 0:
        lua_path.write_bytes(current_bytes)
        raise RuntimeError(
            "Recovered TouchOverlay.lua failed LuaJIT 2.1 compilation; original file restored. "
            + promoted_check.stdout[-1200:]
            + promoted_check.stderr[-1200:]
        )
    return "Recovered Engine/TouchOverlay.lua from its verified readable .luac sibling."


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("work/game_root"))
    args = parser.parse_args()
    try:
        print(recover(args.root))
    except RuntimeError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
