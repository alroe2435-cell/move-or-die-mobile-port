#!/usr/bin/env python3
"""Regression tests for the Android LÖVE 11.5 window API patch."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PATCHER = REPO_ROOT / "scripts" / "patch_android_window_api.py"


class WindowApiPatchTests(unittest.TestCase):
    def run_patcher(self, source: str) -> tuple[subprocess.CompletedProcess[str], Path]:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "main.lua").write_text(source, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(PATCHER), str(root)],
            text=True,
            capture_output=True,
            check=False,
        )
        return result, root / "main.lua"

    def test_replaces_exact_removed_api(self) -> None:
        result, target = self.run_patcher(
            "local created = love.window.isCreated()\n"
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            target.read_text(encoding="utf-8"),
            "local created = love.window.isOpen()\n",
        )
        self.assertIn("Verified main.lua no longer calls removed", result.stdout)

    def test_is_idempotent(self) -> None:
        result, target = self.run_patcher(
            "local created = love.window.isOpen()\n"
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            target.read_text(encoding="utf-8"),
            "local created = love.window.isOpen()\n",
        )

    def test_rejects_missing_old_and_new_api(self) -> None:
        result, target = self.run_patcher("print('no window check')\n")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("found 0", result.stderr)
        self.assertEqual(
            target.read_text(encoding="utf-8"),
            "print('no window check')\n",
        )

    def test_rejects_duplicate_removed_api_calls_without_mutation(self) -> None:
        original = (
            "love.window.isCreated()\n"
            "love.window.isCreated()\n"
        )
        result, target = self.run_patcher(original)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("found 2", result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_rejects_mixed_old_and_new_api_calls(self) -> None:
        original = (
            "love.window.isOpen()\n"
            "love.window.isCreated()\n"
        )
        result, target = self.run_patcher(original)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("verification failed", result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), original)


    def test_android_setmode_initializes_love_window_once_then_skips_redundant_resize(self) -> None:
        workflow = (REPO_ROOT / ".github" / "workflows" / "build_apk.yml").read_text(encoding="utf-8")
        self.assertIn("local androidSetModeCalls = 0", workflow)
        self.assertIn("local androidWindowInitialized = false", workflow)
        self.assertIn("if not androidWindowInitialized then", workflow)
        self.assertIn("local modeCallOk, modeOk, modeError = pcall(originalSetMode, createWidth, createHeight, flags)", workflow)
        self.assertIn("love.window.getDesktopDimensions", workflow)
        self.assertIn("androidWindowInitialized = true", workflow)
        self.assertIn("skipped redundant Android setMode", workflow)
        self.assertIn("pcall(love.graphics.getDimensions)", workflow)
        self.assertIn("desktop setMode must still call the native LÖVE implementation", workflow)
        self.assertIn("return originalSetMode(width, height, flags)", workflow)
        self.assertIn("local isAndroid = love.system", workflow)
        self.assertNotIn("Reusing existing GameActivity EGL surface; skipped native setMode", workflow)

    def test_build_workflow_records_original_source_inventory(self) -> None:
        workflow = (REPO_ROOT / ".github" / "workflows" / "build_apk.yml").read_text(encoding="utf-8")
        self.assertIn("work/src_engine_inventory.txt", workflow)
        self.assertIn("work/globalvariables_candidates.txt", workflow)
        self.assertIn("find work/src_engine", workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
