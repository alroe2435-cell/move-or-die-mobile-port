import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import recover_touch_overlay as recovery


VALID_MODULE = """
local TouchOverlay = {}
function TouchOverlay:render() end
function TouchOverlay:update(dt) end
function TouchOverlay:endUpdate() end
return TouchOverlay
"""


class TouchOverlayRecoveryTests(unittest.TestCase):
    def make_pair(self, root: Path, lua_source: str, sibling_source: str = VALID_MODULE):
        engine = root / "Engine"
        engine.mkdir(parents=True)
        lua = engine / "TouchOverlay.lua"
        sibling = engine / "TouchOverlay.luac"
        lua.write_text(lua_source, encoding="utf-8")
        sibling.write_text(sibling_source, encoding="utf-8")
        return lua, sibling

    @patch.object(recovery, "compile_source", return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
    def test_recovers_noop_decompiler_stub_from_verified_sibling(self, _compile):
        with tempfile.TemporaryDirectory() as directory:
            lua, _ = self.make_pair(Path(directory), "local overlayAlpha = 0.5\\n")
            result = recovery.recover(Path(directory))
            self.assertIn("Recovered Engine/TouchOverlay.lua", result)
            self.assertEqual(lua.read_text(encoding="utf-8"), VALID_MODULE)

    @patch.object(recovery, "compile_source", return_value=SimpleNamespace(returncode=0, stdout="", stderr=""))
    def test_keeps_complete_module(self, _compile):
        with tempfile.TemporaryDirectory() as directory:
            lua, _ = self.make_pair(Path(directory), VALID_MODULE)
            result = recovery.recover(Path(directory))
            self.assertIn("already contains", result)
            self.assertEqual(lua.read_text(encoding="utf-8"), VALID_MODULE)

    def test_fails_closed_when_sibling_lacks_required_api(self):
        with tempfile.TemporaryDirectory() as directory:
            self.make_pair(Path(directory), "local overlayAlpha = 0.5", "local TouchOverlay = {}\\nreturn TouchOverlay")
            with patch.object(recovery, "compile_source", return_value=SimpleNamespace(returncode=0, stdout="", stderr="")):
                with self.assertRaisesRegex(RuntimeError, "does not expose"):
                    recovery.recover(Path(directory))


if __name__ == "__main__":
    unittest.main()
