import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "prepare_android_splash_video.py"
SPEC = importlib.util.spec_from_file_location("prepare_android_splash_video", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class PrepareAndroidMenuVideosTests(unittest.TestCase):
    def test_discovers_background_and_all_other_menu_webm_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "SplashPUB.webm").write_bytes(b"original-pub")
            (root / "SplashDEV.webm").write_bytes(b"original-dev")
            (root / "Background.webm").write_bytes(b"original-background")
            nested = root / "Transitions"
            nested.mkdir()
            (nested / "Lobby.webm").write_bytes(b"original-lobby")
            (root / "poster.png").write_bytes(b"not-video")

            found = MODULE.discover_menu_videos(root)
            self.assertEqual(
                [path.name for path in found],
                ["Background.webm", "SplashDEV.webm", "SplashPUB.webm", "Lobby.webm"],
            )

    def test_extracts_every_source_frame_losslessly_at_native_resolution(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "Background.webm"
            original = b"unchanged original WebM"
            source.write_bytes(original)
            metadata = {
                "width": 1920,
                "height": 1080,
                "frame_rate": 30.0,
                "timestamps": [0.0, 1 / 30, 2 / 30],
                "durations": [1 / 30, 1 / 30, 1 / 30],
            }
            commands = []

            def fake_ffmpeg(command):
                commands.append(command)
                output_pattern = Path(command[-1])
                output_pattern.parent.mkdir(parents=True, exist_ok=True)
                for index in range(1, 4):
                    (output_pattern.parent / f"frame_{index:05d}.png").write_bytes(
                        f"lossless-frame-{index}".encode()
                    )

            with patch.object(MODULE, "probe_video", return_value=metadata), \
                 patch.object(MODULE, "run", side_effect=fake_ffmpeg):
                count = MODULE.prepare_video(source)

            self.assertEqual(count, 3)
            command = commands[0]
            self.assertIn("-vsync", command)
            self.assertIn("0", command)
            self.assertIn("-c:v", command)
            self.assertIn("png", command)
            self.assertIn("-compression_level", command)
            self.assertEqual(command[command.index("-compression_level") + 1], "9")
            self.assertNotIn("-vf", command)
            self.assertFalse(any("fps=" in part or "scale=" in part for part in command))
            self.assertTrue(command[-1].endswith("frame_%05d.png"))
            self.assertEqual(source.read_bytes(), original)
            self.assertTrue((source.with_suffix(".frames") / "frame_00001.png").is_file())
            self.assertTrue((source.with_suffix(".frames") / "frame_00003.png").is_file())
            manifest = (source.with_suffix(".frames") / "timestamps.txt").read_text()
            self.assertEqual(len(manifest.splitlines()), 3)
            self.assertIn("0.000000000", manifest)
            self.assertIn("0.033333333", manifest)

    def test_removes_stale_lossy_frames_before_full_quality_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "Background.webm"
            source.write_bytes(b"video")
            out = source.with_suffix(".frames")
            out.mkdir()
            (out / "frame_00001.jpg").write_bytes(b"old-lossy")
            metadata = {
                "width": 1280,
                "height": 720,
                "frame_rate": 24.0,
                "timestamps": [0.0, 1 / 24],
                "durations": [1 / 24, 1 / 24],
            }

            def fake_ffmpeg(command):
                output_pattern = Path(command[-1])
                (output_pattern.parent / "frame_00001.png").write_bytes(b"png-1")
                (output_pattern.parent / "frame_00002.png").write_bytes(b"png-2")

            with patch.object(MODULE, "probe_video", return_value=metadata), \
                 patch.object(MODULE, "run", side_effect=fake_ffmpeg):
                MODULE.prepare_video(source)

            self.assertFalse((out / "frame_00001.jpg").exists())
            self.assertTrue((out / "frame_00001.png").exists())

    def test_rejects_frame_count_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "Broken.webm"
            source.write_bytes(b"video")
            metadata = {
                "width": 1920,
                "height": 1080,
                "frame_rate": 30.0,
                "timestamps": [0.0, 1 / 30, 2 / 30],
                "durations": [1 / 30, 1 / 30, 1 / 30],
            }

            def fake_ffmpeg(command):
                output_pattern = Path(command[-1])
                (output_pattern.parent / "frame_00001.png").write_bytes(b"only-frame")

            with patch.object(MODULE, "probe_video", return_value=metadata), \
                 patch.object(MODULE, "run", side_effect=fake_ffmpeg):
                with self.assertRaisesRegex(SystemExit, "extraction count mismatch"):
                    MODULE.prepare_video(source)

    def test_android_video_player_uses_native_png_frames_and_source_timestamps(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "VideoPlayer.lua"
            path.write_text(
                "function VideoPlayer:closeVideo()\n"
                "  self.video = nil\n"
                "  self.videoFilename = nil\n"
                "  self.atEnd = nil\n"
                "end\n"
                "function VideoPlayer:openWebm(filename)\n"
                "  self:closeVideo()\n"
                "end\n"
                "function VideoPlayer:update(dt)\n"
                "  if self.video then\n"
                "end\n"
                "function VideoPlayer:render()\n"
                "  if self.visible then\n"
                "end\n"
                "function VideoPlayer:renderAt(x, y, w, h)\n"
                "  if self.visible then\n"
                "end\n",
                encoding="utf-8",
            )

            MODULE.patch_video_player(path)
            source = path.read_text(encoding="utf-8")
            update_start = source.index("function VideoPlayer:update(dt)")
            update_end = source.index("function VideoPlayer:render()", update_start)
            update_source = source[update_start:update_end]

            self.assertIn("ANDROID_FRAME_SEQUENCE_NATIVE_PNG", source)
            self.assertIn('match("^frame_%d+%.png$")', source)
            self.assertIn('love.filesystem.read(frameDir .. "/timestamps.txt")', source)
            self.assertIn("self.frameTimestamps", source)
            self.assertIn("self.frameSequenceDuration", source)
            self.assertIn("self.frameImage:replacePixels(nextFrameData)", update_source)
            self.assertIn("nextFrameData:release()", update_source)
            self.assertIn("[AndroidVideo] frame-cost;", update_source)
            self.assertIn("decodeMs=", update_source)
            self.assertIn("uploadMs=", update_source)
            self.assertNotIn("love.graphics.newImage(", update_source)
            self.assertIn("self.frameImage = love.graphics.newImage(frameDir", source)
            self.assertNotIn("self.frameRate = 15", source)

            MODULE.patch_video_player(path)
            self.assertEqual(source, path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
