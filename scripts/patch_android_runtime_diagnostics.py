#!/usr/bin/env python3
"""Inject low-overhead Android lifecycle and frame diagnostics into the original main.lua."""
from pathlib import Path
import re
import sys

def patch(source: str) -> str:
    # Android compatibility patches can alter indentation and control flow.
    # Match callback lines independent of tabs/spaces.
    event_pattern = re.compile(r"(?m)^(?P<indent>[ \\t]*)for e,a,b,c,d in love\\.event\\.poll\\(\\) do$")
    if "[AndroidRuntimeDiag] event=" not in source:
        event_matches = list(event_pattern.finditer(source))
        if len(event_matches) == 1:
            indent = event_matches[0].group("indent")
            inner = indent + "\\t"
            event_instrument = (
                indent + "for e,a,b,c,d in love.event.poll() do\\n"
                + inner + 'if e == "quit" or e == "wrapup" or e == "focus" or e == "visible"\\n'
                + inner + '    or e == "resize" or e == "lowmemory" or e == "displayrotated" then\\n'
                + inner + '  print("[AndroidRuntimeDiag] event=" .. tostring(e)\\n'
                + inner + '    .. " a=" .. tostring(a) .. " b=" .. tostring(b)\\n'
                + inner + '    .. " c=" .. tostring(c) .. " d=" .. tostring(d))\\n'
                + inner + '  if debug and debug.traceback then\\n'
                + inner + '    print(debug.traceback("[AndroidRuntimeDiag] event stack", 2))\\n'
                + inner + '  end\\n'
                + inner + "end"
            )
            source = event_pattern.sub(lambda _: event_instrument, source, count=1)
        elif not event_matches:
            print("[AndroidRuntimeDiag] event loop differs from stock bootstrap; event hook skipped.")
        else:
            raise SystemExit("Ambiguous main event-poll loop; refusing unsafe event instrumentation.")

    # The existing render-path patch provides a stable marker. Put counters beside
    # its probes rather than depending on a version-specific outer-loop block.
    counter_anchor = "local androidDrawProbeCount = 0"
    counter_declarations = """local androidDrawProbeCount = 0
local androidDiagUpdates = 0
local androidDiagDraws = 0
local androidDiagPresents = 0
local androidDiagLastDrawAt = os.clock()"""
    if "local androidDiagUpdates = 0" not in source:
        if source.count(counter_anchor) != 1:
            raise SystemExit("Expected existing Android render-probe counter; refusing unsafe diagnostics insertion.")
        source = source.replace(counter_anchor, counter_declarations, 1)

    def replace_callback(pattern_text: str, replacement_factory, label: str, marker: str) -> None:
        nonlocal source
        if marker in source:
            return
        pattern = re.compile(pattern_text, re.MULTILINE)
        matches = list(pattern.finditer(source))
        if len(matches) != 1:
            raise SystemExit(f"Expected exactly one {label} callback in main.lua; found {len(matches)}.")
        source = pattern.sub(lambda match: replacement_factory(match.group("indent")), source, count=1)

    replace_callback(
        r"^(?P<indent>[ \\t]*)if love\\.update then love\\.update\\(dt\\) end\\s*$",
        lambda indent: (
            indent + "if love.update then\\n"
            + indent + '\\t' + "love.update(dt)\\n"
            + indent + '\\t' + "androidDiagUpdates = androidDiagUpdates + 1\\n"
            + indent + '\\t' + "if androidDiagUpdates % 120 == 0 then\\n"
            + indent + '\\t\\t' + 'print("[AndroidRuntimeDiag] heartbeat updates=" .. tostring(androidDiagUpdates)\\n'
            + indent + '\\t\\t' + '.. " draws=" .. tostring(androidDiagDraws)\\n'
            + indent + '\\t\\t' + '.. " presents=" .. tostring(androidDiagPresents)\\n'
            + indent + '\\t\\t' + '.. " dt=" .. tostring(dt)\\n'
            + indent + '\\t\\t' + '.. " secondsSinceDraw=" .. tostring(os.clock() - androidDiagLastDrawAt))\\n'
            + indent + '\\t' + "end\\n"
            + indent + "end"
        ),
        "love.update",
        "androidDiagUpdates = androidDiagUpdates + 1",
    )

    replace_callback(
        r"^(?P<indent>[ \\t]*)if love\\.draw then love\\.draw\\(\\) end\\s*$",
        lambda indent: (
            indent + "if love.draw then\\n"
            + indent + '\\t' + "androidDiagDraws = androidDiagDraws + 1\\n"
            + indent + '\\t' + "if androidDiagDraws == 1 or androidDiagDraws % 120 == 0 then\\n'
            + indent + '\\t\\t' + 'print("[AndroidRuntimeDiag] draw-begin count=" .. tostring(androidDiagDraws)\\n'
            + indent + '\\t\\t' + '.. " updates=" .. tostring(androidDiagUpdates))\\n'
            + indent + '\\t' + "end\\n"
            + indent + '\\t' + "love.draw()\\n"
            + indent + '\\t' + "androidDiagLastDrawAt = os.clock()\\n"
            + indent + '\\t' + "if androidDiagDraws == 1 or androidDiagDraws % 120 == 0 then\\n"
            + indent + '\\t\\t' + 'print("[AndroidRuntimeDiag] draw-end count=" .. tostring(androidDiagDraws))\\n'
            + indent + '\\t' + "end\\n"
            + indent + "else\\n"
            + indent + '\\t' + "if androidDiagUpdates == 1 or androidDiagUpdates % 120 == 0 then\\n"
            + indent + '\\t\\t' + 'print("[AndroidRuntimeDiag] draw-missing updates=" .. tostring(androidDiagUpdates))\\n'
            + indent + '\\t' + "end\\n"
            + indent + "end"
        ),
        "love.draw",
        "androidDiagDraws = androidDiagDraws + 1",
    )

    replace_callback(
        r"^(?P<indent>[ \\t]*)love\\.graphics\\.present\\(\\)\\s*$",
        lambda indent: (
            indent + "love.graphics.present()\\n"
            + indent + "androidDiagPresents = androidDiagPresents + 1\\n"
            + indent + "if androidDiagPresents == 1 or androidDiagPresents % 120 == 0 then\\n"
            + indent + '\\t' + 'local statsText = "unavailable"\\n'
            + indent + '\\t' + "if love.graphics.getStats then\\n"
            + indent + '\\t\\t' + "local ok, stats = pcall(love.graphics.getStats)\\n"
            + indent + '\\t\\t' + 'if ok and type(stats) == "table" then\\n'
            + indent + '\\t\\t\\t' + 'statsText = "drawcalls=" .. tostring(stats.drawcalls)\\n'
            + indent + '\\t\\t\\t' + '.. " canvases=" .. tostring(stats.canvases)\\n'
            + indent + '\\t\\t\\t' + '.. " texturememory=" .. tostring(stats.texturememory)\\n'
            + indent + '\\t\\t' + "end\\n"
            + indent + '\\t' + "end\\n"
            + indent + '\\t' + 'print("[AndroidRuntimeDiag] present count=" .. tostring(androidDiagPresents)\\n'
            + indent + '\\t\\t' + '.. " draws=" .. tostring(androidDiagDraws) .. " " .. statsText)\\n'
            + indent + "end"
        ),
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
