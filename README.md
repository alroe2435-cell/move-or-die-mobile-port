# move-or-die-mobile-port
# the same game new device support!

## Android QA and repair gates

The Android pipeline separates fast repair-iteration checks from final acceptance:

- Isolated `ai-repair/*` branches use a short install/launch/render smoke test and three stability samples.
- The `main` acceptance gate requires a visible rendered frame, a visually verified live match, a visible response to a controlled gameplay input, and 30 stability samples over ten minutes.
- Black or blank screenshots fail closed. Runtime diagnostics (Logcat, graphics, memory, SurfaceFlinger, and gameplay evidence) are retained for diagnosis.
- The bounded AI repair loop consumes those diagnostics, rejects repeated failure signatures, and never auto-merges a repair.
- A successful APK build alone is not evidence that gameplay is working.
