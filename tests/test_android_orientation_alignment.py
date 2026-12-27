#!/usr/bin/env python3
"""Ensure landscape is established before SDL starts and remains stable."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "build_apk.yml"


class AndroidOrientationAlignmentTests(unittest.TestCase):
    def test_manifest_establishes_fixed_landscape_before_gameactivity_startup(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(source.count("app.orientation=landscape"), 1)
        self.assertIn("Establish the game's fixed landscape orientation", source)

    def test_sdl_does_not_re_request_landscape_from_an_already_landscape_activity(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("alreadyLandscape", source)
        self.assertIn("requestedLandscape", source)
        self.assertIn("keeping existing landscape Activity; no relaunch", source)

    def test_orientation_guard_is_installed_before_gradle_build(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertLess(
            source.index("Prevent startup Activity recreation during landscape initialization"),
            source.index("./gradlew"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
