#!/usr/bin/env python3
"""Regression tests for the original Daily Challenge getWrap return contract."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PATCHER = REPO / "scripts" / "apply_android_runtime_patches.py"
PATCH = {
    "path": "Src/Menu/DailyChallengeState.lua",
    "old": "  local w, lines = text_2.font:getWrap(noteText, text_2.limit)\n  text_2.staticy = 375 - (lines - 1) * text_2.font:getHeight() * text_2.lineSpacing",
    "new": "  local w, lines = text_2.font:getWrap(noteText, text_2.limit)\n  local lineCount = type(lines) == \"table\" and #lines or tonumber(lines) or 1\n  text_2.staticy = 375 - (lineCount - 1) * text_2.font:getHeight() * text_2.lineSpacing",
    "expected_count": 1,
}


class DailyChallengeGetWrapPatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        (self.root / "game" / "Src" / "Menu").mkdir(parents=True)
        (self.root / "scripts" / "apply_android_runtime_patches.py").write_text(
            PATCHER.read_text(encoding="utf-8"), encoding="utf-8"
        )
        (self.root / "scripts" / "android_runtime_patches.json").write_text(
            json.dumps({"patches": [PATCH]}), encoding="utf-8"
        )
        self.game_root = self.root / "game"
        self.target = self.game_root / PATCH["path"]
        self.target.write_text(
            "function DailyChallengeState:makeDarkFrame(x, titleText, noteText)\n"
            + PATCH["old"] + "\n  return frame\nend\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp.cleanup()

    def run_patcher(self):
        return subprocess.run(
            [sys.executable, str(self.root / "scripts" / "apply_android_runtime_patches.py"),
             str(self.game_root)],
            cwd=self.root, text=True, capture_output=True,
        )

    def test_applies_table_aware_line_count_once(self):
        result = self.run_patcher()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        source = self.target.read_text(encoding="utf-8")
        self.assertIn('type(lines) == "table" and #lines or tonumber(lines) or 1', source)
        self.assertIn("(lineCount - 1) *", source)
        self.assertNotIn("(lines - 1) *", source)

    def test_refuses_changed_or_ambiguous_source_without_editing(self):
        original = self.target.read_text(encoding="utf-8").replace("text_2.limit", "text_2.limit + 1")
        self.target.write_text(original, encoding="utf-8")
        result = self.run_patcher()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.target.read_text(encoding="utf-8"), original)
        self.assertIn("found 0", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
