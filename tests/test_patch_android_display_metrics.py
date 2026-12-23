from __future__ import annotations
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "patch_android_display_metrics.py"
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
OLD_PATCH = """local GameSetup = {}
function GameSetup:ResizeEvent()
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
  _Screen.width = w
  _Screen.height = h
  _cam.zoom = fixer:GetScale()
  r:RefreshBuffer()
end
return GameSetup
"""

class AndroidDisplayMetricsPatchTests(unittest.TestCase):
    def run_patch(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), str(root)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def target(self, root: Path) -> Path:
        path = root / "Engine" / "GameSetup.lua"
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def test_original_logical_window_dimensions_are_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(ORIGINAL, encoding="utf-8")
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = target.read_text(encoding="utf-8")
            self.assertIn("local w, h = love.window.getMode()", patched)
            self.assertLess(patched.index("_Screen.width = w"), patched.index("r:RefreshBuffer()"))
            self.assertNotIn("love.graphics.getDimensions()", patched)
            self.assertNotIn("surfaceWidth", patched)

    def test_removes_known_physical_pixel_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(OLD_PATCH, encoding="utf-8")
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = target.read_text(encoding="utf-8")
            self.assertIn("local w, h = love.window.getMode()", patched)
            self.assertNotIn("surfaceWidth", patched)
            self.assertNotIn("love.graphics.getDimensions()", patched)

    def test_patch_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(OLD_PATCH, encoding="utf-8")
            first = self.run_patch(root)
            self.assertEqual(first.returncode, 0, first.stdout)
            once = target.read_text(encoding="utf-8")
            second = self.run_patch(root)
            self.assertEqual(second.returncode, 0, second.stdout)
            self.assertEqual(target.read_text(encoding="utf-8"), once)

    def test_unknown_surface_override_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = self.target(root)
            target.write_text(ORIGINAL.replace("local w, h = love.window.getMode()", "local w, h = love.graphics.getDimensions()"), encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("logical window-mode dimensions are missing", result.stdout)

if __name__ == "__main__":
    unittest.main(verbosity=2)
