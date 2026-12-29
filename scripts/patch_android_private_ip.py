#!/usr/bin/env python3
"""Avoid the desktop-only LuaSocket UDP probe on Android."""
from __future__ import annotations
import re
import sys
from pathlib import Path

root = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
target = root / "Engine" / "GlobalVariables.lua"
if not target.is_file():
    raise SystemExit(f"Missing original GlobalVariables.lua: {target}")

source = target.read_text(encoding="utf-8")
if "socket.udp()" not in source or "privateip" not in source.lower():
    raise SystemExit("Expected original LuaSocket private-IP thread was not found; refusing an unsafe patch.")

guard = """function GetPrivateIP(callback)
  if love._os == "Android" then
    privateIP = "127.0.0.1"
    callback(privateIP)
    return
  end"""

if guard not in source:
    pattern = re.compile(r"(?m)^function GetPrivateIP\s*\(\s*callback\s*\)\s*$")
    source, count = pattern.subn(lambda _: guard, source, count=1)
    if count != 1:
        raise SystemExit("Could not uniquely locate GetPrivateIP(callback); refusing an unsafe patch.")
    target.write_text(source, encoding="utf-8")
    print("Applied Android private-IP fallback; desktop LuaSocket thread remains unchanged.")
else:
    print("Android private-IP fallback already present.")

check = target.read_text(encoding="utf-8")
if guard not in check:
    raise SystemExit("Android private-IP fallback verification failed.")
print("Verified Android GetPrivateIP returns loopback without starting LuaSocket.")

# Performance: updateRendering() rebuilt the spatial hash on practically every
# frame, although the Lua renderer never reads it. getSpatialHash() already
# rebuilds it lazily when the game asks for it.
love_mod = root / "AndroidLoveMod.lua"
if love_mod.is_file():
    mod_source = love_mod.read_text(encoding="utf-8")
    eager = """    if spatialDirty then
      buildSpatialHash()
    end
    processPendingDestroy()
"""
    lazy = """    processPendingDestroy()
"""
    if eager in mod_source:
        if mod_source.count(eager) != 1:
            raise SystemExit("Spatial-hash anchor is ambiguous in AndroidLoveMod.lua; refusing to patch.")
        love_mod.write_text(mod_source.replace(eager, lazy, 1), encoding="utf-8")
        print("Removed the per-frame spatial-hash rebuild from updateRendering().")
    else:
        print("WARNING: per-frame spatial-hash rebuild not found; AndroidLoveMod.lua left unchanged.")
