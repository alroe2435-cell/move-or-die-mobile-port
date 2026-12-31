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


def replace_once(path, old, new, label):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        print(f"WARNING: {label}: anchor found {text.count(old)} times; left unchanged.")
        return
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"Applied: {label}")


love_mod = root / "AndroidLoveMod.lua"
if love_mod.is_file():
    # updateRendering() rebuilt the spatial hash on practically every frame;
    # getSpatialHash() already rebuilds it lazily when the game asks for it.
    replace_once(love_mod, """    if spatialDirty then
      buildSpatialHash()
    end
    processPendingDestroy()
""", """    processPendingDestroy()
""", "remove per-frame spatial-hash rebuild")

    # A stable insertion sort keeps the registration order of equal priorities.
    replace_once(love_mod, """      table.sort(object._updates, function(a, b)
        return a.priority < b.priority
      end)
""", """      local list = object._updates
      for i = 2, #list do
        local item, j = list[i], i - 1
        while j >= 1 and list[j].priority > item.priority do
          list[j + 1] = list[j]
          j = j - 1
        end
        list[j + 1] = item
      end
""", "stable update-priority sort")

    # updateObject() recursed until "stack overflow" after the menu loaded.
    # Drop any child link that leads back to an object already being updated,
    # which also protects the drawing recursion that runs afterwards.
    replace_once(love_mod, """    for i = 1, #object._children do
      updateObject(object._children[i], dt, pauseNonUI)
    end
  end
""", """    object._visiting = true
    local index = 1
    while index <= #object._children do
      local child = object._children[index]
      if child._visiting then
        print("[AndroidCycle] removed child link; parent=" .. tostring(object._id)
          .. " image=" .. tostring(object._imageName) .. " child=" .. tostring(child._id)
          .. " childImage=" .. tostring(child._imageName))
        table.remove(object._children, index)
      else
        updateObject(child, dt, pauseNonUI)
        index = index + 1
      end
    end
    object._visiting = false
  end
""", "break child cycles in updateObject")

    # Swapping children between an object and its own child made that child its
    # own descendant.
    replace_once(love_mod, """    for i = 1, #other._children do other._children[i]._parent = other end
""", """    for i = 1, #other._children do other._children[i]._parent = other end
    for _, owner in ipairs({self, other}) do
      for i = #owner._children, 1, -1 do
        if owner._children[i] == owner then
          print("[AndroidCycle] swapChildren made object " .. tostring(owner._id) .. " its own child")
          table.remove(owner._children, i)
        end
      end
    end
""", "keep swapChildren from creating a self-child")

# Android diagnostics, prepended to main.lua.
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
    local slowFrames = 0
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
        print("[AndroidFrame] slow frame seconds=" .. string.format("%.2f", now - lastPresent)
          .. " luaKB=" .. math.floor(collectgarbage("count")))
      end
      lastPresent = now
    end
  end
end
"""

# Appended so it wraps whichever love.run main.lua ends up defining. The game's
# love.run is a blocking main loop. When it fails without reaching an error
# handler, LOVE boots again in the same process and only reports "Failed to
# initialize filesystem". Catch the failure here so the real error is logged.
run_guard = r"""

-- ANDROID_RUN_GUARD
do
  if love.system and love.system.getOS() == "Android" and love.run then
    local originalRun = love.run
    local report = print
    love.run = function()
      local trace = "no traceback (error handler was not invoked)"
      local ok, result = xpcall(originalRun, function(message)
        trace = debug.traceback(tostring(message), 2)
        return message
      end)
      if ok then
        report("[AndroidRun] love.run returned " .. tostring(result))
        return result
      end
      report("[AndroidRun] love.run failed: " .. tostring(result))
      report("[AndroidRun] luaKB=" .. math.floor(collectgarbage("count")))
      report("[AndroidRun] " .. trace)
      return function() return 1 end
    end
  end
end
"""

main_lua = root / "main.lua"
if main_lua.is_file():
    main_source = main_lua.read_text(encoding="utf-8").lstrip("\ufeff")
    if "-- ANDROID_SCREEN_LOG" not in main_source:
        main_source = overlay + main_source
        print("Installed temporary on-screen Android diagnostics in main.lua.")
    if "-- ANDROID_RUN_GUARD" not in main_source:
        last_line = main_source.rstrip().splitlines()[-1]
        if last_line.startswith("return"):
            raise SystemExit("main.lua ends with a top-level return; cannot append the run guard.")
        main_source = main_source + run_guard
        print("Installed Android love.run error reporter.")
    main_lua.write_text(main_source, encoding="utf-8")
