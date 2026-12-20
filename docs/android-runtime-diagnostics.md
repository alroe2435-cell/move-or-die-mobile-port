# Android runtime diagnostics

The runtime acceptance workflow must test the APK artifact produced by the exact triggering build run, not an older scheduled or default-branch APK.

A passing screenshot check must come from the startup capture or a timed startup probe while the game remains the foreground activity. A valid PNG of the Android launcher/home screen is not evidence that the game rendered successfully.

The final gate requires:
- successful APK install and launch;
- no fatal Android or Lua runtime errors;
- a live game process that remains in the foreground;
- at least one startup/probe screenshot that passes the game-content screenshot validator;
- stability samples taken while the game remains in the foreground.

A diagnostics run from a different source SHA or build run is not evidence about the current APK. The `main.lua:399 isCreated` error found in the older run must not be attributed to a newer APK until that exact APK reproduces it.

## Legacy blend-mode compatibility

The original game targets LÖVE 0.9.1, while the Android package runs LÖVE 11.5. LÖVE renamed the legacy blend modes in 0.10.0: `additive` to `add`, `subtractive` to `subtract`, and `multiplicative` to `multiply`. In LÖVE 11, `multiply` must use the `premultiplied` alpha mode.

The Android compatibility layer now translates these names at the `love.graphics.setBlendMode` boundary. Keep original game modules unchanged, and retain mocked-runtime regression assertions for all three legacy names plus a native mode.

The December 20, 2026 runtime trace identified the first actual crash at `Engine/RenderingSystem.lua:661`, called from `Src/States/SplashMode.lua:62`: LÖVE rejected `multiplicative`. The screenshot validator also accepted the Android launcher after the process exited, so foreground/stability checks remain mandatory; a non-black PNG alone is not proof of game rendering.
