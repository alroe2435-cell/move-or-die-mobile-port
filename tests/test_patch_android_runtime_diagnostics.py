import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "patch_android_runtime_diagnostics.py"
spec = importlib.util.spec_from_file_location("runtime_diag_patch", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

SOURCE = """local androidRenderProbeCount = 0
local androidDrawProbeCount = 0
function love.draw()
  PerfCounters.start("render")
end
  while true do
    if love.event then
      love.event.pump()
      for e,a,b,c,d in love.event.poll() do
        if e == "wrapup" then
          return
        end
      end
    end
    if love.update then update(dt) end
    if love.window and love.graphics and love.window.isOpen() and shouldDraw then
      love.graphics.origin()
      if love.draw then love.draw() end
      androidRenderProbeCount = androidRenderProbeCount + 1
      love.graphics.present()
      shouldDraw = false
    end
  end
"""

TAB_SOURCE = """local androidRenderProbeCount = 0
local androidDrawProbeCount = 0
function love.draw()
\tPerfCounters.start("render")
end
\twhile true do
\t\tif love.event then
\t\t\tlove.event.pump()
\t\t\tfor e,a,b,c,d in love.event.poll() do
\t\t\t\tif e == "wrapup" then
\t\t\t\t\treturn
\t\t\t\tend
\t\t\tend
\t\tend
\t\tif love.update then update(dt) end
\t\tif love.draw then love.draw() end
\t\tandroidRenderProbeCount = androidRenderProbeCount + 1
\t\tlove.graphics.present()
\tend
"""

class RuntimeDiagnosticsPatchTests(unittest.TestCase):
    def assert_instrumented(self, result):
        for marker in (
            "[AndroidRuntimeDiag] event=",
            "[AndroidRuntimeDiag] heartbeat loops=",
            "androidRenderProbeCount % 30 == 0",
            "windowOpen=",
            "androidDiagDraws = androidDiagDraws + 1",
            "androidDiagPresents = androidDiagPresents + 1",
            "secondsSinceDraw=",
            "love.graphics.getStats",
            "[AndroidRuntimeDiag] draw-gate-after-draw #",
            "[AndroidRuntimeDiag] draw-gate-after-present #",
        ):
            self.assertIn(marker, result)
        self.assertEqual(result.count("androidDiagDraws = androidDiagDraws + 1"), 1)
        self.assertEqual(result.count("androidDiagPresents = androidDiagPresents + 1"), 1)

    def test_space_indented_bootstrap(self):
        result = module.patch(SOURCE)
        self.assert_instrumented(result)
        self.assertIn("androidDiagGateChecks = androidDiagGateChecks + 1", result)
        self.assertIn("[AndroidRuntimeDiag] draw-gate-check #", result)

    def test_tab_indented_bootstrap(self):
        result = module.patch(TAB_SOURCE)
        self.assert_instrumented(result)
        self.assertNotIn("[AndroidRuntimeDiag] draw-gate-check #", result)
        self.assertIn("[AndroidRuntimeDiag] draw-gate-after-draw #", result)

    def test_patch_is_idempotent(self):
        once = module.patch(SOURCE)
        self.assertEqual(module.patch(once), once)

    def test_unknown_main_source_fails_closed(self):
        with self.assertRaises(SystemExit):
            module.patch("print('not the original main loop')")

    def test_render_flag_tracer_keeps_both_transition_directions(self):
        source_path = Path(__file__).resolve().parents[1] / "AndroidLoveMod.lua"
        source = source_path.read_text(encoding="utf-8")
        self.assertIn("visible = {}, render = {}, ui = {}, above = {}", source)
        self.assertIn('local transition = tostring(oldValue) .. "->" .. tostring(newValue)', source)
        self.assertIn("local count = flagCounts[transition] or 0", source)
        self.assertIn('.. "; transition=" .. transition', source)
        self.assertNotIn("local count = androidFlagMutationProbeCount[flag] or 0", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
