#!/usr/bin/env python3
"""Inject bounded Android lifecycle and frame diagnostics into the patched LÖVE bootstrap."""
from pathlib import Path
import re
import sys


def _replace_one(source: str, pattern_text: str, build, label: str, marker: str) -> str:
    if marker in source:
        return source
    pattern = re.compile(pattern_text, re.MULTILINE)
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one {label} callback in main.lua; found {len(matches)}.")
    return pattern.sub(lambda match: build(match.group("indent")), source, count=1)


def _lines(indent: str, lines: list[str]) -> str:
    return "\n".join(indent + line if line else "" for line in lines)


def patch(source: str) -> str:
    # The main event loop may already be rewritten by Android compatibility patches.
    # Add event provenance when the standard poll line remains; otherwise retain the
    # frame counters below rather than failing an otherwise valid APK build.
    event_pattern = re.compile(
        r"^(?P<indent>[ \t]*)for e,a,b,c,d in love\.event\.poll\(\) do[ \t]*$",
        re.MULTILINE,
    )
    if "[AndroidRuntimeDiag] event=" not in source:
        event_matches = list(event_pattern.finditer(source))
        if len(event_matches) == 1:
            indent = event_matches[0].group("indent")
            inner = indent + "\t"
            event_block = "\n".join([
                indent + "for e,a,b,c,d in love.event.poll() do",
                inner + 'if e == "quit" or e == "wrapup" or e == "focus" or e == "visible"',
                inner + '    or e == "resize" or e == "lowmemory" or e == "displayrotated" then',
                inner + '  print("[AndroidRuntimeDiag] event=" .. tostring(e)',
                inner + '    .. " a=" .. tostring(a) .. " b=" .. tostring(b)',
                inner + '    .. " c=" .. tostring(c) .. " d=" .. tostring(d))',
                inner + "  if debug and debug.traceback then",
                inner + '    print(debug.traceback("[AndroidRuntimeDiag] event stack", 2))',
                inner + "  end",
                inner + "end",
            ])
            source = event_pattern.sub(lambda _: event_block, source, count=1)
        elif not event_matches:
            print("[AndroidRuntimeDiag] standard event-poll anchor absent; event hook skipped.")

    # patch_android_render_path.py runs earlier and inserts this stable marker.
    counter_anchor = "local androidDrawProbeCount = 0"
    counter_block = """local androidDrawProbeCount = 0
local androidDiagUpdates = 0
local androidDiagDraws = 0
local androidDiagPresents = 0
local androidDiagLastDrawAt = os.clock()"""
    if "local androidDiagUpdates = 0" not in source:
        if source.count(counter_anchor) != 1:
            raise SystemExit("Expected existing Android render-probe counter; refusing unsafe diagnostics insertion.")
        source = source.replace(counter_anchor, counter_block, 1)

    def update_block(indent: str) -> str:
        i = indent + "\t"
        ii = i + "\t"
        return "\n".join([
            indent + "if love.update then",
            i + "love.update(dt)",
            i + "androidDiagUpdates = androidDiagUpdates + 1",
            i + "if androidDiagUpdates % 120 == 0 then",
            ii + 'print("[AndroidRuntimeDiag] heartbeat updates=" .. tostring(androidDiagUpdates)',
            ii + '  .. " draws=" .. tostring(androidDiagDraws)',
            ii + '  .. " presents=" .. tostring(androidDiagPresents)',
            ii + '  .. " dt=" .. tostring(dt)',
            ii + '  .. " secondsSinceDraw=" .. tostring(os.clock() - androidDiagLastDrawAt))',
            i + "end",
            indent + "end",
        ])

    source = _replace_one(
        source,
        r"^(?P<indent>[ \t]*)if love\.update then love\.update\(dt\) end[ \t]*$",
        update_block,
        "love.update",
        "androidDiagUpdates = androidDiagUpdates + 1",
    )

    def draw_block(indent: str) -> str:
        i = indent + "\t"
        ii = i + "\t"
        return "\n".join([
            indent + "if love.draw then",
            i + "androidDiagDraws = androidDiagDraws + 1",
            i + "if androidDiagDraws == 1 or androidDiagDraws % 120 == 0 then",
            ii + 'print("[AndroidRuntimeDiag] draw-begin count=" .. tostring(androidDiagDraws)',
            ii + '  .. " updates=" .. tostring(androidDiagUpdates))',
            i + "end",
            i + "love.draw()",
            i + "androidDiagLastDrawAt = os.clock()",
            i + "if androidDiagDraws == 1 or androidDiagDraws % 120 == 0 then",
            ii + 'print("[AndroidRuntimeDiag] draw-end count=" .. tostring(androidDiagDraws))',
            i + "end",
            indent + "else",
            i + "if androidDiagUpdates == 1 or androidDiagUpdates % 120 == 0 then",
            ii + 'print("[AndroidRuntimeDiag] draw-missing updates=" .. tostring(androidDiagUpdates))',
            i + "end",
            indent + "end",
        ])

    source = _replace_one(
        source,
        r"^(?P<indent>[ \t]*)if love\.draw then love\.draw\(\) end[ \t]*$",
        draw_block,
        "love.draw",
        "androidDiagDraws = androidDiagDraws + 1",
    )

    def present_block(indent: str) -> str:
        i = indent + "\t"
        ii = i + "\t"
        iii = ii + "\t"
        return "\n".join([
            indent + "love.graphics.present()",
            indent + "androidDiagPresents = androidDiagPresents + 1",
            indent + "if androidDiagPresents == 1 or androidDiagPresents % 120 == 0 then",
            i + 'local statsText = "unavailable"',
            i + "if love.graphics.getStats then",
            ii + "local ok, stats = pcall(love.graphics.getStats)",
            ii + 'if ok and type(stats) == "table" then',
            iii + 'statsText = "drawcalls=" .. tostring(stats.drawcalls)',
            iii + '.. " canvases=" .. tostring(stats.canvases)',
            iii + '.. " texturememory=" .. tostring(stats.texturememory)',
            ii + "end",
            i + "end",
            i + 'print("[AndroidRuntimeDiag] present count=" .. tostring(androidDiagPresents)',
            ii + '.. " draws=" .. tostring(androidDiagDraws) .. " " .. statsText)',
            indent + "end",
        ])

    source = _replace_one(
        source,
        r"^(?P<indent>[ \t]*)love\.graphics\.present\(\)[ \t]*$",
        present_block,
        "love.graphics.present",
        "androidDiagPresents = androidDiagPresents + 1",
    )
    return source


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_android_runtime_diagnostics.py GAME_ROOT")
    path = Path(sys.argv[1]) / "main.lua"
    original = path.read_text(encoding="utf-8")
    updated = patch(original)
    if updated == original:
        print("Android runtime diagnostics already installed.")
    else:
        path.write_text(updated, encoding="utf-8")
        print("Installed Android lifecycle/update/draw/present diagnostics in main.lua.")


if __name__ == "__main__":
    main()
