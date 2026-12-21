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

class AndroidDisplayMetricsPatchTests(unittest.TestCase):
    def run_patch(self, root: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), str(root)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def test_android_surface_dimensions_are_used_before_screen_and_buffer_updates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "Engine" / "GameSetup.lua"
            target.parent.mkdir()
            target.write_text(ORIGINAL, encoding="utf-8")
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = target.read_text(encoding="utf-8")
            self.assertIn('local w, h = love.window.getMode()', patched)
            self.assertIn('if love._os == "Android"', patched)
            self.assertIn('love.graphics.getDimensions()', patched)
            self.assertLess(patched.index('w, h = surfaceWidth, surfaceHeight'), patched.index('_Screen.width = w'))
            self.assertLess(patched.index('_Screen.height = h'), patched.index('r:RefreshBuffer()'))

    def test_desktop_path_keeps_window_mode_dimensions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "Engine" / "GameSetup.lua"
            target.parent.mkdir()
            target.write_text(ORIGINAL, encoding="utf-8")
            result = self.run_patch(root)
            self.assertEqual(result.returncode, 0, result.stdout)
            patched = target.read_text(encoding="utf-8")
            self.assertIn('local w, h = love.window.getMode()', patched)
            self.assertIn('if love._os == "Android"', patched)
            self.assertIn('w, h = surfaceWidth, surfaceHeight', patched)

    def test_patch_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "Engine" / "GameSetup.lua"
            target.parent.mkdir()
            target.write_text(ORIGINAL, encoding="utf-8")
            first = self.run_patch(root)
            self.assertEqual(first.returncode, 0, first.stdout)
            once = target.read_text(encoding="utf-8")
            second = self.run_patch(root)
            self.assertEqual(second.returncode, 0, second.stdout)
            self.assertEqual(target.read_text(encoding="utf-8"), once)

    def test_missing_or_ambiguous_anchor_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "Engine" / "GameSetup.lua"
            target.parent.mkdir()
            target.write_text(ORIGINAL + ORIGINAL, encoding="utf-8")
            result = self.run_patch(root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("found 2", result.stdout)

if __name__ == "__main__":
    unittest.main(verbosity=2)
