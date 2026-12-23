#!/usr/bin/env python3
"""Ensure Android's manifest orientation matches SDL's runtime request."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "build_apk.yml"


class AndroidOrientationAlignmentTests(unittest.TestCase):
    def test_build_sets_sensor_landscape_for_the_manifest(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertEqual(source.count("app.orientation=sensorLandscape"), 1)
        self.assertIn("SCREEN_ORIENTATION_SENSOR_LANDSCAPE request", source)
        self.assertIn('ORIENTATION:project.properties["app.orientation"]', source)

    def test_orientation_is_configured_before_gradle_build(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertLess(
            source.index("app.orientation=sensorLandscape"),
            source.index("./gradlew"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
