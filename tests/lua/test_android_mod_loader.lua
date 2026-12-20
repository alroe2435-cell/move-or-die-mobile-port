-- Regression: the Android Steam proxy must not trigger an infinite Workshop wait.\nlocal root = assert(arg[1], "game root argument required")
package.path = root .. "/?.lua;" .. package.path

local steamCalls = 0
package.preload["Engine/JSON"] = function()
  return {
    decode = function(_, raw)
      assert(raw == "{}", "unexpected test modinfo")
      return { name = "Android Local Test Mod", description = "test", author = "QA" }
    end,
    encode = function() return "{}" end,
  }
end
-- Reproduce the Android desktop-integration proxy bug: missing fields resolve
-- to truthy no-op functions. The loader must not mistake that for initialized Steam.
local steam = setmetatable({}, {
  __index = function()
    return function() steamCalls = steamCalls + 1 end
  end
})
package.preload["Engine/Steam"] = function() return steam end

local mounted = {}
love = {
  system = { getOS = function() return "Android" end },
  filesystem = {
    getDirectoryItems = function(path)
      if path == "Mods" then return { "Android Local Test Mod" } end
      if path == "Mods/Android Local Test Mod" then return { "modinfo.txt", "example.txt" } end
      return {}
    end,
    isDirectory = function(path) return path == "Mods/Android Local Test Mod" end,
    isFile = function(path) return path == "Mods/Android Local Test Mod/example.txt" end,
    exists = function(path) return path == "Mods/Android Local Test Mod/modinfo.txt" end,
    read = function(path)
      assert(path == "Mods/Android Local Test Mod/modinfo.txt")
      return "{}"
    end,
    mount = function(path)
      mounted[path] = true
      return true
    end,
    unmount = function(path)
      mounted[path] = nil
      return true
    end,
  }
}
isempty = function(value) return value == nil or value == "" end
local manager = dofile(root .. "/Src/ModManager.lua")
manager:loadMods()
assert(#manager.modList == 1, "local mod was not discovered")
assert(manager.modList[1].name == "Android Local Test Mod", "wrong local mod loaded")
assert(mounted["Mods/Android Local Test Mod"], "local mod folder was not mounted")
assert(steamCalls == 0, "Steam Workshop was called despite uninitialized proxy")
print("Android local mod loader test passed: local mod discovered, mounted, Steam Workshop bypassed.")
