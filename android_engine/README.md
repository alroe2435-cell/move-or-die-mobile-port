# Move or Die Android Engine

This is the native Android-focused engine layer for the original Move or Die game.
It is introduced alongside the original runtime so original source, assets and behavior
remain available as the reference implementation during migration.

## Fidelity contract

- Original game assets, levels, UI definitions, gameplay rules and source remain authoritative.
- Physics must be measured against the original Box2D-backed implementation: gravity,
  fixed-step behavior, contacts, sensors, filters, mass, friction, restitution, joints,
  sleeping and collision ordering.
- Rendering must preserve sprite frames, transforms, blend modes, shaders, layer/depth
  ordering, camera behavior and alpha/color semantics.
- Every subsystem is migrated behind an adapter. No subsystem is switched by default
  until its parity tests pass on desktop and Android.

## Migration stages

1. Runtime kernel and subsystem contracts.
2. Physics API inventory, compatibility adapter and deterministic parity harness.
3. Renderer and texture/resource lifecycle.
4. Input/UI routing and original menu behavior.
5. Replace individual backend implementations only after parity evidence.
6. Enable the new runtime in Android builds after the full smoke suite passes.

## Current status

- Stage 1: runtime kernel and basic subsystem contract are present.
- Stage 2 (in progress): confirmed body/fixture calls from the recovered
  `Engine/GameObject.lua` are documented in [PhysicsAPI.md](PhysicsAPI.md).
- Stage 3 (inventory started): the original Canvas composition, shader, blend-mode and
  presentation responsibilities are documented in [RenderAPI.md](RenderAPI.md).
- `PhysicsContract.lua` validates bodies, fixtures, shape types, sensor metadata and captures collision filters.
- `PhysicsParity.lua` records named-body trajectories, fixture filters and ordered contact
  events so original and candidate backends can be compared on identical scenarios.
- `tests/android_engine_contract_test.lua` tests fixed-step scheduling, pause behavior,
  deterministic system ordering, shape contracts, physics snapshots and parity pass/fail.
  Run it from the repository root: `luajit tests/android_engine_contract_test.lua`.
- The Android build workflow now runs this Lua contract test after installing LuaJIT and
  includes the recovered `Engine/b2Object.lua` in the original-source evidence artifact.

The game is not yet switched to this runtime or to a replacement physics solver. The
original LÖVE/Box2D path remains active until the complete original `b2Object.lua` API,
contact semantics, shape types and parity scenarios have been inventoried and tested.
An incomplete replacement must never silently alter the original game.
