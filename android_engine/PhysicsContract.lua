-- Physics contract for the Move or Die Android engine.
-- This is a validation boundary, not a replacement physics solver.
-- The original Box2D behavior remains authoritative until parity is demonstrated.

local PhysicsContract = {}

PhysicsContract.REQUIRED_WORLD_METHODS = {
    "update",
    "setGravity",
    "getGravity",
    "setCallbacks",
}

PhysicsContract.REQUIRED_BODY_METHODS = {
    "getPosition",
    "setPosition",
    "getAngle",
    "setAngle",
    "getLinearVelocity",
    "setLinearVelocity",
    "getAngularVelocity",
    "setAngularVelocity",
    "setFixedRotation",
    "setType",
    "getType",
    "isAwake",
    "setAwake",
}

local function checkMethods(value, methods, label)
    assert(type(value) == "table" or type(value) == "userdata",
        label .. " must be a table or userdata")
    for i = 1, #methods do
        local method = methods[i]
        assert(type(value[method]) == "function",
            label .. " is missing method " .. method)
    end
end

function PhysicsContract.validateWorld(world)
    checkMethods(world, PhysicsContract.REQUIRED_WORLD_METHODS, "physics world")
    return true
end

function PhysicsContract.validateBody(body)
    checkMethods(body, PhysicsContract.REQUIRED_BODY_METHODS, "physics body")
    return true
end

-- A future backend must expose this snapshot format so the parity harness can
-- compare trajectories and contacts without depending on backend internals.
function PhysicsContract.snapshotBody(body)
    PhysicsContract.validateBody(body)
    local x, y = body:getPosition()
    local vx, vy = body:getLinearVelocity()
    return {
        x = x, y = y,
        angle = body:getAngle(),
        velocityX = vx, velocityY = vy,
        angularVelocity = body:getAngularVelocity(),
        bodyType = body:getType(),
        awake = body:isAwake(),
    }
end

return PhysicsContract
