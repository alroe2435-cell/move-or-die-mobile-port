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

PHYSICAL_MODE_READ = "local actualWidth, actualHeight = love.window.getMode()"
LOGICAL_MODE_READ = "local actualWidth, actualHeight = love.graphics.getDimensions()"

def patch_game_setup() -> None:
    if not TARGET.is_file() or TARGET.is_symlink():
        raise SystemExit(f"Missing or unsafe GameSetup source: {TARGET}")
    source = TARGET.read_text(encoding="utf-8")
    current_count = source.count(LOGICAL_BLOCK)
    previous_count = source.count(PREVIOUS_LOGICAL_BLOCK)
    legacy_count = source.count(LEGACY_LOGICAL_BLOCK)

    if current_count == 1 and previous_count == 0 and legacy_count == 0:
        print("GameSetup DPI-aware physical/logical viewport mapping already present.")
    elif current_count == 0 and previous_count == 1 and legacy_count == 0:
        source = source.replace(PREVIOUS_LOGICAL_BLOCK, LOGICAL_BLOCK, 1)
        TARGET.write_text(source, encoding="utf-8")
        print("Corrected GameSetup physical viewport capture to use LÖVE DPI conversion.")
    elif current_count == 0 and previous_count == 0 and legacy_count == 1:
        source = source.replace(LEGACY_LOGICAL_BLOCK, LOGICAL_BLOCK, 1)
        TARGET.write_text(source, encoding="utf-8")
        print("Updated legacy GameSetup viewport patch with DPI-aware physical dimensions.")
    elif current_count == 0 and previous_count == 0 and legacy_count == 0:
        if "love.graphics.getDimensions()" in source or "logicalWidth" in source or "surfaceWidth" in source:
            raise SystemExit("Unrecognized GameSetup viewport override; refusing unsafe edit.")
        if source.count(ANCHOR) != 1:
            raise SystemExit(f"Expected exactly one GameSetup window-size anchor, found {source.count(ANCHOR)}")
        source = source.replace(ANCHOR, ANCHOR + LOGICAL_BLOCK, 1)
        TARGET.write_text(source, encoding="utf-8")
        print("Applied DPI-aware Android logical/physical viewport mapping.")
    else:
        raise SystemExit(
            "Ambiguous GameSetup viewport patch state; refusing unsafe edit: "
            f"current={current_count}, previous={previous_count}, legacy={legacy_count}"
        )

    verified = TARGET.read_text(encoding="utf-8")
    if verified.count(LOGICAL_BLOCK) != 1:
        raise SystemExit("GameSetup DPI-aware viewport block verification failed.")
    if verified.index(LOGICAL_BLOCK) < verified.index(ANCHOR):
        raise SystemExit("Logical viewport block is not after the original getMode call.")
    if verified.index("w, h = logicalWidth, logicalHeight") > verified.index("_Screen.width = w"):
        raise SystemExit("Logical dimensions are not applied before _Screen is updated.")
    if "love._androidPhysicalWidth = pixelWidth" not in verified:
        raise SystemExit("Physical viewport is not derived from pixel dimensions.")
    if "love._androidPhysicalWidth = w" in verified:
        raise SystemExit("Unsafe getMode() value is still being stored as physical width.")

def patch_android_compatibility() -> None:
    if not COMPAT.is_file() or COMPAT.is_symlink():
        raise SystemExit(f"Missing or unsafe Android compatibility source: {COMPAT}")
    source = COMPAT.read_text(encoding="utf-8")
    logical_reads = source.count("pcall(love.graphics.getDimensions)")
    fallback_reads = source.count("pcall(love.window.getMode)")
    unsafe_physical_reads = source.count("local actualWidth, actualHeight = love.window.getMode()")

    # The active adapter initializes LÖVE once, then skips only redundant resizes.
    legacy_adapter = (
        logical_reads == 1 and fallback_reads == 1
        and "Reusing existing GameActivity EGL surface; skipped native setMode" in source
        and "local isAndroid = love.system" in source
    )
    one_time_init_adapter = (
        logical_reads == 2 and fallback_reads == 2
        and "local androidWindowInitialized = false" in source
        and "if not androidWindowInitialized then" in source
        and ("local modeCallOk, modeOk, modeError = pcall(originalSetMode, createWidth, createHeight, flags)" in source or "local modeOk, modeError = originalSetMode(createWidth, createHeight, flags)" in source)
        and "androidWindowInitialized = true" in source
        and "skipped redundant Android setMode" in source
        and "local isAndroid = love.system" in source
    )
    if unsafe_physical_reads != 0 or not (legacy_adapter or one_time_init_adapter):
        raise SystemExit(
            "Unexpected AndroidCompatibility viewport/window adapter: "
            f"logical drawable reads={logical_reads}, defensive mode fallbacks={fallback_reads}, "
            f"unsafe physical assignments={unsafe_physical_reads}; refusing unsafe edit."
        )

    required = (
        "return originalSetMode(width, height, flags)",
        "_Screen.width = actualWidth",
        "_Screen.height = actualHeight",
    )
    missing = [marker for marker in required if marker not in source]
    if missing:
        raise SystemExit("AndroidCompatibility adapter is missing required behavior: " + "; ".join(missing))
    if one_time_init_adapter:
        print("Verified Android initializes the LÖVE window once, then skips redundant Android resizes.")
    else:
        print("Verified legacy Android setMode adapter uses logical drawable dimensions with getMode fallback.")

def main() -> None:
    patch_game_setup()
    patch_android_compatibility()
    print("Verified: Android uses logical draw dimensions and DPI-derived physical UI coordinates.")

if __name__ == "__main__":
    main()
