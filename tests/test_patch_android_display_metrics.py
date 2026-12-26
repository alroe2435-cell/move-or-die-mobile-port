from __future__ import annotations
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "patch_android_display_metrics.py"
ANCHOR = "  local w, h = love.window.getMode()\n"
ORIGINAL = """local GameSetup = {}
function GameSetup:ResizeEvent()
  local w, h = love.window.getMode()
  _Screen.width = w
  _Screen.height = h
  _cam.zoom = fixer:GetScale()
  r:RefreshBuffer()
end
return GameSetup
"""
LEGACY_BLOCK = """  -- Android SDL reports physical window pixels from getMode(), while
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
PREVIOUS_BLOCK = """  -- Preserve the physical design viewport before switching _Screen to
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
PHYSICAL_BLOCK = """  -- Android getMode() is DPI-scaled on LÖVE 11.5, so it is NOT the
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
COMPAT_ORIGINAL = """local love = love
local originalSetMode = love.window.setMode
local androidSetModeCalls = 0
local androidWindowInitialized = false
love.window.setMode = function(width, height, flags)
  local isAndroid = love.system and type(love.system.getOS) == "function"
      and love.system.getOS() == "Android"
  if isAndroid then
    androidSetModeCalls = androidSetModeCalls + 1
    if not androidWindowInitialized then
      local createWidth, createHeight = width, height
      if type(createWidth) ~= "number" or createWidth <= 0
          or type(createHeight) ~= "number" or createHeight <= 0 then
        local sizeOk, currentWidth, currentHeight = pcall(love.graphics.getDimensions)
        if (not sizeOk or type(currentWidth) ~= "number" or type(currentHeight) ~= "number"
            or currentWidth <= 0 or currentHeight <= 0) and love.window.getMode then
          sizeOk, currentWidth, currentHeight = pcall(love.window.getMode)
        end
      end
      -- love.window.getDesktopDimensions is checked before logical dimensions in production.
      local modeCallOk, modeOk, modeError = pcall(originalSetMode, createWidth, createHeight, flags)
      androidWindowInitialized = true
    else
      print("skipped redundant Android setMode")
    end
    local sizeOk, actualWidth, actualHeight = pcall(love.graphics.getDimensions)
    if (not sizeOk or type(actualWidth) ~= "number" or type(actualHeight) ~= "number"
        or actualWidth <= 0 or actualHeight <= 0) and love.window.getMode then
      sizeOk, actualWidth, actualHeight = pcall(love.window.getMode)
    end
    if sizeOk and _G._Screen then
      _Screen.width = actualWidth
      _Screen.height = actualHeight
    end
    return true
  end
  return originalSetMode(width, height, flags)
end
"""

class AndroidDisplayMetricsPatchTests(unittest.TestCase):
    def run_patch(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), str(root)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def files(self, root: Path, game_source: str = ORIGINAL) -> tuple[Path, Path]:
        game = root / "Engine" / "GameSetup.lua"
        compat = root / "AndroidCompatibility.lua"
        game.parent.mkdir(parents=True, exist_ok=True)
        game.write_text(game_source, encoding="utf-8")
        compat.write_text(COMPAT_ORIGINAL, encoding="utf-8")
        return game, compat

    def test_uses_dpi_converted_pixel_dimensions_and_logical_screen_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root)
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = game.read_text(encoding="utf-8")
            self.assertEqual(patched.count(PHYSICAL_BLOCK), 1)
            self.assertIn("love.window.toPixels(logicalWidth, logicalHeight)", patched)
            self.assertIn("love.window.getDPIScale()", patched)
            self.assertIn("love._androidPhysicalWidth = pixelWidth", patched)
            self.assertNotIn("love._androidPhysicalWidth = w", patched)
            self.assertLess(patched.index("w, h = logicalWidth, logicalHeight"), patched.index("_Screen.width = w"))
            self.assertLess(patched.index("_Screen.width = w"), patched.index("r:RefreshBuffer()"))
            adapter = compat.read_text(encoding="utf-8")
            self.assertEqual(adapter.count("pcall(love.graphics.getDimensions)"), 2)
            self.assertEqual(adapter.count("pcall(love.window.getMode)"), 2)

    def test_replaces_the_previous_incorrect_physical_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root, ORIGINAL.replace(ANCHOR, ANCHOR + PREVIOUS_BLOCK))
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = game.read_text(encoding="utf-8")
            self.assertEqual(patched.count(PHYSICAL_BLOCK), 1)
            self.assertNotIn("love._androidPhysicalWidth = w", patched)

    def test_replaces_legacy_logical_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root, ORIGINAL.replace(ANCHOR, ANCHOR + LEGACY_BLOCK))
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(game.read_text(encoding="utf-8").count(PHYSICAL_BLOCK), 1)

    def test_patch_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root)
            first = self.run_patch(root)
            self.assertEqual(first.returncode, 0, first.stdout)
            once = (game.read_text(encoding="utf-8"), compat.read_text(encoding="utf-8"))
            second = self.run_patch(root)
            self.assertEqual(second.returncode, 0, second.stdout)
            self.assertEqual((game.read_text(encoding="utf-8"), compat.read_text(encoding="utf-8")), once)

    def test_unknown_game_viewport_override_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root)
            game.write_text(ORIGINAL.replace(ANCHOR, ANCHOR + "  local x, y = love.graphics.getDimensions()\n"), encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unrecognized GameSetup viewport override", result.stdout)

    def test_unexpected_adapter_shape_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root)
            compat.write_text(COMPAT_ORIGINAL.replace("pcall(love.graphics.getDimensions)", "pcall(love.graphics.getMode)"), encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unexpected AndroidCompatibility viewport/window adapter", result.stdout)

    def test_missing_anchor_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root)
            game.write_text("return {}\n", encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Expected exactly one GameSetup window-size anchor", result.stdout)

if __name__ == "__main__":
    unittest.main(verbosity=2)
