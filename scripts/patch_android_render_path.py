#!/usr/bin/env python3
"""Add bounded Android render-path diagnostics and avoid desktop window-state gating."""
from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()

def patch(rel: str, old: str, new: str, marker: str, label: str) -> None:
    path = ROOT / rel
    source = path.read_text(encoding="utf-8")
    if marker in source:
        print(f"Already instrumented: {rel} ({label})")
        return
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one {label} anchor in {rel}; found {count}.")
    path.write_text(source.replace(old, new, 1), encoding="utf-8")
    print(f"Instrumented Android render path: {rel} ({label})")

def patch_all(rel: str, old: str, new: str, marker: str, label: str) -> None:
    path = ROOT / rel
    source = path.read_text(encoding="utf-8")
    if marker in source:
        print(f"Already patched: {rel} ({label})")
        return
    count = source.count(old)
    if count < 1:
        raise SystemExit(f"Expected at least one {label} anchor in {rel}; found {count}.")
    path.write_text(source.replace(old, new), encoding="utf-8")
    print(f"Patched {count} Android screen blit(s): {rel} ({label})")

def main() -> None:
    required = (
        "main.lua",
        "Engine/RenderingSystem.lua",
        "AndroidLoveMod.lua",
        "Engine/VideoPlayer.lua",
    )
    missing = [rel for rel in required if not (ROOT / rel).is_file()]
    if missing:
        raise SystemExit(f"Required Android render diagnostic source is missing: {missing[0]}")

    patch(
        "AndroidLoveMod.lua",
        "        if item.value._isUI then\\n"
        "          parentTransform = uiPositionTransform\\n"
        "        elseif cameraTransform then\\n"
        "          parentTransform = cameraTransform\\n"
        "        end",
        "        -- The entire above pass is screen-space UI, even when an\\n"
        "        -- overlay was not tagged _isUI by the original game.\\n"
        "        if item.value._isUI or pass == \\"above\\" then\\n"
        "          parentTransform = uiPositionTransform\\n"
        "        elseif cameraTransform then\\n"
        "          parentTransform = cameraTransform\\n"
        "        end",
        'if item.value._isUI or pass == "above" then',
        "Keep Android above-pass overlays in the original design viewport",
    )
    patch(
        "main.lua",
        "local cap = (_FPSCap == 0) and 0 or (1/_FPScap);",
        "local cap = (_FPScap == 0) and 0 or (1/_FPScap);",
        "local cap = (_FPScap == 0) and 0 or (1/_FPScap);",
        "FPS-cap case mismatch that stalls the Android main loop",
    )
    patch(
        "main.lua",
        "local shouldDraw = false\n",
        "local shouldDraw = false\nlocal androidRenderProbeCount = 0\nlocal androidDrawProbeCount = 0\n",
        "local androidRenderProbeCount = 0",
        "bounded frame-loop counters",
    )
    patch(
        "main.lua",
        'function love.draw()\n\tPerfCounters.start("render")',
        'function love.draw()\n'
        '  if (love.system and love.system.getOS and love.system.getOS() == "Android") and androidDrawProbeCount < 3 then\n'
        '    androidDrawProbeCount = androidDrawProbeCount + 1\n'
        '    print("[AndroidRender] love.draw reached #" .. tostring(androidDrawProbeCount))\n'
        '  end\n'
        '\tPerfCounters.start("render")',
        "[AndroidRender] love.draw reached #",
        "love.draw entry probe",
    )
    patch(
        "main.lua",
        "\t\tif love.window and love.graphics and love.window.isOpen() and shouldDraw then",
        '\t\tif (love.system and love.system.getOS and love.system.getOS() == "Android") then\n'
        '\t\t\tandroidRenderProbeCount = androidRenderProbeCount + 1\n'
        '\t\t\tif androidRenderProbeCount <= 5 then\n'
        '\t\t\t\tlocal windowOpen = love.window and type(love.window.isOpen) == "function" and love.window.isOpen()\n'
        '\t\t\t\tprint("[AndroidRender] loop #" .. tostring(androidRenderProbeCount)\n'
        '\t\t\t\t\t.. " windowOpen=" .. tostring(windowOpen)\n'
        '\t\t\t\t\t.. " shouldDraw=" .. tostring(shouldDraw))\n'
        '\t\t\tend\n'
        '\t\tend\n'
        '\t\tif love.window and love.graphics and ((love.system and love.system.getOS and love.system.getOS() == "Android") or love.window.isOpen()) and ((love.system and love.system.getOS and love.system.getOS() == "Android") or shouldDraw) then',
        "[AndroidRender] loop #",
        "Android-safe draw gate and loop probe",
    )
    patch(
        "Engine/RenderingSystem.lua",
        "  local drawToBuffer = finalScreen and postFinalScreen\n",
        '  if _CANVAS and SpotBuffer == nil then\n'
        '    self:RefreshBuffer()\n'
        '  end\n'
        "  local drawToBuffer = finalScreen and postFinalScreen\n",
        "  if _CANVAS and SpotBuffer == nil then",
        "Initialize first-frame Android render canvases before the first draw",
    )
    patch(
        "Engine/RenderingSystem.lua",
        "local postFinalScreen = nil\n",
        "local postFinalScreen = nil\n"
        "local function drawRenderCanvas(canvas)\n"
        '  if (love.system and love.system.getOS and love.system.getOS() == "Android") and canvas and love.graphics.getCanvas() == nil then\n'
        '    local probeTime = love.timer and love.timer.getTime and love.timer.getTime() or 0\n'
        '    local lastProbeTime = RenderingSystem._androidCanvasPixelProbeLastTime or -100\n'
        '    local probeCount = RenderingSystem._androidCanvasPixelProbeCount or 0\n'
        '    if probeCount < 4 and probeTime - lastProbeTime >= 12 then\n'
        '      RenderingSystem._androidCanvasPixelProbeCount = probeCount + 1\n'
        '      RenderingSystem._androidCanvasPixelProbeLastTime = probeTime\n'
        '      local probeOk, probeReport = pcall(function()\n'
        '        local pixels = canvas:newImageData()\n'
        '        local pixelWidth, pixelHeight = pixels:getDimensions()\n'
        '        local visible, samples = 0, 0\n'
        '        local buckets = {}\n'
        '        for sampleY = 0, 8 do\n'
        '          for sampleX = 0, 15 do\n'
        '            local px = math.min(pixelWidth - 1, math.floor((sampleX + 0.5) * pixelWidth / 16))\n'
        '            local py = math.min(pixelHeight - 1, math.floor((sampleY + 0.5) * pixelHeight / 9))\n'
        '            local red, green, blue, alpha = pixels:getPixel(px, py)\n'
        '            local luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue\n'
        '            if alpha > 0.05 and luminance > 0.05 then visible = visible + 1 end\n'
        '            buckets[math.floor(red * 3) .. ":" .. math.floor(green * 3) .. ":" .. math.floor(blue * 3)] = true\n'
        '            samples = samples + 1\n'
        '          end\n'
        '        end\n'
        '        pixels:release()\n'
        '        local bucketCount = 0\n'
        '        for _ in pairs(buckets) do bucketCount = bucketCount + 1 end\n'
        '        return "canvas=" .. tostring(pixelWidth) .. "x" .. tostring(pixelHeight)\n'
        '          .. "; visibleSamples=" .. tostring(visible) .. "/" .. tostring(samples)\n'
        '          .. "; colorBuckets=" .. tostring(bucketCount)\n'
        '      end)\n'
        '      if probeOk then\n'
        '        print("[AndroidRender] canvas-pixel-probe #" .. tostring(probeCount + 1) .. "; " .. probeReport)\n'
        '      else\n'
        '        print("[AndroidRender] canvas-pixel-probe failed: " .. tostring(probeReport))\n'
        '      end\n'
        '    end\n'
        "    local windowWidth, windowHeight = love.graphics.getDimensions()\n"
        "    local canvasWidth, canvasHeight = canvas:getDimensions()\n"
        "    if windowWidth > 0 and windowHeight > 0 and canvasWidth > 0 and canvasHeight > 0 then\n"
        '      if not RenderingSystem._androidCanvasScaleLogged then\n'
        '        RenderingSystem._androidCanvasScaleLogged = true\n'
        '        print("[AndroidRender] screen blit scale; window=" .. tostring(windowWidth) .. "x" .. tostring(windowHeight)\n'
        '          .. "; canvas=" .. tostring(canvasWidth) .. "x" .. tostring(canvasHeight)\n'
        '          .. "; scale=" .. tostring(windowWidth / canvasWidth) .. "x" .. tostring(windowHeight / canvasHeight))\n'
        "      end\n"
        "      love.graphics.draw(canvas, 0, 0, 0, windowWidth / canvasWidth, windowHeight / canvasHeight)\n"
        "      return\n"
        "    end\n"
        "  end\n"
        "  love.graphics.draw(canvas)\n"
        "end\n",
        "local function drawRenderCanvas(canvas)",
        "Android logical-window canvas scaling helper",
    )
    patch_all(
        "Engine/RenderingSystem.lua",
        "love.graphics.draw(finalScreen)",
        "drawRenderCanvas(finalScreen)",
        "drawRenderCanvas(finalScreen)",
        "Scale finalScreen only when blitting to the Android window",
    )
    patch_all(
        "Engine/RenderingSystem.lua",
        "love.graphics.draw(postFinalScreen)",
        "drawRenderCanvas(postFinalScreen)",
        "drawRenderCanvas(postFinalScreen)",
        "Scale postFinalScreen only when blitting to the Android window",
    )
    patch(
        "Engine/RenderingSystem.lua",
        "function RenderingSystem:render(postRenderCallback)\n",
        'local function renderAndroidUI(zoom, localZoom, cameraX, cameraY, cameraRotation)\n'
        '  if love.system and love.system.getOS and love.system.getOS() == "Android" then\n'
        '    local pending = RenderingSystem._androidPendingUI\n'
        '    if type(pending) == "table" then\n'
        '      pending[#pending + 1] = {zoom, localZoom, cameraX, cameraY, cameraRotation}\n'
        '    end\n'
        '    return\n'
        '  end\n'
        '  love.mod.renderUI(zoom, localZoom, cameraX, cameraY, cameraRotation)\n'
        'end\n'
        'local function renderAndroidUIAbove(zoom, localZoom, cameraX, cameraY, cameraRotation)\n'
        '  if love.system and love.system.getOS and love.system.getOS() == "Android" then\n'
        '    local pending = RenderingSystem._androidPendingUIAbove\n'
        '    if type(pending) == "table" then\n'
        '      pending[#pending + 1] = {zoom, localZoom, cameraX, cameraY, cameraRotation}\n'
        '    end\n'
        '    return\n'
        '  end\n'
        '  love.mod.renderUIAbove(zoom, localZoom, cameraX, cameraY, cameraRotation)\n'
        'end\n'
        "function RenderingSystem:render(postRenderCallback)\n",
        "local function renderAndroidUI(",
        "Defer original Android UI and above-UI passes until final composition",
    )
    patch_all(
        "Engine/RenderingSystem.lua",
        "love.mod.renderUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)",
        "renderAndroidUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)",
        "renderAndroidUI(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)",
        "Queue both original UI passes until final screen composition",
    )
    patch_all(
        "Engine/RenderingSystem.lua",
        "love.mod.renderUIAbove(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)",
        "renderAndroidUIAbove(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)",
        "renderAndroidUIAbove(_cam.zoom, _cam.localZoom, _cam.x, _cam.y, _cam.rot)",
        "Queue the original above-UI pass until final screen composition",
    )
    patch(
        "Engine/RenderingSystem.lua",
        "function RenderingSystem:render(postRenderCallback)\n",
        'function RenderingSystem:render(postRenderCallback)\n'
        '  if love.system and love.system.getOS and love.system.getOS() == "Android" then\n'
        '    RenderingSystem._androidPendingUI = {}\n'
        '    RenderingSystem._androidPendingUIAbove = {}\n'
        '  end\n'
        '  if (love.system and love.system.getOS and love.system.getOS() == "Android") and not RenderingSystem._androidRenderProbeLogged then\n'
        '    RenderingSystem._androidRenderProbeLogged = true\n'
        '    print("[AndroidRender] RenderingSystem:render reached; finalScreen=" .. tostring(finalScreen ~= nil)\n'
        '      .. "; postFinalScreen=" .. tostring(postFinalScreen ~= nil) .. "; drawUI=" .. tostring(drawUI))\n'
        '  end\n',
        "[AndroidRender] RenderingSystem:render reached",
        "RenderingSystem entry probe",
    )
    patch(
        "Engine/RenderingSystem.lua",
        "  local _v4 = _cam\n  _cam.y = camy\n  _v4.x = camx\nend\nreturn RenderingSystem",
        '  if (love.system and love.system.getOS and love.system.getOS() == "Android") and not RenderingSystem._androidFrameStateLogged then\n'
        '    RenderingSystem._androidFrameStateLogged = true\n'
        '    local width, height = love.graphics.getDimensions()\n'
        '    local activeCanvas = love.graphics.getCanvas()\n'
        '    local stats = love.graphics.getStats() or {}\n'
        '    print("[AndroidRender] frame-state; window=" .. tostring(width) .. "x" .. tostring(height)\n'
        '      .. "; gameScreen=" .. tostring(_Screen.width) .. "x" .. tostring(_Screen.height)\n'
        '      .. "; shader=" .. tostring(_SHADER) .. "; canvasEnabled=" .. tostring(_CANVAS)\n'
        '      .. "; postprocess=" .. tostring(_POSTPROCESS) .. "; postprocessUI=" .. tostring(_POSTPROCESS_UI)\n'
        '      .. "; drawToBuffer=" .. tostring(drawToBuffer ~= nil) .. "; activeCanvas=" .. tostring(activeCanvas)\n'
        '      .. "; drawcalls=" .. tostring(stats.drawcalls) .. "; canvases=" .. tostring(stats.canvases))\n'
        '  end\n'
        '  if love.system and love.system.getOS and love.system.getOS() == "Android" then\n'
        '    local pendingUI = RenderingSystem._androidPendingUI or {}\n'
        '    local pendingAbove = RenderingSystem._androidPendingUIAbove or {}\n'
        '    RenderingSystem._androidPendingUI = nil\n'
        '    RenderingSystem._androidPendingUIAbove = nil\n'
        '    if #pendingUI > 0 or #pendingAbove > 0 then\n'
        '      local beforeStats = love.graphics.getStats and love.graphics.getStats() or {}\n'
        '      local before = beforeStats.drawcalls or 0\n'
        '      love.graphics.push("all")\n'
        '      love.graphics.setCanvas()\n'
        '      love.graphics.origin()\n'
        '      love.graphics.setShader()\n'
        '      if love.graphics.setScissor then love.graphics.setScissor() end\n'
        '      if love.graphics.setStencilTest then love.graphics.setStencilTest() end\n'
        '      love.graphics.setBlendMode("alpha", "alphamultiply")\n'
        '      love.graphics.setColor(1, 1, 1, 1)\n'
        '      local windowWidth, windowHeight = love.graphics.getDimensions()\n'
        '      -- makeUIPositionTransform already maps original 1920x1080 coordinates\n'
        '      -- into LÖVE logical pixels; applying a second window scale here\n'
        '      -- would shrink and displace the original UI a second time.\n'
        '      for i = 1, #pendingUI do\n'
        '        local args = pendingUI[i]\n'
        '        love.mod.renderUI(args[1], args[2], args[3], args[4], args[5])\n'
        '      end\n'
        '      for i = 1, #pendingAbove do\n'
        '        local args = pendingAbove[i]\n'
        '        love.mod.renderUIAbove(args[1], args[2], args[3], args[4], args[5])\n'
        '      end\n'
        '      love.graphics.pop()\n'
        '      local afterStats = love.graphics.getStats and love.graphics.getStats() or {}\n'
        '      local after = afterStats.drawcalls or 0\n'
        '      print("[AndroidRender] deferred-ui-flush; uiPasses=" .. tostring(#pendingUI)\n'
        '        .. "; abovePasses=" .. tostring(#pendingAbove)\n'
        '        .. "; drawcallDelta=" .. tostring(after - before)\n'
        '        .. "; window=" .. tostring(windowWidth) .. "x" .. tostring(windowHeight))\n'
        '    end\n'
        '  end\n'
        '  local _v4 = _cam\n  _cam.y = camy\n  _v4.x = camx\nend\nreturn RenderingSystem',
        "[AndroidRender] frame-state;",
        "post-render framebuffer and resolution probe",
    )
    android_love_mod = (ROOT / "AndroidLoveMod.lua").read_text(encoding="utf-8")
    if "local androidUIViewportProbeLogged = false" in android_love_mod:
        required_ui_markers = (
            "local uniformScale = math.min(scaleX, scaleY)",
            "local offsetX = (logicalWidth - designWidth * uniformScale) / 2",
            "local offsetY = (logicalHeight - designHeight * uniformScale) / 2",
            "positionScaleX = uniformScale, positionScaleY = uniformScale",
        )
        missing_ui = [marker for marker in required_ui_markers if marker not in android_love_mod]
        if missing_ui:
            raise SystemExit("Android UI viewport implementation is incomplete; refusing to continue.")
        print("Android UI viewport already uses uniform centered design scaling; skipping legacy transform patch.")
    else:
        patch(
            "AndroidLoveMod.lua",
            "    local physicalWidth = number(love._androidPhysicalWidth, logicalWidth)\n"
            "    local physicalHeight = number(love._androidPhysicalHeight, logicalHeight)\n"
            "    local scaleX = physicalWidth > 0 and logicalWidth / physicalWidth or 1\n"
            "    local scaleY = physicalHeight > 0 and logicalHeight / physicalHeight or 1\n",
            "    -- Match Engine/AspectRatioFix.lua: uniform 1920x1080 design scaling.\n"
            "    -- Object scales already contain this factor; only map their positions.\n"
            "    local scaleX = logicalWidth / 1920\n"
            "    local scaleY = logicalHeight / 1080\n"
            "    local uniformScale = math.min(scaleX, scaleY)\n"
            "    local offsetX = (logicalWidth - 1920 * uniformScale) / 2\n"
            "    local offsetY = (logicalHeight - 1080 * uniformScale) / 2\n",
            "    local uniformScale = math.min(scaleX, scaleY)",
            "Use the original game's uniform aspect-ratio scale and centered offsets",
        )
        patch(
            "AndroidLoveMod.lua",
            "      x = 0, y = 0, angle = 0, sx = 1, sy = 1,\n      positionScaleX = scaleX, positionScaleY = scaleY,\n",
            "      x = offsetX, y = offsetY, angle = 0, sx = 1, sy = 1,\n      positionScaleX = uniformScale, positionScaleY = uniformScale,\n",
            "      x = offsetX, y = offsetY, angle = 0, sx = 1, sy = 1,",
            "Match original UI size scale and letterbox/pillarbox offset without double-scaling",
        )

    patch(
        "AndroidLoveMod.lua",
        "  function mod.renderUI(zoom, localZoom, cameraX, cameraY, cameraRotation)\n"
        '    renderPass("ui")',
        "  function mod.renderUI(zoom, localZoom, cameraX, cameraY, cameraRotation)\n"
        '    if (love.system and love.system.getOS and love.system.getOS() == "Android") and not mod._androidUiProbeLogged then\n'
        '      mod._androidUiProbeLogged = true\n'
        '      print("[AndroidRender] love.mod.renderUI reached; luaRenderables=" .. tostring(#luaRenderables))\n'
        '    end\n'
        '    renderPass("ui")',
        "[AndroidRender] love.mod.renderUI reached",
        "love.mod UI render probe",
    )
    patch(
        "Engine/VideoPlayer.lua",
        "function VideoPlayer:update(dt)\n  if self.video and self.video.ANDROID_FRAME_SEQUENCE then",
        "function VideoPlayer:update(dt)\n"
        "  if self.video and self.video.ANDROID_FRAME_SEQUENCE then\n"
        '    if (love.system and love.system.getOS and love.system.getOS() == "Android") and not self._androidUpdateProbeLogged then\n'
        '      self._androidUpdateProbeLogged = true\n'
        '      print("[AndroidVideo] update reached; frameCount=" .. tostring(#self.frameFiles))\n'
        "    end",
        "[AndroidVideo] update reached",
        "VideoPlayer update probe",
    )
    patch(
        "Engine/VideoPlayer.lua",
        "function VideoPlayer:render()\n",
        "function VideoPlayer:render()\n"
        '  if (love.system and love.system.getOS and love.system.getOS() == "Android") and not self._androidRenderProbeLogged then\n'
        '    self._androidRenderProbeLogged = true\n'
        '    local px, py = fixer:UIToScreen(self.x, self.y)\n'
        '    local scale = fixer:GetScale()\n'
        '    local iw = self.frameImage and self.frameImage:getWidth() or -1\n'
        '    local ih = self.frameImage and self.frameImage:getHeight() or -1\n'
        '    print("[AndroidVideo] render callback; frame=" .. tostring(self.frameIndex)\n'
        '      .. "; image=" .. tostring(iw) .. "x" .. tostring(ih)\n'
        '      .. "; screen=" .. tostring(_Screen.width) .. "x" .. tostring(_Screen.height)\n'
        '      .. "; position=" .. tostring(px) .. "," .. tostring(py)\n'
        '      .. "; size=" .. tostring(self.width * scale) .. "x" .. tostring(self.height * scale)\n'
        '      .. "; scale=" .. tostring(scale))\n'
        "  end\n",
        "[AndroidVideo] render callback reached",
        "VideoPlayer render probe",
    )
    print("Android render-path instrumentation and Android window-gate bypass verified.")

if __name__ == "__main__":
    main()
