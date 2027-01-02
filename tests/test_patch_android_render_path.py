#!/usr/bin/env python3
"""Regression tests for the Android render-path guard and bounded probes."""
from __future__ import annotations
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[1]
PATCHER = REPO_ROOT / "scripts" / "patch_android_render_path.py"

class AndroidRenderPathPatchTests(unittest.TestCase):
    def make_fixture(self, root: Path) -> None:
        (root / "Engine").mkdir(parents=True)
        (root / "main.lua").write_text(
            'local shouldDraw = false\n'
            'local cap = (_FPSCap == 0) and 0 or (1/_FPScap);\n'
            'function love.draw()\n\tPerfCounters.start("render")\nend\n'
            '\t\tif love.window and love.graphics and love.window.isOpen() and shouldDraw then\n',
            encoding="utf-8",
        )
        (root / "Engine" / "RenderingSystem.lua").write_text(
            "local postFinalScreen = nil\n"
            "function RenderingSystem:render(postRenderCallback)\n"
            "  local drawToBuffer = finalScreen and postFinalScreen\n"
            "  love.graphics.draw(finalScreen)\n"
            "  love.graphics.draw(postFinalScreen)\n"
            "  love.mod.renderUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)\n"
            "  love.mod.renderUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)\n"
            "  love.mod.renderUIAbove(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)\n"
            "  _cam2:attach()\n"
            "  loveframes.draw()\n"
            "  _cam2:detach()\n"
            "  local _v4 = _cam\n"
            "  _cam.y = camy\n"
            "  _v4.x = camx\n"
            "end\n"
            "return RenderingSystem",
            encoding="utf-8",
        )
        (root / "AndroidLoveMod.lua").write_text(
            '  local function makeUIPositionTransform()\n'
            '    local logicalWidth = graphics.getWidth()\n'
            '    local logicalHeight = graphics.getHeight()\n'
            '    local physicalWidth = number(love._androidPhysicalWidth, logicalWidth)\n'
            '    local physicalHeight = number(love._androidPhysicalHeight, logicalHeight)\n'
            '    local scaleX = physicalWidth > 0 and logicalWidth / physicalWidth or 1\n'
            '    local scaleY = physicalHeight > 0 and logicalHeight / physicalHeight or 1\n'
            '    return {\n'
            '      x = 0, y = 0, angle = 0, sx = 1, sy = 1,\n'
            '      positionScaleX = scaleX, positionScaleY = scaleY,\n'
            '    }\n'
            '  end\n'
            '        if item.value._isUI then\n'
            '          parentTransform = uiPositionTransform\n'
            '        elseif cameraTransform then\n'
            '          parentTransform = cameraTransform\n'
            '        end\n'
            '  function mod.renderUI(zoom, localZoom, cameraX, cameraY, cameraRotation)\n'
            '    renderPass("ui")',
            encoding="utf-8",
        )
        (root / "Engine" / "VideoPlayer.lua").write_text(
            "function VideoPlayer:update(dt)\n"
            "  if self.video and self.video.ANDROID_FRAME_SEQUENCE then\n"
            "function VideoPlayer:render()\n",
            encoding="utf-8",
        )

    def test_instruments_render_path_and_bypasses_android_is_open_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_fixture(root)
            first = subprocess.run(
                [sys.executable, str(PATCHER), str(root)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            main = (root / "main.lua").read_text(encoding="utf-8")
            self.assertIn("local cap = (_FPScap == 0) and 0 or (1/_FPScap);", main)
            self.assertNotIn("local cap = (_FPSCap == 0)", main)
            self.assertIn('love.system.getOS() == "Android"', main)
            self.assertIn('(love.system and love.system.getOS and love.system.getOS() == "Android") or love.window.isOpen()', main)
            self.assertIn('(love.system and love.system.getOS and love.system.getOS() == "Android") or shouldDraw', main)
            self.assertIn("[AndroidRender] loop #", main)
            self.assertIn("[AndroidRender] love.draw reached #", main)
            self.assertIn("[AndroidRender] RenderingSystem:render reached", (root / "Engine" / "RenderingSystem.lua").read_text(encoding="utf-8"))
            render_source = (root / "Engine" / "RenderingSystem.lua").read_text(encoding="utf-8")
            self.assertLess(render_source.index("if _CANVAS and SpotBuffer == nil then"), render_source.index("local drawToBuffer = finalScreen and postFinalScreen"))
            self.assertIn("self:RefreshBuffer()", render_source)
            self.assertIn("local function drawRenderCanvas(canvas)", render_source)
            self.assertIn("love.graphics.getCanvas() == nil", render_source)
            self.assertIn("love.graphics.getDimensions()", render_source)
            self.assertIn("windowWidth / canvasWidth", render_source)
            self.assertIn("[AndroidRender] canvas-pixel-probe #", render_source)
            self.assertIn("canvas:newImageData()", render_source)
            self.assertIn("visibleSamples=", render_source)
            self.assertIn("love.graphics.draw(canvas, 0, 0, 0, windowWidth / canvasWidth, windowHeight / canvasHeight)", render_source)
            self.assertIn("drawRenderCanvas(finalScreen)", render_source)
            self.assertIn("drawRenderCanvas(postFinalScreen)", render_source)
            self.assertIn("local function renderAndroidUI(zoom, localZoom, cameraX, cameraY, cameraRotation)", render_source)
            self.assertIn("love.mod.renderUI(zoom, localZoom, cameraX, cameraY, cameraRotation)", render_source)
            self.assertIn("pending[#pending + 1] = {zoom, localZoom, cameraX, cameraY, cameraRotation}", render_source)
            self.assertIn("makeUIPositionTransform already maps original 1920x1080 coordinates", render_source)
            self.assertNotIn("love.graphics.scale(windowWidth / screenWidth, windowHeight / screenHeight)", render_source)
            self.assertEqual(render_source.count("renderAndroidUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)"), 2)
            self.assertIn("renderAndroidUIAbove(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)", render_source)
            self.assertNotIn("RenderingSystem._androidPendingUI = {}", render_source)
            self.assertIn("RenderingSystem._androidPendingUIAbove = {}", render_source)
            self.assertIn("[AndroidRender] deferred-ui-flush", render_source)
            self.assertLess(render_source.index("love.mod.renderUI(zoom, localZoom, cameraX, cameraY, cameraRotation)"), render_source.index("local function renderAndroidUIAbove"))
            self.assertLess(render_source.index("renderAndroidUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)"), render_source.index("loveframes.draw()"))
            self.assertNotIn("[AndroidRender] default-framebuffer marker drawn", render_source)
            self.assertNotIn('love.graphics.setColor(1, 0, 1, 1)', render_source)
            self.assertNotIn('love.graphics.rectangle("fill", 8, 8, 32, 32)', render_source)
            self.assertNotIn("for i = 1, #pendingUI do", render_source)
            self.assertLess(render_source.index("for i = 1, #pendingAbove do"), render_source.index("local _v4 = _cam"))
            self.assertNotIn("love.mod.renderUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)", render_source)
            self.assertNotIn("love.graphics.draw(finalScreen)", render_source)
            self.assertNotIn("love.graphics.draw(postFinalScreen)", render_source)
            ui_mod = (root / "AndroidLoveMod.lua").read_text(encoding="utf-8")
            self.assertIn("local uniformScale = math.min(scaleX, scaleY)", ui_mod)
            self.assertIn("local offsetX = (logicalWidth - 1920 * uniformScale) / 2", ui_mod)
            self.assertIn("local offsetY = (logicalHeight - 1080 * uniformScale) / 2", ui_mod)
            self.assertIn("x = offsetX, y = offsetY, angle = 0, sx = 1, sy = 1", ui_mod)
            self.assertIn("positionScaleX = uniformScale, positionScaleY = uniformScale", ui_mod)
            self.assertNotIn("sx = scaleX, sy = scaleY", ui_mod)
            self.assertIn("[AndroidRender] love.mod.renderUI reached", (root / "AndroidLoveMod.lua").read_text(encoding="utf-8"))
            self.assertIn('if item.value._isUI then', (root / "AndroidLoveMod.lua").read_text(encoding="utf-8"))
            self.assertNotIn('if item.value._isUI or pass == "above" then', (root / "AndroidLoveMod.lua").read_text(encoding="utf-8"))
            video = (root / "Engine" / "VideoPlayer.lua").read_text(encoding="utf-8")
            self.assertIn("[AndroidVideo] update reached", video)
            self.assertIn("[AndroidVideo] render callback;", video)
            self.assertIn("screen=", video)
            render_source = (root / "Engine" / "RenderingSystem.lua").read_text(encoding="utf-8")
            self.assertIn("[AndroidRender] frame-state;", render_source)
            self.assertIn("activeCanvas=", render_source)
            second = subprocess.run(
                [sys.executable, str(PATCHER), str(root)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
            self.assertEqual(main, (root / "main.lua").read_text(encoding="utf-8"))

    def test_fails_closed_when_required_render_source_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = "local shouldDraw = false\n"
            (root / "main.lua").write_text(original, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(PATCHER), str(root)],
                text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Required Android render diagnostic source is missing", result.stderr)
            self.assertEqual((root / "main.lua").read_text(encoding="utf-8"), original)

if __name__ == "__main__":
    unittest.main(verbosity=2)
