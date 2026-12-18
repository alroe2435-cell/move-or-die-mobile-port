#!/usr/bin/env python3
"""Apply declarative, exact-match Android-only Lua source patches to extracted game files."""
from __future__ import annotations
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root").resolve()
PATCH_FILE = Path("scripts/android_runtime_patches.json")
if not ROOT.is_dir():
    raise SystemExit(f"Extracted game root does not exist: {ROOT}")
data = json.loads(PATCH_FILE.read_text(encoding="utf-8"))
patches = data.get("patches")
if not isinstance(patches, list) or len(patches) > 8:
    raise SystemExit("Patch manifest must contain a list of at most 8 patches.")
changed = []
for index, patch in enumerate(patches, 1):
    if not isinstance(patch, dict):
        raise SystemExit(f"Patch {index} is not an object.")
    rel = patch.get("path")
    old = patch.get("old")
    new = patch.get("new")
    expected = patch.get("expected_count", 1)
    if not isinstance(rel, str) or not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise SystemExit(f"Patch {index} has an unsafe relative path.")
    if Path(rel).suffix != ".lua":
        raise SystemExit(f"Patch {index} may only target .lua source files.")
    if not isinstance(old, str) or not old or not isinstance(new, str) or not isinstance(expected, int) or expected != 1:
        raise SystemExit(f"Patch {index} must provide non-empty old text, new text, and expected_count=1.")
    unresolved_target = ROOT / rel
    if unresolved_target.is_symlink():
        raise SystemExit(f"Patch {index} target is a symlink; refusing to follow it: {rel}")
    target = unresolved_target.resolve()
    if ROOT not in target.parents or not target.is_file():
        raise SystemExit(f"Patch {index} target is missing or escapes the extracted game root: {rel}")
    source = target.read_text(encoding="utf-8")
    count = source.count(old)
    if count != expected:
        raise SystemExit(f"Patch {index} expected exactly {expected} match in {rel}; found {count}. No patch applied.")
    target.write_text(source.replace(old, new, 1), encoding="utf-8")
    changed.append(rel)
    print(f"Applied exact-match Android patch {index}: {rel}")
print("No declarative runtime patches configured." if not changed else f"Applied {len(changed)} runtime patch(es): {', '.join(changed)}")
