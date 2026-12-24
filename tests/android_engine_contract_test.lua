package.path = "./?.lua;./?/init.lua;" .. package.path

local Runtime = require("android_engine.Runtime")
local PhysicsContract = require("android_engine.PhysicsContract")
local PhysicsParity = require("android_engine.PhysicsParity")

local calls = {}
local runtime = Runtime.new({ fixedStep = 1 / 60, maxSteps = 5 })
runtime:addSystem("physics", {
    fixedUpdate = function(_, dt, tick)
        calls[#calls + 1] = { "physics", dt, tick }
    end,
}, 10)
runtime:addSystem("game", {
    fixedUpdate = function(_, dt, tick)
        calls[#calls + 1] = { "game", dt, tick }
    end,
}, 20)

assert(runtime:update(1 / 30) == 2, "two fixed steps should run")
assert(#calls == 4, "both systems should run on both fixed steps")
assert(calls[1][1] == "physics" and calls[2][1] == "game",
    "systems must run in ascending priority order")
assert(calls[1][3] == 0 and calls[3][3] == 1,
    "tick index must advance deterministically")

runtime:setPaused(true)
assert(runtime:update(1) == 0, "paused runtime must not simulate")
runtime:setPaused(false)

local fixture = {
    getUserData = function() return { "player" } end,
    setUserData = function() end,
    getFilterData = function() return 1, 65535, 0 end,
    setFilterData = function() end,
}
local body = {
    getPosition = function() return 2, 3 end,
    setPosition = function() end,
    getAngle = function() return 0 end,
    setAngle = function() end,
    getLinearVelocity = function() return 4, 5 end,
    setLinearVelocity = function() end,
    getAngularVelocity = function() return 0 end,
    setAngularVelocity = function() end,
    setFixedRotation = function() end,
    setType = function() end,
    getType = function() return "dynamic" end,
    isAwake = function() return true end,
    setAwake = function() end,
    getFixtureList = function() return { fixture } end,
    destroy = function() end,
}

assert(PhysicsContract.validateBodyFixtures(body))
local polygon = {
    getType = function() return "polygon" end,
    getPoints = function() return -1, -1, 1, -1, 1, 1, -1, 1 end,
}
assert(PhysicsContract.validateObject({
    body = body,
    shapeArray = { { polygon, false } },
}), "physics wrapper shape/sensor contract mismatch")
local snapshot = PhysicsContract.snapshotBody(body)
assert(snapshot.x == 2 and snapshot.y == 3, "body snapshot position mismatch")
assert(snapshot.velocityX == 4 and snapshot.velocityY == 5,
    "body snapshot velocity mismatch")

local reference = PhysicsParity.new()
local candidate = PhysicsParity.new()
reference:record(0, { player = body })
candidate:record(0, { player = body })
reference:recordEvent(0, "beginContact", "player", "floor")
candidate:recordEvent(0, "beginContact", "player", "floor")
local parity = reference:compare(candidate)
assert(parity.passed and parity.comparedFrames == 1,
    "identical physics traces must pass parity")

local differentBody = {}
for k, v in pairs(body) do differentBody[k] = v end
differentBody.getPosition = function() return 2.1, 3 end
local different = PhysicsParity.new()
different:record(0, { player = differentBody })
assert(not reference:compare(different).passed,
    "different body trajectories must fail parity")

print("ANDROID_ENGINE_CONTRACT_TEST=PASS")
