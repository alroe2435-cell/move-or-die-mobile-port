# Android display metrics repair

The Android EGL drawable surface can report dimensions that differ from the
logical window mode. During APK staging, `scripts/patch_android_display_metrics.py`
updates the original `GameSetup:ResizeEvent` path to use
`love.graphics.getDimensions()` on Android before refreshing the game's screen
dimensions and render buffers.

Desktop continues to use `love.window.getMode()`. The patch is guarded to Android,
requires one exact source anchor, and has regression tests for ordering,
idempotence, desktop preservation, and ambiguous-source rejection.

This file also records the source-level repair included in the approved Android
APK build; emulator screenshot validation is still required to establish that
the black-screen defect is resolved.
