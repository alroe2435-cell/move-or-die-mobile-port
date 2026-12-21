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

    def test_prepares_frame_sequence_without_modifying_original_video(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "Background.webm"
            original = b"unchanged original WebM"
            source.write_bytes(original)

            def fake_ffmpeg(command):
                output_pattern = Path(command[-1])
                output_pattern.parent.mkdir(parents=True, exist_ok=True)
                (output_pattern.parent / "frame_00001.jpg").write_bytes(b"frame-1")
                (output_pattern.parent / "frame_00002.jpg").write_bytes(b"frame-2")

            with patch.object(MODULE, "run", side_effect=fake_ffmpeg):
                count = MODULE.prepare_video(source)

            self.assertEqual(count, 2)
            self.assertEqual(source.read_bytes(), original)
            self.assertTrue((source.with_suffix(".frames") / "frame_00001.jpg").is_file())
            self.assertTrue((source.with_suffix(".frames") / "frame_00002.jpg").is_file())

    def test_rejects_video_when_ffmpeg_produces_too_few_frames(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "Broken.webm"
            source.write_bytes(b"video")

            def fake_ffmpeg(command):
                output_pattern = Path(command[-1])
                output_pattern.parent.mkdir(parents=True, exist_ok=True)
                (output_pattern.parent / "frame_00001.jpg").write_bytes(b"only-frame")

            with patch.object(MODULE, "run", side_effect=fake_ffmpeg):
                with self.assertRaisesRegex(SystemExit, "only 1 frames"):
                    MODULE.prepare_video(source)


if __name__ == "__main__":
    unittest.main()
