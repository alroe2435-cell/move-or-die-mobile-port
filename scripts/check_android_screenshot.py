#!/usr/bin/env python3
"""Validate that an Android screenshot contains rendered content, not a blank frame."""
from __future__ import annotations

import argparse
import struct
import zlib
from pathlib import Path


def inspect_png(path: Path) -> dict[str, float | int]:
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("invalid PNG signature")
    pos = 8
    width = height = depth = color = interlace = None
    compressed = bytearray()
    while pos + 12 <= len(data):
        size = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        end = pos + 8 + size
        if end + 4 > len(data):
            raise ValueError("truncated PNG chunk")
        chunk = data[pos + 8:end]
        pos = end + 4
        if kind == b"IHDR":
            if len(chunk) != 13:
                raise ValueError("invalid PNG IHDR")
            width, height, depth, color, _comp, _filt, interlace = struct.unpack(">IIBBBBB", chunk)
        elif kind == b"IDAT":
            compressed.extend(chunk)
        elif kind == b"IEND":
            break
    if not width or not height or depth != 8 or color not in (0, 2, 4, 6) or interlace != 0:
        raise ValueError("unsupported PNG format (need 8-bit, non-interlaced grayscale/RGB/RGBA)")
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[color]
    stride = width * bpp
    raw = zlib.decompress(compressed)
    if len(raw) != height * (stride + 1):
        raise ValueError("truncated PNG pixel stream")

    def paeth(a: int, b: int, c: int) -> int:
        p = a + b - c
        pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
        return a if pa <= pb and pa <= pc else (b if pb <= pc else c)

    previous = bytearray(stride)
    sampled = visible = 0
    luminance_sum = 0.0
    buckets: set[tuple[int, int, int]] = set()
    # Ignore Android status/navigation bars: judge the actual game viewport.
    center_samples = 0
    center_luminance_sum = 0.0
    center_luminance_sq_sum = 0.0
    center_buckets: set[tuple[int, int, int]] = set()
    cursor = 0
    for y in range(height):
        filter_type = raw[cursor]
        scan = raw[cursor + 1:cursor + 1 + stride]
        cursor += stride + 1
        row = bytearray(stride)
        for i, value in enumerate(scan):
            left = row[i - bpp] if i >= bpp else 0
            up = previous[i]
            upper_left = previous[i - bpp] if i >= bpp else 0
            if filter_type == 0:
                predictor = 0
            elif filter_type == 1:
                predictor = left
            elif filter_type == 2:
                predictor = up
            elif filter_type == 3:
                predictor = (left + up) // 2
            elif filter_type == 4:
                predictor = paeth(left, up, upper_left)
            else:
                raise ValueError(f"invalid PNG filter {filter_type}")
            row[i] = (value + predictor) & 255
        if y % 8 == 0:
            for x in range(0, width, 8):
                i = x * bpp
                if color in (0, 4):
                    red = green = blue = row[i]
                else:
                    red, green, blue = row[i:i + 3]
                luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
                luminance_sum += luminance
                sampled += 1
                if luminance > 12:
                    visible += 1
                buckets.add((red >> 5, green >> 5, blue >> 5))
                if height * 0.08 <= y < height * 0.92 and width * 0.05 <= x < width * 0.95:
                    center_samples += 1
                    center_luminance_sum += luminance
                    center_luminance_sq_sum += luminance * luminance
                    center_buckets.add((red >> 4, green >> 4, blue >> 4))
        previous = row

    return {
        "width": width,
        "height": height,
        "mean_luminance": round(luminance_sum / max(sampled, 1), 2),
        "non_dark_fraction": round(visible / max(sampled, 1), 4),
        "color_buckets": len(buckets),
        "viewport_color_buckets": len(center_buckets),
        "viewport_luminance_stddev": round(max(0.0, center_luminance_sq_sum / max(center_samples, 1) - (center_luminance_sum / max(center_samples, 1)) ** 2) ** 0.5, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("png", type=Path)
    args = parser.parse_args()
    try:
        result = inspect_png(args.png)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        print(f"SCREENSHOT_VISUAL=FAIL_INVALID: {type(exc).__name__}: {exc}")
        return 2
    for key, value in result.items():
        print(f"SCREENSHOT_{key.upper()}={value}")
    if (result["mean_luminance"] < 1.0 or result["non_dark_fraction"] < 0.005 or result["color_buckets"] < 4
            or result["viewport_color_buckets"] < 8 or result["viewport_luminance_stddev"] < 3.0):
        print("SCREENSHOT_VISUAL=FAIL_BLANK_OR_BLACK")
        return 1
    print("SCREENSHOT_VISUAL=PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
