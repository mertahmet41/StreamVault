"""
Comprehensive test suite for StreamVault.
Covers:
  1. Strict zero-emoji policy across all repository source and documentation files
  2. Strict absence of headless browser / WebView / background web server dependencies
  3. Cross-platform filename sanitization and clip timestamp validation
  4. Parametric URL sequence template parsing and range expansion
  5. Portable configuration and history persistence
  6. Real bundled FFmpeg offline video/audio conversion and clip trimming
  7. Headless Qt6 MainWindow UI instantiation and page navigation
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from streamvault.config import ConfigManager
from streamvault.converter import LocalMediaConverter
from streamvault.core import (
    DownloadManager,
    DownloadTask,
    expand_url_sequence,
    format_bytes,
    format_duration,
    parse_sequence_template,
    sanitize_filename,
    validate_timestamp,
)
from streamvault.ffmpeg_manager import get_ffmpeg_diagnostics, resolve_ffmpeg_path


def _contains_emoji_or_dingbat(text: str) -> list[tuple[int, str, str]]:
    """Detect any Unicode emoji, pictograph, variation selector-16, or dingbat symbol."""
    findings: list[tuple[int, str, str]] = []
    for idx, ch in enumerate(text):
        cp = ord(ch)
        is_banned = (
            (0x1F000 <= cp <= 0x1FFFF)   # Supplementary emojis, symbols, pictographs, flags
            or (0x2600 <= cp <= 0x27BF)  # Misc symbols & Dingbats (checkmarks, lightning, crosses, gears)
            or (0x2300 <= cp <= 0x23FF)  # Misc technical symbols often rendered as emoji (watch, stop, hourglass)
            or (0x2B00 <= cp <= 0x2BFF)  # Arrows/stars rendered as emoji
            or cp in (0xFE0F, 0x200D, 0x2139, 0x21AA, 0x21A9, 0x3030, 0x303D, 0x3297, 0x3299)
        )
        if is_banned:
            findings.append((idx, ch, f"U+{cp:04X}"))
    return findings


class TestStreamVaultSuite(unittest.TestCase):
    def test_zero_emojis_across_repository(self) -> None:
        checked_exts = {".py", ".md", ".txt", ".json", ""}
        skip_dirs = {"build", "dist", "__pycache__", ".git", ".venv", "venv", "StreamVault_Data"}
        violations: list[str] = []

        for root, dirs, files in os.walk(PROJECT_ROOT):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for fname in files:
                fpath = Path(root) / fname
                if fpath.suffix.lower() not in checked_exts and fname != "LICENSE":
                    continue
                content = fpath.read_text(encoding="utf-8", errors="replace")
                bad = _contains_emoji_or_dingbat(content)
                if bad:
                    rel = fpath.relative_to(PROJECT_ROOT)
                    sample = ", ".join(f"{code}" for _, _, code in bad[:5])
                    violations.append(f"{rel}: {sample}")

        self.assertEqual(violations, [], f"Emoji veya sembol tespit edildi: {violations}")

    def test_no_web_engine_or_browser_imports(self) -> None:
        forbidden_tokens = [
            "playwright",
            "selenium",
            "QtWebEngine",
            "QtWebView",
            "pywebview",
            "cefpython",
        ]
        for py_file in (PROJECT_ROOT / "streamvault").rglob("*.py"):
            src = py_file.read_text(encoding="utf-8")
            for tok in forbidden_tokens:
                self.assertNotIn(tok, src, f"Yasakli web bileseni bulundu ({tok}): {py_file}")

    def test_filename_sanitizer_and_timestamps(self) -> None:
        self.assertEqual(sanitize_filename("https://cdn.example.com/media/clip.mp4?token=abc"), "clip.mp4")
        self.assertEqual(sanitize_filename('in:va*li/d?"na<me>|'), "invalidname")
        self.assertEqual(sanitize_filename("%(title)s"), "%(title)s")
        self.assertEqual(sanitize_filename("CON"), "_CON")
        self.assertEqual(sanitize_filename("   ", default="varsayilan"), "varsayilan")

        self.assertEqual(validate_timestamp("00:01:45"), "00:01:45")
        self.assertEqual(validate_timestamp("02:15"), "02:15")
        self.assertIsNone(validate_timestamp("   "))
        with self.assertRaises(ValueError):
            validate_timestamp("1saat20dk")

        self.assertEqual(format_duration(125), "02:05")
        self.assertEqual(format_duration(3661), "01:01:01")
        self.assertIn("MB", format_bytes(5 * 1024 * 1024))

    def test_sequence_template_and_expansion(self) -> None:
        # Domain digits preserved + zero-padded S04E02
        url1 = "https://cdn24.archive99.org/series/quantum-lectures-s04e02.mp4"
        tmpl1, g1, i1, name1 = parse_sequence_template(url1)
        self.assertEqual((g1, i1), (4, 2))
        self.assertEqual(name1, "Quantum Lectures")
        assert tmpl1 is not None
        self.assertIn("cdn24.archive99.org", tmpl1)
        expanded1 = expand_url_sequence(tmpl1, 4, 2, 4, 4)
        self.assertEqual(len(expanded1), 3)
        self.assertTrue(expanded1[-1][0].endswith("s04e04.mp4"))

        # Explicit Turkish season/episode format
        url2 = "https://medya7.ornek.com/belgesel/anadolu-1-sezon-3-bolum"
        tmpl2, g2, i2, name2 = parse_sequence_template(url2)
        self.assertEqual((g2, i2, name2), (1, 3, "Anadolu"))
        assert tmpl2 is not None
        self.assertIn("{sezon}", tmpl2)
        self.assertIn("{bolum}", tmpl2)

        # Bracket notation
        url3 = "https://files.example.org/audio/track-[01-03].mp3"
        tmpl3, g3, i3, _ = parse_sequence_template(url3)
        self.assertEqual((g3, i3), (1, 1))
        assert tmpl3 is not None
        expanded3 = expand_url_sequence(tmpl3, 1, 1, 1, 3)
        self.assertEqual(expanded3[2][0], "https://files.example.org/audio/track-03.mp3")

    def test_portable_config_and_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = ConfigManager(data_dir=Path(tmp))
            cfg.save_settings({
                "organize_subfolders": False,
                "max_concurrent_downloads": 3,
                "speed_limit_kbps": 2048,
            })

            reloaded = ConfigManager(data_dir=Path(tmp))
            self.assertFalse(reloaded.get("organize_subfolders"))
            self.assertEqual(reloaded.get("max_concurrent_downloads"), 3)
            self.assertEqual(reloaded.get("speed_limit_kbps"), 2048)

            reloaded.append_history("Ornek Kayit", "https://example.org/a.mp4", "C:/a.mp4", "MP4")
            hist = reloaded.load_history()
            self.assertEqual(len(hist), 1)
            self.assertEqual(hist[0]["title"], "Ornek Kayit")

            reloaded.clear_history()
            self.assertEqual(reloaded.load_history(), [])

    def test_offline_ffmpeg_conversion_and_audio_transcode(self) -> None:
        ffmpeg_exe = resolve_ffmpeg_path()
        self.assertIsNotNone(ffmpeg_exe, "FFmpeg motoru bulunamadi")
        assert ffmpeg_exe is not None

        diag = get_ffmpeg_diagnostics()
        self.assertEqual(diag["available"], "Evet")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sample_mp4 = tmp_dir / "synthetic_input.mp4"

            # Generate a real 1.5-second video + sine audio MP4 offline
            gen_cmd = [
                ffmpeg_exe,
                "-y",
                "-hide_banner",
                "-f", "lavfi", "-i", "testsrc=duration=1.5:size=320x240:rate=15",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1.5",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-shortest",
                str(sample_mp4),
            ]
            subprocess.run(gen_cmd, check=True, capture_output=True)
            self.assertTrue(sample_mp4.is_file() and sample_mp4.stat().st_size > 1000)

            converter = LocalMediaConverter()
            progress_events: list[float] = []
            mp3_out = Path(
                converter.convert_file(
                    input_path=str(sample_mp4),
                    output_dir=str(tmp_dir / "out"),
                    preset_label="MP3 (192 kbps)",
                    on_progress=lambda r, _t: progress_events.append(r),
                )
            )
            self.assertTrue(mp3_out.is_file() and mp3_out.stat().st_size > 1000)
            self.assertEqual(mp3_out.suffix.lower(), ".mp3")
            self.assertTrue(len(progress_events) >= 1)

            flac_out = Path(
                converter.convert_file(
                    input_path=str(sample_mp4),
                    output_dir=str(tmp_dir / "out"),
                    preset_label="FLAC (Kayipsiz Ses)",
                )
            )
            self.assertTrue(flac_out.is_file() and flac_out.stat().st_size > 1000)

            # Verify DownloadManager's internal audio transcoder & video clip trimmer directly
            cfg = ConfigManager(data_dir=tmp_dir / "cfg")
            mgr = DownloadManager(config=cfg)

            raw_copy = tmp_dir / "raw_audio_source.mp4"
            raw_copy.write_bytes(sample_mp4.read_bytes())
            audio_task = DownloadTask(
                url="https://example.org/test",
                mode="audio",
                audio_codec="mp3",
                audio_bitrate="320",
                clip_start="00:00:00",
                clip_end="00:00:01",
            )
            transcoded = mgr._transcode_audio_with_ffmpeg(
                task=audio_task,
                ffmpeg_exe=ffmpeg_exe,
                raw_file=raw_copy,
                target_dir=tmp_dir / "audio_dl",
                meta_title="Birim Test Sesi",
                meta_artist="StreamVault",
            )
            self.assertTrue(transcoded.is_file() and transcoded.stat().st_size > 500)
            self.assertFalse(raw_copy.exists())

    def test_headless_qt_ui_self_test(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "selftest.json"
            env = dict(os.environ)
            env["QT_QPA_PLATFORM"] = "offscreen"
            env["STREAMVAULT_DATA_DIR"] = str(Path(tmp) / "data")
            proc = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "main.py"), "--self-test", "--self-test-out", str(report)],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, f"Self-test hatasi: {proc.stderr}\n{proc.stdout}")
            self.assertTrue(report.is_file())


if __name__ == "__main__":
    unittest.main()
