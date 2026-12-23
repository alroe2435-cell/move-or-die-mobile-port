#!/usr/bin/env python3
"""Keep the original logical window dimensions for the game's render buffers.

LÖVE's graphics drawable dimensions can be physical pixels on high-density
Android surfaces. Feeding those values into the game's virtual _Screen makes
its off-screen canvases unnecessarily huge and can exceed GPU render-target
limits. The original window mode dimensions are the correct game-coordinate
viewport; the final blit is scaled separately by patch_android_render_path.py.
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
TARGET = ROOT / "Engine" / "GameSetup.lua"

def main() -> None:
    if not TARGET.is_file() or TARGET.is_symlink():
        raise SystemExit(f"Missing or unsafe GameSetup source: {TARGET}")
    source = TARGET.read_text(encoding="utf-8")
    marker = "Android physical display metrics patch"
    # Older revisions injected love.graphics.getDimensions() here. Remove that
    # Android-only override and retain the original logical window mode.
    start = source.find("  -- Android may report a logical window mode that differs from the EGL surface.")
    if start >= 0:
        end_marker = "  end\n"
        end = source.find(end_marker, start)
        if end < 0:
            raise SystemExit("Found Android surface override but could not locate its closing block.")
        end += len(end_marker)
        block = source[start:end]
        if "love.graphics.getDimensions()" not in block or "w, h = surfaceWidth, surfaceHeight" not in block:
            raise SystemExit("Android display override differs from the known patch; refusing unsafe edit.")
        source = source[:start] + source[end:]
        TARGET.write_text(source, encoding="utf-8")
        print("Removed physical-pixel override; restored original logical window dimensions.")
    elif "love.graphics.getDimensions()" in source and "surfaceWidth, surfaceHeight" in source:
        raise SystemExit("Unrecognized Android surface-dimensions override; refusing unsafe edit.")
    else:
        print("Original logical window dimensions already preserved.")

    verified = TARGET.read_text(encoding="utf-8")
    if "local w, h = love.window.getMode()" not in verified:
        raise SystemExit("Original logical window-mode dimensions are missing.")
    if "w, h = surfaceWidth, surfaceHeight" in verified:
        raise SystemExit("Physical-pixel override remains in GameSetup.lua.")
    if "love.graphics.getDimensions()" in verified:
        raise SystemExit("Unexpected drawable-dimension dependency remains in GameSetup.lua.")
    print("Verified: _Screen and RefreshBuffer use logical window dimensions; Android blit scaling remains separate.")

if __name__ == "__main__":
    main()
