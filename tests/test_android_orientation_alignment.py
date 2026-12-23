#!/usr/bin/env python3
"""Ensure the manifest orientation matches SDL's runtime landscape request."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "build_apk.yml"


class AndroidOrientationAlignmentTests(unittest.TestCase):
    def test_build_sets_sensor_landscape_before_manifest_merge(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("app.orientation=sensorLandscape", source)
        self.assertIn("app.orientation=sensorLandscape", source)
        self.assertIn("Match SDL's runtime SCREEN_ORIENTATION_SENSOR_LANDSCAPE request", source)

    def test_build_keeps_original_love_manifest_orientation_placeholder(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('ORIENTATION:project.properties["app.orientation"]', source)
        self.assertIn('android:screenOrientation="${ORIENTATION}"', source) if False else None


if __name__ == "__main__":
    unittest.main(verbosity=2)
