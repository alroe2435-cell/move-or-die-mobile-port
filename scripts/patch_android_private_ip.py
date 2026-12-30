#!/usr/bin/env python3
"""Avoid the desktop-only LuaSocket UDP probe on Android."""
from __future__ import annotations
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
target = root / "Engine" / "GlobalVariables.lua"
if not target.is_file():
    raise SystemExit(f"Missing original GlobalVariables.lua: {target}")

source = target.read_text(encoding="utf-8")
if "socket.udp()" not in source or "privateip" not in source.lower():
    raise SystemExit("Expected original LuaSocket private-IP thread was not found; refusing an unsafe patch.")

guard = """function GetPrivateIP(callback)
  if love._os == "Android" then
    privateIP = "127.0.0.1"
    callback(privateIP)
    return
  end"""

if guard not in source:
    pattern = re.compile(r"(?m)^function GetPrivateIP\s*\(\s*callback\s*\)\s*$")
    source, count = pattern.subn(lambda _: guard, source, count=1)
    if count != 1:
        raise SystemExit("Could not uniquely locate GetPrivateIP(callback); refusing an unsafe patch.")
    target.write_text(source, encoding="utf-8")
    print("Applied Android private-IP fallback; desktop LuaSocket thread remains unchanged.")
else:
    print("Android private-IP fallback already present.")

check = target.read_text(encoding="utf-8")
if guard not in check:
    raise SystemExit("Android private-IP fallback verification failed.")
print("Verified Android GetPrivateIP returns loopback without starting LuaSocket.")

# Performance: updateRendering() rebuilt the spatial hash on practically every
# frame, although the Lua renderer never reads it. getSpatialHash() already
# rebuilds it lazily when the game asks for it.
love_mod = root / "AndroidLoveMod.lua"
if love_mod.is_file():
    mod_source = love_mod.read_text(encoding="utf-8")
    eager = """    if spatialDirty then
      buildSpatialHash()
    end
    processPendingDestroy()
"""
    lazy = """    processPendingDestroy()
"""
    if eager in mod_source:
        if mod_source.count(eager) != 1:
            raise SystemExit("Spatial-hash anchor is ambiguous in AndroidLoveMod.lua; refusing to patch.")
        love_mod.write_text(mod_source.replace(eager, lazy, 1), encoding="utf-8")
        print("Removed the per-frame spatial-hash rebuild from updateRendering().")
    else:
        print("WARNING: per-frame spatial-hash rebuild not found; AndroidLoveMod.lua left unchanged.")

# Temporary diagnostics: draw the latest [Android...] log lines over the game,
# log slow frames, and print a Lua traceback when no frame completes for 5s.
overlay = r"""-- ANDROID_SCREEN_LOG
do
  if love.system and love.system.getOS() == "Android" and love.graphics then
    local order, latest, font = {}, {}, nil
    local originalPrint = print
    local originalPresent = love.graphics.present
    print = function(...)
      originalPrint(...)
      local parts = {}
      for i = 1, select("#", ...) do parts[#parts + 1] = tostring((select(i, ...))) end
      local line = table.concat(parts, " ")
      local key = line:match("^%[Android[%w]*%]%s*[%a%-_%. ]+")
      if key then
        if not latest[key] then order[#order + 1] = key end
        latest[key] = line:sub(1, 260)
      end
    end
    local lastPresent = love.timer.getTime()
    local lastReport, slowFrames = 0, 0
    -- Debug hooks do not fire inside JIT-compiled loops, so disable the JIT
    -- while this hang diagnostic is installed.
    if jit then jit.off(); jit.flush() end
    debug.sethook(function()
      local now = love.timer.getTime()
      if now - lastPresent > 5 and now - lastReport > 5 then
        lastReport = now
        print("[AndroidHang] seconds=" .. math.floor(now - lastPresent) .. " "
          .. debug.traceback("", 2):gsub("\n", " | "))
      end
    end, "", 100000)
    love.graphics.present = function(...)
      love.graphics.push("all")
      pcall(function()
        love.graphics.setCanvas()
        love.graphics.origin()
        love.graphics.setShader()
        love.graphics.setScissor()
        love.graphics.setStencilTest()
        love.graphics.setBlendMode("alpha", "alphamultiply")
        font = font or love.graphics.newFont(10)
        love.graphics.setFont(font)
        local lines = {"FPS " .. tostring(love.timer.getFPS())}
        for i = math.max(1, #order - 11), #order do lines[#lines + 1] = latest[order[i]] end
        local text = table.concat(lines, "\n")
        local width = love.graphics.getWidth() - 8
        local _, wrapped = font:getWrap(text, width)
        love.graphics.setColor(0, 0, 0, 0.75)
        love.graphics.rectangle("fill", 0, 0, width + 8, #wrapped * font:getHeight() + 8)
        love.graphics.setColor(1, 1, 1, 1)
        love.graphics.printf(text, 4, 4, width)
      end)
      love.graphics.pop()
      originalPresent(...)
      local now = love.timer.getTime()
      if now - lastPresent > 0.5 and slowFrames < 60 then
        slowFrames = slowFrames + 1
        print("[AndroidFrame] slow frame seconds=" .. string.format("%.2f", now - lastPresent))
      end
      lastPresent = now
    end
  end
end
"""
main_lua = root / "main.lua"
if main_lua.is_file():
    main_source = main_lua.read_text(encoding="utf-8").lstrip("\ufeff")
    if "-- ANDROID_SCREEN_LOG" not in main_source:
        main_lua.write_text(overlay + main_source, encoding="utf-8")
        print("Installed temporary on-screen Android diagnostics in main.lua.")
