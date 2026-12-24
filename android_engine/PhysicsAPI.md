# Original Move or Die physics API map

This document records the original game's physics boundary before any backend is replaced.
It is based on the recovered `Engine/GameObject.lua` source from the `Fun` release and
is intentionally limited to calls that were directly observed.

## Confirmed calls from the game layer

### Body

- `body:getFixtureList()` — enumerate the body's fixtures.
- `body:setPosition(x, y)` — move a body in physics-world coordinates.
- `body:getPosition()` — read physics-world coordinates.
- `body:destroy()` — destroy the body and its fixtures.

### Fixture

- `fixture:getUserData()` — read fixture metadata; the game reads element `[1]`.
- `fixture:setUserData(value)` — attach or clear metadata before body destruction.
- `fixture:getFilterData()` — read category, mask and group.
- `fixture:setFilterData(category, mask, group)` — update collision filtering.

### Game-object integration

- `GameObject:attachBody` stores the body wrapper and binds it to the render object.
- Game coordinates are converted to physics coordinates with `_b2Scale`.
- The render object's `b2Xoffset` and `b2Yoffset` are subtracted before setting body position.
- `GameObject:attachBox` delegates shape/body creation to `Engine/b2Object.lua`.
- Collision toggles are implemented by changing fixture masks, not by destroying fixtures.
- Category bits, mask bits and signed collision groups must remain observable and mutable.

### Physics-object wrapper and shape metadata

- The wrapper exposes `body` and `shapeArray`.
- Each `shapeArray` entry is `{ shape, isSensor }`.
- Debug rendering branches on `shape:getType()` for `polygon`, `edge`, and `circle`.
- Polygon and edge shapes expose `getPoints()`; circle shapes expose `getRadius()`.
- Sensor state is separately retained in the wrapper and affects debug rendering.

## Not yet fully inventoried

The original `Engine/b2Object.lua` and every game call site must be read before declaring
the contract complete. In particular, do not assume the game uses only axis-aligned boxes:
shape construction, sensors, contact callbacks, joints, body types, mass/inertia, sleeping,
continuous collision, restitution, friction, and collision ordering still require a complete
source-level inventory.

## Migration rule

The replacement backend must implement this API through an adapter first. The original
backend remains active until recorded scenarios produce matching body trajectories,
fixture filters, contact/sensor events, and gameplay outcomes. No approximate solver may be
enabled merely because it passes a basic falling-box test.
