#!/usr/bin/env python3
"""Evidence-first static compatibility inventory for the original game tree."""
from __future__ import annotations
import argparse, hashlib, json, re, subprocess
from collections import Counter, defaultdict
from pathlib import Path

PATTERNS = {
 "threads": r"\b(?:love\.thread|newThread|newChannel|Channel|thread:|thread\.)",
 "sockets": r"\b(?:require\s*['\"]socket|socket\.udp|getsockname|setpeername|settimeout|udp:)",
 "filesystem": r"\b(?:love\.filesystem|io\.open|os\.(?:remove|rename|execute)|lfs\.)",
 "graphics_canvas": r"\b(?:newCanvas|:clear\s*\(|:renderTo|setCanvas|newShader|newMesh)",
 "graphics_gles": r"\b(?:newShader|Shader|glsl|extern\s+vec|precision\s+\w+)",
 "audio": r"\b(?:love\.audio|newSource|newQueueableSource|Source:|setEffect|setPitch)",
 "input": r"\b(?:love\.keyboard|love\.mouse|love\.joystick|love\.touch|keypressed|mousepressed|touchpressed)",
 "window_display": r"\b(?:love\.window|setMode|getMode|desktop|fullscreen|highdpi|display)",
 "native_ffi": r"\b(?:ffi\.|jit\.|package\.loadlib|loadlib|require\s*['\"]ffi)",
 "network_http": r"\b(?:socket\.http|https?://|request\s*\()",
 "platform_paths": r"\b(?:Windows|win32|Linux|OSX|Android|android|\\\\\\\\|[A-Z]:\\\\)",
 "dynamic_code": r"\b(?:loadstring|loadfile|dofile|load\s*\()",
}
LOVE_API = {
 "graphics.newCanvas": "LÖVE 11 CanvasSettings signature",
 "graphics.clear": "graphics clear API / Canvas object clear method distinction",
 "graphics.newShader": "shader GLSL/backend compatibility",
 "thread.newThread": "Android thread availability and startup",
 "thread.newChannel": "thread channel lifecycle",
 "filesystem.getSaveDirectory": "Android writable storage",
 "filesystem.mount": "Android archive mounting",
 "audio.newSource": "Android audio source/decoder support",
 "window.setMode": "Android window mode behavior",
 "keyboard.isDown": "hardware keyboard availability",
 "joystick.getJoysticks": "controller availability",
}

def run(cmd):
    return subprocess.run(cmd, text=True, errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("roots", nargs="+")
    ap.add_argument("--out", default="android-compatibility-audit.txt")
    args=ap.parse_args()
    roots=[Path(x).resolve() for x in args.roots if Path(x).is_dir()]
    files=sorted({p for r in roots for p in r.rglob("*") if p.is_file()})
    lua=[p for p in files if p.suffix.lower() in {".lua",".luac",".el"}]
    textlua=[]
    bytecode=[]
    invalid=[]
    for p in lua:
        data=p.read_bytes()
        if data.startswith((b"\x1bLua",b"\x1bLJ")) or p.suffix.lower() in {".el",".luac"}:
            bytecode.append(p)
        elif p.suffix.lower()==".lua":
            textlua.append(p)
            chk=run(["luajit","-b",str(p),"/dev/null"])
            if chk.returncode: invalid.append((p,chk.stdout[-700:]))
    occurrences=defaultdict(list)
    modules=set()
    require_refs=defaultdict(list)
    for p in textlua:
        try: s=p.read_text(encoding="utf-8")
        except UnicodeDecodeError: continue
        rel=str(p)
        for cat,pat in PATTERNS.items():
            for m in re.finditer(pat,s,re.I):
                line=s.count("\n",0,m.start())+1
                occurrences[cat].append((rel,line,m.group(0)))
        for m in re.finditer(r"\brequire\s*\(?\s*['\"]([^'\"]+)['\"]",s):
            name=m.group(1); require_refs[name].append((rel,s.count("\n",0,m.start())+1))
        if p.name=="init.lua":
            modules.add(str(p.parent))
    module_paths=set()
    for r in roots:
        for p in r.rglob("*.lua"):
            if not p.read_bytes().startswith((b"\x1bLua",b"\x1bLJ")):
                module_paths.add(p.relative_to(r).with_suffix("").as_posix().replace("/","." ))
    missing=[]
    for name,refs in sorted(require_refs.items()):
        if name not in module_paths and not any(name+"." in x for x in module_paths):
            # Built-ins and LÖVE modules are classified separately, not reported as missing game modules.
            if name.split(".")[0] not in {"love","socket","mime","bit","ffi","jit","jitutil","debug","io","os","math","string","table","coroutine","utf8"}:
                missing.append((name,refs[:8]))
    disassembly=[]
    for p in bytecode:
        # Disassemble only plausible LuaJIT chunks; record errors as evidence.
        if p.stat().st_size > 20_000_000: continue
        d=run(["luajit","-bl",str(p)])
        out=d.stdout
        if d.returncode==0:
            for cat,pat in PATTERNS.items():
                if re.search(pat,out,re.I):
                    disassembly.append((cat,str(p),len(re.findall(pat,out,re.I))))
        else:
            disassembly.append(("BYTECODE_DISASSEMBLY_FAILED",str(p),out[-300:].replace("\n"," ")))
    rows=["MOVE OR DIE — ANDROID COMPATIBILITY STATIC AUDIT",
          "Scope: extracted original assets, decrypted code, and src+engine archive.",
          "This is a static risk inventory, not proof of runtime behavior.",
          f"Files scanned: {len(files)}",f"Lua candidates: {len(lua)}",
          f"Readable Lua files: {len(textlua)}",f"Bytecode files: {len(bytecode)}",
          f"LuaJIT syntax failures: {len(invalid)}",""]
    rows += ["== RISK COUNTS =="]
    for cat in PATTERNS:
        rows.append(f"{cat}: {len(occurrences[cat])}")
    rows += ["","== REQUIRES NOT RESOLVED TO READABLE GAME LUA (REVIEW, NOT AUTOMATIC FAILURE) =="]
    rows += [f"{n}: {refs}" for n,refs in missing] or ["None detected."]
    rows += ["","== LUAJIT SYNTAX FAILURES =="]
    rows += [f"{p}: {e}" for p,e in invalid] or ["None."]
    rows += ["","== BYTECODE DISASSEMBLY SIGNALS =="]
    rows += [f"{a} | {p} | {v}" for a,p,v in disassembly] or ["No disassembly signals."]
    rows += ["","== HIGH-RISK SOURCE LOCATIONS =="]
    for cat in PATTERNS:
        rows.append(f"-- {cat} --")
        rows += [f"{p}:{line}: {token}" for p,line,token in occurrences[cat][:250]] or ["None."]
    rows += ["","== LÖVE API REVIEW CHECKLIST =="]
    rows += [f"{k}: {v}" for k,v in LOVE_API.items()]
    rows += ["","== BYTECODE FILE INVENTORY =="]
    rows += [f"{p} | {p.stat().st_size} bytes | sha256={hashlib.sha256(p.read_bytes()).hexdigest()}" for p in bytecode]
    Path(args.out).write_text("\n".join(rows)+"\n",encoding="utf-8")
    print("\n".join(rows[:45]))
    print(f"\nFull report: {args.out}")
if __name__=="__main__": main()
