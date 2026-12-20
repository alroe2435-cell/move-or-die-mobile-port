#!/usr/bin/env python3
"""Replace removed LÖVE 0.9 Canvas:clear calls with the LÖVE 11.5 renderTo API."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
TARGET = ROOT / "Engine" / "RenderingSystem.lua"
if not TARGET.is_file() or TARGET.is_symlink():
    raise SystemExit("Missing or unsafe original Engine/RenderingSystem.lua")

source = TARGET.read_text(encoding="utf-8")
expected = {"rainbowBuffer": 4, "SpotBuffer": 2}

for canvas, count_expected in expected.items():
    pattern = re.compile(
        rf"(?m)^(\s*){re.escape(canvas)}:clear\(([^()\n]*)\)\s*$"
    )
    count = len(pattern.findall(source))
    if count == 0:
        marker = f"{canvas}:renderTo(function() love.graphics.clear("
        if source.count(marker) == count_expected:
            continue
        raise SystemExit(
            f"Expected {count_expected} original {canvas}:clear calls or their converted form; found {count}."
        )
    if count != count_expected:
        raise SystemExit(
            f"Expected exactly {count_expected} original {canvas}:clear calls; found {count}. Refusing to guess."
        )

    def replace(match: re.Match[str]) -> str:
        indent, arguments = match.groups()
        return (
            f"{indent}{canvas}:renderTo(function() "
            f"love.graphics.clear({arguments}) end)"
        )

    source, replaced = pattern.subn(replace, source)
    if replaced != count_expected:
        raise SystemExit(f"Could not convert all {canvas}:clear calls.")

remaining = re.findall(r"(?m)^\s*(?:rainbowBuffer|SpotBuffer):clear\(", source)
if remaining:
    raise SystemExit("Legacy Canvas:clear calls remain in RenderingSystem.lua.")

for canvas, count_expected in expected.items():
    converted = source.count(f"{canvas}:renderTo(function() love.graphics.clear(")
    if converted != count_expected:
        raise SystemExit(
            f"Converted {canvas} call count mismatch: expected {count_expected}, found {converted}."
        )

TARGET.write_text(source, encoding="utf-8")
print("Converted and verified all 6 original Canvas:clear calls for LÖVE 11.5.")
