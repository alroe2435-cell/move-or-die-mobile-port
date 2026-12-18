#!/usr/bin/env python3
"""Apply guarded Android GLES compatibility fixes and runtime shader diagnostics."""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else "work/game_root")
p = root / "Engine" / "Shaders.lua"
source = p.read_text(encoding="utf-8")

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
replacements.extend((f"pow(scale, {n})", f"pow(scale, {float(n):.1f})", 1) for n in range(1, 8))
for old, new, expected in replacements:
    actual = source.count(old)
    if actual != expected:
        raise SystemExit(
            f"Shader GLES audit expected {expected} occurrences of {old!r}; found {actual}."
        )
    source = source.replace(old, new)

p.write_text(source, encoding="utf-8")

# Continue initialization after an individual shader constructor fails.
shader_path = root / "Engine" / "Shaders.lua"
shader_source = shader_path.read_text(encoding="utf-8")
old_loop = """      for _k0, name in ipairs(shaderNames) do
                  local shader = self[name]()
                  array[name] = shader
                  if not shader then
                    _ShaderErrors = _ShaderErrors .. "Failed to create shader \\"" .. name .. "\\"\\n"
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
        local ok, shader = pcall(self[name])
        if not ok or not shader then
          local reason = ok and "constructor returned nil" or tostring(shader)
          _ShaderErrors = (_ShaderErrors or "") .. "FAIL " .. name .. ": " .. reason .. "\\n"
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
        love.window.showMessageBox("Failed to create some shaders", "Move or Die failed to create some shaders, please report this to the developers.\\n\\n" .. _ShaderErrors)
      end'''
new_message = '''      if _ShaderErrors ~= "" then
        print("[ShaderAudit] COMPLETE FAILURE SUMMARY\\n" .. _ShaderErrors)
      else
        print("[ShaderAudit] COMPLETE: every registered shader initialized successfully.")
      end'''
if shader_source.count(old_message) != 1:
    raise SystemExit("Could not uniquely locate the shader error dialog block.")
shader_source = shader_source.replace(old_message, new_message, 1)
shader_path.write_text(shader_source, encoding="utf-8")
print("Applied guarded Android GLES shader fixes and exhaustive runtime shader diagnostics.")
