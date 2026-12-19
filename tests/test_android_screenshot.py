import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from scripts.check_android_screenshot import inspect_png


def png(width, height, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    def chunk(kind, payload):
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


class ScreenshotInspectionTests(unittest.TestCase):
    def test_rejects_black_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "black.png"
            path.write_bytes(png(64, 64, (0, 0, 0)))
            result = inspect_png(path)
            self.assertEqual(result["mean_luminance"], 0.0)
            self.assertEqual(result["color_buckets"], 1)

    def test_accepts_rendered_multicolor_frame(self):
        # A vertically repeated RGB pattern provides visible pixels and multiple buckets.
        rows = []
        colors = ((255, 32, 16), (16, 220, 64), (20, 40, 240), (240, 220, 32))
        for y in range(64):
            color = colors[(y // 16) % len(colors)]
            rows.append(b"\x00" + bytes(color) * 64)
        raw = b"".join(rows)
        def chunk(kind, payload):
            return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xffffffff)
        data = (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 64, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rendered.png"
            path.write_bytes(data)
            result = inspect_png(path)
            self.assertGreater(result["mean_luminance"], 1.0)
            self.assertGreaterEqual(result["color_buckets"], 4)


if __name__ == "__main__":
    unittest.main()
