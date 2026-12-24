# Move or Die Android Engine

This is the native Android-focused engine layer for the original Move or Die game.
It is deliberately introduced alongside the original runtime. It does not replace,
rewrite, or approximate original game content.

## Fidelity contract

- Original game assets, levels, UI definitions, gameplay rules and source remain authoritative.
- Physics behavior must be measured against the original Box2D-backed implementation
  (gravity, fixed-step behavior, contacts, sensors, filters, mass, friction, restitution,
  joints, sleeping and collision ordering) before a replacement solver is enabled.
- Rendering must preserve sprite frames, transforms, blend modes, shaders, layer/depth
  ordering, camera behavior and alpha/color semantics.
- Every subsystem is migrated behind an adapter. No subsystem is switched by default
  until its parity tests pass on desktop and Android.

## Migration stages

1. Runtime kernel and subsystem contracts (this directory).
2. Physics compatibility adapter and deterministic parity harness.
3. Renderer and texture/resource lifecycle.
4. Input/UI routing and original menu behavior.
5. Replace individual backend implementations only after parity evidence.
6. Enable the new runtime in Android builds after the full smoke suite passes.

## Current status

Stage 1 foundation only. The current game still uses its original gameplay and physics
implementation through the existing LÖVE runtime. The kernel below is not yet wired into
the shipping APK. This is intentional: a half-migrated engine must never silently alter
the original game.
