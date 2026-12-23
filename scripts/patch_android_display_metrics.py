#!/usr/bin/env python3
"""Keep GameSetup and SDL window-adapter buffers in LÖVE logical drawing coordinates."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
TARGET = ROOT / "Engine" / "GameSetup.lua"
COMPAT = ROOT / "AndroidCompatibility.lua"
ANCHOR = "  local w, h = love.window.getMode()\n"
LEGACY_LOGICAL_BLOCK = """  -- Android SDL reports physical window pixels from getMode(), while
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
LOGICAL_BLOCK = """  -- Preserve the physical design viewport before switching _Screen to
  -- LÖVE's DPI-scaled logical drawing dimensions. UI positions in the
  -- original menu are authored in this physical coordinate space.
  if love._os == "Android" then
    love._androidPhysicalWidth = w
    love._androidPhysicalHeight = h
  end
  if love._os == "Android" and love.graphics
      and type(love.graphics.getDimensions) == "function" then
    local logicalWidth, logicalHeight = love.graphics.getDimensions()
    if type(logicalWidth) == "number" and type(logicalHeight) == "number"
        and logicalWidth > 0 and logicalHeight > 0 then
      w, h = logicalWidth, logicalHeight
    end
  end
"""
PHYSICAL_MODE_READ = "local actualWidth, actualHeight = love.window.getMode()"
LOGICAL_MODE_READ = "local actualWidth, actualHeight = love.graphics.getDimensions()"

def patch_game_setup() -> None:
    if not TARGET.is_file() or TARGET.is_symlink():
        raise SystemExit(f"Missing or unsafe GameSetup source: {TARGET}")
    source = TARGET.read_text(encoding="utf-8")
    count = source.count(LOGICAL_BLOCK)
    legacy_count = source.count(LEGACY_LOGICAL_BLOCK)
    if count == 0 and legacy_count == 1:
        source = source.replace(LEGACY_LOGICAL_BLOCK, LOGICAL_BLOCK, 1)
        TARGET.write_text(source, encoding="utf-8")
        print("Updated GameSetup to preserve physical design dimensions for UI coordinate mapping.")
    elif count == 0 and legacy_count == 0:
        if "love.graphics.getDimensions()" in source or "logicalWidth" in source or "surfaceWidth" in source:
            raise SystemExit("Unrecognized GameSetup viewport override; refusing unsafe edit.")
        if source.count(ANCHOR) != 1:
            raise SystemExit(f"Expected exactly one GameSetup window-size anchor, found {source.count(ANCHOR)}")
        source = source.replace(ANCHOR, ANCHOR + LOGICAL_BLOCK, 1)
        TARGET.write_text(source, encoding="utf-8")
        print("Applied GameSetup Android logical-viewport fix.")
    elif count != 1 or legacy_count != 0:
        raise SystemExit(f"Expected one logical viewport block and no legacy block; found current={count}, legacy={legacy_count}")
    else:
        print("GameSetup logical viewport and physical design dimensions already preserved.")

    verified = TARGET.read_text(encoding="utf-8")
    if verified.count(LOGICAL_BLOCK) != 1:
        raise SystemExit("GameSetup logical viewport block verification failed.")
    if verified.index(LOGICAL_BLOCK) < verified.index(ANCHOR):
        raise SystemExit("Logical viewport block is not after the original getMode call.")
    if verified.index("w, h = logicalWidth, logicalHeight") > verified.index("_Screen.width = w"):
        raise SystemExit("Logical dimensions are not applied before _Screen is updated.")

def patch_android_compatibility() -> None:
    if not COMPAT.is_file() or COMPAT.is_symlink():
        raise SystemExit(f"Missing or unsafe Android compatibility source: {COMPAT}")
    source = COMPAT.read_text(encoding="utf-8")
    old_count = source.count(PHYSICAL_MODE_READ)
    new_count = source.count(LOGICAL_MODE_READ)
    if old_count == 2 and new_count == 0:
        source = source.replace(PHYSICAL_MODE_READ, LOGICAL_MODE_READ)
        COMPAT.write_text(source, encoding="utf-8")
        print("Patched both Android setMode adapter paths to retain LÖVE logical draw dimensions.")
    elif old_count == 0 and new_count == 2:
        print("Android setMode adapter already uses logical draw dimensions.")
    else:
        raise SystemExit(
            "Unexpected AndroidCompatibility viewport adapter: "
            f"physical reads={old_count}, logical reads={new_count}; refusing unsafe edit."
        )

    verified = COMPAT.read_text(encoding="utf-8")
    if verified.count(PHYSICAL_MODE_READ) != 0 or verified.count(LOGICAL_MODE_READ) != 2:
        raise SystemExit("AndroidCompatibility logical viewport verification failed.")

def main() -> None:
    patch_game_setup()
    patch_android_compatibility()
    print("Verified: GameSetup and both Android setMode adapter paths use LÖVE logical draw dimensions.")

if __name__ == "__main__":
    main()
