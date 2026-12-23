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

class AndroidDisplayMetricsPatchTests(unittest.TestCase):
    def run_patch(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), str(root)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def target(self, root: Path) -> Path:
        path = root / "Engine" / "GameSetup.lua"
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def test_uses_love_logical_draw_dimensions_for_android(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(ORIGINAL, encoding="utf-8")
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = target.read_text(encoding="utf-8")
            self.assertEqual(patched.count(LOGICAL_BLOCK), 1)
            self.assertLess(patched.index("w, h = logicalWidth, logicalHeight"), patched.index("_Screen.width = w"))
            self.assertLess(patched.index("_Screen.width = w"), patched.index("r:RefreshBuffer()"))
            self.assertIn("local w, h = love.window.getMode()", patched)

    def test_patch_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(ORIGINAL, encoding="utf-8")
            first = self.run_patch(root)
            self.assertEqual(first.returncode, 0, first.stdout)
            once = target.read_text(encoding="utf-8")
            second = self.run_patch(root)
            self.assertEqual(second.returncode, 0, second.stdout)
            self.assertEqual(target.read_text(encoding="utf-8"), once)

    def test_preserves_existing_exact_logical_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(ORIGINAL.replace(ANCHOR, ANCHOR + LOGICAL_BLOCK), encoding="utf-8")
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            self.assertEqual(target.read_text(encoding="utf-8").count(LOGICAL_BLOCK), 1)

    def test_unknown_viewport_override_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(ORIGINAL.replace(ANCHOR, ANCHOR + "  local x, y = love.graphics.getDimensions()\n"), encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unrecognized Android viewport override", result.stdout)

    def test_missing_anchor_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text("return {}\n", encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Expected exactly one GameSetup window-size anchor", result.stdout)

if __name__ == "__main__":
    unittest.main(verbosity=2)
