# Android love.mod Compatibility Design

**Date:** 2026-12-18

## Intent

Restore the missing Move or Die custom `love.mod` runtime interface on Android LÖVE 11.5a so the original game code can run without replacing its gameplay or physics systems.

## Evidence and current state

- The Android build uses upstream LÖVE Android 11.5a.
- The original Windows engine DLL contains the custom `luaopen_love_mod` entry point and the 19 identified API names.
- The original source archive contains no C/C++ or native build-system source for that module.
- Recovered game-side Lua callers establish the constructors, rendering passes, SpriteBatch registration, face-mask calls, and object methods.
- The current APK installs and launches, but the game crashes at `RenderingSystem:initBatching()` because `love.mod` is nil.
- Box2D creation and gameplay physics are implemented separately in the game's Lua modules through `love.physics`.

## Selected approach

Implement a clean-room Lua compatibility module, `AndroidLoveMod.lua`, installed before the original game modules load. It will expose the recovered `love.mod` API and return Lua-backed render objects implementing the `c0` methods expected by `Engine/GameObject.lua` and `Engine/JoeClass.lua`.

The compatibility layer will use LÖVE 11.5 graphics primitives and preserve the original game-side Lua code and Box2D world. It will implement object state, updates, children, sprite-sheet animation, SolidAnimation timelines, render registration, render passes, and face/pupil behavior based on recovered callers. Performance batching may be implemented incrementally, but visual correctness and stable object ordering take priority.

## Alternatives considered

1. **Find and build the original custom LÖVE fork:** preferred if its source becomes available, but no native source was found in the supplied source archive or the public searches completed so far.
2. **Add empty or partial stubs:** rejected because they only hide the first nil access and would lead to missing rendering or later crashes.
3. **Clean-room Lua compatibility layer:** selected because the game-side Lua callers and LÖVE 11.5 public APIs are available, and this keeps Box2D unchanged.

## Goals

- Provide every confirmed `love.mod` function used by the game.
- Provide the object methods consumed through `c0`.
- Preserve the original Lua gameplay code, assets, object properties, and Box2D behavior.
- Keep rendering passes distinct: game, UI, UI-above, debug, and outline.
- Test behavior under LuaJIT and then run the APK in an Android emulator.

## Non-goals

- Rewriting or replacing Box2D.
- Changing game rules, movement constants, collision filters, or level logic to work around rendering.
- Treating an APK build or a disappeared startup exception as proof that the game works.
- Claiming pixel-perfect equivalence before visual and gameplay comparison.

## Constraints and risks

- The native implementation is unavailable, so some semantics must be inferred from the recovered Lua callers and validated experimentally.
- The original C++ renderer may have batching, culling, interpolation, and mask behavior not fully documented by callers.
- A Lua renderer may initially be slower than the native renderer; optimization must not change ordering or visuals.
- Face masks and pupil movement are quality-sensitive and require dedicated tests.
- Any uncertainty in a behavior must be recorded rather than silently guessed.

## Acceptance criteria

1. LuaJIT contract tests cover all known API entry points and object behaviors.
2. The Android app reaches the original game menu without a `love.mod` nil error.
3. The emulator confirms the game activity remains in the foreground and captures a real game screen.
4. Gameplay checks confirm original Box2D bodies, collisions, and movement remain active.
5. Rendering checks cover sprites, sprite sheets, children, SpriteBatch, UI layers, face/pupil behavior, and outlines.
6. Any remaining differences or unsupported behaviors are documented; no 1:1 claim is made without evidence.
