#!/usr/bin/env python3
"""Patch the recovered original MainMenuState Lua source for Android.

The release ships this module as LuaJIT bytecode. This script must run only
after the build workflow has recovered and compile-checked readable Lua source.
"""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

BYTECODE_HEADERS = (b"\x1bLua", b"\x1bLJ")


def patch_text(source: str) -> tuple[str, int]:
    declarations = list(re.finditer(
        r"(?m)^[ \t]*function[ \t]+[^\n]*\bsetBannerData[ \t]*\([^\n]*\)[^\n]*\n",
        source,
    ))
    if len(declarations) != 1:
        raise ValueError(
            f"Expected exactly one setBannerData function, found {len(declarations)}"
        )

    start = declarations[0].end()
    next_function = re.search(r"(?m)^[ \t]*function[ \t]+[A-Za-z_]", source[start:])
    end = start + next_function.start() if next_function else len(source)
    body = source[start:end]

    body, left_count = re.subn(
        r"(?<![\w#])lines(?P<ws>[ \t]*)\*",
        r"#lines\g<ws>*",
        body,
    )
    body, right_count = re.subn(
        r"\*(?P<ws>[ \t]*)lines(?![\w])",
        r"*\g<ws>#lines",
        body,
    )
    count = left_count + right_count
    if count == 0:
        raise ValueError(
            "setBannerData contains no multiplication involving local 'lines'; "
            "refusing to guess at a different edit"
        )

    return source[:start] + body + source[end:], count


def self_test() -> None:
    fixture = """function MainMenuState:setBannerData(data)
    local lines = { "one", "two" }
    local height = lines * self.font:getHeight()
    local width = 2 * lines
    self.bannerLines = lines
end

function MainMenuState:drawBanner()
end
"""
    patched, count = patch_text(fixture)
    assert count == 2, count
    assert "local height = #lines * self.font:getHeight()" in patched
    assert "local width = 2 * #lines" in patched
    assert "self.bannerLines = lines" in patched
    print("Banner line-count patch self-test: PASS")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("work/game_root"))
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    self_test()
    if args.self_test:
        return

    path = args.root / "Src" / "Menu" / "MainMenuState.lua"
    if not path.is_file():
        raise SystemExit(f"Recovered original menu source is missing: {path}")

    raw = path.read_bytes()
    if raw.startswith(BYTECODE_HEADERS):
        raise SystemExit(
            f"{path} is still LuaJIT bytecode. This patch must run after source recovery."
        )

    try:
        original = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"Recovered menu source is not UTF-8 text: {exc}") from exc

    patched, count = patch_text(original)
    path.write_text(patched, encoding="utf-8")

    check = subprocess.run(
        ["luajit", "-b", str(path), "/dev/null"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if check.returncode != 0:
        path.write_bytes(raw)
        raise SystemExit(
            "Patched MainMenuState.lua failed LuaJIT validation; original file restored.\n"
            + check.stdout[-2000:]
        )

    print(
        f"Patched recovered original {path}: converted {count} arithmetic "
        "operand(s) from lines to #lines."
    )
    print("Patched MainMenuState.lua LuaJIT compile check: PASS")


if __name__ == "__main__":
    main()
