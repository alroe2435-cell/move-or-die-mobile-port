#!/usr/bin/env python3
"""Read-only inventory and static audit of the extracted Move or Die game tree."""
from __future__ import annotations
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "work/full_game_audit")
if not ROOT.is_dir():
    raise SystemExit(f"Game root does not exist or is not a directory: {ROOT}")
OUT.mkdir(parents=True, exist_ok=True)
files = sorted(p for p in ROOT.rglob("*") if p.is_file())
if not files:
    raise SystemExit(f"Game root contains no files; refusing to report an empty audit as success: {ROOT}")
counts = Counter(p.suffix.lower() or "[no extension]" for p in files)
issues = []
inventory = []
lua_rows = []
asset_rows = []
known_asset_calls = re.compile(
    r"""(?:love\.(?:graphics|audio|filesystem|video)\.[A-Za-z_]\w*|io\.open|dofile)\s*\(\s*["']([^"']+)["']"""
)
def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

for path in files:
    rel = path.relative_to(ROOT).as_posix()
    try:
        size = path.stat().st_size
        sha = digest(path)
        inventory.append({"path": rel, "size": size, "sha256": sha})
        if size == 0:
            issues.append(("EMPTY_FILE", rel, "zero-byte file"))
    except OSError as exc:
        issues.append(("UNREADABLE_FILE", rel, str(exc)))
        continue

    if path.suffix.lower() == ".lua":
        try:
            check = subprocess.run(
                ["luajit", "-b", str(path), "/dev/null"],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
            )
        except FileNotFoundError:
            raise SystemExit("LuaJIT executable not found; cannot validate Lua syntax.")
        lua_rows.append((rel, check.returncode, check.stdout[-1200:].strip()))
        if check.returncode:
            issues.append(("LUA_SYNTAX_ERROR", rel, check.stdout[-1200:].strip()))

    if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".ogg", ".wav", ".mp3", ".ttf", ".otf"}:
        with path.open("rb") as asset_file:
            head = asset_file.read(16)
        valid = True
        ext = path.suffix.lower()
        if ext == ".png": valid = head.startswith(b"\x89PNG\r\n\x1a\n")
        elif ext in {".jpg", ".jpeg"}: valid = head.startswith(b"\xff\xd8")
        elif ext == ".ogg": valid = head.startswith(b"OggS")
        elif ext == ".wav": valid = head.startswith(b"RIFF") and head[8:12] == b"WAVE"
        elif ext == ".mp3": valid = head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
        elif ext == ".ttf": valid = head.startswith(b"\x00\x01\x00\x00") or head.startswith(b"true")
        elif ext == ".otf": valid = head.startswith(b"OTTO")
        asset_rows.append((rel, "HEADER_OK" if valid else "HEADER_SUSPECT"))
        if not valid:
            issues.append(("ASSET_HEADER_SUSPECT", rel, f"unexpected {ext} header: {head.hex()}"))

# Detect case-insensitive path collisions, which commonly break Android packaging.
case_map = {}
for item in inventory:
    key = item["path"].casefold()
    case_map.setdefault(key, []).append(item["path"])
for paths in case_map.values():
    if len(paths) > 1:
        issues.append(("CASE_COLLISION", " | ".join(paths), "paths differ only by case"))

# Resolve literal resource paths when the source gives a simple string argument.
for path in files:
    if path.suffix.lower() != ".lua":
        continue
    try:
        source = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        continue
    for match in known_asset_calls.finditer(source):
        literal = match.group(1).replace("\\", "/")
        if not literal or "://" in literal or literal.startswith("#"):
            continue
        candidates = [ROOT / literal, path.parent / literal]
        if not any(candidate.exists() for candidate in candidates):
            asset_rows.append((f"{path.relative_to(ROOT).as_posix()} -> {literal}", "UNRESOLVED_LITERAL"))
            # Candidate only: dynamic paths, aliases and generated resources can be valid.
            issues.append(("POSSIBLE_MISSING_RESOURCE", f"{path.relative_to(ROOT).as_posix()} -> {literal}",
                           "literal path not found from game root or source directory; review manually"))

report = {
    "root": str(ROOT),
    "file_count": len(files),
    "extension_counts": dict(sorted(counts.items())),
    "lua_source_count": len(lua_rows),
    "lua_syntax_errors": sum(1 for row in lua_rows if row[1] != 0),
    "issues_count": len(issues),
    "issues": [{"type": t, "path": p, "detail": d} for t, p, d in issues],
    "inventory": inventory,
}
(OUT / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
with (OUT / "file_inventory.tsv").open("w", encoding="utf-8") as f:
    f.write("path\tsize\tsha256\n")
    for item in inventory:
        f.write(f'{item["path"]}\t{item["size"]}\t{item["sha256"]}\n')
with (OUT / "lua_syntax.txt").open("w", encoding="utf-8") as f:
    for rel, code, detail in lua_rows:
        f.write(f'{"PASS" if code == 0 else "FAIL"}\t{rel}\t{detail}\n')
with (OUT / "asset_checks.txt").open("w", encoding="utf-8") as f:
    for rel, status in asset_rows:
        f.write(f"{status}\t{rel}\n")
with (OUT / "issues.txt").open("w", encoding="utf-8") as f:
    for kind, rel, detail in issues:
        f.write(f"{kind}\t{rel}\t{detail}\n")
print(f"Full game-tree audit: {len(files)} files; {len(lua_rows)} Lua sources; {len(issues)} findings.")
print(f"Reports: {OUT}")
print("Note: POSSIBLE_MISSING_RESOURCE entries are review candidates, not automatic proof of defects.")
