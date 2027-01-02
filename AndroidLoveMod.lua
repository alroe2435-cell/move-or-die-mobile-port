-- Android compatibility implementation for Move or Die's custom love.mod API.
-- This is a clean-room Lua implementation based on the recovered game-side
-- callers. It intentionally leaves love.physics / Box2D untouched.
local AndroidLoveMod = {}

local function copyArray(source, count)
  local result = {}
  if type(source) ~= "table" then
    return result
  end
  local limit = count or #source
  for i = 1, limit do
    result[i] = source[i]
  end
  return result
end

local function number(value, fallback)
  if type(value) == "number" then
    return value
  end
  local converted = tonumber(value)
  if converted ~= nil then
    return converted
  end
  return fallback or 0
end

local function colorValues(value, alpha)
  if type(value) ~= "table" then
    return 255, 255, 255, alpha or 255
  end
  local r = number(value[1] or value.r, 255)
  local g = number(value[2] or value.g, 255)
  local b = number(value[3] or value.b, 255)
  local a = number(value[4] or value.a, alpha or 255)
  return r, g, b, a
end

function AndroidLoveMod.install(love)
  assert(type(love) == "table", "AndroidLoveMod.install expects the LÖVE table")
  assert(type(love.graphics) == "table", "LÖVE graphics module is unavailable")

  if love.mod and love.mod.__androidLoveMod then
    return love.mod
  end

  local graphics = love.graphics
  local Object = {}
  Object.__index = Object

  local objects = {}
  local luaRenderables = {}
  local batchRenderables = {}
  local pendingDestroy = {}
  local faceMasks = {}
  local standardShaders = {}
  local spatialHash = {}
  local batchPlan = {}
  local nextId = 0
  local spatialDirty = true
  local androidObjectCreateCounts = {game = 0, dynamic = 0, ui = 0}
  local androidObjectProbeCount = 0
  local androidResetCount = 0
  local batchPlanVersion = 0
  local faceMasksLoaded = false
  local unpackValues = unpack or table.unpack

  local function imageFor(name, supplied)
    if supplied ~= nil then
      return supplied
    end
    local images = rawget(_G, "_Images")
    if type(images) == "table" then
      return images[name]
    end
    return nil
  end

  local function imageDimensions(object)
    -- Sprite-sheet animation stores the active frame in _quad; dimensions and draw offsets must use that frame, not the full sheet.
  local quad = object._quad or object.quad
    if quad and type(quad.getViewport) == "function" then
      local _, _, width, height = quad:getViewport()
      return number(width), number(height)
    end
    local image = object.image or object.sprite
    if image and type(image.getWidth) == "function" and type(image.getHeight) == "function" then
      return number(image:getWidth()), number(image:getHeight())
    end
    return number(object.width), number(object.height)
  end

  local function registerObject(object, isRoot)
    nextId = nextId + 1
    object._id = nextId
    object._isRoot = isRoot ~= false
    if object._isRoot then
      objects[#objects + 1] = object
    end
    spatialDirty = true
    return object
  end

  local function makeObject(x, y, imageName, image, kind, parent)
    local object = setmetatable({
      _id = 0,
      _isRoot = parent == nil,
      _destroyed = false,
      _updateEnabled = true,
      _renderEnabled = true,
      _updates = {},
      _children = {},
      _animations = {},
      _frames = {},
      _speedEntries = {},
      _frameIndex = 1,
      _frameElapsed = 0,
      _defaultSpeed = 1,
      _playing = false,
      _looping = false,
      _animationUpdate = false,
      _hasSpriteSheetUpdate = false,
      _debugDrawFunc = nil,
      _box2dBody = nil,
      _parent = parent,
      _kind = kind or "game",
      _isUI = kind == "ui",
      _renderAbove = false,
      _visible = true,
      _alwaysRender = false,
      _fixedRotation = false,
      _isFlipped = false,
      _isSheet = false,
      _initialized = true,
      _x = number(x),
      _y = number(y),
      _px = number(x),
      _py = number(y),
      _finalX = number(x),
      _finalY = number(y),
      _angle = 0,
      _finalAngle = 0,
      _alpha = 1,
      _layer = 1,
      _depth = 1,
      _name = imageName,
      _imageName = imageName,
      image = imageFor(imageName, image),
      sprite = imageFor(imageName, image),
      spriteSource = imageName,
      _scaleX = 1,
      _scaleY = 1,
      _oScaleX = 1,
      _oScaleY = 1,
      _offsetX = nil,
      _offsetY = nil,
      _paddingX = 0,
      _paddingY = 0,
      _sheetScale = 1,
      _quad = nil,
      _tint = nil,
      _renderColor = nil,
      _customRender = nil,
      _colorTransform = nil,
      _hardMatrix = nil,
      _hardCodeColor = nil,
      _postColorMatrix = nil,
      _overwriteColor = nil,
      _whiten = 0,
      _whiteAlpha = 0,
      _flashing = false,
      _flashWhite = false,
      _firstDeathTile = nil,
      _b2XOffset = 0,
      _b2YOffset = 0,
      _gravityFlipped = 1,
      _outlineColor = {255, 255, 255, 255},
      _outlineThickness = 1,
      _drawOutline = false,
      _type = kind or "game",
      _pupilImage = nil,
      _pupilQuad = nil,
      _pupilVisible = true,
      _pupilTargetScale = 1,
      _pupilCurrentScale = 1,
      _pupilSpeed = 10,
      _pupilFollow = nil,
      _pupilFollowX = 0,
      _pupilFollowY = 0,
      _pupilOffsetX = 0,
      _pupilOffsetY = 0,
      _pupilFaceName = nil,
      _pupilSkinName = nil,
      _pupilFaceObject = nil,
      _rollingEyes = false,
      _childrenDepthDirty = false,
      _enablePreDraw = false,
      _preDrawFunc = nil,
      _enablePostDraw = false,
      _postDrawFunc = nil,
      _enableMask = false,
      _maskFunc = nil,
      _outlineRequested = false,
      _flashEffect = nil,
      _alphaFlashEffect = nil,
      _pulsatePower = 0,
      _pulsateTime = 0,
      _baseScaleX = 1,
      _baseScaleY = 1,
    }, Object)
    registerObject(object, parent == nil)
    local objectKind = kind or "game"
    if androidObjectCreateCounts[objectKind] ~= nil then
      androidObjectCreateCounts[objectKind] = androidObjectCreateCounts[objectKind] + 1
    end
    if love.system and type(love.system.getOS) == "function" and love.system.getOS() == "Android"
      and androidObjectProbeCount < 32 then
      androidObjectProbeCount = androidObjectProbeCount + 1
      print("[AndroidRender] object-created; kind=" .. tostring(objectKind)
        .. "; id=" .. tostring(object._id) .. "; roots=" .. tostring(#objects)
        .. "; imageName=" .. tostring(imageName) .. "; hasImage=" .. tostring(object.image ~= nil))
    end
    if parent then
      parent._children[#parent._children + 1] = object
    end
    return object
  end

  local function sortByLayerDepth(a, b)
    local al = number(a._layer or a.layer, 1)
    local bl = number(b._layer or b.layer, 1)
    if al ~= bl then
      return al < bl
    end
    local ad = number(a._depth or a.depth, 1)
    local bd = number(b._depth or b.depth, 1)
    if ad ~= bd then
      return ad < bd
    end
    return number(a._id, 0) < number(b._id, 0)
  end

  local function worldTransform(object, parentTransform)
    local parent = parentTransform or {
      x = 0, y = 0, angle = 0, sx = 1, sy = 1
    }
    local localX = number(object._x)
    local localY = number(object._y)
    local radians = number(parent.angle)
    local parentPositionScaleX = number(parent.positionScaleX, number(parent.sx, 1))
    local parentPositionScaleY = number(parent.positionScaleY, number(parent.sy, 1))
    local scaledX = localX * parentPositionScaleX
    local scaledY = localY * parentPositionScaleY
    local cosine = math.cos(radians)
    local sine = math.sin(radians)
    local worldX = number(parent.x) + scaledX * cosine - scaledY * sine
    local worldY = number(parent.y) + scaledX * sine + scaledY * cosine
    local scaleX = number(parent.sx, 1) * number(object._scaleX, 1) * number(object._oScaleX, 1)
    local scaleY = number(parent.sy, 1) * number(object._scaleY, 1) * number(object._oScaleY, 1)
    if object._isFlipped then
      scaleX = -scaleX
    end
    return {
      x = worldX,
      y = worldY,
      angle = radians + number(object._angle),
      sx = scaleX,
      sy = scaleY,
      positionScaleX = parentPositionScaleX * number(object._scaleX, 1) * number(object._oScaleX, 1),
      positionScaleY = parentPositionScaleY * number(object._scaleY, 1) * number(object._oScaleY, 1),
    }
  end

  local function makeCameraTransform(zoom, localZoom, cameraX, cameraY, rotation)
    local totalZoom = number(zoom, 1) * number(localZoom, 1)
    local angle = -number(rotation)
    local centerX = type(graphics.getWidth) == "function" and graphics.getWidth() / 2 or 0
    local centerY = type(graphics.getHeight) == "function" and graphics.getHeight() / 2 or 0
    if centerX == 0 or centerY == 0 then
      local screen = rawget(_G, "_Screen")
      if screen then
        centerX = number(screen.width, centerX * 2) / 2
        centerY = number(screen.height, centerY * 2) / 2
      end
    end
    local cosine = math.cos(angle)
    local sine = math.sin(angle)
    local cx = number(cameraX)
    local cy = number(cameraY)
    return {
      x = centerX - totalZoom * (cx * cosine - cy * sine),
      y = centerY - totalZoom * (cx * sine + cy * cosine),
      angle = angle,
      sx = totalZoom,
      sy = totalZoom,
      cameraX = cx,
      cameraY = cy,
      centerX = centerX,
      centerY = centerY,
      zoom = totalZoom,
    }
  end

  local androidUIViewportProbeLogged = false
  local function makeUIPositionTransform()
    local logicalWidth = type(graphics.getWidth) == "function" and number(graphics.getWidth()) or 0
    local logicalHeight = type(graphics.getHeight) == "function" and number(graphics.getHeight()) or 0
    local screen = rawget(_G, "_Screen")
    -- GameSetup may retain its original 1920x1080 design coordinates when
    -- SDL exposes a DPI-scaled 731x363 drawable. Prefer the explicitly
    -- measured Android pixel viewport; otherwise use the game's design
    -- viewport as the source coordinate space instead of silently assuming
    -- that design coordinates already equal drawable coordinates.
    local designWidth = number(love._androidPhysicalWidth, 0)
    local designHeight = number(love._androidPhysicalHeight, 0)
    -- The Android startup compatibility path synchronizes _Screen to the
    -- DPI-scaled SDL drawable (731x363 on the diagnostic Pixel profile).
    -- Original Move or Die menu coordinates remain in the 1920x1080 design
    -- space (for example, the main menu anchors at x=960 and y=250/700).
    -- When no physical pixel metrics are available, do not mistake that
    -- synchronized drawable size for the game's original design resolution.
    if designWidth <= 0 or designHeight <= 0 then
      local screenWidth = screen and number(screen.width, 0) or 0
      local screenHeight = screen and number(screen.height, 0) or 0
      if screenWidth > 0 and screenHeight > 0
          and (screenWidth < 1200 or screenHeight < 700) then
        designWidth, designHeight = 1920, 1080
      else
        designWidth = screenWidth > 0 and screenWidth or logicalWidth
        designHeight = screenHeight > 0 and screenHeight or logicalHeight
      end
    end
    local scaleX = designWidth > 0 and logicalWidth / designWidth or 1
    local scaleY = designHeight > 0 and logicalHeight / designHeight or 1
    local uniformScale = math.min(scaleX, scaleY)
    local offsetX = (logicalWidth - designWidth * uniformScale) / 2
    local offsetY = (logicalHeight - designHeight * uniformScale) / 2
    if not androidUIViewportProbeLogged and love.system
        and type(love.system.getOS) == "function" and love.system.getOS() == "Android" then
      androidUIViewportProbeLogged = true
      print("[AndroidRender] ui-viewport-transform; logical=" .. tostring(logicalWidth) .. "x" .. tostring(logicalHeight)
        .. "; androidPhysical=" .. tostring(love._androidPhysicalWidth) .. "x" .. tostring(love._androidPhysicalHeight)
        .. "; design=" .. tostring(designWidth) .. "x" .. tostring(designHeight)
        .. "; scale=" .. tostring(scaleX) .. "x" .. tostring(scaleY))
    end
    return {
      x = offsetX, y = offsetY, angle = 0, sx = 1, sy = 1,
      positionScaleX = uniformScale, positionScaleY = uniformScale,
    }
  end

  local function withCameraTransform(camera, callback)
    if not camera or type(callback) ~= "function" then
      if type(callback) == "function" then callback() end
      return
    end
    if type(graphics.push) == "function" then graphics.push() end
    if type(graphics.translate) == "function" then
      graphics.translate(camera.centerX, camera.centerY)
    end
    if type(graphics.scale) == "function" then
      graphics.scale(camera.zoom, camera.zoom)
    end
    if type(graphics.rotate) == "function" then
      graphics.rotate(camera.angle)
    end
    if type(graphics.translate) == "function" then
      graphics.translate(-camera.cameraX, -camera.cameraY)
    end
    callback()
    if type(graphics.pop) == "function" then graphics.pop() end
  end

  local function objectMatchesPass(object, pass)
    if object._destroyed or object._visible == false or object._renderEnabled == false or object._initialized == false then
      return false
    end
    if pass == "game" then
      return not object._isUI and not object._renderAbove
    elseif pass == "ui" then
      return object._isUI and not object._renderAbove
    elseif pass == "above" then
      return object._renderAbove == true
    end
    return false
  end

  local identityColorMatrix = {
    1, 0, 0, 0, 0,
    0, 1, 0, 0, 0,
    0, 0, 1, 0, 0,
    0, 0, 0, 1, 0,
  }

  local function normalizeColorMatrix(value)
    if type(value) ~= "table" then
      return nil
    end
    local result = {}
    if #value >= 20 then
      for i = 1, 20 do
        result[i] = number(value[i], identityColorMatrix[i])
      end
      return result
    end
    if #value == 4 and type(value[1]) == "table" then
      for row = 1, 4 do
        for column = 1, 5 do
          result[(row - 1) * 5 + column] = number(value[row][column], identityColorMatrix[(row - 1) * 5 + column])
        end
      end
      return result
    end
    return nil
  end

  local function multiplyColorMatrices(a, b)
    local result = {}
    for row = 0, 3 do
      for column = 0, 3 do
        local value = 0
        for k = 0, 3 do
          value = value + a[row * 5 + k + 1] * b[k * 5 + column + 1]
        end
        result[row * 5 + column + 1] = value
      end
      local bias = a[row * 5 + 5]
      for k = 0, 3 do
        bias = bias + a[row * 5 + k + 1] * b[k * 5 + 5]
      end
      result[row * 5 + 5] = bias
    end
    return result
  end

  local function matrixForObject(object)
    local matrix = copyArray(identityColorMatrix, 20)
    local transform = normalizeColorMatrix(object._colorTransform)
    local hard = normalizeColorMatrix(object._hardMatrix)
    local post = normalizeColorMatrix(object._postColorMatrix)
    if transform then matrix = multiplyColorMatrices(transform, matrix) end
    if hard then matrix = multiplyColorMatrices(hard, matrix) end
    if post then matrix = multiplyColorMatrices(post, matrix) end
    return matrix
  end

  local function isIdentityColorMatrix(matrix)
    for i = 1, 20 do
      if matrix[i] ~= identityColorMatrix[i] then
        return false
      end
    end
    return true
  end

  local function normalizeLoveColor(r, g, b, a)
    -- The original game stores colors in 0..255, while LÖVE 11.x expects
    -- normalized 0..1 values. Convert only legacy byte-range colors.
    if math.max(math.abs(r), math.abs(g), math.abs(b), math.abs(a)) > 1 then
      return r / 255, g / 255, b / 255, a / 255
    end
    return r, g, b, a
  end

  local function applyColorShader(object)
    local shader = standardShaders.ColorTransform
    if not shader or type(graphics.setShader) ~= "function" then
      return false, nil
    end
    local matrix = matrixForObject(object)
    local alpha = number(object._alpha, 1)
    if alpha > 1 then alpha = alpha / 255 end
    local overwriteSource = object._overwriteColor
    if overwriteSource == nil and number(object._whiten) > 0 then
      overwriteSource = {1, 1, 1, number(object._whiteAlpha, 1)}
    end
    local overwrite = {0, 0, 0, 0}
    if type(overwriteSource) == "table" then
      local r, g, b, a = colorValues(overwriteSource, 0)
      local maxValue = math.max(math.abs(r), math.abs(g), math.abs(b), math.abs(a))
      if maxValue > 1 then
        overwrite = {r / 255, g / 255, b / 255, a / 255}
      else
        overwrite = {r, g, b, a}
      end
    end
    -- Most original sprites use the identity transform. Drawing those through
    -- the custom matrix shader is unnecessary and can produce a blank frame
    -- on GLES drivers; preserve the native LÖVE texture/color path instead.
    if isIdentityColorMatrix(matrix) and alpha >= 0.9999
        and overwrite[4] == 0 then
      return false, nil
    end
    local previousShader = type(graphics.getShader) == "function" and graphics.getShader() or nil
    if type(shader.send) == "function" then
      pcall(shader.send, shader, "array", matrix)
      pcall(shader.send, shader, "Alpha", alpha)
      pcall(shader.send, shader, "maskOn", 0)
      pcall(shader.send, shader, "maskXY", {0, 0})
      pcall(shader.send, shader, "overwriteColor", overwrite)
    end
    graphics.setShader(shader)
    return true, previousShader
  end

  local function setDrawColor(object, shaderActive)
    if type(graphics.setColor) ~= "function" then
      return
    end
    local tint = object._renderColor or object._tint
    local r, g, b, a = colorValues(tint, 255)
    if not shaderActive then
      local alpha = number(object._alpha, 1)
      if alpha <= 1 then
        a = a * alpha
      else
        a = alpha
      end
    end
    r, g, b, a = normalizeLoveColor(r, g, b, a)
    graphics.setColor(r, g, b, a)
  end

  local function polygonCentroid(points)
    if type(points) ~= "table" or #points < 6 then
      return 0, 0
    end
    local count = math.floor(#points / 2)
    local area = 0
    local cx = 0
    local cy = 0
    for i = 1, count do
      local j = i % count + 1
      local x1 = number(points[i * 2 - 1])
      local y1 = number(points[i * 2])
      local x2 = number(points[j * 2 - 1])
      local y2 = number(points[j * 2])
      local cross = x1 * y2 - x2 * y1
      area = area + cross
      cx = cx + (x1 + x2) * cross
      cy = cy + (y1 + y2) * cross
    end
    if math.abs(area) < 0.0001 then
      local x, y = 0, 0
      for i = 1, count do
        x = x + number(points[i * 2 - 1])
        y = y + number(points[i * 2])
      end
      return x / count, y / count
    end
    return cx / (3 * area), cy / (3 * area)
  end

  local function drawPupils(object)
    if object._pupilVisible == false or not object._pupilImage or not object._pupilQuad then
      return
    end
    local faceObject = object._pupilFaceObject
    local faceData = faceMasks[object._pupilSkinName or ""] and faceMasks[object._pupilSkinName or ""][object._pupilFaceName or ""]
    if not faceObject or not faceData then
      return
    end
    local transform = worldTransform(faceObject, faceObject._parent and worldTransform(faceObject._parent) or nil)
    local centerX = number(faceData.centerX)
    local centerY = number(faceData.centerY)
    local followX, followY = 0, 0
    if object._pupilFollow then
      local target = object._pupilFollow
      local tx = type(target.getX) == "function" and target:getX() or number(target._x)
      local ty = type(target.getY) == "function" and target:getY() or number(target._y)
      local fx, fy = transform.x, transform.y
      local dx, dy = tx - fx, ty - fy
      local length = math.sqrt(dx * dx + dy * dy)
      if length > 0.0001 then
        followX = dx / length * 7 + number(object._pupilFollowX)
        followY = dy / length * 7 + number(object._pupilFollowY)
      end
    else
      followX = number(object._pupilFollowX)
      followY = number(object._pupilFollowY)
    end
    local targetScale = number(object._pupilTargetScale, 1)
    local speed = math.max(0, number(object._pupilSpeed, 10))
    local blend = math.min(1, speed / 60)
    object._pupilCurrentScale = object._pupilCurrentScale
      + (targetScale - object._pupilCurrentScale) * blend
    object._pupilOffsetX = object._pupilOffsetX + (followX - object._pupilOffsetX) * blend
    object._pupilOffsetY = object._pupilOffsetY + (followY - object._pupilOffsetY) * blend

    local imageWidth = type(object._pupilImage.getWidth) == "function" and object._pupilImage:getWidth() or 16
    local imageHeight = type(object._pupilImage.getHeight) == "function" and object._pupilImage:getHeight() or 16
    local _, _, quadWidth, quadHeight = object._pupilQuad:getViewport()
    quadWidth = number(quadWidth, imageWidth)
    quadHeight = number(quadHeight, imageHeight)
    local polygons = {faceData.left or {}, faceData.right or {}}
    for i = 1, 2 do
      local points = polygons[i]
      if type(points) == "table" and #points >= 6 then
        local cx, cy = polygonCentroid(points)
        local localX = cx - centerX
        local localY = cy - centerY
        local px = transform.x + localX * transform.sx * math.cos(transform.angle)
          - localY * transform.sy * math.sin(transform.angle)
        local py = transform.y + localX * transform.sx * math.sin(transform.angle)
          + localY * transform.sy * math.cos(transform.angle)
        local offsetX = object._pupilOffsetX * transform.sx
        local offsetY = object._pupilOffsetY * transform.sy
        local drawX = px + offsetX
        local drawY = py + offsetY
        if type(graphics.stencil) == "function" and type(graphics.setStencilTest) == "function"
          and type(graphics.polygon) == "function" then
          local worldPoints = {}
          for p = 1, #points, 2 do
            local lx = (number(points[p]) - centerX) * transform.sx
            local ly = (number(points[p + 1]) - centerY) * transform.sy
            worldPoints[#worldPoints + 1] = transform.x + lx * math.cos(transform.angle) - ly * math.sin(transform.angle)
            worldPoints[#worldPoints + 1] = transform.y + lx * math.sin(transform.angle) + ly * math.cos(transform.angle)
          end
          graphics.stencil(function()
            graphics.polygon("fill", unpackValues(worldPoints))
          end, "replace", 1)
          graphics.setStencilTest("greater", 0)
          if type(graphics.draw) == "function" then
            graphics.draw(object._pupilImage, object._pupilQuad, drawX, drawY,
              transform.angle, transform.sx * object._pupilCurrentScale,
              transform.sy * object._pupilCurrentScale, quadWidth / 2, quadHeight / 2)
          end
          graphics.setStencilTest()
        elseif type(graphics.draw) == "function" then
          graphics.draw(object._pupilImage, object._pupilQuad, drawX, drawY,
            transform.angle, transform.sx * object._pupilCurrentScale,
            transform.sy * object._pupilCurrentScale, quadWidth / 2, quadHeight / 2)
        end
      end
    end
  end

  local function drawObject(object, parentTransform, pass)
    if object._destroyed or object._visible == false or object._renderEnabled == false then
      return
    end
    local transform = worldTransform(object, parentTransform)
    local shouldDraw = pass == nil or objectMatchesPass(object, pass)
    if shouldDraw then
      if object._enablePreDraw and type(object._preDrawFunc) == "function" then
        object._preDrawFunc()
      end
      local function drawImage()
        if type(object._customRender) == "function" then
          object._customRender()
          return
        end
        local image = object.image or object.sprite
        if type(image) == "string" then
          image = imageFor(image)
        end
        if image and type(graphics.draw) == "function" then
          local width, height = imageDimensions(object)
          local scaleFactor = number(object._sheetScale, 1)
          local scaleX = transform.sx * scaleFactor
          local scaleY = transform.sy * scaleFactor
          local offsetX = object._offsetX
          local offsetY = object._offsetY
          if offsetX == nil then offsetX = width / 2 end
          if offsetY == nil then offsetY = height / 2 end
          offsetX = offsetX + number(object._paddingX)
          offsetY = offsetY + number(object._paddingY)
          local shaderActive, previousShader = applyColorShader(object)
          setDrawColor(object, shaderActive)
          if object._quad then
            graphics.draw(image, object._quad, transform.x, transform.y, transform.angle,
              scaleX, scaleY, offsetX, offsetY)
          else
            graphics.draw(image, transform.x, transform.y, transform.angle,
              scaleX, scaleY, offsetX, offsetY)
          end
          if shaderActive and type(graphics.setShader) == "function" then
            graphics.setShader(previousShader)
          end
          if type(graphics.setColor) == "function" then
            graphics.setColor(1, 1, 1, 1)
          end
        end
      end
      if object._enableMask and type(object._maskFunc) == "function" then
        if type(graphics.stencil) == "function" and type(graphics.setStencilTest) == "function" then
          graphics.stencil(function() object._maskFunc() end, "replace", 1)
          graphics.setStencilTest("greater", 0)
          drawImage()
          graphics.setStencilTest()
        else
          object._maskFunc()
          drawImage()
        end
      else
        drawImage()
      end
      if object._enablePostDraw and type(object._postDrawFunc) == "function" then
        object._postDrawFunc()
      end
    end
    local children = {}
    for i = 1, #object._children do
      children[i] = object._children[i]
    end
    table.sort(children, sortByLayerDepth)
    for i = 1, #children do
      drawObject(children[i], transform, pass)
    end
    if shouldDraw and object._pupilImage then
      drawPupils(object)
    end
  end

  local function drawTreeForPass(object, pass, parentTransform)
    drawObject(object, parentTransform, pass)
  end

  local function renderableMatches(object, pass)
    if object.visible == false then
      return false
    end
    if pass == "game" then
      return object.isUI ~= true and object.renderAbove ~= true
    elseif pass == "ui" then
      return object.isUI == true and object.renderAbove ~= true
    elseif pass == "above" then
      return object.renderAbove == true
    end
    return false
  end

  local renderPassProbeCount = {game = 0, ui = 0, above = 0}
  local androidPostMenuPassProbeLogged = {}
  local function renderPass(pass, cameraTransform)
    -- UI objects use the original design viewport in both UI passes. The
    -- above pass also contains UI overlays (for example emote/menu layers);
    -- routing those through the world camera leaves their design-space
    -- coordinates unscaled and can place them outside the Android drawable.
    local uiPositionTransform = (pass == "ui" or pass == "above") and makeUIPositionTransform() or nil
    local items = {}
    local roots = 0
    local rootMatches = 0
    local rootImages = 0
    local rootDrawables = 0
    for i = 1, #objects do
      local object = objects[i]
      if not object._parent then
        roots = roots + 1
        if objectMatchesPass(object, pass) then
          rootMatches = rootMatches + 1
          if object.image or object.sprite then rootImages = rootImages + 1 end
          if (object.image or object.sprite) and object._visible ~= false and object._renderEnabled ~= false then
            rootDrawables = rootDrawables + 1
          end
        end
        items[#items + 1] = {kind = "object", value = object}
      end
    end
    local function appendRenderables(list, kind)
      for i = 1, #list do
        local object = list[i]
        if renderableMatches(object, pass) then
          items[#items + 1] = {kind = kind, value = object}
        end
      end
    end
    appendRenderables(luaRenderables, "lua")
    appendRenderables(batchRenderables, "batch")
    renderPassProbeCount[pass] = (renderPassProbeCount[pass] or 0) + 1
    if renderPassProbeCount[pass] <= 6 then
      local imageCount = 0
      for i = 1, #items do
        local value = items[i].value
        if value.image or value.sprite then imageCount = imageCount + 1 end
      end
      print(string.format("[AndroidRender] pass-probe pass=%s call=%d roots=%d rootMatches=%d rootImages=%d rootDrawables=%d lua=%d batches=%d items=%d itemImages=%d screen=%sx%s",
        tostring(pass), renderPassProbeCount[pass], roots, rootMatches, rootImages, rootDrawables,
        #luaRenderables, #batchRenderables, #items, imageCount,
        tostring(type(graphics.getWidth) == "function" and graphics.getWidth() or "?"),
        tostring(type(graphics.getHeight) == "function" and graphics.getHeight() or "?")))
    end
    local androidPostMenuProbe = love.system and type(love.system.getOS) == "function"
      and love.system.getOS() == "Android" and roots > 0 and not androidPostMenuPassProbeLogged[pass]
    if androidPostMenuProbe then
      local audit = {
        destroyed = 0, invisible = 0, renderDisabled = 0, uninitialized = 0,
        ui = 0, above = 0, gameEligible = 0, uiEligible = 0, aboveEligible = 0,
        noImage = 0, imageNotResolved = 0,
      }
      for i = 1, #objects do
        local object = objects[i]
        if object._destroyed then audit.destroyed = audit.destroyed + 1 end
        if object._visible == false then audit.invisible = audit.invisible + 1 end
        if object._renderEnabled == false then audit.renderDisabled = audit.renderDisabled + 1 end
        if object._initialized == false then audit.uninitialized = audit.uninitialized + 1 end
        if object._isUI then audit.ui = audit.ui + 1 end
        if object._renderAbove then audit.above = audit.above + 1 end
        if not (object.image or object.sprite) then
          audit.noImage = audit.noImage + 1
        elseif type(object.image or object.sprite) == "string" then
          audit.imageNotResolved = audit.imageNotResolved + 1
        end
        if not object._destroyed and object._visible ~= false
            and object._renderEnabled ~= false and object._initialized ~= false then
          if not object._isUI and not object._renderAbove then
            audit.gameEligible = audit.gameEligible + 1
          elseif object._isUI and not object._renderAbove then
            audit.uiEligible = audit.uiEligible + 1
          elseif object._renderAbove then
            audit.aboveEligible = audit.aboveEligible + 1
          end
        end
      end
      print("[AndroidRender] object-filter-audit"
        .. "; destroyed=" .. tostring(audit.destroyed)
        .. "; invisible=" .. tostring(audit.invisible)
        .. "; renderDisabled=" .. tostring(audit.renderDisabled)
        .. "; uninitialized=" .. tostring(audit.uninitialized)
        .. "; ui=" .. tostring(audit.ui)
        .. "; above=" .. tostring(audit.above)
        .. "; gameEligible=" .. tostring(audit.gameEligible)
        .. "; uiEligible=" .. tostring(audit.uiEligible)
        .. "; aboveEligible=" .. tostring(audit.aboveEligible)
        .. "; noImage=" .. tostring(audit.noImage)
        .. "; imageNotResolved=" .. tostring(audit.imageNotResolved))
    end
    local androidPostMenuDrawcallsBefore = nil
    if androidPostMenuProbe then
      local imageCount = 0
      for i = 1, #items do
        local value = items[i].value
        if value.image or value.sprite then imageCount = imageCount + 1 end
      end
      if type(graphics.getStats) == "function" then
        local ok, stats = pcall(graphics.getStats)
        if ok and type(stats) == "table" then
          androidPostMenuDrawcallsBefore = number(stats.drawcalls)
        end
      end
      print("[AndroidRender] post-menu-pass pass=" .. tostring(pass)
        .. "; roots=" .. tostring(roots)
        .. "; rootMatches=" .. tostring(rootMatches)
        .. "; rootImages=" .. tostring(rootImages)
        .. "; rootDrawables=" .. tostring(rootDrawables)
        .. "; lua=" .. tostring(#luaRenderables)
        .. "; batches=" .. tostring(#batchRenderables)
        .. "; items=" .. tostring(#items)
        .. "; itemImages=" .. tostring(imageCount)
        .. "; createdUI=" .. tostring(androidObjectCreateCounts.ui))
    end
    table.sort(items, function(a, b)
      return sortByLayerDepth(a.value, b.value)
    end)
    for i = 1, #items do
      local item = items[i]
      if item.kind == "object" then
        local parentTransform = nil
        -- The above pass may contain both screen-space UI and world
        -- overlays; select the transform from the original object type.
        if item.value._isUI then
          parentTransform = uiPositionTransform
        elseif cameraTransform then
          parentTransform = cameraTransform
        end
        drawTreeForPass(item.value, pass, parentTransform)
      elseif item.kind == "batch" then
        if type(item.value.render) == "function" then
          local callback = function() item.value:render(true) end
          if cameraTransform and item.value.isUI ~= true then
            withCameraTransform(cameraTransform, callback)
          else
            callback()
          end
        end
      elseif item.kind == "lua" then
        if type(item.value.render) == "function" then
          local callback = function() item.value:render() end
          if cameraTransform and item.value.isUI ~= true then
            withCameraTransform(cameraTransform, callback)
          else
            callback()
          end
        end
      end
    end
    if androidPostMenuProbe then
      local drawcallsAfter = nil
      if type(graphics.getStats) == "function" then
        local ok, stats = pcall(graphics.getStats)
        if ok and type(stats) == "table" then drawcallsAfter = number(stats.drawcalls) end
      end
      local delta = androidPostMenuDrawcallsBefore ~= nil and drawcallsAfter ~= nil
        and tostring(drawcallsAfter - androidPostMenuDrawcallsBefore) or "unavailable"
      print("[AndroidRender] post-menu-draw pass=" .. tostring(pass)
        .. "; drawcallsBefore=" .. tostring(androidPostMenuDrawcallsBefore)
        .. "; drawcallsAfter=" .. tostring(drawcallsAfter)
        .. "; drawcallDelta=" .. delta)
      -- Capture the exact objects admitted to each post-menu pass. This is
      -- diagnostic-only: it does not alter transforms, visibility, or drawing.
      local loggedObjects = 0
      for i = 1, #objects do
        local object = objects[i]
        if not object._parent and objectMatchesPass(object, pass) and loggedObjects < 8 then
          loggedObjects = loggedObjects + 1
          local diagnosticParentTransform = object._isUI
            and uiPositionTransform or cameraTransform
          local transform = worldTransform(object, diagnosticParentTransform)
          local width, height = imageDimensions(object)
          local image = object.image or object.sprite
          local imageWidth = image and type(image.getWidth) == "function" and image:getWidth() or "?"
          local imageHeight = image and type(image.getHeight) == "function" and image:getHeight() or "?"
          local canvasLabel = "default"
          if type(graphics.getCanvas) == "function" then
            local ok, currentCanvas = pcall(graphics.getCanvas)
            if ok and currentCanvas ~= nil then
              local cw = type(currentCanvas.getWidth) == "function" and currentCanvas:getWidth() or "?"
              local ch = type(currentCanvas.getHeight) == "function" and currentCanvas:getHeight() or "?"
              canvasLabel = tostring(cw) .. "x" .. tostring(ch)
            end
          end
          print("[AndroidRender] post-menu-object"
            .. "; pass=" .. tostring(pass)
            .. "; id=" .. tostring(object._id)
            .. "; image=" .. tostring(object._imageName)
            .. "; x=" .. tostring(transform.x)
            .. "; y=" .. tostring(transform.y)
            .. "; scaleX=" .. tostring(transform.sx)
            .. "; scaleY=" .. tostring(transform.sy)
            .. "; alpha=" .. tostring(object._alpha)
            .. "; objectSize=" .. tostring(width) .. "x" .. tostring(height)
            .. "; imageSize=" .. tostring(imageWidth) .. "x" .. tostring(imageHeight)
            .. "; quad=" .. tostring(object._quad ~= nil)
            .. "; canvas=" .. canvasLabel)
        end
      end
      androidPostMenuPassProbeLogged[pass] = true
    end
  end

  local function updateObject(object, dt, pauseNonUI)
    if object._destroyed then
      return
    end
    local shouldUpdate = object._updateEnabled and (not pauseNonUI or object._isUI)
    if shouldUpdate then
      table.sort(object._updates, function(a, b)
        return a.priority < b.priority
      end)
      local updates = {}
      for i = 1, #object._updates do
        updates[i] = object._updates[i]
      end
      for i = 1, #updates do
        local entry = updates[i]
        if entry.active and type(entry.callback) == "function" then
          entry.callback(entry.owner, dt)
        end
      end
      if object._flashEffect then
        local effect = object._flashEffect
        effect.elapsed = effect.elapsed + dt
        if effect.elapsed >= effect.duration then
          object._flashEffect = nil
          object._flashing = false
        else
          local interval = math.max(0.01, effect.interval)
          object._flashing = math.floor(effect.elapsed / interval) % 2 == 0
        end
      end
      if object._alphaFlashEffect then
        local effect = object._alphaFlashEffect
        effect.elapsed = effect.elapsed + dt
        if effect.elapsed >= effect.duration then
          object._alpha = effect.maxAlpha
          object._alphaFlashEffect = nil
        else
          local interval = math.max(0.01, effect.interval)
          if math.floor(effect.elapsed / interval) % 2 == 0 then
            object._alpha = effect.minAlpha
          else
            object._alpha = effect.maxAlpha
          end
        end
      end
      if object._pulsatePower > 0 then
        object._pulsateTime = object._pulsateTime + dt
        local pulse = 1 + math.sin(object._pulsateTime * 12) * object._pulsatePower
        object._scaleX = object._baseScaleX * pulse
        object._scaleY = object._baseScaleY * pulse
      end
      if object._animationUpdate then
        for i = 1, #object._animations do
          object._animations[i]:update(dt)
        end
      end
      if object._animationUpdate or object._hasSpriteSheetUpdate then
        local count = #object._frames
        if count > 0 and object._playing then
          local speed = number(object._speedEntries[object._frameIndex], object._defaultSpeed)
          local interval = math.max(1 / 240, speed / 60)
          object._frameElapsed = object._frameElapsed + math.max(0, dt)
          while object._frameElapsed >= interval do
            object._frameElapsed = object._frameElapsed - interval
            object._frameIndex = object._frameIndex + 1
            if object._frameIndex > count then
              if object._looping then
                object._frameIndex = 1
              else
                object._frameIndex = count
                object._playing = false
                break
              end
            end
            local frame = object._frames[object._frameIndex]
            if frame then
              object._quad = frame.quad
            end
            speed = number(object._speedEntries[object._frameIndex], object._defaultSpeed)
            interval = math.max(1 / 240, speed / 60)
          end
        end
      end
    end
    for i = 1, #object._children do
      updateObject(object._children[i], dt, pauseNonUI)
    end
  end

  local function processPendingDestroy()
    local pending = pendingDestroy
    pendingDestroy = {}
    for i = 1, #pending do
      local entry = pending[i]
      if type(entry.callback) == "function" then
        entry.callback()
      end
      local object = entry.object
      if object then
        object._destroyed = true
        object._children = {}
      end
    end
    local kept = {}
    for i = 1, #objects do
      if not objects[i]._destroyed then
        kept[#kept + 1] = objects[i]
      end
    end
    objects = kept
    spatialDirty = true
  end

  local function addRenderable(list, object)
    if type(object) ~= "table" then
      return
    end
    for i = 1, #list do
      if list[i] == object then
        return
      end
    end
    list[#list + 1] = object
  end

  local function removeRenderable(list, object)
    for i = #list, 1, -1 do
      if list[i] == object then
        table.remove(list, i)
      end
    end
  end

  local function buildBatchPlan()
    local groups = {}
    for i = 1, #objects do
      local object = objects[i]
      if not object._destroyed and object.image then
        local key = object.imageName or object.image
        local group = groups[key]
        if not group then
          group = {image = object.image, objects = {}}
          groups[key] = group
        end
        group.objects[#group.objects + 1] = object
      end
    end
    batchPlan = groups
    batchPlanVersion = batchPlanVersion + 1
  end

  local function buildSpatialHash()
    spatialHash = {}
    local cellSize = 512
    for i = 1, #objects do
      local object = objects[i]
      if not object._destroyed and not object._isUI then
        local transform = worldTransform(object)
        local width, height = imageDimensions(object)
        width = width * math.abs(transform.sx * number(object._sheetScale, 1))
        height = height * math.abs(transform.sy * number(object._sheetScale, 1))
        local minX = math.floor((transform.x - width / 2) / cellSize)
        local maxX = math.floor((transform.x + width / 2) / cellSize)
        local minY = math.floor((transform.y - height / 2) / cellSize)
        local maxY = math.floor((transform.y + height / 2) / cellSize)
        for x = minX, maxX do
          spatialHash[x] = spatialHash[x] or {}
          for y = minY, maxY do
            spatialHash[x][y] = spatialHash[x][y] or {}
            local bucket = spatialHash[x][y]
            bucket[#bucket + 1] = object
          end
        end
      end
    end
    spatialDirty = false
  end

  function Object:setCustomRender(callback)
    if callback ~= nil and type(callback) ~= "function" then
      error("custom render callback must be a function or nil", 2)
    end
    self._customRender = callback
  end
  function Object:setEnablePreDraw(value) self._enablePreDraw = not not value end
  function Object:setPreDrawFunc(callback) self._preDrawFunc = callback end
  function Object:setEnablePostDraw(value) self._enablePostDraw = not not value end
  function Object:setPostDrawFunc(callback) self._postDrawFunc = callback end
  function Object:setEnableMask(value) self._enableMask = not not value end
  function Object:setMaskFunc(callback) self._maskFunc = callback end
  function Object:requestOutlineCache()
    self._outlineRequested = true
  end
  function Object:setWhite(enabled, alpha)
    if enabled then
      self._whiten = 1
      self._whiteAlpha = number(alpha, 1)
    else
      self._whiten = 0
      self._whiteAlpha = 0
    end
  end
  function Object:changeSprite(name, image)
    self.spriteSource = name
    self._imageName = name
    self.sprite = image or imageFor(name)
    self.image = self.sprite
    self._quad = nil
    self._offsetX = nil
    self._offsetY = nil
    spatialDirty = true
  end
  function Object:flash(duration, interval, count)
    self._flashEffect = {
      duration = math.max(0, number(duration)),
      interval = math.max(0.01, number(interval, 0.1)),
      count = count,
      elapsed = 0,
    }
    self._flashing = true
  end
  function Object:alphaFlash(duration, interval, count, minAlpha, maxAlpha)
    self._alphaFlashEffect = {
      duration = math.max(0, number(duration)),
      interval = math.max(0.01, number(interval, 0.1)),
      count = count,
      minAlpha = number(minAlpha, 0.2),
      maxAlpha = number(maxAlpha, 1),
      elapsed = 0,
    }
  end
  function Object:pulsate(power)
    self._baseScaleX = self._scaleX
    self._baseScaleY = self._scaleY
    self._pulsatePower = math.max(0, number(power))
    self._pulsateTime = 0
  end
  function Object:tryBatchRender(batchFunc)
    if type(batchFunc) ~= "function" or not self.image then
      return false
    end
    batchFunc(self)
    return true
  end
  function Object:batchRender(batchFunc)
    if type(batchFunc) == "function" then
      return batchFunc(self)
    end
  end
  function Object:render()
    drawObject(self, nil, nil)
  end
  function Object:update(dt)
    updateObject(self, math.max(0, number(dt)), false)
  end

  function Object:setDebugDrawFunc(callback)
    self._debugDrawFunc = callback
  end

  function Object:setBox2dBody(body)
    self._box2dBody = body
  end

  function Object:setPadding(x, y)
    self._paddingX = number(x)
    self._paddingY = number(y)
  end

  function Object:setX(value) self._x = number(value); spatialDirty = true end
  function Object:getX() return self._x end
  function Object:setY(value) self._y = number(value); spatialDirty = true end
  function Object:getY() return self._y end
  function Object:setPX(value) self._px = number(value) end
  function Object:getPX() return self._px end
  function Object:setPY(value) self._py = number(value) end
  function Object:getPY() return self._py end
  function Object:setAlpha(value) self._alpha = number(value, 1) end
  function Object:getAlpha() return self._alpha end
  function Object:setLayer(value) self._layer = number(value, 1) end
  function Object:getLayer() return self._layer end
  function Object:setDepth(value) self._depth = number(value, 1) end
  function Object:getDepth() return self._depth end
  function Object:setAngle(value) self._angle = number(value); spatialDirty = true end
  function Object:getAngle() return self._angle end
  function Object:setName(value) self._name = value end
  function Object:getName() return self._name end
  -- Bounded forensic tracing: identify which original game call changes
  -- render eligibility before altering any rendering semantics.
  -- Keep separate bounded samples for each transition direction. The original
  -- menu intentionally disables objects during construction; a single per-flag
  -- cap hides the later false->true transitions that determine whether they ever
  -- become renderable.
  local androidFlagMutationProbeCount = {visible = {}, render = {}, ui = {}, above = {}}
  local function traceAndroidFlagMutation(object, flag, oldValue, newValue)
    if oldValue == newValue or not (love.system and type(love.system.getOS) == "function"
        and love.system.getOS() == "Android") then
      return
    end
    local transition = tostring(oldValue) .. "->" .. tostring(newValue)
    local flagCounts = androidFlagMutationProbeCount[flag]
    if type(flagCounts) ~= "table" then
      flagCounts = {}
      androidFlagMutationProbeCount[flag] = flagCounts
    end
    local count = flagCounts[transition] or 0
    if count >= 24 then return end
    flagCounts[transition] = count + 1
    -- Some Android/LuaJIT builds return an empty traceback string even
    -- when debug.traceback exists. Capture concrete caller frames instead.
    local callerFrames = {}
    if debug and type(debug.getinfo) == "function" then
      for level = 3, 7 do
        local ok, info = pcall(debug.getinfo, level, "nSl")
        if ok and type(info) == "table" then
          callerFrames[#callerFrames + 1] = table.concat({
            tostring(info.short_src or info.source or "?"),
            tostring(info.currentline or 0),
            tostring(info.name or info.namewhat or "?")
          }, ":")
        end
      end
    end
    local caller = #callerFrames > 0 and table.concat(callerFrames, " <- ")
      or "debug-frames-unavailable"
    print("[AndroidRender] flag-mutation"
      .. "; flag=" .. tostring(flag)
      .. "; object=" .. tostring(object._id)
      .. "; image=" .. tostring(object._imageName)
      .. "; old=" .. tostring(oldValue)
      .. "; new=" .. tostring(newValue)
      .. "; transition=" .. transition
      .. "; sample=" .. tostring(count + 1)
      .. "; caller=" .. tostring(caller))
  end

  function Object:setVisible(value)
    local nextValue = not not value
    traceAndroidFlagMutation(self, "visible", self._visible, nextValue)
    self._visible = nextValue
  end
  function Object:getVisible() return self._visible end
  function Object:setOffsetX(value) self._offsetX = number(value) end
  function Object:getOffsetX() return self._offsetX end
  function Object:setOffsetY(value) self._offsetY = number(value) end
  function Object:getOffsetY() return self._offsetY end
  function Object:setRawScaleX(value) self._scaleX = number(value, 1); spatialDirty = true end
  function Object:getScaleX() return self._scaleX end
  function Object:setRawScaleY(value) self._scaleY = number(value, 1); spatialDirty = true end
  function Object:getScaleY() return self._scaleY end
  function Object:setScaleX(value) self._scaleX = number(value, 1); spatialDirty = true end
  function Object:setScaleY(value) self._scaleY = number(value, 1); spatialDirty = true end
  function Object:setScaleXY(x, y)
    self._scaleX = number(x, 1)
    self._scaleY = number(y, 1)
    spatialDirty = true
  end
  function Object:setOScaleX(value) self._oScaleX = number(value, 1); spatialDirty = true end
  function Object:getOScaleX() return self._oScaleX end
  function Object:setOScaleY(value) self._oScaleY = number(value, 1); spatialDirty = true end
  function Object:getOScaleY() return self._oScaleY end
  function Object:setSprite(value)
    self.sprite = value
    if type(value) == "string" then
      self.image = imageFor(value)
    elseif value ~= nil then
      self.image = value
    end
  end
  function Object:getSprite() return self.sprite end
  function Object:setSpriteSource(value)
    self.spriteSource = value
    self._imageName = value
    local image = imageFor(value)
    if image then self.image = image end
    spatialDirty = true
  end
  function Object:getSpriteSource() return self.spriteSource end
  function Object:setFixedRotation(value) self._fixedRotation = not not value end
  function Object:hasFixedRotation() return self._fixedRotation end
  function Object:setAlwaysRender(value) self._alwaysRender = not not value end
  function Object:setIsUI(value)
    local nextValue = not not value
    traceAndroidFlagMutation(self, "ui", self._isUI, nextValue)
    self._isUI = nextValue
  end
  function Object:isUI() return self._isUI end
  function Object:setRenderAbove(value)
    local nextValue = not not value
    traceAndroidFlagMutation(self, "above", self._renderAbove, nextValue)
    self._renderAbove = nextValue
  end
  function Object:getRenderAbove() return self._renderAbove end
  function Object:setQuad(value) self._quad = value; spatialDirty = true end
  function Object:updateQuad(value) self:setQuad(value) end
  function Object:getQuad() return self._quad end
  function Object:setSheetScale(value) self._sheetScale = number(value, 1); spatialDirty = true end
  function Object:getSheetScale() return self._sheetScale end
  function Object:setLooping(value) self._looping = not not value end
  function Object:setTint(value) self._tint = value end
  function Object:getTint() return self._tint end
  function Object:setRenderColor(value) self._renderColor = value end
  function Object:getRenderColor() return self._renderColor end
  function Object:setColorTransform(value) self._colorTransform = value end
  function Object:getColorTransform() return self._colorTransform end
  function Object:setFinalX(value) self._finalX = number(value); spatialDirty = true end
  function Object:getFinalX() return self._finalX end
  function Object:setFinalY(value) self._finalY = number(value); spatialDirty = true end
  function Object:getFinalY() return self._finalY end
  function Object:setFinalAngle(value) self._finalAngle = number(value) end
  function Object:getFinalAngle() return self._finalAngle end
  function Object:setInitialized(value) self._initialized = not not value end
  function Object:getInitialized() return self._initialized end
  function Object:setIsFlipped(value) self._isFlipped = not not value end
  function Object:getIsFlipped() return self._isFlipped end
  function Object:setIsSheet(value) self._isSheet = not not value end
  function Object:getIsSheet() return self._isSheet end
  function Object:setHardMatrix(value) self._hardMatrix = value end
  function Object:setHardCodeColor(value) self._hardCodeColor = value end
  function Object:setPostColorMatrix(value) self._postColorMatrix = value end
  function Object:getType() return self._type end
  function Object:setType(value) self._type = value end
  function Object:getWhiten() return self._whiten end
  function Object:setWhiten(value) self._whiten = number(value) end
  function Object:getWhiteAlpha() return self._whiteAlpha end
  function Object:setWhiteAlpha(value) self._whiteAlpha = number(value) end
  function Object:getFlashing() return self._flashing end
  function Object:getFlashWhite() return self._flashWhite end
  function Object:setFirstDeathTile(value) self._firstDeathTile = value end
  function Object:getFirstDeathTile() return self._firstDeathTile end
  function Object:getIsFirstDeathTile() return self._firstDeathTile ~= nil end
  function Object:getFrame() return self._frameIndex end
  function Object:setFrame(value)
    local index = tonumber(value)
    if index then
      self._frameIndex = math.max(1, math.floor(index))
    else
      for i = 1, #self._frames do
        if self._frames[i].name == value then
          self._frameIndex = i
          break
        end
      end
    end
    local frame = self._frames[self._frameIndex]
    if frame then self._quad = frame.quad end
  end
  function Object:getFrameCount() return #self._frames end
  function Object:overwriteColor(value) self._overwriteColor = value end
  function Object:getB2XOffset() return self._b2XOffset end
  function Object:setB2XOffset(value) self._b2XOffset = number(value) end
  function Object:getB2YOffset() return self._b2YOffset end
  function Object:setB2YOffset(value) self._b2YOffset = number(value) end
  function Object:setGravityFlipped(value) self._gravityFlipped = number(value, 1) end
  function Object:getDrawOutline() return self._drawOutline end
  function Object:setDrawOutline(value) self._drawOutline = not not value end
  function Object:setOutlineParameters(color, thickness)
    self._outlineColor = color or self._outlineColor
    self._outlineThickness = number(thickness, 1)
  end
  function Object:setOutlineColor(value) self._outlineColor = value end
  function Object:getOutlineColor() return self._outlineColor end
  function Object:setDefaultSpeed(value) self._defaultSpeed = number(value, 1) end
  function Object:clearSpeedTable() self._speedEntries = {} end
  function Object:setSpeedEntry(index, value)
    self._speedEntries[index] = number(value, self._defaultSpeed)
  end
  function Object:addFrame(name, quad)
    self._frames[#self._frames + 1] = {name = name, quad = quad}
    if #self._frames == 1 then
      self._quad = quad
    end
  end
  function Object:clearFrameArray()
    self._frames = {}
    self._frameIndex = 1
    self._frameElapsed = 0
  end
  function Object:setPlaying(value) self._playing = not not value end
  function Object:setHasSpriteSheetUpdate(value) self._hasSpriteSheetUpdate = not not value end
  function Object:setAnimationUpdate(value) self._animationUpdate = not not value end
  function Object:setBox2dBody(body) self._box2dBody = body end
  function Object:enableUpdate(value) self._updateEnabled = not not value end
  function Object:getUpdateEnabled() return self._updateEnabled end
  function Object:enableRender(value)
    local nextValue = not not value
    traceAndroidFlagMutation(self, "render", self._renderEnabled, nextValue)
    self._renderEnabled = nextValue
  end
  function Object:getRenderEnabled() return self._renderEnabled end
  function Object:addUpdate(priority, owner, callback)
    self._updates[#self._updates + 1] = {
      priority = number(priority, 1),
      owner = owner,
      callback = callback,
      active = true,
    }
  end
  function Object:removeUpdate(callback)
    for i = #self._updates, 1, -1 do
      if self._updates[i].callback == callback then
        self._updates[i].active = false
        table.remove(self._updates, i)
      end
    end
  end
  function Object:refreshHash() spatialDirty = true end
  function Object:sortChildrenDepth()
    table.sort(self._children, sortByLayerDepth)
  end
  function Object:newChild(x, y, imageName, image)
    return makeObject(x, y, imageName, image, self._kind, self)
  end
  function Object:childrenUpdate(dt)
    for i = 1, #self._children do
      updateObject(self._children[i], dt or 0, false)
    end
  end
  function Object:queueForDestroy(callback)
    if self._destroyed then return end
    self._destroyed = true
    pendingDestroy[#pendingDestroy + 1] = {object = self, callback = callback}
    spatialDirty = true
  end
  function Object:swapChildren(other)
    if not other or not other._children then return end
    self._children, other._children = other._children, self._children
    for i = 1, #self._children do self._children[i]._parent = self end
    for i = 1, #other._children do other._children[i]._parent = other end
  end
  function Object:getWidth(noScale)
    local width = imageDimensions(self)
    if noScale then
      return width * number(self._sheetScale, 1)
    end
    return width * math.abs(self._scaleX * self._oScaleX * number(self._sheetScale, 1))
  end
  function Object:getHeight(noScale)
    local _, height = imageDimensions(self)
    if noScale then
      return height * number(self._sheetScale, 1)
    end
    return height * math.abs(self._scaleY * self._oScaleY * number(self._sheetScale, 1))
  end
  Object.GetWidth = Object.getWidth
  Object.GetHeight = Object.getHeight
  function Object:setPupils(imageName, image, quad)
    self._pupilImage = imageFor(imageName, image)
    self._pupilQuad = quad
    self._pupilVisible = true
  end
  function Object:setPupilTargetScale(value) self._pupilTargetScale = number(value, 1) end
  function Object:setPupilSpeed(value) self._pupilSpeed = number(value, 10) end
  function Object:setPupilFollow(x, y, target)
    self._pupilFollowX = number(x)
    self._pupilFollowY = number(y)
    self._pupilFollow = target
  end
  function Object:resetPupilDefaults()
    self._pupilTargetScale = 1
    self._pupilCurrentScale = 1
    self._pupilSpeed = 10
    self._pupilFollow = nil
    self._pupilFollowX = 0
    self._pupilFollowY = 0
    self._pupilOffsetX = 0
    self._pupilOffsetY = 0
    self._pupilVisible = true
    self._rollingEyes = false
  end
  function Object:rollEyes() self._rollingEyes = true end
  function Object:hidePupils() self._pupilVisible = false end
  function Object:updatePupils(dt, skinName, faceName, faceObject)
    self._pupilSkinName = skinName
    self._pupilFaceName = faceName
    self._pupilFaceObject = faceObject
    if self._rollingEyes then
      self._pupilFollowX = 6
      self._pupilFollowY = 0
    end
  end

  local Animation = {}
  Animation.__index = Animation

  local function currentAnimationData(animation)
    return animation._animations[animation._currentAnimation]
  end

  local function applyAnimationFrame(animation)
    local data = currentAnimationData(animation)
    if not data then
      if animation._parentObject then animation._parentObject._initialized = true end
      return
    end
    for partName, part in pairs(data.parts) do
      local child = animation._children[partName]
      local frame = part.frames[animation._frame]
      if child and frame then
        child:setX(frame.x + animation._globalOffsetX)
        child:setY(frame.y + animation._globalOffsetY)
        child:setScaleX(frame.scaleX)
        child:setScaleY(frame.scaleY)
        child:setAngle(frame.rotation)
        child:setAlpha(frame.alpha)
        child:setDepth(frame.depth)
        if frame.colorMatrix ~= nil then
          child:setColorTransform(frame.colorMatrix)
        end
        child:setInitialized(true)
      end
    end
    if animation._parentObject then
      animation._parentObject._initialized = true
    end
  end

  local function playAnimationSounds(animation)
    for i = 1, #animation._sounds do
      local sound = animation._sounds[i]
      if sound.animation == animation._currentAnimation and sound.frame == animation._frame then
        if sound.object then
          if type(sound.object.Play) == "function" then
            sound.object:Play()
          elseif type(sound.object.play) == "function" then
            sound.object:play()
          end
        end
      end
    end
  end

  function Animation:startAnimationDesc(name, frameCount)
    if not self._animations[name] then
      self._animationOrder[#self._animationOrder + 1] = name
    end
    self._animations[name] = {
      name = name,
      frameCount = math.max(0, math.floor(number(frameCount, 0))),
      parts = {},
    }
    if not self._currentAnimation then
      self._currentAnimation = name
      self._frame = 1
    end
  end

  function Animation:startPartDesc(animationName, partName)
    local animation = self._animations[animationName]
    if not animation then
      self:startAnimationDesc(animationName, 0)
      animation = self._animations[animationName]
    end
    animation.parts[partName] = animation.parts[partName] or {frames = {}}
  end

  function Animation:addFrame(animationName, partName, x, y, scaleX, scaleY, rotation, alpha, depth, colorMatrix)
    local animation = self._animations[animationName]
    if not animation then
      self:startAnimationDesc(animationName, 0)
      animation = self._animations[animationName]
    end
    animation.parts[partName] = animation.parts[partName] or {frames = {}}
    local frames = animation.parts[partName].frames
    frames[#frames + 1] = {
      x = number(x),
      y = number(y),
      scaleX = number(scaleX, 1),
      scaleY = number(scaleY, 1),
      rotation = number(rotation),
      alpha = number(alpha, 1),
      depth = number(depth, 1),
      colorMatrix = colorMatrix,
    }
    if #frames > animation.frameCount then
      animation.frameCount = #frames
    end
  end

  function Animation:initializeChild(partName, child)
    self._children[partName] = child
    if child and self._parentObject and child._parent ~= self._parentObject then
      child._parent = self._parentObject
      local found = false
      for i = 1, #self._parentObject._children do
        if self._parentObject._children[i] == child then found = true end
      end
      if not found then
        self._parentObject._children[#self._parentObject._children + 1] = child
      end
    end
  end

  function Animation:gotoAndPlay(name, nextAnimation)
    if not self._animations[name] then return false end
    self._currentAnimation = name
    self._nextAnimation = nextAnimation
    self._stopAfterNext = false
    self._frame = 1
    self._elapsed = 0
    self._playing = true
    self._paused = false
    self._waiting = false
    applyAnimationFrame(self)
    playAnimationSounds(self)
    return true
  end

  function Animation:gotoAndStop(name, stopAtAnimation)
    if not self._animations[name] then return false end
    self._currentAnimation = name
    self._frame = 1
    self._elapsed = 0
    if stopAtAnimation and self._animations[stopAtAnimation] then
      self._nextAnimation = stopAtAnimation
      self._stopAfterNext = true
      self._playing = true
    else
      self._nextAnimation = nil
      self._stopAfterNext = false
      self._playing = false
    end
    self._paused = false
    self._waiting = false
    applyAnimationFrame(self)
    return true
  end

  function Animation:setFrame(value)
    local data = currentAnimationData(self)
    if not data then return end
    self._frame = math.max(1, math.min(data.frameCount, math.floor(number(value, 1))))
    self._elapsed = 0
    applyAnimationFrame(self)
  end

  function Animation:getFrame()
    return self._frame
  end

  function Animation:getFrameCount()
    local data = currentAnimationData(self)
    return data and data.frameCount or 0
  end

  function Animation:getTotalFrames()
    local total = 0
    for _, name in ipairs(self._animationOrder) do
      local data = self._animations[name]
      total = total + (data and data.frameCount or 0)
    end
    return total
  end

  function Animation:getCurrentFrame()
    return self._currentAnimation
  end

  function Animation:getCurrentFrameName()
    return self._currentAnimation
  end

  function Animation:getJustCreated()
    return self._justCreated
  end

  function Animation:setJustCreated(value)
    self._justCreated = not not value
  end

  function Animation:getRandomizePitch()
    return self._randomizePitch
  end

  function Animation:setRandomizePitch(value)
    self._randomizePitch = not not value
  end

  function Animation:setGlobalOffsetX(value)
    self._globalOffsetX = number(value)
    applyAnimationFrame(self)
  end

  function Animation:setGlobalOffsetY(value)
    self._globalOffsetY = number(value)
    applyAnimationFrame(self)
  end

  function Animation:setAnimationSpeed(value)
    self._animationSpeed = math.max(0, number(value, 1))
  end

  function Animation:setDelay(animationName, seconds)
    self._delays[animationName] = math.max(1 / 240, number(seconds, 1 / 60))
  end

  function Animation:setGameObj(gameObject)
    self._gameObject = gameObject
  end

  function Animation:setPaused(value)
    self._paused = not not value
  end

  function Animation:setStopFrame(value)
    self._stopAtEnd = not not value
  end

  function Animation:toggleWait(value)
    if value == nil then
      self._waiting = not self._waiting
    else
      self._waiting = not not value
    end
  end

  function Animation:attachSound(animationName, frame, soundObject)
    self._sounds[#self._sounds + 1] = {
      animation = animationName,
      frame = math.floor(number(frame, 1)),
      object = soundObject,
    }
  end

  function Animation:removeSound(soundObject)
    for i = #self._sounds, 1, -1 do
      if self._sounds[i].object == soundObject then
        table.remove(self._sounds, i)
      end
    end
  end

  function Animation:isAtEnd()
    local data = currentAnimationData(self)
    if not data then return true end
    return self._frame >= data.frameCount and not self._playing
  end

  function Animation:update(dt)
    if self._destroyed then return end
    dt = math.max(0, number(dt))
    if self._justCreated then self._justCreated = false end
    if self._playing and not self._paused and not self._waiting then
      local delay = math.max(1 / 240, number(self._delays[self._currentAnimation], 1 / 60))
      self._elapsed = self._elapsed + dt * self._animationSpeed
      while self._animationSpeed > 0 and self._elapsed >= delay do
        self._elapsed = self._elapsed - delay
        local data = currentAnimationData(self)
        if not data or data.frameCount <= 0 then
          self._playing = false
          break
        end
        self._frame = self._frame + 1
        if self._frame > data.frameCount then
          if self._nextAnimation and self._animations[self._nextAnimation] then
            self._currentAnimation = self._nextAnimation
            self._nextAnimation = nil
            self._frame = 1
            if self._stopAfterNext then
              self._playing = false
              self._stopAfterNext = false
            end
          elseif self._stopAtEnd then
            self._frame = data.frameCount
            self._playing = false
          else
            self._frame = 1
          end
        end
        applyAnimationFrame(self)
        playAnimationSounds(self)
        delay = math.max(1 / 240, number(self._delays[self._currentAnimation], 1 / 60))
        if not self._playing then break end
      end
    else
      applyAnimationFrame(self)
    end
  end

  function Animation:reinitialize()
    self._currentAnimation = self._animationOrder[1]
    self._frame = 1
    self._elapsed = 0
    self._playing = false
    self._paused = false
    self._waiting = false
    self._nextAnimation = nil
    self._stopAfterNext = false
    self._stopAtEnd = false
    applyAnimationFrame(self)
  end

  function Animation:destroy()
    if self._destroyed then return end
    self._destroyed = true
    local parent = self._parentObject
    if parent then
      for i = #parent._animations, 1, -1 do
        if parent._animations[i] == self then
          table.remove(parent._animations, i)
        end
      end
      parent._initialized = true
    end
    self._children = {}
    self._sounds = {}
  end

  local function makeAnimation(parent, sheetName)
    local animation = setmetatable({
      _parentObject = parent,
      _sheetName = sheetName,
      _animations = {},
      _animationOrder = {},
      _children = {},
      _sounds = {},
      _currentAnimation = nil,
      _nextAnimation = nil,
      _frame = 1,
      _elapsed = 0,
      _animationSpeed = 1,
      _delays = {},
      _gameObject = nil,
      _playing = false,
      _paused = false,
      _waiting = false,
      _stopAtEnd = false,
      _stopAfterNext = false,
      _justCreated = true,
      _randomizePitch = false,
      _globalOffsetX = 0,
      _globalOffsetY = 0,
      _destroyed = false,
    }, Animation)
    if parent and parent._animations then
      parent._animations[#parent._animations + 1] = animation
    end
    return animation
  end

  local mod = {
    __androidLoveMod = true,
    _implementation = "lua-compatibility",
  }

  function mod.newGameObject(x, y, imageName, image)
    return makeObject(x, y, imageName, image, "game")
  end

  function mod.newDynamicObject(x, y, imageName, image)
    return makeObject(x, y, imageName, image, "dynamic")
  end

  function mod.newUIObject(x, y, imageName, image)
    return makeObject(x, y, imageName, image, "ui")
  end
  function mod.newAnimation(parentObject, sheetName)
    return makeAnimation(parentObject, sheetName)
  end

  function mod.resetRendering()
    androidResetCount = androidResetCount + 1
    if love.system and type(love.system.getOS) == "function" and love.system.getOS() == "Android" then
      print("[AndroidRender] resetRendering #" .. tostring(androidResetCount)
        .. "; before roots=" .. tostring(#objects)
        .. "; lua=" .. tostring(#luaRenderables)
        .. "; batches=" .. tostring(#batchRenderables)
        .. "; createdGame=" .. tostring(androidObjectCreateCounts.game)
        .. "; createdDynamic=" .. tostring(androidObjectCreateCounts.dynamic)
        .. "; createdUI=" .. tostring(androidObjectCreateCounts.ui))
      if androidResetCount == 1 and debug and type(debug.traceback) == "function" then
        print("[AndroidRender] resetRendering caller: " .. debug.traceback("", 2))
      end
    end
    objects = {}
    luaRenderables = {}
    batchRenderables = {}
    pendingDestroy = {}
    spatialHash = {}
    batchPlan = {}
    spatialDirty = true
  end

  function mod.getRenderDiagnostics()
    return {
      roots = #objects,
      luaRenderables = #luaRenderables,
      batchRenderables = #batchRenderables,
      resetCount = androidResetCount,
      created = {
        game = androidObjectCreateCounts.game,
        dynamic = androidObjectCreateCounts.dynamic,
        ui = androidObjectCreateCounts.ui,
      },
    }
  end

  function mod.createDynamicBatches()
    -- Build the same image-to-object index used by the renderer. Drawing is
    -- deliberately delegated to LÖVE's public graphics API on this fallback.
    buildBatchPlan()
  end

  function mod.updateRendering(dt, b2Factor, pauseNonUI, zoom, localZoom, cameraX, cameraY, cameraRotation)
    dt = math.max(0, number(dt))
    for i = 1, #objects do
      updateObject(objects[i], dt, pauseNonUI == true)
    end
    for i = 1, #luaRenderables do
      local object = luaRenderables[i]
      if type(object.update) == "function" then
        object:update(dt)
      end
    end
    for i = 1, #batchRenderables do
      local object = batchRenderables[i]
      if type(object.update) == "function" then
        object:update(dt)
      end
    end
    if spatialDirty then
      buildSpatialHash()
    end
    processPendingDestroy()
  end

  function mod.renderGame(zoom, localZoom, cameraX, cameraY, cameraRotation)
    -- World-space objects must use the active camera transform. Without this,
    -- the original game keeps updating and playing audio while its world
    -- sprites are drawn at untransformed world coordinates (often off-screen).
    renderPass("game", makeCameraTransform(zoom, localZoom, cameraX, cameraY, cameraRotation))
  end

  function mod.renderUI(zoom, localZoom, cameraX, cameraY, cameraRotation)
    renderPass("ui")
  end

  function mod.renderUIAbove(zoom, localZoom, cameraX, cameraY, cameraRotation)
    renderPass("above", makeCameraTransform(zoom, localZoom, cameraX, cameraY, cameraRotation))
  end

  function mod.renderDebug(zoom, localZoom, cameraX, cameraY, cameraRotation)
    for i = 1, #objects do
      local object = objects[i]
      if not object._destroyed and object._debugDrawFunc then
        object._debugDrawFunc()
      end
    end
  end

  function mod.renderOutlineCache(zoom, localZoom, cameraX, cameraY, cameraRotation)
    local camera = makeCameraTransform(zoom, localZoom, cameraX, cameraY, cameraRotation)
    local outlineShader = standardShaders.Outline
    for i = 1, #objects do
      local object = objects[i]
      if object._drawOutline and not object._destroyed and object._visible then
        local parentTransform = object._isUI and nil or camera
        local transform = worldTransform(object, parentTransform)
        local image = object.image or object.sprite
        if type(image) == "string" then image = imageFor(image) end
        if image and type(graphics.draw) == "function" and outlineShader then
          local imageWidth = type(image.getWidth) == "function" and image:getWidth() or imageDimensions(object)
          local imageHeight = type(image.getHeight) == "function" and image:getHeight() or select(2, imageDimensions(object))
          local thickness = math.max(1, number(object._outlineThickness, 1))
          if type(outlineShader.send) == "function" then
            pcall(outlineShader.send, outlineShader, "textureDimensions", {
              number(imageWidth, 1) * 10 / thickness,
              number(imageHeight, 1) * 10 / thickness,
            })
          end
          local previousShader = type(graphics.getShader) == "function" and graphics.getShader() or nil
          graphics.setShader(outlineShader)
          local r, g, b, a = colorValues(object._outlineColor, 255)
          if type(graphics.setColor) == "function" then
            r, g, b, a = normalizeLoveColor(r, g, b, a)
            graphics.setColor(r, g, b, a)
          end
          local width, height = imageDimensions(object)
          local offsetX = object._offsetX
          local offsetY = object._offsetY
          if offsetX == nil then offsetX = width / 2 end
          if offsetY == nil then offsetY = height / 2 end
          local scaleFactor = number(object._sheetScale, 1)
          if object._quad then
            graphics.draw(image, object._quad, transform.x, transform.y, transform.angle,
              transform.sx * scaleFactor, transform.sy * scaleFactor,
              offsetX + number(object._paddingX), offsetY + number(object._paddingY))
          else
            graphics.draw(image, transform.x, transform.y, transform.angle,
              transform.sx * scaleFactor, transform.sy * scaleFactor,
              offsetX + number(object._paddingX), offsetY + number(object._paddingY))
          end
          if type(graphics.setShader) == "function" then graphics.setShader(previousShader) end
        elseif type(graphics.rectangle) == "function" then
          local width = object:getWidth()
          local height = object:getHeight()
          local cameraScale = object._isUI and 1 or camera.zoom
          local r, g, b, a = colorValues(object._outlineColor, 255)
          if type(graphics.setColor) == "function" then
            r, g, b, a = normalizeLoveColor(r, g, b, a)
            graphics.setColor(r, g, b, a)
          end
          if type(graphics.setLineWidth) == "function" then
            graphics.setLineWidth(math.max(1, object._outlineThickness))
          end
          graphics.rectangle("line", transform.x - width * cameraScale / 2,
            transform.y - height * cameraScale / 2, width * cameraScale, height * cameraScale)
        end
      end
    end
    if type(graphics.setColor) == "function" then
      graphics.setColor(1, 1, 1, 1)
    end
  end

  function mod.addLuaRenderable(object)
    addRenderable(luaRenderables, object)
  end

  -- VideoPlayer is a Lua renderable that must be drawn in the UI pass,
  -- not in the camera-transformed world pass.
  function mod.addLuaUIRenderable(object)
    if type(object) ~= "table" then return end
    object.isUI = true
    addRenderable(luaRenderables, object)
  end

  function mod.removeLuaUIRenderable(object)
    removeRenderable(luaRenderables, object)
  end

  function mod.removeLuaRenderable(object)
    removeRenderable(luaRenderables, object)
  end

  function mod.addLuaBatchRenderable(object)
    addRenderable(batchRenderables, object)
  end

  function mod.updateSpatialHash()
    buildSpatialHash()
  end

  function mod.addFace(skinName, faceName, centerX, centerY, leftCount, leftPoints, rightCount, rightPoints)
    faceMasks[skinName] = faceMasks[skinName] or {}
    faceMasks[skinName][faceName] = {
      centerX = number(centerX),
      centerY = number(centerY),
      left = copyArray(leftPoints, leftCount),
      right = copyArray(rightPoints, rightCount),
    }
  end

  function mod.loadFaceMasks()
    faceMasksLoaded = true
  end

  function mod.removeSkin(skinName)
    faceMasks[skinName] = nil
  end

  function mod.setStdShader(name, shader)
    standardShaders[name] = shader
  end

  mod.getFaceMasks = function()
    return faceMasks
  end
  mod.getSpatialHash = function()
    if spatialDirty then buildSpatialHash() end
    return spatialHash
  end
  mod.getBatchPlanVersion = function()
    return batchPlanVersion
  end
  mod.getStandardShaders = function()
    return standardShaders
  end

  -- Android input bridge. Touch screens have no hover cursor, and the original
  -- game gates every menu button on love.mouse.isVisible(). Report a visible
  -- pointer on Android and log input events so touch problems are visible in
  -- the runtime diagnostics.
  local function installAndroidInput()
    if not (love.system and type(love.system.getOS) == "function"
        and love.system.getOS() == "Android") then
      return
    end
    if love.__androidInputInstalled then
      return
    end
    love.__androidInputInstalled = true

    local mouse = love.mouse
    if type(mouse) == "table" then
      local originalIsVisible = mouse.isVisible
      mouse.isVisible = function()
        if type(originalIsVisible) == "function" then
          local ok, value = pcall(originalIsVisible)
          if ok and value == true then
            return true
          end
        end
        return true
      end
      local originalSetVisible = mouse.setVisible
      mouse.setVisible = function()
        if type(originalSetVisible) == "function" then
          pcall(originalSetVisible, true)
        end
        return true
      end
    end

    local probeCount = 0

    local function inputState()
      local parts = {}
      local _mouse = rawget(_G, "_Mouse")
      if type(_mouse) == "table" then
        parts[#parts + 1] = "_Mouse=" .. tostring(_mouse.x) .. "," .. tostring(_mouse.y)
      end
      local screen = rawget(_G, "_Screen")
      if type(screen) == "table" then
        parts[#parts + 1] = "_Screen=" .. tostring(screen.width) .. "x" .. tostring(screen.height)
      end
      if type(mouse) == "table" and type(mouse.isVisible) == "function" then
        local ok, visible = pcall(mouse.isVisible)
        if ok then
          parts[#parts + 1] = "isVisible=" .. tostring(visible)
        end
      end
      if type(_mouse) == "table" then
        local ok, fixer = pcall(require, "Engine/AspectRatioFix")
        if ok and type(fixer) == "table" and type(fixer.screenToUI) == "function" then
          local ok2, ux, uy = pcall(fixer.screenToUI, fixer, _mouse.x, _mouse.y)
          if ok2 then
            parts[#parts + 1] = "ui=" .. tostring(ux) .. "," .. tostring(uy)
          end
        end
      end
      local loveframes = rawget(_G, "loveframes")
      if type(loveframes) == "table" then
        parts[#parts + 1] = "modal=" .. tostring(loveframes.modalobject)
          .. "; collisions=" .. tostring(loveframes.collisioncount)
      end
      local setup = rawget(_G, "gamesetup")
      if type(setup) == "table" and type(setup.getCurrentMode) == "function" then
        local okMode, mode = pcall(setup.getCurrentMode, setup)
        if okMode and type(mode) == "table" and type(mode.getMenu) == "function" then
          local okMenu, menu = pcall(mode.getMenu, mode)
          if okMenu and type(menu) == "table" then
            local current = rawget(menu, "currentState")
            if type(current) == "table" then
              current = rawget(current, "name") or tostring(current)
            end
            parts[#parts + 1] = "activeInput=" .. tostring(rawget(menu, "activeInput"))
              .. "; state=" .. tostring(current)
              .. "; selectedNum=" .. tostring(rawget(menu, "selectedNum"))
          end
        end
      end
      return table.concat(parts, "; ")
    end

    local handlers = love.handlers
    if type(handlers) == "table" then
      local function wrap(name, describeArgs)
        local original = handlers[name]
        handlers[name] = function(...)
          probeCount = probeCount + 1
          if probeCount <= 80 then
            local ok, args = pcall(describeArgs, ...)
            if not ok then
              args = "probe-error:" .. tostring(args)
            end
            local okState, state = pcall(inputState)
            print("[AndroidInput] #" .. tostring(probeCount) .. " " .. name
              .. "; " .. tostring(args) .. "; " .. (okState and state or "state-error:" .. tostring(state)))
          end
          if type(original) == "function" then
            return original(...)
          end
        end
      end
      wrap("mousepressed", function(x, y, b, istouch, presses)
        return "x=" .. tostring(x) .. " y=" .. tostring(y) .. " button=" .. tostring(b)
          .. " istouch=" .. tostring(istouch) .. " presses=" .. tostring(presses)
      end)
      wrap("mousereleased", function(x, y, b, istouch, presses)
        return "x=" .. tostring(x) .. " y=" .. tostring(y) .. " button=" .. tostring(b)
          .. " istouch=" .. tostring(istouch) .. " presses=" .. tostring(presses)
      end)
      wrap("mousemoved", function(x, y, dx, dy, istouch)
        return "x=" .. tostring(x) .. " y=" .. tostring(y) .. " istouch=" .. tostring(istouch)
      end)
      wrap("touchpressed", function(id, x, y, dx, dy, pressure)
        return "id=" .. tostring(id) .. " x=" .. tostring(x) .. " y=" .. tostring(y)
          .. " pressure=" .. tostring(pressure)
      end)
      wrap("touchreleased", function(id, x, y, dx, dy, pressure)
        return "id=" .. tostring(id) .. " x=" .. tostring(x) .. " y=" .. tostring(y)
          .. " pressure=" .. tostring(pressure)
      end)
      wrap("joystickadded", function(joystick)
        local name, guid, isGamepad = "?", "?", "?"
        if type(joystick) == "userdata" or type(joystick) == "table" then
          if type(joystick.getName) == "function" then
            local ok, value = pcall(joystick.getName, joystick)
            if ok then name = tostring(value) end
          end
          if type(joystick.getGUID) == "function" then
            local ok, value = pcall(joystick.getGUID, joystick)
            if ok then guid = tostring(value) end
          end
          if type(joystick.isGamepad) == "function" then
            local ok, value = pcall(joystick.isGamepad, joystick)
            if ok then isGamepad = tostring(value) end
          end
        end
        return "name=" .. name .. " guid=" .. guid .. " isGamepad=" .. isGamepad
      end)
    end
  end

  installAndroidInput()

  love.mod = mod
  return mod
end

return AndroidLoveMod
