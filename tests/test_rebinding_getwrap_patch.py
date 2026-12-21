#!/usr/bin/env python3
"""Regression tests for the RebindingState LÖVE 11.5 getWrap contract.

The build recovers this module from the paired LuaJIT 2.0 .luac archive entry.
"""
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
    "path": "Src/Menu/RebindingState.lua",
    "old": "    local w, lines = text.font:getWrap(content:sub(1, index), text.limit)\n    height = lines * text.font:getLineHeight()",
    "new": "    local w, lines = text.font:getWrap(content:sub(1, index), text.limit)\n    local lineCount = type(lines) == \"table\" and #lines or tonumber(lines) or 1\n    height = lineCount * text.font:getLineHeight()",
    "expected_count": 1,
}


class RebindingGetWrapPatchTests(unittest.TestCase):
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
            "local function PositionIcon(text, icon)\n"
            "  local content = text.text\n"
            "  local index = content:find(\"[ALT]\", 1, true)\n"
            "  if index then\n"
            + PATCH["old"] + "\n"
            "  end\n"
            "end\n",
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
        self.assertIn("height = lineCount * text.font:getLineHeight()", source)
        self.assertNotIn("height = lines * text.font:getLineHeight()", source)

    def test_refuses_changed_or_ambiguous_source_without_editing(self):
        original = self.target.read_text(encoding="utf-8").replace("text.limit", "text.limit + 1")
        self.target.write_text(original, encoding="utf-8")
        result = self.run_patcher()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.target.read_text(encoding="utf-8"), original)
        self.assertIn("found 0", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
