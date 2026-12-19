"""
Clean command-line interface for StreamVault (optional --cli mode).
Contains zero emojis and supports direct argument-driven or interactive usage.
"""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path
from typing import List

from streamvault import APP_NAME, APP_VERSION
from streamvault.config import ConfigManager
from streamvault.converter import LocalMediaConverter
from streamvault.core import DownloadManager, DownloadTask
from streamvault.ffmpeg_manager import get_ffmpeg_diagnostics


def run_cli(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description=f"{APP_NAME} v{APP_VERSION} - Tasinabilir Medya Indirme ve Donusturme Araci",
    )
    parser.add_argument("--cli", action="store_true", help="Komut satiri modunda calistir")
    parser.add_argument("--url", type=str, default="", help="Indirilecek medya baglantisi")
    parser.add_argument("--audio", action="store_true", help="Sadece ses olarak indir")
    parser.add_argument("--codec", type=str, default="mp3", choices=["mp3", "flac", "wav", "m4a", "opus"])
    parser.add_argument("--bitrate", type=str, default="192", choices=["128", "192", "256", "320"])
    parser.add_argument("--quality", type=str, default="best", help="Video kalitesi (best, 1080, 720, 480)")
    parser.add_argument("--container", type=str, default="mp4", choices=["mp4", "mkv", "webm"])
    parser.add_argument("--output", type=str, default="", help="Cikti klasoru")
    parser.add_argument("--convert", type=str, default="", help="Yerel medya dosyasini donustur")
    parser.add_argument("--preset", type=str, default="MP3 (192 kbps)", help="Yerel donusum profili")
    parser.add_argument("--diag", action="store_true", help="Sistem ve motor tanilama bilgisini yazdir")

    args = parser.parse_args(argv)
    cfg = ConfigManager()

    if args.diag:
        ff = get_ffmpeg_diagnostics()
        print(f"{APP_NAME} v{APP_VERSION}")
        print(f"Veri Dizini     : {cfg.data_dir}")
        print(f"Indirme Dizini  : {cfg.get('download_dir')}")
        print(f"FFmpeg Durumu   : {ff['available']} ({ff['version']})")
        print(f"FFmpeg Yolu     : {ff['path']}")
        return 0

    if args.convert:
        conv = LocalMediaConverter()
        out_dir = args.output or cfg.get("download_dir")
        try:
            result = conv.convert_file(
                input_path=args.convert,
                output_dir=out_dir,
                preset_label=args.preset,
                on_log=print,
            )
            print(f"[BASARILI] Cikti dosyasi: {result}")
            return 0
        except Exception as exc:
            print(f"[HATA] {exc}", file=sys.stderr)
            return 1

    target_url = args.url.strip()
    if not target_url:
        print(f"=== {APP_NAME} v{APP_VERSION} Komut Satiri Modu ===")
        target_url = input("Medya Baglantisi (URL): ").strip()
        if not target_url:
            print("Baglanti girilmedi, cikiliyor.")
            return 0

    done_event = threading.Event()
    final_task_holder: List[DownloadTask] = []

    def on_update(task: DownloadTask) -> None:
        if task.status in ("Tamamlandi", "Hata", "Iptal Edildi"):
            final_task_holder.append(task)
            done_event.set()

    mgr = DownloadManager(config=cfg, on_task_updated=on_update, on_log=print)
    task = DownloadTask(
        url=target_url,
        mode="audio" if args.audio else "video",
        quality=args.quality,
        container=args.container,
        audio_codec=args.codec,
        audio_bitrate=args.bitrate,
        output_dir=args.output or cfg.get("download_dir"),
    )
    mgr.enqueue(task)
    done_event.wait()

    if final_task_holder and final_task_holder[-1].status == "Tamamlandi":
        print(f"[BASARILI] Kaydedildi: {final_task_holder[-1].output_path}")
        return 0

    err = final_task_holder[-1].error_message if final_task_holder else "Bilinmeyen hata"
    print(f"[HATA] Indirme tamamlanamadi: {err}", file=sys.stderr)
    return 1
