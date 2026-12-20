"""
Comprehensive automated test suite for StreamVault v8.0.
Covers:
  1. Strict zero-emoji compliance across all code, i18n dictionaries, and bilingual docs
  2. Exclusive 'Wumpus' author/copyright attribution audit across the entire repository
  3. Complete 9-language translation key parity and live Translator formatting
  4. Strict absence of headless browser / WebView / background web server dependencies
  5. Cross-platform filename sanitization and clip timestamp validation
  6. Parametric URL sequence template parsing and range expansion
  7. Portable configuration, CSV history export, and thread-safe persistence
  8. Real bundled FFmpeg offline conversions, video compression, loudness normalization, GIF, mute, and trimming
  9. Headless Qt6 MainWindow UI instantiation cycling all 5 pages, 9 languages, and Dark/Light themes
Copyright (c) 2026 Wumpus
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from streamvault import APP_AUTHOR, APP_VERSION
from streamvault.config import ConfigManager
from streamvault.converter import LocalMediaConverter
from streamvault.core import (
    DownloadManager,
    DownloadTask,
    _extract_embed_iframes,
    _extract_streams_from_html,
    expand_url_sequence,
    format_bytes,
    format_duration,
    format_sequence_url,
    parse_sequence_template,
    sanitize_filename,
    validate_timestamp,
)
from streamvault.ffmpeg_manager import get_ffmpeg_diagnostics, resolve_ffmpeg_path
from streamvault.i18n import SUPPORTED_LANGUAGES, TRANSLATIONS, Translator


def _contains_emoji_or_dingbat(text: str) -> list[tuple[int, str, str]]:
    """Detect any Unicode emoji, pictograph, variation selector-16, or dingbat symbol."""
    findings: list[tuple[int, str, str]] = []
    for idx, ch in enumerate(text):
        cp = ord(ch)
        is_banned = (
            (0x1F000 <= cp <= 0x1FFFF)
            or (0x2600 <= cp <= 0x27BF)
            or (0x2300 <= cp <= 0x23FF)
            or (0x2B00 <= cp <= 0x2BFF)
            or cp in (0xFE0F, 0x200D, 0x2139, 0x21AA, 0x21A9, 0x3030, 0x303D, 0x3297, 0x3299)
        )
        if is_banned:
            findings.append((idx, ch, f"U+{cp:04X}"))
    return findings


class TestStreamVaultV8Suite(unittest.TestCase):
    def test_zero_emojis_across_repository(self) -> None:
        checked_exts = {".py", ".md", ".txt", ".json", ""}
        skip_dirs = {"build", "dist", "vendor", "__pycache__", ".git", ".venv", "venv", "StreamVault_Data"}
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

        self.assertEqual(violations, [], f"Emoji or dingbat symbol detected: {violations}")

    def test_wumpus_author_attribution(self) -> None:
        self.assertEqual(APP_AUTHOR, "Wumpus")
        self.assertEqual(APP_VERSION, "8.1.0")

        license_text = (PROJECT_ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("Copyright (c) 2026 Wumpus", license_text)

        readme_en = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        readme_tr = (PROJECT_ROOT / "README_TR.md").read_text(encoding="utf-8")
        self.assertIn("Wumpus", readme_en)
        self.assertIn("Wumpus", readme_tr)

        # Ensure no old real-name strings remain anywhere in the repository
        disallowed_names = ("ahmet mert", "mert celik", "mert çelik")
        skip_dirs = {"build", "dist", "vendor", "__pycache__", ".git", ".venv", "venv", "StreamVault_Data"}
        for root, dirs, files in os.walk(PROJECT_ROOT):
            dirs[:] = [d for d in dirs if d not in skip_dirs]
            for fname in files:
                fpath = Path(root) / fname
                if fpath.name == "test_streamvault.py":
                    continue
                if fpath.suffix.lower() in {".py", ".md", ".txt", ".json", ""} or fname == "LICENSE":
                    low = fpath.read_text(encoding="utf-8", errors="replace").lower()
                    for dname in disallowed_names:
                        self.assertNotIn(dname, low, f"Old author name '{dname}' found in {fpath}")

    def test_all_nine_languages_complete(self) -> None:
        expected_langs = {"tr", "en", "de", "es", "fr", "pt", "ru", "zh", "ja"}
        self.assertEqual(set(SUPPORTED_LANGUAGES.keys()), expected_langs)

        reference_keys = set(TRANSLATIONS["en"].keys())
        self.assertGreaterEqual(len(reference_keys), 80)

        for lang_code in expected_langs:
            self.assertIn(lang_code, TRANSLATIONS)
            lang_keys = set(TRANSLATIONS[lang_code].keys())
            missing = reference_keys - lang_keys
            self.assertEqual(missing, set(), f"Language '{lang_code}' missing keys: {missing}")
            for k, val in TRANSLATIONS[lang_code].items():
                self.assertTrue(isinstance(val, str) and val.strip(), f"Empty translation {lang_code}.{k}")

        tr_inst = Translator("ru")
        self.assertIn("3", tr_inst.t("active_tasks", count=3))
        tr_inst.set_language("ja")
        self.assertIn("5", tr_inst.t("active_tasks", count=5))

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
                self.assertNotIn(tok, src, f"Forbidden web module ({tok}) in {py_file}")

    def test_filename_sanitizer_and_timestamps(self) -> None:
        self.assertEqual(sanitize_filename("https://cdn.example.com/media/clip.mp4?token=abc"), "clip.mp4")
        self.assertEqual(sanitize_filename('in:va*li/d?"na<me>|'), "invalidname")
        self.assertEqual(sanitize_filename("%(title)s"), "%(title)s")
        self.assertEqual(sanitize_filename("CON"), "_CON")
        self.assertEqual(sanitize_filename("   ", default="fallback"), "fallback")

        self.assertEqual(validate_timestamp("00:01:45"), "00:01:45")
        self.assertEqual(validate_timestamp("02:15"), "02:15")
        self.assertIsNone(validate_timestamp("   "))
        with self.assertRaises(ValueError):
            validate_timestamp("invalid_time")

        self.assertEqual(format_duration(125), "02:05")
        self.assertEqual(format_duration(3661), "01:01:01")
        self.assertIn("MB", format_bytes(5 * 1024 * 1024))

    def test_sequence_template_and_expansion(self) -> None:
        url1 = "https://cdn24.archive99.org/series/quantum-lectures-s04e02.mp4"
        tmpl1, g1, i1, name1 = parse_sequence_template(url1)
        self.assertEqual((g1, i1), (4, 2))
        self.assertEqual(name1, "Quantum Lectures")
        assert tmpl1 is not None
        self.assertIn("cdn24.archive99.org", tmpl1)
        expanded1 = expand_url_sequence(tmpl1, 4, 2, 4, 4)
        self.assertEqual(len(expanded1), 3)
        self.assertTrue(expanded1[-1][0].endswith("s04e04.mp4"))

        url2 = "https://medya7.ornek.com/belgesel/anadolu-1-sezon-3-bolum"
        tmpl2, g2, i2, name2 = parse_sequence_template(url2)
        self.assertEqual((g2, i2, name2), (1, 3, "Anadolu"))
        assert tmpl2 is not None
        self.assertIn("{sezon}", tmpl2)
        self.assertIn("{bolum}", tmpl2)

        url3 = "https://files.example.org/audio/track-[01-03].mp3"
        tmpl3, g3, i3, _ = parse_sequence_template(url3)
        self.assertEqual((g3, i3), (1, 1))
        assert tmpl3 is not None
        expanded3 = expand_url_sequence(tmpl3, 1, 1, 1, 3)
        self.assertEqual(expanded3[2][0], "https://files.example.org/audio/track-03.mp3")

        # Complex multi-segment URL with slug ID and suffixed item token
        url4 = "https://archive.example.org/series/open-physics-6/sezon-1/bolum-4-hd15/"
        tmpl4, g4, i4, name4 = parse_sequence_template(url4)
        self.assertEqual((g4, i4), (1, 4))
        self.assertEqual(name4, "Open Physics")
        assert tmpl4 is not None
        self.assertIn("open-physics-6", tmpl4)
        self.assertEqual(
            format_sequence_url(tmpl4, 2, 3),
            "https://archive.example.org/series/open-physics-6/sezon-2/bolum-3-hd15/",
        )
        self.assertEqual(
            format_sequence_url(tmpl4, 4, 1),
            "https://archive.example.org/series/open-physics-6/sezon-4/bolum-1-hd15/",
        )

    def test_smart_multi_group_sequence_auto_advance(self) -> None:
        import time

        available = {
            "https://archive.example.org/s/2/e/3",
            "https://archive.example.org/s/2/e/4",
            "https://archive.example.org/s/3/e/1",
            "https://archive.example.org/s/3/e/2",
            "https://archive.example.org/s/3/e/3",
            "https://archive.example.org/s/4/e/1",
            "https://archive.example.org/s/4/e/2",
        }
        completed_urls: list[str] = []

        with tempfile.TemporaryDirectory() as tmp:
            cfg = ConfigManager(data_dir=Path(tmp))
            mgr = DownloadManager(config=cfg)

            def fake_fetcher(task: DownloadTask) -> None:
                if task.url in available:
                    task.status = "completed"
                    completed_urls.append(task.url)
                else:
                    task.status = "error"

            mgr.enqueue_smart_sequence(
                template_url="https://archive.example.org/s/{sezon}/e/{bolum}",
                collection_name="OpenSeries",
                group_start=2,
                item_start=3,
                group_end=4,
                item_end=1,
                max_consecutive_misses=2,
                fetcher_override=fake_fetcher,
            )

            deadline = time.time() + 5.0
            while time.time() < deadline:
                if "https://archive.example.org/s/4/e/1" in completed_urls:
                    time.sleep(0.05)
                    break
                time.sleep(0.02)

            self.assertEqual(
                completed_urls,
                [
                    "https://archive.example.org/s/2/e/3",
                    "https://archive.example.org/s/2/e/4",
                    "https://archive.example.org/s/3/e/1",
                    "https://archive.example.org/s/3/e/2",
                    "https://archive.example.org/s/3/e/3",
                    "https://archive.example.org/s/4/e/1",
                ],
            )

    def test_generic_html5_hls_and_iframe_discovery(self) -> None:
        sample_html = """
        <html>
          <head>
            <meta property="og:video" content="https://cdn.example.org/fallback.mp4" />
          </head>
          <body>
            <script>
              var playerCfg = {"file": "\\/streams\\/lecture01\\/master.m3u8?token=xyz"};
            </script>
            <video><source src="/media/local_720p.mp4" type="video/mp4"></video>
            <iframe src="https://googletagmanager.com/ns.html"></iframe>
            <iframe data-src="/embed/player-frame.html"></iframe>
          </body>
        </html>
        """
        streams = _extract_streams_from_html("https://portal.example.org/watch/10", sample_html)
        self.assertIn("https://portal.example.org/streams/lecture01/master.m3u8?token=xyz", streams)
        self.assertIn("https://portal.example.org/media/local_720p.mp4", streams)
        self.assertIn("https://cdn.example.org/fallback.mp4", streams)

        iframes = _extract_embed_iframes("https://portal.example.org/watch/10", sample_html)
        self.assertEqual(iframes, ["https://portal.example.org/embed/player-frame.html"])

    def test_portable_config_history_and_csv_export(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = ConfigManager(data_dir=Path(tmp))
            cfg.save_settings({
                "language": "de",
                "theme": "light",
                "organize_subfolders": False,
                "max_concurrent_downloads": 3,
                "sponsorblock": True,
            })

            reloaded = ConfigManager(data_dir=Path(tmp))
            self.assertEqual(reloaded.get("language"), "de")
            self.assertEqual(reloaded.get("theme"), "light")
            self.assertFalse(reloaded.get("organize_subfolders"))
            self.assertTrue(reloaded.get("sponsorblock"))

            reloaded.append_history("Sample Media", "https://example.org/a.mp4", "C:/a.mp4", "MP4")
            csv_file = Path(tmp) / "exported.csv"
            exported_count = reloaded.export_history_csv(str(csv_file))
            self.assertEqual(exported_count, 1)
            self.assertTrue(csv_file.is_file())
            self.assertIn("Sample Media", csv_file.read_text(encoding="utf-8-sig"))

            reloaded.clear_history()
            self.assertEqual(reloaded.load_history(), [])

    def test_offline_ffmpeg_studio_presets_and_trim(self) -> None:
        ffmpeg_exe = resolve_ffmpeg_path()
        self.assertIsNotNone(ffmpeg_exe, "FFmpeg binary not found")
        assert ffmpeg_exe is not None
        self.assertEqual(get_ffmpeg_diagnostics()["available"], "Evet")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            sample_mp4 = tmp_dir / "synthetic_input.mp4"

            gen_cmd = [
                ffmpeg_exe,
                "-y",
                "-hide_banner",
                "-f", "lavfi", "-i", "testsrc=duration=1.8:size=320x240:rate=15",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1.8",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-shortest",
                str(sample_mp4),
            ]
            subprocess.run(gen_cmd, check=True, capture_output=True)
            self.assertTrue(sample_mp4.is_file() and sample_mp4.stat().st_size > 1000)

            converter = LocalMediaConverter()
            out_dir = str(tmp_dir / "studio_out")

            # 1. Loudness Normalized MP3
            norm_mp3 = Path(
                converter.convert_file(
                    input_path=str(sample_mp4),
                    output_dir=out_dir,
                    preset_label="Audio Loudness Normalize (EBU R128 MP3)",
                )
            )
            self.assertTrue(norm_mp3.is_file() and norm_mp3.stat().st_size > 1000)

            # 2. Video Compression with Timestamp Trimming
            comp_mp4 = Path(
                converter.convert_file(
                    input_path=str(sample_mp4),
                    output_dir=out_dir,
                    preset_label="Video Compress - Balanced (CRF 25)",
                    trim_start="00:00:00",
                    trim_end="00:00:01",
                )
            )
            self.assertTrue(comp_mp4.is_file() and comp_mp4.stat().st_size > 1000)

            # 3. Mute Video
            muted_mp4 = Path(
                converter.convert_file(
                    input_path=str(sample_mp4),
                    output_dir=out_dir,
                    preset_label="Mute Video (Remove Audio Track)",
                )
            )
            self.assertTrue(muted_mp4.is_file() and muted_mp4.stat().st_size > 500)

            # 4. Animated GIF
            gif_out = Path(
                converter.convert_file(
                    input_path=str(sample_mp4),
                    output_dir=out_dir,
                    preset_label="Animated GIF (12 fps, 480px)",
                    trim_start="00:00:00",
                    trim_end="00:00:01",
                )
            )
            self.assertTrue(gif_out.is_file() and gif_out.suffix.lower() == ".gif")

            # 5. Internal DownloadManager audio transcoder
            cfg = ConfigManager(data_dir=tmp_dir / "cfg")
            mgr = DownloadManager(config=cfg)
            raw_copy = tmp_dir / "raw_audio_source.mp4"
            raw_copy.write_bytes(sample_mp4.read_bytes())
            audio_task = DownloadTask(
                url="https://example.org/test",
                mode="audio",
                audio_codec="mp3",
                audio_bitrate="320",
            )
            transcoded = mgr._transcode_audio_with_ffmpeg(
                task=audio_task,
                ffmpeg_exe=ffmpeg_exe,
                raw_file=raw_copy,
                target_dir=tmp_dir / "audio_dl",
                meta_title="Unit Test Audio",
                meta_artist="Wumpus",
            )
            self.assertTrue(transcoded.is_file() and transcoded.stat().st_size > 500)

    def test_headless_qt_ui_all_languages_and_themes(self) -> None:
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
                timeout=35,
            )
            self.assertEqual(proc.returncode, 0, f"Self-test failed: {proc.stderr}\n{proc.stdout}")
            self.assertTrue(report.is_file())
            data = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(data["author"], "Wumpus")
            self.assertEqual(data["version"], "8.1.0")
            self.assertEqual(len(data["languages_verified"]), 9)


if __name__ == "__main__":
    unittest.main()
