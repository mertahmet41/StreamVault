"""
Clean command-line interface for StreamVault (optional --cli mode).
Contains zero emojis and supports direct argument-driven or interactive usage.
Copyright (c) 2026 Wumpus
"""

from __future__ import annotations

import argparse
import sys
import threading
from typing import List

from streamvault import APP_AUTHOR, APP_NAME, APP_VERSION
from streamvault.config import ConfigManager
from streamvault.converter import LocalMediaConverter
from streamvault.core import DownloadManager, DownloadTask
from streamvault.ffmpeg_manager import get_ffmpeg_diagnostics


def run_cli(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(
        prog=APP_NAME,
        description=f"{APP_NAME} v{APP_VERSION} by {APP_AUTHOR} - Portable Media Downloader & Studio Toolbox",
    )
    parser.add_argument("--cli", action="store_true", help="Run in command-line mode")
    parser.add_argument("--url", type=str, default="", help="Source media URL")
    parser.add_argument("--audio", action="store_true", help="Extract audio only")
    parser.add_argument("--codec", type=str, default="mp3", choices=["mp3", "flac", "wav", "m4a", "opus"])
    parser.add_argument("--bitrate", type=str, default="192", choices=["128", "192", "256", "320"])
    parser.add_argument("--quality", type=str, default="best", help="Video quality (best, 2160, 1440, 1080, 720, 480)")
    parser.add_argument("--container", type=str, default="mp4", choices=["mp4", "mkv", "webm"])
    parser.add_argument("--sponsorblock", action="store_true", help="Remove sponsor segments via SponsorBlock")
    parser.add_argument("--output", type=str, default="", help="Target output directory")
    parser.add_argument("--convert", type=str, default="", help="Process or convert a local media file")
    parser.add_argument("--preset", type=str, default="MP3 (192 kbps)", help="Local FFmpeg studio preset")
    parser.add_argument("--trim-start", type=str, default="", help="Optional start timestamp (HH:MM:SS)")
    parser.add_argument("--trim-end", type=str, default="", help="Optional end timestamp (HH:MM:SS)")
    parser.add_argument("--diag", action="store_true", help="Print system and bundled engine diagnostics")

    args = parser.parse_args(argv)
    cfg = ConfigManager()

    if args.diag:
        ff = get_ffmpeg_diagnostics()
        print(f"{APP_NAME} v{APP_VERSION} (Author: {APP_AUTHOR})")
        print(f"Data Dir        : {cfg.data_dir}")
        print(f"Download Dir    : {cfg.get('download_dir')}")
        print(f"FFmpeg Available: {ff['available']} ({ff['version']})")
        print(f"FFmpeg Path     : {ff['path']}")
        return 0

    if args.convert:
        conv = LocalMediaConverter()
        out_dir = args.output or cfg.get("download_dir")
        try:
            result = conv.convert_file(
                input_path=args.convert,
                output_dir=out_dir,
                preset_label=args.preset,
                trim_start=args.trim_start,
                trim_end=args.trim_end,
                on_log=print,
            )
            print(f"[OK] Output file: {result}")
            return 0
        except Exception as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1

    target_url = args.url.strip()
    if not target_url:
        print(f"=== {APP_NAME} v{APP_VERSION} CLI ({APP_AUTHOR}) ===")
        target_url = input("Media URL: ").strip()
        if not target_url:
            print("No URL provided, exiting.")
            return 0

    done_event = threading.Event()
    final_task_holder: List[DownloadTask] = []

    def on_update(task: DownloadTask) -> None:
        if task.status in ("completed", "error", "cancelled"):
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
        sponsorblock=args.sponsorblock,
        clip_start=args.trim_start,
        clip_end=args.trim_end,
        output_dir=args.output or cfg.get("download_dir"),
    )
    mgr.enqueue(task)
    done_event.wait()

    if final_task_holder and final_task_holder[-1].status == "completed":
        print(f"[OK] Saved: {final_task_holder[-1].output_path}")
        return 0

    err = final_task_holder[-1].error_message if final_task_holder else "Unknown error"
    print(f"[ERROR] Download failed: {err}", file=sys.stderr)
    return 1
