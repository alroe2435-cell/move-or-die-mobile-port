#!/usr/bin/env python3
"""Inject bounded Android loop, draw, present and lifecycle diagnostics."""
from pathlib import Path
import re
import sys


def replace_one(source: str, pattern_text: str, builder, label: str, marker: str) -> str:
    if marker in source:
        return source
    pattern = re.compile(pattern_text, re.MULTILINE)
    matches = list(pattern.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"Expected exactly one {label} anchor in main.lua; found {len(matches)}.")
    return pattern.sub(lambda match: builder(match.group("indent")), source, count=1)


def patch(source: str) -> str:
    # Record lifecycle events if the standard event-poll statement remains.
    # Some Android bootstrap variants restructure this block, so it is optional.
    event_pattern = re.compile(
        r"^(?P<indent>[ \t]*)for e,a,b,c,d in love\.event\.poll\(\) do[ \t]*$",
        re.MULTILINE,
    )
    if "[AndroidRuntimeDiag] event=" not in source:
        events = list(event_pattern.finditer(source))
        if len(events) == 1:
            indent = events[0].group("indent")
            inner = indent + "\t"
            block = "\n".join([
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
            source = event_pattern.sub(lambda _: block, source, count=1)
        elif not events:
            print("[AndroidRuntimeDiag] standard event-poll anchor absent; event hook skipped.")

    # These markers are created by patch_android_render_path.py earlier in the
    # same APK build. Reuse them; do not assume a particular LÖVE update callback.
    counter_anchor = "local androidDrawProbeCount = 0"
    counter_block = """local androidDrawProbeCount = 0
local androidDiagDraws = 0
local androidDiagPresents = 0
local androidDiagLastDrawAt = os.clock()
local androidDiagGateChecks = 0"""
    if "local androidDiagDraws = 0" not in source:
        if source.count(counter_anchor) != 1:
            raise SystemExit("Expected existing Android draw-probe counter; refusing unsafe diagnostics insertion.")
        source = source.replace(counter_anchor, counter_block, 1)

    def loop_heartbeat(indent: str) -> str:
        i = indent + "\t"
        return "\n".join([
            indent + "androidRenderProbeCount = androidRenderProbeCount + 1",
            indent + "if androidRenderProbeCount % 30 == 0 then",
            i + 'local windowOpen = love.window and type(love.window.isOpen) == "function" and love.window.isOpen()',
            i + 'local windowWidth, windowHeight = -1, -1',
            i + 'if love.graphics and type(love.graphics.getDimensions) == "function" then',
            i + '  windowWidth, windowHeight = love.graphics.getDimensions()',
            i + 'end',
            i + 'print("[AndroidRuntimeDiag] heartbeat loops=" .. tostring(androidRenderProbeCount)',
            i + '  .. " draws=" .. tostring(androidDiagDraws)',
            i + '  .. " presents=" .. tostring(androidDiagPresents)',
            i + '  .. " windowOpen=" .. tostring(windowOpen)',
            i + '  .. " shouldDraw=" .. tostring(shouldDraw)',
            i + '  .. " window=" .. tostring(windowWidth) .. "x" .. tostring(windowHeight)',
            i + '  .. " secondsSinceDraw=" .. tostring(os.clock() - androidDiagLastDrawAt))',
            indent + "end",
        ])

    source = replace_one(
        source,
        r"^(?P<indent>[ \t]*)androidRenderProbeCount = androidRenderProbeCount \+ 1[ \t]*$",
        loop_heartbeat,
        "Android render-loop counter",
        '[AndroidRuntimeDiag] heartbeat loops=',
    )

    # Trace whether Android reaches the draw branch and where a frame stops.
    gate_pattern = re.compile(
        r"^(?P<indent>[ \t]*)if love\.window and love\.graphics and .* then[ \t]*$",
        re.MULTILINE,
    )
    if "[AndroidRuntimeDiag] draw-gate-check #" not in source:
        matches = list(gate_pattern.finditer(source))
        if len(matches) == 1:
            indent = matches[0].group("indent")
            i = indent + "\t"
            block = "\n".join([
                indent + "androidDiagGateChecks = androidDiagGateChecks + 1",
                indent + "if androidDiagGateChecks <= 12 or androidDiagGateChecks % 30 == 0 then",
                i + 'local androidWindowOpen = love.window and type(love.window.isOpen) == "function" and love.window.isOpen()',
                i + 'print("[AndroidRuntimeDiag] draw-gate-check #" .. tostring(androidDiagGateChecks)',
                i + '  .. " windowOpen=" .. tostring(androidWindowOpen)',
                i + '  .. " shouldDraw=" .. tostring(shouldDraw)',
                i + '  .. " draw=" .. tostring(type(love.draw))',
                i + '  .. " present=" .. tostring(love.graphics and type(love.graphics.present)))',
                indent + "end",
                matches[0].group(0),
            ])
            source = gate_pattern.sub(lambda _: block, source, count=1)
        elif len(matches) > 1:
            raise SystemExit(f"Expected at most one Android draw gate; found {len(matches)}.")
        else:
            print("[AndroidRuntimeDiag] explicit draw-gate anchor absent; using the unconditional draw branch as the gate.")
            draw_anchor = "if love.draw then love.draw() end\n"
            if source.count(draw_anchor) != 1:
                raise SystemExit(f"Expected exactly one unconditional draw call; found {source.count(draw_anchor)}.")
            source = source.replace(
                draw_anchor,
                "androidDiagGateChecks = androidDiagGateChecks + 1\n" + draw_anchor,
                1,
            )

    for anchor, marker, label in (
        ("if love.draw then love.draw() end\n",
         '          if androidDiagGateChecks > 0 and androidDiagGateChecks <= 12 then print("[AndroidRuntimeDiag] draw-gate-after-draw #" .. tostring(androidDiagGateChecks)) end\n',
         "post-draw gate"),
        ("love.graphics.present()\n",
         '          if androidDiagGateChecks > 0 and androidDiagGateChecks <= 12 then print("[AndroidRuntimeDiag] draw-gate-after-present #" .. tostring(androidDiagGateChecks)) end\n',
         "post-present gate"),
    ):
        if marker.strip() not in source:
            if source.count(anchor) != 1:
                raise SystemExit(f"Expected exactly one {label} anchor; found {source.count(anchor)}.")
            source = source.replace(anchor, anchor + marker, 1)

    def draw_entry(indent: str) -> str:
        i = indent + "\t"
        ii = i + "\t"
        return "\n".join([
            indent + "androidDiagDraws = androidDiagDraws + 1",
            indent + "androidDiagLastDrawAt = os.clock()",
            indent + "if androidDiagDraws == 1 or androidDiagDraws % 30 == 0 then",
            i + 'print("[AndroidRuntimeDiag] draw-entry count=" .. tostring(androidDiagDraws)',
            i + '  .. " loops=" .. tostring(androidRenderProbeCount))',
            indent + "end",
            indent + 'PerfCounters.start("render")',
        ])

    source = replace_one(
        source,
        r"^(?P<indent>[ \t]*)PerfCounters\.start\(\"render\"\)[ \t]*$",
        draw_entry,
        "love.draw entry",
        "androidDiagDraws = androidDiagDraws + 1",
    )

    def present_entry(indent: str) -> str:
        i = indent + "\t"
        ii = i + "\t"
        iii = ii + "\t"
        return "\n".join([
            indent + "love.graphics.present()",
            indent + "androidDiagPresents = androidDiagPresents + 1",
            indent + "if androidDiagPresents == 1 or androidDiagPresents % 30 == 0 then",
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

    source = replace_one(
        source,
        r"^(?P<indent>[ \t]*)love\.graphics\.present\(\)[ \t]*$",
        present_entry,
        "graphics.present",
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
        print("Installed Android loop/draw/present diagnostics in main.lua.")


if __name__ == "__main__":
    main()
