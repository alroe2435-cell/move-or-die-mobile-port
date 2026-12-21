#!/usr/bin/env python3
"""Use the real Android surface dimensions for the original game's render buffers."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
OLD = """function GameSetup:ResizeEvent()
  local w, h = love.window.getMode()
"""
NEW = """function GameSetup:ResizeEvent()
  local w, h = love.window.getMode()
  -- Android may report a logical window mode that differs from the EGL surface.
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
MARKER = "Android may report a logical window mode that differs from the EGL surface."

def main() -> None:
    target = ROOT / "Engine" / "GameSetup.lua"
    if not target.is_file() or target.is_symlink():
        raise SystemExit(f"Missing or unsafe GameSetup source: {target}")
    source = target.read_text(encoding="utf-8")
    if MARKER in source:
        print("Android physical display metrics patch already present.")
    else:
        count = source.count(OLD)
        if count != 1:
            raise SystemExit(
                "Expected exactly one original GameSetup:ResizeEvent dimensions anchor; "
                f"found {count}. Refusing to guess."
            )
        source = source.replace(OLD, NEW, 1)
        target.write_text(source, encoding="utf-8")
        print("Patched Android ResizeEvent to use love.graphics.getDimensions().")
    verified = target.read_text(encoding="utf-8")
    if verified.count(MARKER) != 1 or "w, h = surfaceWidth, surfaceHeight" not in verified:
        raise SystemExit("Android physical display metrics patch verification failed.")
    print("Verified desktop window dimensions remain the default; Android uses the drawable surface.")

if __name__ == "__main__":
    main()
