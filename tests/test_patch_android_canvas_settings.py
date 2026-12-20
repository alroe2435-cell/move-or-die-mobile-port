#!/usr/bin/env python3
from __future__ import annotations
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "scripts" / "patch_android_canvas_settings.py"

class CanvasSettingsPatchTests(unittest.TestCase):
    def test_converts_all_original_canvas_calls_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = root / "Engine"
            engine.mkdir()
            lines = (
                ['SpotBuffer = love.graphics.newCanvas(_Screen.width, _Screen.height, "normal", _FSAA)'] * 8
                + ['postFinalScreen = love.graphics.newCanvas(_Screen.width, _Screen.height, "normal", 0)'] * 8
            )
            target = engine / "RenderingSystem.lua"
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")
            first = subprocess.run([sys.executable, str(PATCH), str(root)], text=True, capture_output=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            result = target.read_text(encoding="utf-8")
            self.assertEqual(result.count('{format = "normal", msaa = _FSAA}'), 8)
            self.assertEqual(result.count('{format = "normal", msaa = 0}'), 8)
            self.assertNotIn('"normal", _FSAA', result)
            self.assertNotIn('"normal", 0)', result)
            second = subprocess.run([sys.executable, str(PATCH), str(root)], text=True, capture_output=True)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)

    def test_refuses_unexpected_call_count_without_modifying_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = root / "Engine"
            engine.mkdir()
            target = engine / "RenderingSystem.lua"
            original = 'love.graphics.newCanvas(_Screen.width, _Screen.height, "normal", _FSAA)\n'
            target.write_text(original, encoding="utf-8")
            result = subprocess.run([sys.executable, str(PATCH), str(root)], text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)

if __name__ == "__main__":
    unittest.main()

# Trigger a clean CI run that includes the LÖVE 11.5 canvas compatibility fix.
