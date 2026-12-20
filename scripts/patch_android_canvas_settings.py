#!/usr/bin/env python3
"""Translate original positional LÖVE 0.9 canvas arguments to LÖVE 11 settings tables."""
from __future__ import annotations
import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
TARGET = ROOT / "Engine" / "RenderingSystem.lua"
if not TARGET.is_file() or TARGET.is_symlink():
    raise SystemExit("Missing or unsafe original Engine/RenderingSystem.lua")
source = TARGET.read_text(encoding="utf-8")

patterns = (
    (re.compile(r'love\\.graphics\\.newCanvas\\(([^,\\n]+),\\s*([^,\\n]+),\\s*"normal",\\s*_FSAA\\)'),
     r'love.graphics.newCanvas(\\1, \\2, {format = "normal", msaa = _FSAA})', 8, "_FSAA"),
    (re.compile(r'love\\.graphics\\.newCanvas\\(([^,\\n]+),\\s*([^,\\n]+),\\s*"normal",\\s*0\\)'),
     r'love.graphics.newCanvas(\\1, \\2, {format = "normal", msaa = 0})', 8, "zero MSAA"),
)
for pattern, replacement, expected, label in patterns:
    count = len(pattern.findall(source))
    if count == 0:
        marker = '{format = "normal", msaa = _FSAA}' if label == "_FSAA" else '{format = "normal", msaa = 0}'
        if marker in source:
            continue
        raise SystemExit(f"No recognized {label} canvas calls found; refusing to guess.")
    if count != expected:
        raise SystemExit(f"Expected exactly {expected} original {label} canvas calls; found {count}.")
    source, replaced = pattern.subn(replacement, source)
    if replaced != expected:
        raise SystemExit(f"Could not convert all {label} canvas calls.")

if re.search(r'love\\.graphics\\.newCanvas\\([^\\n]*,\\s*"normal",', source):
    raise SystemExit("Legacy positional newCanvas arguments remain in RenderingSystem.lua.")
if source.count('{format = "normal", msaa = _FSAA}') != 8 or source.count('{format = "normal", msaa = 0}') != 8:
    raise SystemExit("Converted canvas settings count failed verification.")
TARGET.write_text(source, encoding="utf-8")
print("Converted and verified all 16 original RenderingSystem canvas calls for LÖVE 11.5.")
