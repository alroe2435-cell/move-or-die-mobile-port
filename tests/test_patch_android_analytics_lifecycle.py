#!/usr/bin/env python3
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PATCH = REPO / "scripts" / "patch_android_analytics_lifecycle.py"

GAME_SETUP = """function GameSetup:update(dt)
    analytics:update(dt)
end
"""
MAIN = """function love.quit()
    analytics:sendSessionAnalytics()
    if menu.timeInMenu > 0 then
        analytics:logBlocking({"Time","Time_In_Menu","-",menu.timeInMenu})
        menu.timeInMenu = nil
    end
end
"""

class AndroidAnalyticsLifecycleTests(unittest.TestCase):
    def test_guards_all_uninitialized_desktop_analytics_hooks_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Engine").mkdir()
            (root / "Engine" / "GameSetup.lua").write_text(GAME_SETUP, encoding="utf-8")
            (root / "main.lua").write_text(MAIN, encoding="utf-8")

            first = subprocess.run([sys.executable, str(PATCH), str(root)], text=True, capture_output=True)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)

            game = (root / "Engine" / "GameSetup.lua").read_text(encoding="utf-8")
            main = (root / "main.lua").read_text(encoding="utf-8")
            compact_game = " ".join(game.split())
            compact_main = " ".join(main.split())
            self.assertIn('if love._os ~= "Android" then analytics:update(dt) end', compact_game)
            self.assertIn('if love._os ~= "Android" then analytics:sendSessionAnalytics() end', compact_main)
            self.assertIn('if love._os ~= "Android" then analytics:logBlocking({"Time","Time_In_Menu","-",menu.timeInMenu}) end', compact_main)
            self.assertIn("menu.timeInMenu = nil", main)

            before = (game, main)
            second = subprocess.run([sys.executable, str(PATCH), str(root)], text=True, capture_output=True)
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(before[0], (root / "Engine" / "GameSetup.lua").read_text(encoding="utf-8"))
            self.assertEqual(before[1], (root / "main.lua").read_text(encoding="utf-8"))

    def test_refuses_missing_call_without_modifying_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Engine").mkdir()
            (root / "Engine" / "GameSetup.lua").write_text("function GameSetup:update(dt) end\\n", encoding="utf-8")
            (root / "main.lua").write_text(MAIN, encoding="utf-8")
            before_game = (root / "Engine" / "GameSetup.lua").read_text(encoding="utf-8")
            before_main = (root / "main.lua").read_text(encoding="utf-8")
            result = subprocess.run([sys.executable, str(PATCH), str(root)], text=True, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(before_game, (root / "Engine" / "GameSetup.lua").read_text(encoding="utf-8"))
            self.assertEqual(before_main, (root / "main.lua").read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main()
