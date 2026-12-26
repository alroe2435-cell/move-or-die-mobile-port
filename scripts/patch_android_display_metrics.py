#!/usr/bin/env python3
"""Keep GameSetup in LÖVE logical coordinates and retain true Android pixel dimensions."""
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

PREVIOUS_LOGICAL_BLOCK = """  -- Preserve the physical design viewport before switching _Screen to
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

LOGICAL_BLOCK = """  -- Android getMode() is DPI-scaled on LÖVE 11.5, so it is NOT the
  -- physical design viewport. Convert the logical drawable dimensions back
  -- to pixels before _Screen is changed to logical drawing coordinates.
  if love._os == "Android" and love.graphics
      and type(love.graphics.getDimensions) == "function" then
    local logicalWidth, logicalHeight = love.graphics.getDimensions()
    if type(logicalWidth) == "number" and type(logicalHeight) == "number"
        and logicalWidth > 0 and logicalHeight > 0 then
      local pixelWidth, pixelHeight
      if love.window and type(love.window.toPixels) == "function" then
        pixelWidth, pixelHeight = love.window.toPixels(logicalWidth, logicalHeight)
      elseif love.window and type(love.window.getDPIScale) == "function" then
        local dpiScale = love.window.getDPIScale()
        if type(dpiScale) == "number" and dpiScale > 0 then
          pixelWidth, pixelHeight = logicalWidth * dpiScale, logicalHeight * dpiScale
        end
      end
      if type(pixelWidth) == "number" and type(pixelHeight) == "number"
          and pixelWidth > 0 and pixelHeight > 0 then
        love._androidPhysicalWidth = pixelWidth
        love._androidPhysicalHeight = pixelHeight
        print("[AndroidCompatibility] Physical design viewport from DPI conversion "
          .. tostring(pixelWidth) .. "x" .. tostring(pixelHeight)
          .. "; logical viewport " .. tostring(logicalWidth) .. "x" .. tostring(logicalHeight))
      else
        print("[AndroidCompatibility] WARNING: LÖVE pixel/DPI conversion unavailable; "
          .. "physical UI coordinate mapping cannot be applied.")
      end
      w, h = logicalWidth, logicalHeight
    end
  end
"""

# The Android setMode wrapper must read the already-created logical drawable first.
# getMode is only a defensive fallback; it must never be treated as physical pixels.
LOGICAL_DRAW_READ = "pcall(love.graphics.getDimensions)"
MODE_FALLBACK_READ = "pcall(love.window.getMode)"

def patch_android_compatibility() -> None:
    if not COMPAT.is_file() or COMPAT.is_symlink():
        raise SystemExit(f"Missing or unsafe Android compatibility source: {COMPAT}")
    source = COMPAT.read_text(encoding="utf-8")
    logical_reads = source.count(LOGICAL_DRAW_READ)
    fallback_reads = source.count(MODE_FALLBACK_READ)
    unsafe_physical_reads = source.count("local actualWidth, actualHeight = love.window.getMode()")
    if logical_reads != 1 or fallback_reads != 1 or unsafe_physical_reads != 0:
        raise SystemExit(
            "Unexpected AndroidCompatibility viewport adapter: "
            f"logical drawable reads={logical_reads}, defensive mode fallbacks={fallback_reads}, "
            f"unsafe physical assignments={unsafe_physical_reads}; refusing unsafe edit."
        )
    required = (
        "Reusing existing GameActivity EGL surface; skipped native setMode",
        "return originalSetMode(width, height, flags)",
        "_Screen.width = actualWidth",
        "_Screen.height = actualHeight",
    )
    missing = [marker for marker in required if marker not in source]
    if missing:
        raise SystemExit("AndroidCompatibility adapter is missing required behavior: " + "; ".join(missing))
    print("Verified Android setMode uses logical drawable dimensions, with getMode only as fallback.")


def main() -> None:
    patch_game_setup()
    patch_android_compatibility()
    print("Verified: Android uses logical draw dimensions and DPI-derived physical UI coordinates.")

if __name__ == "__main__":
    main()
