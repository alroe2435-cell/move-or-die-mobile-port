-- Android bridge for the original SLAM audio wrapper.
-- This source file is copied into the extracted game before Android packaging.
-- LÖVE 11.x exposes Source:setFilter; the game's legacy SLAM wrapper calls
-- Source:setLowPassFilter. Preserve the original low-pass behavior by mapping
-- that call to LÖVE's native low-pass filter instead of disabling audio.
local love = assert(_G.love, "LÖVE runtime is not initialized")
local audio = assert(love.audio, "LÖVE audio module is unavailable")
local originalNewSource = assert(audio.newSource, "LÖVE audio.newSource is unavailable")

local function installSourceMethod(source)
    if source == nil then
        return source
    end

    local mt = getmetatable(source)
    if type(mt) ~= "table" and debug and type(debug.getmetatable) == "function" then
        mt = debug.getmetatable(source)
    end
    assert(type(mt) == "table", "Cannot inspect LÖVE Source metatable on Android")

    local methods = mt.__index
    assert(type(methods) == "table", "Unexpected LÖVE Source method table on Android")

    if type(methods.setLowPassFilter) ~= "function" then
        assert(type(methods.setFilter) == "function",
            "LÖVE Source:setFilter is unavailable; cannot preserve SLAM low-pass audio")

        methods.setLowPassFilter = function(self, gain)
            if gain == nil or gain == false then
                return self:setFilter()
            end
            assert(type(gain) == "number", "SLAM low-pass gain must be numeric")
            gain = math.max(0, math.min(1, gain))
            return self:setFilter({ type = "lowpass", highgain = gain })
        end
    end

    return source
end

audio.newSource = function(...)
    return installSourceMethod(originalNewSource(...))
end

print("[AndroidAudioCompatibility] SLAM low-pass filter bridge installed; native LÖVE filter API retained")
