-- Deterministic, backend-neutral physics parity recorder.
-- Records the same named bodies on the original and candidate backends.
local PhysicsContract = require("android_engine.PhysicsContract")

local Parity = {}
Parity.__index = Parity

local FIELDS = {
    "x", "y", "angle", "velocityX", "velocityY", "angularVelocity",
}

local DEFAULT_TOLERANCES = {
    x = 1e-4, y = 1e-4, angle = 1e-4,
    velocityX = 1e-4, velocityY = 1e-4, angularVelocity = 1e-4,
}

local function sortedKeys(value)
    local keys = {}
    for key in pairs(value) do keys[#keys + 1] = key end
    table.sort(keys)
    return keys
end

local function copySnapshot(snapshot)
    local result = {}
    for k, v in pairs(snapshot) do result[k] = v end
    return result
end

function Parity.new(options)
    options = options or {}
    local tolerances = {}
    for k, v in pairs(DEFAULT_TOLERANCES) do tolerances[k] = v end
    for k, v in pairs(options.tolerances or {}) do
        assert(type(v) == "number" and v >= 0,
            "physics parity tolerances must be non-negative numbers")
        tolerances[k] = v
    end
    return setmetatable({
        tolerances = tolerances,
        frames = {},
        events = {},
    }, Parity)
end

function Parity:record(tick, namedBodies)
    assert(type(tick) == "number" and tick >= 0 and tick % 1 == 0,
        "physics parity tick must be a non-negative integer")
    assert(type(namedBodies) == "table", "namedBodies must be a table")
    assert(self.frames[tick] == nil, "duplicate physics parity tick: " .. tick)

    local frame = {}
    for name, body in pairs(namedBodies) do
        assert(type(name) == "string" and name ~= "",
            "physics parity body names must be non-empty strings")
        frame[name] = copySnapshot(PhysicsContract.snapshotBody(body))
    end
    self.frames[tick] = frame
    return self
end

function Parity:recordEvent(tick, eventType, objectA, objectB)
    assert(type(tick) == "number" and tick >= 0 and tick % 1 == 0,
        "physics event tick must be a non-negative integer")
    assert(type(eventType) == "string" and eventType ~= "",
        "physics event type is required")
    self.events[#self.events + 1] = {
        tick = tick,
        type = eventType,
        a = objectA,
        b = objectB,
    }
    return self
end

function Parity:compare(candidate)
    assert(getmetatable(candidate) == Parity, "candidate must be a parity recorder")
    local report = { passed = true, mismatches = {}, comparedFrames = 0, maxError = 0 }

    local function mismatch(kind, tick, name, field, expected, actual, errorValue, tolerance)
        report.passed = false
        report.mismatches[#report.mismatches + 1] = {
            kind = kind, tick = tick, body = name, field = field,
            expected = expected, actual = actual,
            error = errorValue, tolerance = tolerance,
        }
    end

    local referenceTicks = sortedKeys(self.frames)
    for ti = 1, #referenceTicks do
        local tick = referenceTicks[ti]
        local expectedFrame = self.frames[tick]
        local actualFrame = candidate.frames[tick]
        if not actualFrame then
            mismatch("missing_frame", tick, nil, nil, true, false, nil, nil)
        else
            report.comparedFrames = report.comparedFrames + 1
            local expectedNames = sortedKeys(expectedFrame)
            for ni = 1, #expectedNames do
                local name = expectedNames[ni]
                local expected = expectedFrame[name]
                local actual = actualFrame[name]
                if not actual then
                    mismatch("missing_body", tick, name, nil, true, false, nil, nil)
                else
                    for i = 1, #FIELDS do
                        local field = FIELDS[i]
                        local delta = math.abs(expected[field] - actual[field])
                        if delta > report.maxError then report.maxError = delta end
                        if delta > (self.tolerances[field] or 0) then
                            mismatch("numeric", tick, name, field,
                                expected[field], actual[field], delta,
                                self.tolerances[field] or 0)
                        end
                    end
                    for _, field in ipairs({ "bodyType", "awake" }) do
                        if expected[field] ~= actual[field] then
                            mismatch("state", tick, name, field,
                                expected[field], actual[field], nil, nil)
                        end
                    end
                    local expectedFixtures = expected.fixtureFilters or {}
                    local actualFixtures = actual.fixtureFilters or {}
                    if #expectedFixtures ~= #actualFixtures then
                        mismatch("fixture_count", tick, name, nil,
                            #expectedFixtures, #actualFixtures, nil, nil)
                    end
                    for fi = 1, math.max(#expectedFixtures, #actualFixtures) do
                        local ef, af = expectedFixtures[fi], actualFixtures[fi]
                        if not ef or not af then
                            mismatch("fixture_presence", tick, name, tostring(fi),
                                ef ~= nil, af ~= nil, nil, nil)
                        else
                            for _, field in ipairs({ "category", "mask", "group", "userDataName" }) do
                                if ef[field] ~= af[field] then
                                    mismatch("fixture_filter", tick, name,
                                        tostring(fi) .. "." .. field,
                                        ef[field], af[field], nil, nil)
                                end
                            end
                        end
                    end
                end
            end
            local actualNames = sortedKeys(actualFrame)
            for ni = 1, #actualNames do
                local name = actualNames[ni]
                if expectedFrame[name] == nil then
                    mismatch("unexpected_body", tick, name, nil, false, true, nil, nil)
                end
            end
        end
    end

    local candidateTicks = sortedKeys(candidate.frames)
    for ti = 1, #candidateTicks do
        local tick = candidateTicks[ti]
        if self.frames[tick] == nil then
            mismatch("unexpected_frame", tick, nil, nil, false, true, nil, nil)
        end
    end

    if #self.events ~= #candidate.events then
        mismatch("event_count", nil, nil, nil, #self.events, #candidate.events, nil, nil)
    else
        for i = 1, #self.events do
            local a, b = self.events[i], candidate.events[i]
            if a.tick ~= b.tick or a.type ~= b.type or a.a ~= b.a or a.b ~= b.b then
                mismatch("event_order_or_payload", a.tick, nil, nil,
                    a.type .. ":" .. tostring(a.a) .. ":" .. tostring(a.b),
                    b.type .. ":" .. tostring(b.a) .. ":" .. tostring(b.b), nil, nil)
            end
        end
    end
    return report
end

return Parity
