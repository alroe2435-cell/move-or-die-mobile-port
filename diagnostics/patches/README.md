# Move or Die source-only patch candidates

These patch files were generated from recovered original Lua sources and passed LuaJIT syntax validation in the source-only GitHub Actions workflow.

They are **not applied to the game tree**. No APK was built or downloaded.

## 1. SimpleStates spacing

`SimpleStates.lua` declared `spacing` as `nil`. The Play state's initializer later assigned `Menu.BUTTON_SPACING` to `50`, but the module creates states with `pairs(states)`, whose iteration order is not guaranteed. Options can therefore initialize first and use nil spacing. Initializing the upvalue to the existing intended value removes that order dependency.

## 2. State_MakeList getWrap

The old code compared the second return from `Font:getWrap` directly with a number. In the Android LÖVE runtime, that value was a table, matching the earlier `attempt to compare number with table` crash. The patch normalizes either a table or numeric return before comparing.

## Validation boundary

Both patched files passed `luajit -b` syntax checks. This does not replace an Android runtime test. Applying these patches to the packaged game and testing them requires a separately authorized APK build.
