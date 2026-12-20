#!/usr/bin/env python3
"""Patch the removed LÖVE 11.5 window API in the recovered Android game entry point."""
from __future__ import annotations
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
target = root / "main.lua"
if not target.is_file():
    raise SystemExit(f"Missing original main.lua: {target}")

source = target.read_text(encoding="utf-8")
old = "love.window.isCreated()"
new = "love.window.isOpen()"

if new not in source:
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"Expected exactly one removed LÖVE window API call in main.lua; found {count}."
        )
    source = source.replace(old, new, 1)
    target.write_text(source, encoding="utf-8")
    print("Patched Android main.lua: love.window.isCreated() -> love.window.isOpen().")
else:
    print("LÖVE 11.5 window API patch already present.")

verified = target.read_text(encoding="utf-8")
if old in verified or verified.count(new) < 1:
    raise SystemExit("LÖVE 11.5 window API patch verification failed.")
print("Verified main.lua no longer calls removed love.window.isCreated().")
