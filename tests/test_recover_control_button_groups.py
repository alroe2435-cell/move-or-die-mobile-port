import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.recover_control_button_groups import recover

GOOD_SOURCE = """return function(Control)
function Control:ButtonPressHandler() end
function Control:SetActiveGroup() end
function Control:HideAllButtonGroups() end
function Control:InitBtnGroups() end
function Control:MakeButtonGroup() end
end
"""

class ControlButtonGroupsRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        target = self.root / "Src/Menu/Control_ButtonGroups.lua"
        sibling = self.root / "Src/Menu/Control_ButtonGroups.luac"
        target.parent.mkdir(parents=True)
        target.write_text("return function() end\n", encoding="utf-8")
        sibling.write_text(GOOD_SOURCE + ("-- preserved original source\n" * 80), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    @patch("scripts.recover_control_button_groups.subprocess.run")
    def test_promotes_verified_original_sibling(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = ""
        message = recover(self.root)
        target = self.root / "Src/Menu/Control_ButtonGroups.lua"
        sibling = self.root / "Src/Menu/Control_ButtonGroups.luac"
        self.assertEqual(target.read_bytes(), sibling.read_bytes())
        self.assertIn("Recovered Src/Menu/Control_ButtonGroups.lua", message)
        self.assertEqual(run.call_count, 2)

    @patch("scripts.recover_control_button_groups.subprocess.run")
    def test_refuses_missing_api(self, run):
        run.return_value.returncode = 0
        sibling = self.root / "Src/Menu/Control_ButtonGroups.luac"
        sibling.write_text("return function(Control)\n" + ("-- too little\n" * 100), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "missing required module API"):
            recover(self.root)
        run.assert_not_called()

    @patch("scripts.recover_control_button_groups.subprocess.run")
    def test_refuses_binary_bytecode(self, run):
        sibling = self.root / "Src/Menu/Control_ButtonGroups.luac"
        sibling.write_bytes(b"\x1bLJ\x01" + b"x" * 3000)
        with self.assertRaisesRegex(RuntimeError, "binary bytecode"):
            recover(self.root)
        run.assert_not_called()

    @patch("scripts.recover_control_button_groups.subprocess.run")
    def test_refuses_compile_failure(self, run):
        run.return_value.returncode = 1
        run.return_value.stdout = "syntax error"
        with self.assertRaisesRegex(RuntimeError, "failed LuaJIT compilation"):
            recover(self.root)
        run.assert_called_once()

if __name__ == "__main__":
    unittest.main()
