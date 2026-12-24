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
    "getFixtureList",
    "destroy",
}

PhysicsContract.REQUIRED_FIXTURE_METHODS = {
    "getUserData",
    "setUserData",
    "getFilterData",
    "setFilterData",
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

function PhysicsContract.validateFixture(fixture)
    checkMethods(fixture, PhysicsContract.REQUIRED_FIXTURE_METHODS, "physics fixture")
    return true
end

function PhysicsContract.validateBodyFixtures(body)
    PhysicsContract.validateBody(body)
    local fixtures = body:getFixtureList()
    assert(type(fixtures) == "table", "physics body fixture list must be a table")
    for i = 1, #fixtures do
        PhysicsContract.validateFixture(fixtures[i])
    end
    return true
end


PhysicsContract.REQUIRED_SHAPE_METHODS = {
    "getType",
}

function PhysicsContract.validateShape(shape)
    checkMethods(shape, PhysicsContract.REQUIRED_SHAPE_METHODS, "physics shape")
    local shapeType = shape:getType()
    assert(shapeType == "polygon" or shapeType == "edge" or shapeType == "circle",
        "unsupported original-game debug shape type: " .. tostring(shapeType))
    if shapeType == "polygon" or shapeType == "edge" then
        assert(type(shape.getPoints) == "function",
            "polygon/edge shape is missing getPoints")
    elseif shapeType == "circle" then
        assert(type(shape.getRadius) == "function",
            "circle shape is missing getRadius")
    end
    return true
end

-- The game stores the body and its debug/render shape metadata in a wrapper.
-- shapeArray entries are { shape, isSensor }, where isSensor is a boolean.
function PhysicsContract.validateObject(object)
    assert(type(object) == "table", "physics object wrapper must be a table")
    PhysicsContract.validateBodyFixtures(object.body)
    assert(type(object.shapeArray) == "table",
        "physics object is missing shapeArray")
    for i = 1, #object.shapeArray do
        local entry = object.shapeArray[i]
        assert(type(entry) == "table" and entry[1] ~= nil,
            "physics shapeArray entry must contain a shape")
        PhysicsContract.validateShape(entry[1])
        assert(entry[2] == nil or type(entry[2]) == "boolean",
            "physics shapeArray sensor flag must be nil or boolean")
    end
    return true
end

-- A future backend must expose this snapshot format so the parity harness can
-- compare trajectories and contacts without depending on backend internals.
function PhysicsContract.snapshotBody(body)
    PhysicsContract.validateBody(body)
    local x, y = body:getPosition()
    local vx, vy = body:getLinearVelocity()
    local fixtures = body:getFixtureList()
    local fixtureFilters = {}
    for i = 1, #fixtures do
        PhysicsContract.validateFixture(fixtures[i])
        local category, mask, group = fixtures[i]:getFilterData()
        local userData = fixtures[i]:getUserData()
        fixtureFilters[i] = {
            category = category,
            mask = mask,
            group = group,
            userDataName = type(userData) == "table" and userData[1] or nil,
        }
    end
    return {
        x = x, y = y,
        angle = body:getAngle(),
        velocityX = vx, velocityY = vy,
        angularVelocity = body:getAngularVelocity(),
        bodyType = body:getType(),
        awake = body:isAwake(),
        fixtureFilters = fixtureFilters,
    }
end

return PhysicsContract
