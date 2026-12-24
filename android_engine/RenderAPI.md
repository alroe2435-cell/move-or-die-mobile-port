# Original Move or Die rendering API map

Based on the recovered `Engine/RenderingSystem.lua` and the game-object renderer source.

## Confirmed rendering responsibilities

- Capability probing: renderer identity and Canvas / DXT support.
- Buffer lifecycle: `SpotBuffer`, `finalScreen`, `postFinalScreen`, and
  `rainbowBuffer` Canvases are created at the logical screen dimensions.
- Frame composition: scene render, light/spot buffer composition, post-processing,
  chromatic/color-transform shaders, and final screen presentation.
- State management: Canvas target, Shader, BlendMode, and Color are changed repeatedly
  during composition and must be restored in the same order as the original.
- Special blend modes include `multiplicative`, `screen`, and `replace`.
- The renderer has both Canvas-supported and fallback paths; both are fidelity-critical.

## Fidelity hazards

1. Canvas dimensions and logical/physical display scaling must agree.
2. Blend-mode names and semantics must be supported or translated explicitly.
3. Shader uniforms and shader source compatibility must be preserved.
4. Color values in the recovered source frequently use 0–255 channels. The Android
   compatibility layer must normalize these at the API boundary where required by the
   bundled LÖVE version; do not globally rewrite original source literals.
5. The final composition target must be reset to the screen before presentation.
6. Render ordering for scene, UI, above-UI objects, lights and post-processing must match.

## Validation gates

- Render known solid-color, alpha, sprite, quad, shader and blend-mode test scenes.
- Compare desktop reference screenshots with Android captures at identical logical
  dimensions and camera state.
- Verify both Canvas and fallback paths.
- Confirm no blank/black final frame and no leaked Canvas/Shader/BlendMode state.

The existing game renderer remains authoritative until these checks pass.
