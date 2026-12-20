#!/usr/bin/env python3
"""Guard desktop-only Engine Analytics lifecycle calls on Android.

Engine/Analytics:init() is intentionally skipped on Android because the
desktop analytics worker depends on unavailable desktop networking/thread
services. Its update and quit hooks must therefore also remain uncalled.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
GAME_SETUP = ROOT / "Engine" / "GameSetup.lua"
MAIN = ROOT / "main.lua"

for path in (GAME_SETUP, MAIN):
    if not path.is_file() or path.is_symlink():
        raise SystemExit(f"Missing or unsafe source file: {path}")

def guard_call(source: str, call: str, label: str) -> str:
    pattern = re.compile(
        r'(?m)^(?P<indent>[ \t]*)' + re.escape(call) + r'[ \t]*$'
    )
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise SystemExit(
            f"Expected exactly one {label} call before patching; found {len(matches)}."
        )
    match = matches[0]
    indent = match.group("indent")
    guarded = (
        f'{indent}if love._os ~= "Android" then\n'
        f'{indent}\t{call}\n'
        f'{indent}end'
    )
    if guarded in source:
        return source
    return source[:match.start()] + guarded + source[match.end():]

game_source = GAME_SETUP.read_text(encoding="utf-8")
main_source = MAIN.read_text(encoding="utf-8")

# These hooks are safe only on desktop, where analytics:init() starts the worker.
game_source = guard_call(game_source, "analytics:update(dt)", "Engine Analytics update")
main_source = guard_call(main_source, "analytics:sendSessionAnalytics()", "session analytics upload")
main_source = guard_call(
    main_source,
    'analytics:logBlocking({"Time","Time_In_Menu","-",menu.timeInMenu})',
    "blocking menu analytics upload",
)

GAME_SETUP.write_text(game_source, encoding="utf-8")
MAIN.write_text(main_source, encoding="utf-8")
print("Android Engine Analytics lifecycle guards applied and verified.")
