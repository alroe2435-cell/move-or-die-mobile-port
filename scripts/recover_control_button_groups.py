#!/usr/bin/env python3
"""Recover the original Control button-group module from its verified source sibling."""
from __future__ import annotations

import argparse
import hashlib
import subprocess
from pathlib import Path

BYTECODE_HEADERS = (b"\x1bLJ\x01", b"\x1bLJ\x02", b"\x1bLua")
REQUIRED_MARKERS = (
    "return function(",
    "ButtonPressHandler",
    "SetActiveGroup",
    "HideAllButtonGroups",
    "InitBtnGroups",
    "MakeButtonGroup",
)

def recover(root: Path, luajit: str = "luajit") -> str:
    target = root / "Src/Menu/Control_ButtonGroups.lua"
    sibling = root / "Src/Menu/Control_ButtonGroups.luac"
    if not target.is_file() or not sibling.is_file():
        raise RuntimeError("Control_ButtonGroups.lua/.luac source pair is incomplete")

    data = sibling.read_bytes()
    if len(data) < 1024:
        raise RuntimeError("Control_ButtonGroups.luac is unexpectedly small; refusing recovery")
    if data.startswith(BYTECODE_HEADERS):
        raise RuntimeError("Control_ButtonGroups.luac is binary bytecode, not readable source")
    try:
        source = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise RuntimeError("Control_ButtonGroups.luac is not UTF-8 source") from exc

    missing = [marker for marker in REQUIRED_MARKERS if marker not in source]
    if missing:
        raise RuntimeError("Control_ButtonGroups.luac is missing required module API: " + ", ".join(missing))

    check = subprocess.run(
        [luajit, "-b", str(sibling), "/dev/null"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    if check.returncode != 0:
        raise RuntimeError("Control_ButtonGroups.luac failed LuaJIT compilation: " + check.stdout[-1500:])

    current = target.read_bytes()
    if current != data:
        target.write_bytes(data)

    promoted = subprocess.run(
        [luajit, "-b", str(target), "/dev/null"],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    if promoted.returncode != 0:
        raise RuntimeError("Recovered Control_ButtonGroups.lua failed LuaJIT compilation: " + promoted.stdout[-1500:])

    digest = hashlib.sha256(data).hexdigest()
    return f"Recovered {target.relative_to(root)} from verified original {sibling.name}; sha256={digest}"

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("game_root", type=Path)
    parser.add_argument("--luajit", default="luajit")
    args = parser.parse_args()
    print(recover(args.game_root, args.luajit))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
