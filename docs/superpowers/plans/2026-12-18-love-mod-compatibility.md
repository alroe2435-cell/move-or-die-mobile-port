# Android love.mod Compatibility Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restore the original game's missing `love.mod` contract on Android with a Lua compatibility layer while leaving Box2D and game rules unchanged.

**Architecture:** `AndroidLoveMod.lua` installs a `love.mod` table and Lua-backed render objects. The module owns object state, update callbacks, render registries, sprite-sheet state, and face/pupil data; it delegates actual drawing to LÖVE 11.5. The existing Android compatibility adapter installs it before the original game modules load.

**Tech Stack:** LuaJIT 2.1, LÖVE 11.5, GitHub Actions Android emulator workflow.

**Spec:** `docs/superpowers/specs/2026-12-18-love-mod-compatibility-design.md`

## Global Constraints

- Do not modify Box2D initialization, stepping, collision filters, or game movement constants.
- Do not change original game modules unless a compatibility integration point requires it.
- Do not implement empty stubs for any confirmed `love.mod` entry point.
- Preserve the original call signatures recovered from the Lua callers.
- Verify with LuaJIT contract tests before building an APK.
- A successful build is not a successful runtime test.

## Review Focus

- Parent/child objects with nested transforms must render and update consistently.
- Objects created from sprite sheets must retain quad dimensions, scale, and frame timing.
- UI and render-above objects must not leak into the wrong render pass.
- Hidden, destroyed, or queued-for-destroy objects must not render or continue receiving updates.
- Face masks and pupil-follow behavior must not draw outside their eye regions or crash when masks are absent.

---

### Task 1: Lua-backed render object contract

**Files:**
- Create: `AndroidLoveMod.lua`
- Modify: `tests/lua/test_android_love_mod.lua`

**Interfaces:**
- Produces: `install(love) -> love.mod`.
- Produces constructors: `newGameObject(x, y, imageName, image)`, `newDynamicObject(x, y, imageName, image)`, `newUIObject(x, y, imageName, image)`.
- Each returned object exposes the getters/setters used by `Engine/GameObject.lua`, plus child, update, animation, and deferred-destroy methods.

- [ ] **Step 1: Add failing tests** named `test_object_constructors_and_properties`, `test_parent_child_transforms`, `test_update_callback_priority`, and `test_sprite_sheet_frame_progression`.
- [ ] **Step 2: Run RED** with `luajit tests/lua/test_android_love_mod.lua`; expected: fail because `AndroidLoveMod.lua` does not exist.
- [ ] **Step 3: Implement object state and methods** in `AndroidLoveMod.lua`, including the property bridge used by `GameObject.lua`, children, update callbacks, animation frames, Box2D body references, and deferred destruction.
- [ ] **Step 4: Run GREEN** with `luajit tests/lua/test_android_love_mod.lua`; expected: all Task 1 tests pass.
- [ ] **Step 5: Commit** as `implement Lua-backed love.mod objects`.

### Task 2: Rendering registries and passes

**Files:**
- Modify: `AndroidLoveMod.lua`
- Modify: `tests/lua/test_android_love_mod.lua`

**Interfaces:**
- Consumes: object contract from Task 1.
- Produces: `resetRendering`, `createDynamicBatches`, `updateRendering`, `renderGame`, `renderUI`, `renderUIAbove`, `renderDebug`, `renderOutlineCache`, and `updateSpatialHash`.

- [ ] **Step 1: Add failing tests** named `test_render_pass_filtering`, `test_layer_and_depth_order`, `test_renderables_registration`, and `test_reset_rendering`.
- [ ] **Step 2: Run RED** with `luajit tests/lua/test_android_love_mod.lua`; expected: the new rendering assertions fail before implementation.
- [ ] **Step 3: Implement rendering registries and passes** using `love.graphics.draw`, preserving layer/depth order, visibility, UI, render-above, child transforms, and registered Lua renderables/SpriteBatches.
- [ ] **Step 4: Run GREEN** with `luajit tests/lua/test_android_love_mod.lua`; expected: all Task 1 and Task 2 tests pass.
- [ ] **Step 5: Commit** as `implement love.mod rendering passes`.

### Task 3: SpriteBatch, face masks, and pupil controls

**Files:**
- Modify: `AndroidLoveMod.lua`
- Modify: `tests/lua/test_android_love_mod.lua`

**Interfaces:**
- Consumes: render registries from Task 2.
- Produces: `addLuaRenderable`, `removeLuaRenderable`, `addLuaBatchRenderable`, `addFace`, `loadFaceMasks`, `removeSkin`, and `setStdShader`; object methods for pupil state and child swapping.

- [ ] **Step 1: Add failing tests** named `test_sprite_batch_registration`, `test_face_mask_lifecycle`, and `test_pupil_controls`.
- [ ] **Step 2: Run RED** with `luajit tests/lua/test_android_love_mod.lua`; expected: the new auxiliary API assertions fail before implementation.
- [ ] **Step 3: Implement the auxiliary APIs** based on recovered `SpriteBatch.lua` and `JoeClass.lua` callers. Keep missing face data safe without inventing mask geometry.
- [ ] **Step 4: Run GREEN** with `luajit tests/lua/test_android_love_mod.lua`; expected: all contract tests pass.
- [ ] **Step 5: Commit** as `implement love.mod sprite and face support`.

### Task 4: SolidAnimation timeline compatibility

**Files:**
- Modify: `AndroidLoveMod.lua`
- Modify: `tests/lua/test_android_love_mod.lua`

**Interfaces:**
- Produces: `newAnimation(parentC0, sheetName)` and the animation object methods called by `Engine/SolidAnimation.lua`: `startAnimationDesc`, `startPartDesc`, `addFrame`, `initializeChild`, `update`, `reinitialize`, `gotoAndPlay`, `gotoAndStop`, `setPaused`, `setStopFrame`, `toggleWait`, sound attachment/removal, frame getters, and destruction.
- Integrates animation updates with the parent GameObject's `setAnimationUpdate(true)` lifecycle.

- [ ] **Step 1: Add failing tests** named `test_animation_descriptors_and_child_binding`, `test_animation_frame_application`, `test_animation_pause_and_stop`, and `test_animation_sound_lifecycle`.
- [ ] **Step 2: Run RED** with `luajit tests/lua/test_android_love_mod.lua`; expected: the new animation API assertions fail before implementation.
- [ ] **Step 3: Implement the timeline engine** from the recovered `Engine/SolidAnimation.lua` caller contract. Apply each frame's position, scale, rotation, alpha, depth, and color matrix to its bound child object; do not change physics bodies.
- [ ] **Step 4: Run GREEN** with `luajit tests/lua/test_android_love_mod.lua`; expected: all object, rendering, face, and animation contract tests pass.
- [ ] **Step 5: Commit** as `implement love.mod animation timelines`.

### Task 5: Android integration and runtime verification

**Files:**
- Modify: `AndroidCompatibility.lua` generation/injection in `.github/workflows/build_apk.yml`
- Modify: `.github/workflows/build_apk.yml`
- Modify: `tests/lua/test_android_love_mod.lua`

**Interfaces:**
- Consumes: complete `AndroidLoveMod.install(love)` from Tasks 1–4.
- Produces: early Android installation of `love.mod` before `Engine/GlobalVariables` and other original modules load.

- [ ] **Step 1: Add failing integration assertion** that loading the Android adapter installs `love.mod` before game modules.
- [ ] **Step 2: Run RED** with the LuaJIT test workflow; expected: integration assertion fails before build injection is added.
- [ ] **Step 3: Copy `AndroidLoveMod.lua` into the packaged game root** and install it from `AndroidCompatibility.lua` before original engine modules load. Add the LuaJIT contract suite to the build checks.
- [ ] **Step 4: Run GREEN** with `luajit tests/lua/test_android_love_mod.lua`; expected: all contract tests pass.
- [ ] **Step 5: Build and run the APK** using the existing Android workflow. Expected: no `love.mod` nil error, game activity remains foreground, and a real game screen is captured.
- [ ] **Step 6: Commit** as `integrate love.mod compatibility on Android`.

## Final verification

- Run the full LuaJIT contract suite.
- Run the Android APK build.
- Run the APK in the emulator and inspect the actual screenshot and logcat.
- Confirm Box2D is still created and stepped by the original game code.
- Record any remaining rendering differences or performance risks; do not claim pixel-perfect equivalence without a comparison.
