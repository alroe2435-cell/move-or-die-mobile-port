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
COMPAT_ORIGINAL = """local love = love
love.window.setMode = function(width, height, flags)
  local actualWidth, actualHeight = love.window.getMode()
  _Screen.width = actualWidth
  _Screen.height = actualHeight
  local actualWidth, actualHeight = love.window.getMode()
  _Screen.width = actualWidth
  _Screen.height = actualHeight
end
"""
LOGICAL_READ = "local actualWidth, actualHeight = love.graphics.getDimensions()"

class AndroidDisplayMetricsPatchTests(unittest.TestCase):
    def run_patch(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), str(root)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def files(self, root: Path) -> tuple[Path, Path]:
        game = root / "Engine" / "GameSetup.lua"
        compat = root / "AndroidCompatibility.lua"
        game.parent.mkdir(parents=True, exist_ok=True)
        game.write_text(ORIGINAL, encoding="utf-8")
        compat.write_text(COMPAT_ORIGINAL, encoding="utf-8")
        return game, compat

    def test_uses_logical_draw_dimensions_in_game_setup_and_both_adapter_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game, compat = self.files(root)
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = game.read_text(encoding="utf-8")
            self.assertEqual(patched.count(LOGICAL_BLOCK), 1)
            self.assertLess(patched.index("w, h = logicalWidth, logicalHeight"), patched.index("_Screen.width = w"))
            self.assertLess(patched.index("_Screen.width = w"), patched.index("r:RefreshBuffer()"))
            adapter = compat.read_text(encoding="utf-8")
            self.assertEqual(adapter.count(LOGICAL_READ), 2)
            self.assertNotIn("local actualWidth, actualHeight = love.window.getMode()", adapter)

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
            compat.write_text(COMPAT_ORIGINAL.replace("local actualWidth, actualHeight = love.window.getMode()", "local width, height = love.window.getMode()", 1), encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unexpected AndroidCompatibility viewport adapter", result.stdout)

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
