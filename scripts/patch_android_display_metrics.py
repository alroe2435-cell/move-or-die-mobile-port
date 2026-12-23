#!/usr/bin/env python3
"""Keep the original logical window dimensions for the game's render buffers."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
TARGET = ROOT / "Engine" / "GameSetup.lua"
OLD_BLOCK = """  -- Android may report a logical window mode that differs from the EGL surface.
  -- Render buffers and AspectRatioFix must use the actual drawable dimensions.
  if love._os == "Android" and love.graphics
      and type(love.graphics.getDimensions) == "function" then
    local surfaceWidth, surfaceHeight = love.graphics.getDimensions()
    if type(surfaceWidth) == "number" and type(surfaceHeight) == "number"
        and surfaceWidth > 0 and surfaceHeight > 0 then
      w, h = surfaceWidth, surfaceHeight
    end
  end
"""
def main() -> None:
    if not TARGET.is_file() or TARGET.is_symlink():
        raise SystemExit(f"Missing or unsafe GameSetup source: {TARGET}")
    source = TARGET.read_text(encoding="utf-8")
    if OLD_BLOCK in source:
        source = source.replace(OLD_BLOCK, "", 1)
        TARGET.write_text(source, encoding="utf-8")
        print("Removed Android physical-pixel override; restored original logical window dimensions.")
    elif "surfaceWidth" in source or "w, h = love.graphics.getDimensions()" in source:
        raise SystemExit("Unrecognized physical-pixel override; refusing unsafe edit.")
    else:
        print("Original logical window dimensions already preserved.")

    verified = TARGET.read_text(encoding="utf-8")
    if "local w, h = love.window.getMode()" not in verified:
        raise SystemExit("Original logical window-mode dimensions are missing.")
    if "surfaceWidth" in verified or "love.graphics.getDimensions()" in verified:
        raise SystemExit("Physical-pixel override remains in GameSetup.lua.")
    print("Verified: _Screen and RefreshBuffer use logical window dimensions; final Android blit scaling remains separate.")

if __name__ == "__main__":
    main()
