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

    # The menu audit only ran on the first menu frame, before anything had faded
    # in. Repeat it every 15 seconds so the log shows why buttons stay hidden.
    replace_once(love_mod, """roots > 0 and not androidPostMenuPassProbeLogged[pass]""",
                 """roots > 0 and love.timer.getTime() - (androidPostMenuPassProbeLogged[pass] or -100) > 15""",
                 "repeat the menu audit")
    replace_once(love_mod, """      androidPostMenuPassProbeLogged[pass] = true
""", """      androidPostMenuPassProbeLogged[pass] = love.timer.getTime()
""", "time-stamp the menu audit")

    # Diagnostic only: every 45 seconds, list the UI objects that are enabled for
    # rendering (and what hides them), so missing buttons can be located. It runs
    # for the whole session because the saved log only keeps its last part.
    replace_once(love_mod, """  function mod.updateRendering(""", """  local androidUIDumpAt, androidUIDumps = 0, 0
  local function androidDumpUI()
    local now = love.timer.getTime()
    if now - androidUIDumpAt < 45 then return end
    androidUIDumpAt, androidUIDumps = now, androidUIDumps + 1
    local lines, seen = 0, {}
    local totals = {ui = 0, enabled = 0, children = 0, custom = 0}
    local function walk(object, depth, hiddenBy)
      if seen[object] or depth > 12 then return end
      seen[object] = true
      local enabled = object._renderEnabled ~= false
      if object._isUI or object._renderAbove then
        totals.ui = totals.ui + 1
        if depth > 0 then totals.children = totals.children + 1 end
        if object._customRender then totals.custom = totals.custom + 1 end
        if enabled then totals.enabled = totals.enabled + 1 end
        if enabled and lines < 45 then
          lines = lines + 1
          local width, height = imageDimensions(object)
          print("[AndroidUI] #" .. androidUIDumps .. " id=" .. tostring(object._id)
            .. " parent=" .. tostring(object._parent and object._parent._id)
            .. " hiddenBy=" .. tostring(hiddenBy)
            .. " vis=" .. tostring(object._visible) .. " a=" .. tostring(object._alpha)
            .. " x=" .. tostring(object._x) .. " y=" .. tostring(object._y)
            .. " s=" .. tostring(object._scaleX) .. " size=" .. tostring(width) .. "x" .. tostring(height)
            .. " img=" .. tostring(object._imageName) .. " custom=" .. tostring(object._customRender ~= nil)
            .. " above=" .. tostring(object._renderAbove) .. " layer=" .. tostring(object._layer)
            .. " kids=" .. tostring(#object._children))
        end
      end
      local blocker = hiddenBy
      if not enabled or object._visible == false then blocker = blocker or object._id end
      for i = 1, #object._children do walk(object._children[i], depth + 1, blocker) end
    end
    for i = 1, #objects do
      if not objects[i]._parent then walk(objects[i], 0, nil) end
    end
    print("[AndroidUI] #" .. androidUIDumps .. " total=" .. totals.ui .. " enabled=" .. totals.enabled
      .. " children=" .. totals.children .. " custom=" .. totals.custom)
    for i = 1, #luaRenderables do
      local item = luaRenderables[i]
      print("[AndroidUI] lua#" .. i .. " isUI=" .. tostring(item.isUI) .. " above=" .. tostring(item.renderAbove)
        .. " visible=" .. tostring(item.visible) .. " layer=" .. tostring(item.layer)
        .. " name=" .. tostring(item.name))
    end
  end

  function mod.updateRendering(""", "add the UI dump")
    replace_once(love_mod, """    processPendingDestroy()
  end

  function mod.renderGame(""", """    processPendingDestroy()
    androidDumpUI()
  end

  function mod.renderGame(""", "run the UI dump")

# love.steam is a desktop-only module. Skip optional Steam UI calls when it is
# absent (closing a popup crashed on one of them).
condition = re.compile(r"(?m)^([ \t]*(?:if|elseif)[ \t]+)love\.steam\.")
statement = re.compile(r"(?m)^([ \t]*)(love\.steam\.\w+\([^\r\n]*\))[ \t]*(\r?)$")


def guard_statement(match):
    indent, call, ending = match.groups()
    if call.count("(") != call.count(")"):
        return match.group(0)
    return f"{indent}if love.steam then {call} end{ending}"


for lua_file in sorted(root.rglob("*.lua")):
    raw = lua_file.read_bytes()
    if raw.startswith(b"\x1bLJ") or b"love.steam." not in raw:
        continue
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        continue
    patched = condition.sub(r"\1love.steam and love.steam.", text)
    patched = statement.sub(guard_statement, patched)
    if patched != text:
        lua_file.write_bytes(patched.encode("utf-8"))
        print(f"Guarded optional love.steam calls in {lua_file.relative_to(root)}")

# Android fixes and diagnostics, prepended to main.lua.
overlay = r"""-- ANDROID_SCREEN_LOG
do
  if love.system and love.system.getOS() == "Android" and love.graphics then
    -- LOVE 11 refuses stencil drawing on a Canvas unless a stencil buffer was
    -- requested when the Canvas was activated. Request one for every Canvas.
    local originalSetCanvas = love.graphics.setCanvas
    love.graphics.setCanvas = function(first, ...)
      if first == nil then return originalSetCanvas() end
      if type(first) == "table" then
        if first.stencil ~= nil or first.depthstencil ~= nil then
          return originalSetCanvas(first, ...)
        end
        local setup = {}
        for key, value in pairs(first) do setup[key] = value end
        setup.stencil = true
        return originalSetCanvas(setup)
      end
      if type((...)) == "number" then return originalSetCanvas(first, ...) end
      local setup = {first, ...}
      setup.stencil = true
      return originalSetCanvas(setup)
    end
    local originalPresent = love.graphics.present
    local font = nil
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
        love.graphics.setColor(1, 1, 1, 1)
        love.graphics.print("FPS " .. tostring(love.timer.getFPS()), 4, 4)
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
        print("Installed Android canvas fix and FPS counter in main.lua.")
    if "-- ANDROID_RUN_GUARD" not in main_source:
        last_line = main_source.rstrip().splitlines()[-1]
        if last_line.startswith("return"):
            raise SystemExit("main.lua ends with a top-level return; cannot append the run guard.")
        main_source = main_source + run_guard
        print("Installed Android love.run error reporter.")
    main_lua.write_text(main_source, encoding="utf-8")
