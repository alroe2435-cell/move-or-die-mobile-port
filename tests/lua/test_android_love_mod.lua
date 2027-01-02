-- Contract tests for the Android replacement of the original love.mod module.
-- These tests intentionally use a tiny fake LÖVE graphics surface so they can
-- run under LuaJIT in CI without an Android device.

local AndroidLoveMod = dofile("AndroidLoveMod.lua")

local drawCalls = {}
local colorCalls = {}
local love = {
  graphics = {
    draw = function(...)
      drawCalls[#drawCalls + 1] = {...}
    end,
    setColor = function(r, g, b, a) colorCalls[#colorCalls + 1] = {r, g, b, a} end,
    getColor = function() return 1, 1, 1, 1 end,
    setShader = function() end,
    getShader = function() return nil end,
    getWidth = function() return 800 end,
    getHeight = function() return 600 end,
    push = function() end,
    pop = function() end,
    translate = function() end,
    rotate = function() end,
    scale = function() end,
    rectangle = function() end,
    setLineWidth = function() end,
  },
  timer = {
    getDelta = function() return 1 / 60 end,
  },
}

local mod = AndroidLoveMod.install(love)
assert(type(mod) == "table", "install must return the love.mod API")
for _, name in ipairs({
  "newGameObject", "newDynamicObject", "newUIObject",
  "resetRendering", "updateRendering", "createDynamicBatches",
  "renderGame", "renderDebug", "renderUI", "renderUIAbove",
  "renderOutlineCache", "addLuaRenderable", "removeLuaRenderable",
  "addLuaUIRenderable", "removeLuaUIRenderable",
  "addLuaBatchRenderable", "updateSpatialHash", "addFace", "newAnimation",
  "loadFaceMasks", "removeSkin", "setStdShader",
}) do
  assert(type(mod[name]) == "function", "missing love.mod." .. name)
end

local image = {
  getWidth = function() return 64 end,
  getHeight = function() return 32 end,
}
local world = mod.newGameObject(10, 20, "hero", image)
for _, name in ipairs({
  "setCustomRender", "setDebugDrawFunc", "setBox2dBody", "setPadding", "setX", "getX", "setY", "getY",
  "setPX", "getPX", "setPY", "getPY", "setAlpha", "getAlpha", "setLayer", "getLayer",
  "setDepth", "getDepth", "setAngle", "getAngle", "setName", "getName", "setVisible",
  "getVisible", "setOffsetX", "getOffsetX", "setOffsetY", "getOffsetY", "setRawScaleX",
  "getScaleX", "setRawScaleY", "getScaleY", "setScaleX", "setScaleY", "setScaleXY",
  "setOScaleX", "getOScaleX", "setOScaleY", "getOScaleY", "setSprite", "getSprite",
  "setSpriteSource", "getSpriteSource", "setFixedRotation", "hasFixedRotation",
  "setAlwaysRender", "setIsUI", "isUI", "setRenderAbove", "getRenderAbove", "setQuad",
  "updateQuad", "getQuad", "setSheetScale", "getSheetScale", "setLooping", "setTint",
  "getTint", "setRenderColor", "getRenderColor", "setColorTransform", "getColorTransform",
  "setFinalX", "getFinalX", "setFinalY", "getFinalY", "setFinalAngle", "getFinalAngle",
  "setInitialized", "getInitialized", "setIsFlipped", "getIsFlipped", "setIsSheet",
  "getIsSheet", "setHardMatrix", "setHardCodeColor", "setPostColorMatrix", "getType",
  "setType", "getWhiten", "setWhiten", "getWhiteAlpha", "setWhiteAlpha", "getFlashing",
  "getFlashWhite", "setFirstDeathTile", "getFirstDeathTile", "getIsFirstDeathTile",
  "getFrame", "setFrame", "getFrameCount", "overwriteColor", "getB2XOffset", "setB2XOffset",
  "getB2YOffset", "setB2YOffset", "setGravityFlipped", "getDrawOutline", "setDrawOutline",
  "setOutlineParameters", "setOutlineColor", "getOutlineColor", "setDefaultSpeed",
  "clearSpeedTable", "setSpeedEntry", "addFrame", "clearFrameArray", "setPlaying",
  "setHasSpriteSheetUpdate", "setAnimationUpdate", "enableUpdate", "getUpdateEnabled",
  "enableRender", "getRenderEnabled", "addUpdate", "removeUpdate", "refreshHash",
  "sortChildrenDepth", "newChild", "childrenUpdate", "queueForDestroy", "swapChildren",
  "getWidth", "getHeight", "GetWidth", "GetHeight", "setPupils", "setPupilTargetScale",
  "setPupilSpeed", "setPupilFollow", "resetPupilDefaults", "rollEyes", "hidePupils",
  "updatePupils", "setEnablePreDraw", "setPreDrawFunc", "setEnablePostDraw",
  "setPostDrawFunc", "setEnableMask", "setMaskFunc", "requestOutlineCache", "setWhite",
  "changeSprite", "flash", "alphaFlash", "pulsate", "tryBatchRender", "batchRender",
  "render", "update",
}) do
  assert(type(world[name]) == "function", "missing GameObject c0 method " .. name)
end
assert(world:getX() == 10 and world:getY() == 20, "world object initial position")
assert(world:getWidth() == 64 and world:getHeight() == 32, "world object image dimensions")
assert(world:GetWidth() == 64 and world:GetHeight() == 32, "legacy width aliases")
world:setX(30)
world:setY(40)
world:setAngle(0.5)
world:setScaleXY(2, 3)
assert(world:getX() == 30 and world:getY() == 40, "position setters")
assert(world:getAngle() == 0.5, "angle setter")
assert(world:getScaleX() == 2 and world:getScaleY() == 3, "scale setters")

local preDrawCount, postDrawCount, maskCount = 0, 0, 0
world:setEnablePreDraw(true)
world:setPreDrawFunc(function() preDrawCount = preDrawCount + 1 end)
world:setEnablePostDraw(true)
world:setPostDrawFunc(function() postDrawCount = postDrawCount + 1 end)
world:setEnableMask(true)
world:setMaskFunc(function() maskCount = maskCount + 1 end)
world:setWhite(true, 0.5)
assert(world:getWhiten() == 1 and world:getWhiteAlpha() == 0.5, "white overlay state")
world:requestOutlineCache()
world:changeSprite("hero", image)
assert(world:getSpriteSource() == "hero", "changeSprite updates source")
local batchCalls = 0
assert(world:tryBatchRender(function() batchCalls = batchCalls + 1 end) == true, "tryBatchRender accepts callback")
world:batchRender(function() batchCalls = batchCalls + 1 end)
assert(batchCalls == 2, "batch callbacks are invoked")
world:flash(0.2, 0.1, 2)
world:alphaFlash(0.2, 0.1, 2, 0.2, 1)
world:pulsate(0.1)
world:render()
world:update(0.01)
assert(preDrawCount == 1 and postDrawCount == 1 and maskCount == 1, "pre/post draw and mask callbacks run")
local lastColor = colorCalls[#colorCalls]
assert(lastColor and lastColor[1] == 1 and lastColor[2] == 1
  and lastColor[3] == 1 and lastColor[4] == 1,
  "legacy 0..255 default sprite color is normalized for LÖVE 11.x")

local dynamic = mod.newDynamicObject(5, 6, "dynamic", image)
local ui = mod.newUIObject(7, 8, "ui", image)
assert(dynamic and ui, "all three object constructors must return objects")

local objectDiagnostics = mod.getRenderDiagnostics()
assert(objectDiagnostics.created.game >= 1 and objectDiagnostics.created.dynamic == 1
  and objectDiagnostics.created.ui == 1, "object constructor diagnostics count created roots")
assert(objectDiagnostics.roots >= 3, "new objects must be registered as render roots")

-- Sprite-sheet objects must size and anchor from the active frame quad,
-- not from the dimensions of the entire source texture.
local sheetImage = {
  getWidth = function() return 1024 end,
  getHeight = function() return 2048 end,
}
local frameQuad = {
  getViewport = function() return 100, 200, 120, 60 end,
}
local sheetUI = mod.newUIObject(20, 30, "sheet-ui", sheetImage)
sheetUI:setQuad(frameQuad)
assert(sheetUI:getWidth() == 120 and sheetUI:getHeight() == 60,
  "sprite-sheet dimensions come from the active _quad viewport")

ui:setIsUI(true)

local updateOrder = {}
local updateTwo = function(_, dt)
  assert(dt == 0.25, "update receives frame delta")
  updateOrder[#updateOrder + 1] = 2
end
local updateOne = function()
  updateOrder[#updateOrder + 1] = 1
end
world:addUpdate(2, world, updateTwo)
world:addUpdate(1, world, updateOne)
mod.updateRendering(0.25, 1, false, 1, 1, 0, 0, 0)
assert(updateOrder[1] == 1 and updateOrder[2] == 2, "update callbacks run by ascending priority")
world:removeUpdate(updateOne)
world:removeUpdate(updateTwo)

drawCalls = {}
mod.renderGame(1, 1, 0, 0, 0)
assert(#drawCalls >= 2, "world and dynamic objects are rendered")
for i = 1, #drawCalls do
  assert(drawCalls[i][1] ~= image or drawCalls[i][2] ~= 7, "UI object must not render in game pass")
end

drawCalls = {}
mod.renderUI(1, 1, 0, 0, 0)
assert(#drawCalls >= 1, "UI pass renders UI objects")

-- Original Move or Die calls c0:setCustomRender(function() ... end) to
-- replace the object's normal sprite draw with a closure that draws the full UI.
mod.resetRendering()
local custom = mod.newUIObject(30, 40, "custom", image)
local customRenderCalls, customRenderArgCount = 0, -1
custom:setCustomRender(function(...)
  customRenderCalls = customRenderCalls + 1
  customRenderArgCount = select("#", ...)
end)
drawCalls = {}
mod.renderUI(1, 1, 0, 0, 0)
assert(customRenderCalls == 1, "custom render callback is invoked for its UI pass")
assert(customRenderArgCount == 0, "custom render callback keeps the original zero-argument contract")
assert(#drawCalls == 0, "custom render replaces the default sprite draw")
custom:setCustomRender(nil)
drawCalls = {}
mod.renderUI(1, 1, 0, 0, 0)
assert(#drawCalls == 1, "clearing custom render restores the default sprite draw")

local above = mod.newGameObject(11, 12, "above", image)
above:setRenderAbove(true)
drawCalls = {}
mod.renderUIAbove(1, 1, 0, 0, 0)
assert(#drawCalls >= 1, "above pass renders renderAbove objects")
local aboveWasCameraTransformed = false
for i = 1, #drawCalls do
  if drawCalls[i][1] == image and drawCalls[i][2] == 411 and drawCalls[i][3] == 312 then
    aboveWasCameraTransformed = true
  end
end
assert(aboveWasCameraTransformed, "world renderAbove objects are transformed into screen space")

local luaRenderableCalls = 0
local luaRenderable = {render = function() luaRenderableCalls = luaRenderableCalls + 1 end}
mod.addLuaRenderable(luaRenderable)
mod.renderGame(1, 1, 0, 0, 0)
assert(luaRenderableCalls > 0, "Lua renderables are invoked")
mod.removeLuaRenderable(luaRenderable)

local uiRenderableCalls = 0
local uiRenderable = {
  isUI = false,
  render = function() uiRenderableCalls = uiRenderableCalls + 1 end,
}
mod.addLuaUIRenderable(uiRenderable)
assert(uiRenderable.isUI == true, "UI renderable registration marks the object as UI")
mod.renderGame(1, 1, 0, 0, 0)
assert(uiRenderableCalls == 0, "UI renderable is excluded from the game pass")
mod.renderUI(1, 1, 0, 0, 0)
assert(uiRenderableCalls == 1, "UI renderable is drawn in the UI pass")
mod.removeLuaUIRenderable(uiRenderable)
mod.renderUI(1, 1, 0, 0, 0)
assert(uiRenderableCalls == 1, "removed UI renderable is no longer drawn")

local batchRenderableCalls = 0
local batchRenderable = {render = function() batchRenderableCalls = batchRenderableCalls + 1 end}
mod.addLuaBatchRenderable(batchRenderable)
mod.renderGame(1, 1, 0, 0, 0)
assert(batchRenderableCalls > 0, "Lua SpriteBatch renderables are invoked")

local parent = mod.newGameObject(100, 100, "parent", image)
local child = parent:newChild(4, 5, "child", image)
assert(child:getX() == 4 and child:getY() == 5, "child keeps local coordinates")
parent:setX(200)
drawCalls = {}
mod.renderGame(1, 1, 0, 0, 0)
local childRenderedAtWorldPosition = false
for i = 1, #drawCalls do
  if drawCalls[i][1] == image and drawCalls[i][2] == 604 and drawCalls[i][3] == 405 then
    childRenderedAtWorldPosition = true
  end
end
assert(childRenderedAtWorldPosition, "child rendering composes parent and centered camera transforms")

local frames = mod.newDynamicObject(0, 0, "sheet", image)
frames:addFrame(1, "frame-1")
frames:addFrame(2, "frame-2")
frames:setDefaultSpeed(10)
frames:setLooping(true)
frames:setPlaying(true)
mod.updateRendering(0.2, 1, false, 1, 1, 0, 0, 0)
assert(frames:getFrameCount() == 2, "sprite sheet frame list is retained")
assert(frames:getFrame() >= 1, "sprite sheet frame state is valid")

local animationParent = mod.newGameObject(0, 0, "animation-parent", image)
animationParent:setInitialized(false)
animationParent:setAnimationUpdate(true)
local animatedChild = animationParent:newChild(0, 0, "body", image)
local animation = mod.newAnimation(animationParent, "JoeBlueSheet")
for _, name in ipairs({
  "startAnimationDesc", "startPartDesc", "addFrame", "initializeChild", "update",
  "reinitialize", "gotoAndPlay", "gotoAndStop", "setPaused", "setStopFrame", "toggleWait",
  "attachSound", "removeSound", "getFrame", "setFrame", "getFrameCount", "getCurrentFrame",
  "getCurrentFrameName", "getJustCreated", "setJustCreated", "getRandomizePitch",
  "setRandomizePitch", "setGlobalOffsetX", "setGlobalOffsetY", "setAnimationSpeed",
  "getTotalFrames", "isAtEnd", "setDelay", "setGameObj", "destroy",
}) do
  assert(type(animation[name]) == "function", "missing SolidAnimation c0 method " .. name)
end
animation:startAnimationDesc("Run", 2)
animation:startPartDesc("Run", "Body")
animation:addFrame("Run", "Body", "10", "20", "2", "3", "0.5", "0.75", "4", nil)
animation:addFrame("Run", "Body", "20", "30", "1", "1", "0", "1", "5", nil)
animation:startAnimationDesc("Idle", 1)
animation:startPartDesc("Idle", "Body")
animation:addFrame("Idle", "Body", 0, 0, 1, 1, 0, 1, 1, nil)
animation:initializeChild("Body", animatedChild)
animation:gotoAndPlay("Run", "Idle")
animation:update(0)
assert(animatedChild:getX() == 10 and animatedChild:getY() == 20, "animation applies first frame position")
assert(animatedChild:getScaleX() == 2 and animatedChild:getScaleY() == 3, "animation applies first frame scale")
assert(animatedChild:getAngle() == 0.5 and animatedChild:getAlpha() == 0.75, "animation applies first frame rotation and alpha")
assert(animation:getCurrentFrame() == "Run" and animation:getFrameCount() == 2, "animation frame metadata")
assert(animationParent:getInitialized() == true, "animation initialization releases parent render gate")
local sound = {playCount = 0, Play = function(self) self.playCount = self.playCount + 1 end}
animation:attachSound("Run", 2, sound)
animation:setPaused(true)
mod.updateRendering(1, 1, false, 1, 1, 0, 0, 0)
assert(animation:getFrame() == 1, "paused animation does not advance")
animation:setPaused(false)
animation:setAnimationSpeed(1)
mod.updateRendering(1 / 60, 1, false, 1, 1, 0, 0, 0)
assert(animation:getFrame() == 2, "parent rendering update advances animation by frame duration")
assert(sound.playCount == 1, "frame-bound sound plays on the matching frame")
mod.updateRendering(1 / 60, 1, false, 1, 1, 0, 0, 0)
assert(animation:getCurrentFrame() == "Idle", "animation transitions to its next animation")
animation:removeSound(sound)
animation:setGameObj(animationParent)
animation:setDelay("Run", 0.05)
animation:gotoAndPlay("Run")
mod.updateRendering(1 / 60, 1, false, 1, 1, 0, 0, 0)
assert(animation:getFrame() == 1, "per-animation delay holds the current frame")
mod.updateRendering(0.05, 1, false, 1, 1, 0, 0, 0)
assert(animation:getFrame() == 2, "per-animation delay advances after its duration")
animation:gotoAndStop("Run")
assert(animation:getFrame() == 1, "gotoAndStop selects first frame")
assert(animation:getTotalFrames() == 3, "animation total frame count")
assert(animation:isAtEnd() == false, "animation end state is reported")
animation:toggleWait(true)
animation:setStopFrame(true)
animation:reinitialize()
animation:destroy()

mod.addFace("skin", "Eyes", 10, 10, 0, {}, 0, {})
mod.loadFaceMasks()
mod.removeSkin("skin")
local colorShaderCalls = {}
local colorShader = {
  send = function(_, name, value)
    colorShaderCalls[name] = value
  end,
}
mod.setStdShader("ColorTransform", colorShader)
world:setAlpha(0.5)
world:setColorTransform({
  0.5, 0, 0, 0, 0,
  0, 1, 0, 0, 0,
  0, 0, 1, 0, 0,
  0, 0, 0, 1, 0,
})
world:render()
assert(colorShaderCalls.array and colorShaderCalls.array[1] == 0.5, "non-identity ColorTransform shader receives the object matrix")
assert(colorShaderCalls.Alpha == 0.5, "ColorTransform shader receives object alpha")
world:overwriteColor({1, 0, 0, 0.5})
world:render()
assert(colorShaderCalls.overwriteColor[1] == 1 and colorShaderCalls.overwriteColor[2] == 0
  and colorShaderCalls.overwriteColor[4] == 0.5, "overwriteColor uses normalized shader values")
world:overwriteColor(nil)
world:setAlpha(1)
world:setColorTransform(nil)

local outlineShaderCalls = {}
local outlineShader = {
  send = function(_, name, value)
    outlineShaderCalls[name] = value
  end,
}
mod.setStdShader("Outline", outlineShader)
above:setDrawOutline(true)
above:setOutlineParameters({255, 0, 0, 255}, 2)
mod.renderOutlineCache(1, 1, 0, 0, 0)
assert(outlineShaderCalls.textureDimensions, "outline shader receives texture dimensions")

mod.setStdShader("standard", {})
mod.createDynamicBatches()
mod.updateSpatialHash()
mod.renderDebug(1, 1, 0, 0, 0)
mod.renderOutlineCache(1, 1, 0, 0, 0)

mod.resetRendering()
drawCalls = {}
mod.renderGame(1, 1, 0, 0, 0)
assert(#drawCalls == 0, "resetRendering clears registered render objects")

print("Android love.mod contract tests passed.")

-- Android touch bridge: the original menu gates clicks on love.mouse.isVisible()
-- and touch input arrives through love.handlers. Verify both contracts.
do
  local AndroidInputMod = dofile("AndroidLoveMod.lua")
  local calls = {}
  local fakeLove = {
    graphics = {
      draw = function() end, setColor = function() end, getColor = function() return 1, 1, 1, 1 end,
      setShader = function() end, getShader = function() return nil end,
      getWidth = function() return 800 end, getHeight = function() return 600 end,
      push = function() end, pop = function() end, translate = function() end,
      rotate = function() end, scale = function() end, rectangle = function() end, setLineWidth = function() end,
    },
    timer = { getDelta = function() return 1 / 60 end },
    system = { getOS = function() return "Android" end },
    mouse = {
      isVisible = function() return false end,
      setVisible = function(value) calls[#calls + 1] = "setVisible:" .. tostring(value) end,
    },
    handlers = {
      mousepressed = function(x, y, b) calls[#calls + 1] = "pressed:" .. tostring(x) .. "," .. tostring(y) .. "," .. tostring(b) end,
      mousereleased = function() end,
      mousemoved = function() end,
      touchpressed = function() end,
      touchreleased = function() end,
      joystickadded = function() end,
    },
  }
  AndroidInputMod.install(fakeLove)
  assert(fakeLove.mouse.isVisible() == true, "Android mouse must report visible for the original menu gates")
  fakeLove.mouse.setVisible(false)
  assert(fakeLove.mouse.isVisible() == true, "Android mouse must stay visible after setVisible(false)")
  fakeLove.handlers.mousepressed(365.5, 235.3, 1, true, 1)
  assert(calls[#calls] == "pressed:365.5,235.3,1", "mousepressed handler must still reach the game callback")
  assert(type(fakeLove.handlers.touchpressed) == "function", "touchpressed handler must be wrapped")
  print("Android input bridge tests passed.")
end
