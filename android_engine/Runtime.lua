-- Move or Die Android Engine - runtime kernel.
-- Kept independent of LÖVE so its scheduling contract can be unit-tested.
-- This module is not enabled by the shipping game yet.

local Runtime = {}
Runtime.__index = Runtime

local DEFAULT_STEP = 1 / 60
local DEFAULT_MAX_STEPS = 5

local function finiteNumber(value)
    return type(value) == "number" and value == value
        and value ~= math.huge and value ~= -math.huge
end

function Runtime.new(options)
    options = options or {}
    local step = options.fixedStep or DEFAULT_STEP
    assert(finiteNumber(step) and step > 0, "fixedStep must be a positive finite number")

    return setmetatable({
        fixedStep = step,
        maxSteps = options.maxSteps or DEFAULT_MAX_STEPS,
        accumulator = 0,
        simulationTime = 0,
        tick = 0,
        systems = {},
        systemOrder = {},
        paused = false,
        droppedTime = 0,
    }, Runtime)
end

function Runtime:addSystem(name, system, priority)
    assert(type(name) == "string" and name ~= "", "system name is required")
    assert(type(system) == "table", "system must be a table")
    assert(not self.systems[name], "system already registered: " .. name)
    priority = priority or 0
    assert(finiteNumber(priority), "system priority must be finite")

    local entry = { name = name, system = system, priority = priority }
    self.systems[name] = entry
    self.systemOrder[#self.systemOrder + 1] = entry
    table.sort(self.systemOrder, function(a, b)
        if a.priority == b.priority then return a.name < b.name end
        return a.priority < b.priority
    end)
    if system.attach then system:attach(self) end
    return system
end

function Runtime:removeSystem(name)
    local entry = self.systems[name]
    if not entry then return false end
    if entry.system.detach then entry.system:detach(self) end
    self.systems[name] = nil
    for i = #self.systemOrder, 1, -1 do
        if self.systemOrder[i] == entry then
            table.remove(self.systemOrder, i)
            break
        end
    end
    return true
end

function Runtime:setPaused(paused)
    self.paused = not not paused
end

function Runtime:update(elapsed)
    assert(finiteNumber(elapsed) and elapsed >= 0, "elapsed must be non-negative and finite")
    if self.paused then return 0 end

    -- Prevent a long Android resume/surface stall from causing an unbounded catch-up.
    local maxElapsed = self.fixedStep * self.maxSteps
    if elapsed > maxElapsed then
        self.droppedTime = self.droppedTime + (elapsed - maxElapsed)
        elapsed = maxElapsed
    end
    self.accumulator = self.accumulator + elapsed

    local steps = 0
    while self.accumulator + 1e-12 >= self.fixedStep and steps < self.maxSteps do
        for i = 1, #self.systemOrder do
            local system = self.systemOrder[i].system
            if system.fixedUpdate then system:fixedUpdate(self.fixedStep, self.tick) end
        end
        self.accumulator = self.accumulator - self.fixedStep
        self.simulationTime = self.simulationTime + self.fixedStep
        self.tick = self.tick + 1
        steps = steps + 1
    end
    return steps
end

function Runtime:render(alpha)
    alpha = alpha or (self.accumulator / self.fixedStep)
    assert(finiteNumber(alpha), "render alpha must be finite")
    if alpha < 0 then alpha = 0 elseif alpha > 1 then alpha = 1 end
    for i = 1, #self.systemOrder do
        local system = self.systemOrder[i].system
        if system.render then system:render(alpha) end
    end
end

function Runtime:getStats()
    return {
        tick = self.tick,
        simulationTime = self.simulationTime,
        accumulator = self.accumulator,
        interpolationAlpha = self.accumulator / self.fixedStep,
        droppedTime = self.droppedTime,
        paused = self.paused,
        systemCount = #self.systemOrder,
    }
end

return Runtime
