import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "patch_android_runtime_diagnostics.py"
spec = importlib.util.spec_from_file_location("runtime_diag_patch", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

SOURCE = """  while true do
    if love.event then
      love.event.pump()
      for e,a,b,c,d in love.event.poll() do
        if e == "wrapup" then
          return
        end
      end
    end
    if love.update then love.update(dt) end
    if love.window and love.graphics and love.window.isOpen() and shouldDraw then
      love.graphics.origin()
      if love.draw then love.draw() end
      love.graphics.present()
      shouldDraw = false
    end
  end
"""

def test_instruments_lifecycle_and_frame_pipeline():
    result = module.patch(SOURCE)
    for marker in (
        "[AndroidRuntimeDiag] event=",
        "androidDiagUpdates = androidDiagUpdates + 1",
        "androidDiagDraws = androidDiagDraws + 1",
        "androidDiagPresents = androidDiagPresents + 1",
        "secondsSinceDraw=",
        "love.graphics.getStats",
    ):
        assert marker in result, marker
    assert result.count("androidDiagUpdates = androidDiagUpdates + 1") == 1
    assert result.count("androidDiagDraws = androidDiagDraws + 1") == 1
    assert result.count("androidDiagPresents = androidDiagPresents + 1") == 1

def test_patch_is_idempotent():
    once = module.patch(SOURCE)
    twice = module.patch(once)
    assert twice == once

def test_refuses_unknown_main_loop():
    try:
        module.patch("print('not the original main loop')")
    except SystemExit:
        return
    raise AssertionError("patch must refuse unknown source")
