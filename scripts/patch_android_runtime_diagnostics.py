#!/usr/bin/env python3
"""Inject low-overhead Android lifecycle and frame diagnostics into the original main.lua."""
from pathlib import Path
import sys

def patch(source: str) -> str:
    event_anchor = "      for e,a,b,c,d in love.event.poll() do"
    event_instrument = """      for e,a,b,c,d in love.event.poll() do
        if e == "quit" or e == "wrapup" or e == "focus" or e == "visible"
            or e == "resize" or e == "lowmemory" or e == "displayrotated" then
          print("[AndroidRuntimeDiag] event=" .. tostring(e)
            .. " a=" .. tostring(a) .. " b=" .. tostring(b)
            .. " c=" .. tostring(c) .. " d=" .. tostring(d))
          if debug and debug.traceback then
            print(debug.traceback("[AndroidRuntimeDiag] event stack", 2))
          end
        end"""
    if "[AndroidRuntimeDiag] event=" not in source:
        event_count = source.count(event_anchor)
        if event_count == 1:
            source = source.replace(event_anchor, event_instrument, 1)
        elif event_count == 0:
            # The established Android render-path patch may wrap or replace the
            # original poll loop. Keep frame diagnostics active; do not abort APK build.
            print("[AndroidRuntimeDiag] event-loop anchor already transformed; event hook skipped.")
        else:
            raise SystemExit("Ambiguous main event-poll loop; refusing unsafe diagnostics patch.")

    loop_anchor = "  while true do\n    if love.event then"
    loop_instrument = """  local androidDiagUpdates = 0
  local androidDiagDraws = 0
  local androidDiagPresents = 0
  local androidDiagLastDrawAt = os.clock()
  while true do
    if love.event then"""
    if "local androidDiagUpdates = 0" not in source:
        if source.count(loop_anchor) != 1:
            raise SystemExit("Expected exactly one main event/render loop; refusing unsafe frame instrumentation.")
        source = source.replace(loop_anchor, loop_instrument, 1)

    update_anchor = "    if love.update then love.update(dt) end"
    update_instrument = """    if love.update then
      love.update(dt)
      androidDiagUpdates = androidDiagUpdates + 1
      if androidDiagUpdates % 120 == 0 then
        print("[AndroidRuntimeDiag] heartbeat updates=" .. tostring(androidDiagUpdates)
          .. " draws=" .. tostring(androidDiagDraws)
          .. " presents=" .. tostring(androidDiagPresents)
          .. " dt=" .. tostring(dt)
          .. " secondsSinceDraw=" .. tostring(os.clock() - androidDiagLastDrawAt))
      end
    end"""
    if "androidDiagUpdates = androidDiagUpdates + 1" not in source:
        if source.count(update_anchor) != 1:
            raise SystemExit("Expected exactly one original love.update call; refusing unsafe frame instrumentation.")
        source = source.replace(update_anchor, update_instrument, 1)

    draw_anchor = "      if love.draw then love.draw() end"
    draw_instrument = """      if love.draw then
        androidDiagDraws = androidDiagDraws + 1
        if androidDiagDraws == 1 or androidDiagDraws % 120 == 0 then
          print("[AndroidRuntimeDiag] draw-begin count=" .. tostring(androidDiagDraws)
            .. " updates=" .. tostring(androidDiagUpdates))
        end
        love.draw()
        androidDiagLastDrawAt = os.clock()
        if androidDiagDraws == 1 or androidDiagDraws % 120 == 0 then
          print("[AndroidRuntimeDiag] draw-end count=" .. tostring(androidDiagDraws))
        end
      else
        if androidDiagUpdates == 1 or androidDiagUpdates % 120 == 0 then
          print("[AndroidRuntimeDiag] draw-missing updates=" .. tostring(androidDiagUpdates))
        end
      end"""
    if "androidDiagDraws = androidDiagDraws + 1" not in source:
        if source.count(draw_anchor) != 1:
            raise SystemExit("Expected exactly one original love.draw call; refusing unsafe frame instrumentation.")
        source = source.replace(draw_anchor, draw_instrument, 1)

    present_anchor = "      love.graphics.present()"
    present_instrument = """      love.graphics.present()
      androidDiagPresents = androidDiagPresents + 1
      if androidDiagPresents == 1 or androidDiagPresents % 120 == 0 then
        local statsText = "unavailable"
        if love.graphics.getStats then
          local ok, stats = pcall(love.graphics.getStats)
          if ok and type(stats) == "table" then
            statsText = "drawcalls=" .. tostring(stats.drawcalls)
              .. " canvases=" .. tostring(stats.canvases)
              .. " texturememory=" .. tostring(stats.texturememory)
          end
        end
        print("[AndroidRuntimeDiag] present count=" .. tostring(androidDiagPresents)
          .. " draws=" .. tostring(androidDiagDraws)
          .. " " .. statsText)
      end"""
    if "androidDiagPresents = androidDiagPresents + 1" not in source:
        if source.count(present_anchor) != 1:
            raise SystemExit("Expected exactly one original graphics.present call; refusing unsafe frame instrumentation.")
        source = source.replace(present_anchor, present_instrument, 1)

    return source

def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_android_runtime_diagnostics.py GAME_ROOT")
    path = Path(sys.argv[1]) / "main.lua"
    original = path.read_text(encoding="utf-8")
    updated = patch(original)
    if updated == original:
        print("Android runtime diagnostics already installed.")
    else:
        path.write_text(updated, encoding="utf-8")
        print("Installed Android lifecycle/update/draw/present diagnostics in main.lua.")

if __name__ == "__main__":
    main()
