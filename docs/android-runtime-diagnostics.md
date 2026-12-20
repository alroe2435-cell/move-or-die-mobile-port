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
