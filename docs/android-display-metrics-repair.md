# Android display metrics repair

The Android SDL window mode and LÖVE drawing dimensions are DPI-scaled logical
coordinates. They must not be stored as the original game's physical design
viewport. Build #547 exposed that defect: `love.window.getMode()` returned
`731x363`, and the previous patch incorrectly saved those values as physical
dimensions, leaving the UI position transform at `1x1`.

The current staging patch converts the logical drawable dimensions back to
pixels with `love.window.toPixels()`, falling back to
`love.window.getDPIScale()`, and stores those pixel dimensions separately.
It then keeps `_Screen` and the render buffers in LÖVE logical coordinates.
The Android window adapter continues to restore logical dimensions after
skipping repeated SDL window reconfiguration.

This preserves original game assets, UI sizes, and rendering behavior while
mapping original physical UI positions into the logical viewport. Desktop
behavior is unchanged. Regression tests cover the incorrect prior patch,
legacy patch migration, idempotence, adapter behavior, and fail-closed source
matching. Exact APK emulator screenshots are still required to prove the
black-screen issue is resolved.
