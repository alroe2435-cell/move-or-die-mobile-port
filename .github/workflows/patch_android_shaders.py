#!/usr/bin/env python3
"""Apply guarded Android GLES compatibility fixes and runtime shader diagnostics."""
# Runtime regression target: Censored must compile on Android GLES without sampler parameters.
from pathlib import Path
import re
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root")
p = root / "Engine" / "Shaders.lua"
source = p.read_text(encoding="utf-8")

# Emit exact source around every shader that failed the previous device compiler
# run. This keeps subsequent fixes evidence-based rather than guessing expressions.
for shader_name in ("Censored", "UpStream", "Tentacles"):
    match = re.search(r"(?m)^\s*" + re.escape(shader_name) + r"\s*=\s*function", source)
    if match:
        start = max(0, source.rfind("\n", 0, match.start() - 1) + 1)
        next_match = re.search(r"(?m)^\s*[A-Za-z0-9_]+\s*=\s*function", source[match.end():])
        end = match.end() + next_match.start() if next_match else min(len(source), match.start() + 5000)
        print(f"\n[ShaderSourceDump] {shader_name}\n" + source[start:min(end, start + 7000)])
    else:
        print(f"[ShaderSourceDump] Could not locate constructor for {shader_name}")

analytics_source_path = root / "Src" / "Server" / "MoDAnalytics.lua"
if analytics_source_path.is_file():
    analytics_lines = analytics_source_path.read_text(encoding="utf-8").splitlines()
    print("[MoDAnalyticsSourceDump] lines 748-765\n" + "\n".join(
        f"{i + 1}: {line}" for i, line in enumerate(analytics_lines[747:765], start=747)
    ))

declarations = {
    "extern int maskOn = 0;": "extern int maskOn;",
    "extern vec2 maskXY = vec2(0.0);": "extern vec2 maskXY;",
    "extern vec4 overwriteColor = vec4(0.0);": "extern vec4 overwriteColor;",
    "extern vec2 param = vec2(0.0,0.003);": "extern vec2 param;",
    "extern vec2 screenScale = vec2(1, 1);": "extern vec2 screenScale;",
    "extern number dist = 100.0;": "extern number dist;",
    "extern number left = 0.0;": "extern number left;",
    "extern number right = 0.0;": "extern number right;",
    "extern number radius = 100.0;": "extern number radius;",
    "extern number padding = 20.0;": "extern number padding;",
    "extern number feathering = 1.0;": "extern number feathering;",
}
for old, new in declarations.items():
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one occurrence of {old!r}; found {count}.")
    source = source.replace(old, new, 1)

defaults = {
    "ColorTransform": [
        'shader:send("maskOn", 0)',
        'shader:send("maskXY", {0.0, 0.0})',
        'shader:send("overwriteColor", {0.0, 0.0, 0.0, 0.0})',
    ],
    "Chromatic": ['shader:send("param", {0.0, 0.003})'],
    "Underwater": ['shader:send("screenScale", {1.0, 1.0})'],
    "HorizontalFade": [
        'shader:send("dist", 100.0)',
        'shader:send("left", 0.0)',
        'shader:send("right", 0.0)',
    ],
    "CircularFade": [
        'shader:send("radius", 100.0)',
        'shader:send("padding", 20.0)',
        'shader:send("feathering", 1.0)',
    ],
}
for name, sends in defaults.items():
    pattern = re.compile(
        rf'(?s)(  {re.escape(name)} = function\(self\).*?)(    return shader\n  end,)'
    )
    replacement = lambda m, sends=sends: (
        m.group(1) + "".join("    " + line + "\n" for line in sends) + m.group(2)
    )
    source, count = pattern.subn(replacement, source, count=1)
    if count != 1:
        raise SystemExit(f"Could not safely add uniform defaults to {name}.")

replacements = [
    ("if(f < 0) f = 0;", "if(f < 0.0) f = 0.0;", 1),
    ("if(param.x == 1.0) f = 1;", "if(param.x == 1.0) f = 1.0;", 1),
    ("direction * 2", "direction * 2.0", 4),
    ("direction * 3", "direction * 3.0", 4),
    ("direction * 4", "direction * 4.0", 4),
    ("dp.x >= 0 && dp.y >= 0", "dp.x >= 0.0 && dp.y >= 0.0", 5),
    ("(8-16*abs(x))*x", "(8.0-16.0*abs(x))*x", 5),
    ("tc.x<0 || tc.x>1 || tc.y<0 || tc.y>1",
     "tc.x<0.0 || tc.x>1.0 || tc.y<0.0 || tc.y>1.0", 2),
    ("number alpha = 4 * pixel.a;", "number alpha = 4.0 * pixel.a;", 1),
    ("number stepX = 10/textureDimensions.x;", "number stepX = 10.0/textureDimensions.x;", 1),
    ("number stepY = 10/textureDimensions.y;", "number stepY = 10.0/textureDimensions.y;", 1),
    ("number maxr=450;", "number maxr=450.0;", 1),
]
# Strict GLES shader fixes confirmed by the Android emulator's compiler diagnostics.
replacements.extend([
    ("hsv(hue, 1, 1)", "hsv(hue, 1.0, 1.0)", 1),
    ("128.0/255", "128.0/255.0", 2),
    ("16.0/255", "16.0/255.0", 2),
    ("2 * uv.x", "2.0 * uv.x", 4),
    ("* 2 * size", "* 2.0 * size", 1),
    ("step(1, i)", "step(1.0, float(i))", 2),
    ("step(2, i)", "step(2.0, float(i))", 2),
    ("step(3, i)", "step(3.0, float(i))", 2),
    ("grid / (stepped_passes - 1)", "grid / (float(stepped_passes) - 1.0)", 1),
    ("mix(stepped_passes * stepped_passes, 1, fraction)", "mix(float(stepped_passes * stepped_passes), 1.0, fraction)", 1),
    ("tc.x/401", "tc.x/401.0", 1),
    ("tc.y/409", "tc.y/409.0", 1),
    ("tc.x/199", "tc.x/199.0", 1),
    ("tc.y/211", "tc.y/211.0", 1),
    ("tc.x/223", "tc.x/223.0", 1),
    ("tc.y/227", "tc.y/227.0", 1),
    ("tc*2-0.5", "tc*2.0-0.5", 1),
    ("screen_coords.x/period*2.11+time*2", "screen_coords.x/period*2.11+time*2.0", 1),
    ("screen_coords.x/period*2.23-time*2", "screen_coords.x/period*2.23-time*2.0", 1),
    ("screen_coords.x/period*4.01+time*3", "screen_coords.x/period*4.01+time*3.0", 1),
    ("screen_coords.x/period*4.09-time*3", "screen_coords.x/period*4.09-time*3.0", 1),
    ("wavePos.x/401", "wavePos.x/401.0", 2),
    ("wavePos.x/409", "wavePos.x/409.0", 2),
    ("wavePos.x/211", "wavePos.x/211.0", 2),
    ("wavePos.x/223", "wavePos.x/223.0", 2),
    ("pixel_coords.y = 1 - pixel_coords.y;", "pixel_coords.y = 1.0 - pixel_coords.y;", 1),
    ("1 / (1+f*f)", "1.0 / (1.0+f*f)", 1),
    ("dist - (pixel_coords.x + dist - right)) / dist, 1)", "dist - (pixel_coords.x + dist - right)) / dist, 1.0)", 1),
    ("p.x=abs(p.x-1920/2);", "p.x=abs(p.x-1920.0/2.0);", 1),
    ("length(p-vec2(0, 440))-250", "length(p-vec2(0.0, 440.0))-250.0", 1),
    ("max(690-p.y, p.y-845)", "max(690.0-p.y, p.y-845.0)", 1),
    ("vec2(360, 70), 15", "vec2(360.0, 70.0), 15.0", 1),
    ("1 - (1-2*", "1.0 - (1.0-2.0*", 3),
    (": 2*res.", ": 2.0*res.", 3),
    ("27/255.0", "27.0/255.0", 1),
    ("(237-27)/255.0", "(237.0-27.0)/255.0", 1),
    ("p.x-=1920/2;", "p.x-=1920.0/2.0;", 1),
    ("p.y-=1080/2+40;", "p.y-=1080.0/2.0+40.0;", 1),
    ("tc.x/401.0+time*3", "tc.x/401.0+time*3.0", 1),
    ("tc.y/409.0+time*3", "tc.y/409.0+time*3.0", 1),
    ("tc.x/199.0+time*2", "tc.x/199.0+time*2.0", 1),
    ("tc.y/211.0+time*2", "tc.y/211.0+time*2.0", 1),
    ("tc.x/223.0+time*1", "tc.x/223.0+time*1.0", 1),
    ("tc.y/227.0+time*1", "tc.y/227.0+time*1.0", 1),
    ("a*=15/3.14159265359;", "a*=15.0/3.14159265359;", 1),
])
replacements.extend((f"pow(scale, {n})", f"pow(scale, {float(n):.1f})", 1) for n in range(1, 8))
# Correct the remaining six expressions identified by the Android GLES compiler.
replacements.extend([
    ("int stepped_passes = int(mix(passes, 0, fraction));",
     "int stepped_passes = int(mix(float(passes), 0.0, fraction));", 1),  # Censored: mix requires float overload
    ("return vec4(spr.rgb*bg.rgb*3, spr.a);",
     "return vec4(spr.rgb*bg.rgb*3.0, spr.a);", 1),                       # UpStream: vec3 * float
    ("number af=min(abs(a/3.14159265359-0.5)*1, 1.0);",
     "number af=min(abs(a/3.14159265359-0.5)*1.0, 1.0);", 1),             # Tentacles: float arithmetic
    ("r+=wavefunc(a/0.199+t*2)*amp;",
     "r+=wavefunc(a/0.199+t*2.0)*amp;", 1),
    ("a+=wavefunc(r/0.211+t*2)*amp;",
     "a+=wavefunc(r/0.211+t*2.0)*amp;", 1),
    ("r+=wavefunc(a/0.223+t*1)*amp;",
     "r+=wavefunc(a/0.223+t*1.0)*amp;", 1),
    ("a+=wavefunc(r/0.227+t*1)*amp;",
     "a+=wavefunc(r/0.227+t*1.0)*amp;", 1),
    ("number d=min(0.5-r+a*a*2, 0.5-r+pow(1-a, 2)*2)*maxr;",
     "number d=min(0.5-r+a*a*2.0, 0.5-r+pow(1.0-a, 2.0)*2.0)*maxr;", 1),
    ("smoothstep(0.5, 1, length(p-vec2(0, maxr))/maxr*0.7)*0.75+0.25",
     "smoothstep(0.5, 1.0, length(p-vec2(0.0, maxr))/maxr*0.7)*0.75+0.25", 1),
    ("c.a = 1;", "c.a = 1.0;", 1),                    # YUV: float output alpha
    ("bounds / 2", "bounds / 2.0", 1),                # Censored: vec2 / float
    ("*a*2;", "*a*2.0;", 2),                          # Underwater: float arithmetic
    ("stc.y = 1-stc.y;", "stc.y = 1.0-stc.y;", 1),   # UpStream: float coordinate
    ("(1-tint.", "(1.0-tint.", 3),                    # PandorasTint: float blend
    ("*amp*2;", "*amp*2.0;", 2),                      # Tentacles: float distortion
    # These two expressions are adjusted after the generic *amp*2 conversion above.
    ("r+=wavefunc(a/0.401+t*3)*amp*2.0;",
     "r+=wavefunc(a/0.401+t*3.0)*amp*2.0;", 1),
    ("a+=wavefunc(r/0.409+t*3)*amp*2.0;",
     "a+=wavefunc(r/0.409+t*3.0)*amp*2.0;", 1),
])
# Some upstream shader variants legitimately repeat the same expression.
for old, new, expected in replacements:
    actual = source.count(old)
    if actual < expected:
        raise SystemExit(
            f"Shader GLES audit expected at least {expected} occurrences of {old!r}; found {actual}."
        )
    # Some upstream shader variants legitimately repeat the same expression.
    # Replace every occurrence after verifying the minimum expected coverage.
    source = source.replace(old, new)

# GLES ES portability: avoid passing an opaque sampler (Image) as a helper-function
# parameter. Inline the Censored blur body into effect(), where the texture sampler
# is a legal effect parameter. The emulator compiler identified the unresolved blur()
# call and vec4 assignment as the remaining shader failure.
censored_helper = re.compile(
    r"vec4 blur\(Image texture, vec2 texture_coords, vec4 res, number i\)\\n\\t\\t\{.*?\\n\\t\\t\}\\n\\n(?=\\t\\tvec4 effect)",
    re.S,
)
source, helper_count = censored_helper.subn("", source, count=1)
if helper_count != 1:
    raise SystemExit(f"Expected exactly one Censored blur(Image, ...) helper; found {helper_count}.")
old_censored_call = r"res = blur(texture, texture_coords, res, i);"
inline_censored_blur = r"vec2 position = positions_1;\n\t\t\tvec2 bounds = bounds_1;\n\n\t\t\tposition = mix(position, positions_2, step(1.0, float(i)));\n\t\t\tposition = mix(position, positions_3, step(2.0, float(i)));\n\t\t\tposition = mix(position, positions_4, step(3.0, float(i)));\n\n\t\t\tbounds = mix(bounds, bounds_2, step(1.0, float(i)));\n\t\t\tbounds = mix(bounds, bounds_3, step(2.0, float(i)));\n\t\t\tbounds = mix(bounds, bounds_4, step(3.0, float(i)));\n\n\t\t\tposition = snap(position);\n\t\t\tbounds = snap(bounds);\n\n\t\t\tvec2 coords = snap(texture_coords);\n\t\t\tvec2 centered_coords = coords - position - (bounds / 2.0);\n\t\t\tfloat fraction = step(0.5, length(centered_coords / bounds));\n\t\t\tint stepped_passes = int(mix(float(passes), 0.0, fraction));\n\t\t\tvec2 subgrid = grid / (float(stepped_passes) - 1.0);\n\t\t\tvec3 averaged_output = vec3(0.0, 0.0, 0.0);\n\n\t\t\tfor(int x = 0; x < stepped_passes; x++) {\n\t\t\t\tfor(int y = 0; y < stepped_passes; y++) {\n\t\t\t\t\taveraged_output += Texel(texture, coords + (subgrid * vec2(float(x), float(y)))).rgb;\n\t\t\t\t}\n\t\t\t}\n\n\t\t\taveraged_output /= mix(float(stepped_passes * stepped_passes), 1.0, fraction);\n\t\t\tres = mix(vec4(averaged_output, 1.0), res, fraction);"
if source.count(old_censored_call) != 1:
    raise SystemExit(f"Expected exactly one Censored blur() call; found {source.count(old_censored_call)}.")
source = source.replace(old_censored_call, inline_censored_blur, 1)
print("Rewrote Censored shader to inline its sampler-dependent blur loop for GLES portability.")

# Analytics uses LuaSocket, which is not shipped by the Android LÖVE runtime.
# It is telemetry only; keep it disabled on Android instead of crashing startup.
game_setup_path = root / "Engine" / "GameSetup.lua"
game_setup = game_setup_path.read_text(encoding="utf-8")
old_analytics_init = "  analytics:init()"
new_analytics_init = """  if love._os == "Android" then
    print("[AndroidCompatibility] Skipping optional desktop analytics: LuaSocket is unavailable.")
  else
    analytics:init()
  end"""
if new_analytics_init not in game_setup:
    if game_setup.count(old_analytics_init) != 1:
        raise SystemExit("Could not uniquely locate Analytics:init() in GameSetup.lua.")
    game_setup = game_setup.replace(old_analytics_init, new_analytics_init, 1)
else:
    print("Android analytics initialization guard already present; skipping.")
old_analytics_log = '  analytics:log({"Sessions", "Game_Opened", love._os, 1}, finish)'
new_analytics_log = '''  if love._os ~= "Android" then
    analytics:log({"Sessions", "Game_Opened", love._os, 1}, finish)
  else
    print("[AndroidCompatibility] Skipping optional analytics session upload on Android.")
  end'''
if new_analytics_log not in game_setup:
    if game_setup.count(old_analytics_log) != 1:
        raise SystemExit("Could not uniquely locate Analytics session log in GameSetup.lua.")
    game_setup = game_setup.replace(old_analytics_log, new_analytics_log, 1)
else:
    print("Android analytics session guard already present; skipping.")
game_setup_path.write_text(game_setup, encoding="utf-8")
print("Disabled LuaSocket-dependent telemetry on Android; preserved desktop analytics.")


# Add narrow startup checkpoints around the first unobserved Android initialization path.
game_setup_path = root / "Engine" / "GameSetup.lua"
game_setup = game_setup_path.read_text(encoding="utf-8")
late_init_markers = [
    ("function GameSetup:lateInit()\n", 'function GameSetup:lateInit()\n  print("[AndroidStartup] lateInit begin")\n'),
    ('  self:startFade(0)\n', '  self:startFade(0)\n  print("[AndroidStartup] startFade complete")\n'),
    ('  Localization:loadCsv("Lib/UI/Localization - All Lang.csv", _LANGUAGE)\n', '  Localization:loadCsv("Lib/UI/Localization - All Lang.csv", _LANGUAGE)\n  print("[AndroidStartup] localization complete")\n'),
    ('  dcData:resetBadges()\n', '  dcData:resetBadges()\n  print("[AndroidStartup] resetBadges complete")\n'),
    ('  dcData:requestSeasonInfo()\n', '  dcData:requestSeasonInfo()\n  print("[AndroidStartup] requestSeasonInfo complete")\n'),
    ('  modManager:loadMods()\n', '  modManager:loadMods()\n  print("[AndroidStartup] loadMods complete")\n'),
    ('  Announcer:reloadLastAnnouncer()\n', '  Announcer:reloadLastAnnouncer()\n  print("[AndroidStartup] reloadLastAnnouncer complete")\n'),
    ('  Soundtrack:reload()\n', '  Soundtrack:reload()\n  print("[AndroidStartup] Soundtrack reload complete")\n'),
    ('  ShopManager:scanConsumableFolders()\n', '  ShopManager:scanConsumableFolders()\n  print("[AndroidStartup] lateInit complete")\n'),
]
for old_marker, new_marker in late_init_markers:
    if game_setup.count(old_marker) != 1:
        raise SystemExit("Could not uniquely instrument GameSetup checkpoint: " + old_marker.splitlines()[0])
    game_setup = game_setup.replace(old_marker, new_marker, 1)
game_setup_path.write_text(game_setup, encoding="utf-8")
print("Inserted ordered Android startup checkpoints in GameSetup:lateInit.")

main_path = root / "main.lua"
main_source = main_path.read_text(encoding="utf-8")
# Decompiled game entry points vary between semicolon/no-semicolon formatting.
# Match the call structurally and make checkpoint insertion idempotent.
for call, label, before, after in [
    ("gamesetup:init()", "init", '[AndroidStartup] before gamesetup:init', '[AndroidStartup] after gamesetup:init'),
    ("gamesetup:loadMode(_StartMode)", "loadMode", '[AndroidStartup] before loadMode:', '[AndroidStartup] after loadMode'),
]:
    if before in main_source and after in main_source:
        print(f"main.lua {label} checkpoints already present; skipping.")
        continue
    pattern = re.compile(r"(?m)^([ \\t]*)" + re.escape(call) + r";?[ \\t]*$")
    matches = list(pattern.finditer(main_source))
    if len(matches) != 1:
        raise SystemExit(
            f"Could not uniquely instrument main.lua {label} call; found {len(matches)}."
        )
    match = matches[0]
    indent = match.group(1)
    if label == "init":
        inserted = (
            indent + 'print("[AndroidStartup] before gamesetup:init")\\n' +
            indent + "gamesetup:init()\\n" +
            indent + 'print("[AndroidStartup] after gamesetup:init")'
        )
    else:
        inserted = (
            indent + 'print("[AndroidStartup] before loadMode: " .. tostring(_StartMode))\\n' +
            indent + "gamesetup:loadMode(_StartMode)\\n" +
            indent + 'print("[AndroidStartup] after loadMode")'
        )
    main_source = main_source[:match.start()] + inserted + main_source[match.end():]
main_path.write_text(main_source, encoding="utf-8")
print("Inserted or verified main.lua loadMode lifecycle checkpoints.")


print("Inserted main.lua loadMode lifecycle checkpoints.")

p.write_text(source, encoding="utf-8")

# Continue initialization after an individual shader constructor fails.
shader_path = root / "Engine" / "Shaders.lua"
shader_source = shader_path.read_text(encoding="utf-8")
old_loop = """      for _k0, name in ipairs(shaderNames) do
        local shader = self[name]()
        array[name] = shader
        if not shader then
          _ShaderErrors = _ShaderErrors .. "Failed to create shader \\"" .. name .. "\\"\n"
        end
      end"""
new_loop = """      local fallbackSource = [[
        vec4 effect(vec4 color, Image texture, vec2 texture_coords, vec2 pixel_coords) {
          return Texel(texture, texture_coords) * color;
        }
      ]]
      local fallbackShader = nil
      local function getFallbackShader()
        if fallbackShader then return fallbackShader end
        local ok, result = pcall(love.graphics.newShader, fallbackSource)
        if ok then
          fallbackShader = result
        else
          print("[ShaderAudit] Could not create neutral fallback shader: " .. tostring(result))
        end
        return fallbackShader
      end
      for _k0, name in ipairs(shaderNames) do
        local ok, shader = pcall(self[name], self)
        if not ok or not shader then
          local reason = ok and "constructor returned nil" or tostring(shader)
          _ShaderErrors = (_ShaderErrors or "") .. "FAIL " .. name .. ": " .. reason .. "\n"
          print("[ShaderAudit] FAIL " .. name .. ": " .. reason)
          shader = getFallbackShader()
        else
          print("[ShaderAudit] PASS " .. name)
        end
        array[name] = shader
      end"""
if shader_source.count(old_loop) != 1:
    raise SystemExit("Could not uniquely locate the original all-shader initialization loop.")
shader_source = shader_source.replace(old_loop, new_loop, 1)

old_message = '''      if _ShaderErrors ~= "" then
        print(_ShaderErrors)
        love.window.showMessageBox("Failed to create some shaders", "Move or Die failed to create some shaders, please report this to the developers.\n\n" .. _ShaderErrors)
      end'''
new_message = '''      if _ShaderErrors ~= "" then
        print("[ShaderAudit] COMPLETE FAILURE SUMMARY\n" .. _ShaderErrors)
      else
        print("[ShaderAudit] COMPLETE: every registered shader initialized successfully.")
      end'''
if shader_source.count(old_message) != 1:
    raise SystemExit("Could not uniquely locate the shader error dialog block.")
shader_source = shader_source.replace(old_message, new_message, 1)
old_std = """    love.mod.setStdShader("ColorTransform", array.ColorTransform)
    love.mod.setStdShader("Outline", array.Outline)"""
new_std = """    if love.mod and type(love.mod.setStdShader) == "function" then
      love.mod.setStdShader("ColorTransform", array.ColorTransform)
      love.mod.setStdShader("Outline", array.Outline)
    else
      print("[AndroidCompatibility] love.mod.setStdShader is unavailable in upstream LÖVE 11.5; standard-shader registration skipped.")
    end"""
if shader_source.count(old_std) != 1:
    raise SystemExit("Could not uniquely locate legacy love.mod standard-shader registration.")
shader_source = shader_source.replace(old_std, new_std, 1)
shader_path.write_text(shader_source, encoding="utf-8")
print("Applied guarded Android GLES shader fixes and exhaustive runtime shader diagnostics.")

# Re-run the exact-APK emulator diagnostic after the Censored shader patch.

# Trigger a fresh build now that the default-branch runtime workflow accepts this branch.
