#!/usr/bin/env python3
"""Safely fix the original menu banner line-count arithmetic for Android.

The runtime trace from the exact #445 APK proves that setBannerData receives
`lines` as a table and then multiplies it.  The original table is retained
for rendering; only arithmetic uses are converted to its length.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path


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

    # The runtime trace identifies this local as a table.  Use its element
    # count only where arithmetic expects a numeric line count.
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
            "Found setBannerData, but no multiplication involving local 'lines'; "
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

    candidates = list(args.root.rglob("MainMenuState.lua"))
    if len(candidates) != 1:
        raise SystemExit(
            f"Expected exactly one MainMenuState.lua under {args.root}, found {len(candidates)}"
        )

    path = candidates[0]
    original = path.read_text(encoding="utf-8")
    patched, count = patch_text(original)
    path.write_text(patched, encoding="utf-8")
    print(f"Patched {path}: converted {count} banner line-count multiplication operand(s) to #lines")


if __name__ == "__main__":
    main()
