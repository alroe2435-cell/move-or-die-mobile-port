#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "scripts" / "patch_android_canvas_clear.py"


class CanvasClearPatchTests(unittest.TestCase):
    def fixture(self) -> str:
        return "\n".join(
            ["    rainbowBuffer:clear(0, 0, 0, 0)"] * 4
            + ["    SpotBuffer:clear(255, 255, 255)"] * 2
        ) + "\n"

    def test_converts_all_original_calls_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = root / "Engine"
            engine.mkdir()
            target = engine / "RenderingSystem.lua"
            target.write_text(self.fixture(), encoding="utf-8")

            first = subprocess.run(
                [sys.executable, str(PATCH), str(root)],
                text=True, capture_output=True,
            )
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            converted = target.read_text(encoding="utf-8")
            self.assertEqual(
                converted.count("rainbowBuffer:renderTo(function() love.graphics.clear("), 4
            )
            self.assertEqual(
                converted.count("SpotBuffer:renderTo(function() love.graphics.clear("), 2
            )
            self.assertNotIn(":clear(", converted)

            second = subprocess.run(
                [sys.executable, str(PATCH), str(root)],
                text=True, capture_output=True,
            )
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(target.read_text(encoding="utf-8"), converted)

    def test_refuses_unexpected_count_without_modifying_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            engine = root / "Engine"
            engine.mkdir()
            target = engine / "RenderingSystem.lua"
            original = "rainbowBuffer:clear(0, 0, 0, 0)\n"
            target.write_text(original, encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(PATCH), str(root)],
                text=True, capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()

# Regression coverage for the removed Canvas:clear API in LÖVE 11.5.
