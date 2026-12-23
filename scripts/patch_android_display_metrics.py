#!/usr/bin/env python3
"""Use LÖVE's logical graphics viewport for the original game's Android buffers."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
TARGET = ROOT / "Engine" / "GameSetup.lua"
ANCHOR = "  local w, h = love.window.getMode()\n"
LOGICAL_BLOCK = """  -- Android SDL reports physical window pixels from getMode(), while
  -- LÖVE draws in its DPI-scaled logical coordinate space. The original
  -- game sizes UI and render buffers from _Screen, so use draw dimensions.
  if love._os == "Android" and love.graphics
      and type(love.graphics.getDimensions) == "function" then
    local logicalWidth, logicalHeight = love.graphics.getDimensions()
    if type(logicalWidth) == "number" and type(logicalHeight) == "number"
        and logicalWidth > 0 and logicalHeight > 0 then
      w, h = logicalWidth, logicalHeight
    end
  end
"""

def main() -> None:
    if not TARGET.is_file() or TARGET.is_symlink():
        raise SystemExit(f"Missing or unsafe GameSetup source: {TARGET}")
    source = TARGET.read_text(encoding="utf-8")
    count = source.count(LOGICAL_BLOCK)
    if count == 0:
        if source.count(ANCHOR) != 1:
            raise SystemExit(f"Expected exactly one GameSetup window-size anchor, found {source.count(ANCHOR)}")
        if "love.graphics.getDimensions()" in source or "logicalWidth" in source or "surfaceWidth" in source:
            raise SystemExit("Unrecognized Android viewport override; refusing unsafe edit.")
        source = source.replace(ANCHOR, ANCHOR + LOGICAL_BLOCK, 1)
        TARGET.write_text(source, encoding="utf-8")
        print("Applied Android logical-viewport fix using love.graphics.getDimensions().")
    elif count != 1:
        raise SystemExit(f"Expected one logical viewport block, found {count}")
    else:
        print("Android logical-viewport fix already present.")

    verified = TARGET.read_text(encoding="utf-8")
    if verified.count(LOGICAL_BLOCK) != 1:
        raise SystemExit("Android logical viewport block verification failed.")
    if verified.index(LOGICAL_BLOCK) < verified.index(ANCHOR):
        raise SystemExit("Logical viewport block is not after the original getMode call.")
    if verified.index("w, h = logicalWidth, logicalHeight") > verified.index("_Screen.width = w"):
        raise SystemExit("Logical dimensions are not applied before _Screen is updated.")
    print("Verified: _Screen and original render buffers use LÖVE logical draw dimensions; original artwork and final blit remain unchanged.")

if __name__ == "__main__":
    main()
