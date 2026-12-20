"""
Native offline media engineering & format conversion studio powered by bundled FFmpeg.
Supports format transcoding, video size compression, EBU R128 loudness normalization,
lossless stream remuxing, audio track muting, animated GIF generation, and precision trimming.
Copyright (c) 2026 Wumpus
"""

from __future__ import annotations

import re
import subprocess
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from streamvault.ffmpeg_manager import get_subprocess_creationflags, resolve_ffmpeg_path

DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
TIME_RE = re.compile(r"time=\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def _hms_to_seconds(hours: str, minutes: str, seconds: str) -> float:
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


SUPPORTED_CONVERSIONS: Dict[str, Tuple[str, List[str]]] = {
    "MP3 (320 kbps)": ("mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "320k"]),
    "MP3 (192 kbps)": ("mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "192k"]),
    "MP3 (128 kbps)": ("mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "128k"]),
    "M4A / AAC (256 kbps)": ("m4a", ["-vn", "-c:a", "aac", "-b:a", "256k"]),
    "FLAC (Lossless Audio)": ("flac", ["-vn", "-c:a", "flac"]),
    "WAV (PCM 16-bit)": ("wav", ["-vn", "-c:a", "pcm_s16le"]),
    "OPUS (160 kbps)": ("opus", ["-vn", "-c:a", "libopus", "-b:a", "160k"]),
    "MP4 (H.264 + AAC Universal)": (
        "mp4",
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"],
    ),
    "MP4 (Fast Copy / Remux)": ("mp4", ["-c", "copy", "-movflags", "+faststart"]),
    "MKV (Fast Copy / Remux)": ("mkv", ["-c", "copy"]),
    "Video Compress - Balanced (CRF 25)": (
        "mp4",
        ["-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"],
    ),
    "Video Compress - Compact 720p (CRF 28)": (
        "mp4",
        [
            "-vf", "scale='min(1280,iw)':-2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        ],
    ),
    "Audio Loudness Normalize (EBU R128 MP3)": (
        "mp3",
        ["-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "libmp3lame", "-b:a", "256k"],
    ),
    "Video Loudness Normalize (EBU R128 MP4)": (
        "mp4",
        ["-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"],
    ),
    "Mute Video (Remove Audio Track)": (
        "mp4",
        ["-c:v", "copy", "-an", "-movflags", "+faststart"],
    ),
    "Animated GIF (12 fps, 480px)": (
        "gif",
        ["-vf", "fps=12,scale=480:-1:flags=lanczos", "-loop", "0"],
    ),
}


class LocalMediaConverter:
    """Thread-safe FFmpeg local media processor with live progress, trimming, and instant cancel."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active_proc: Optional[subprocess.Popen] = None
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True
        with self._lock:
            proc = self._active_proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass

    def convert_file(
        self,
        input_path: str,
        output_dir: str,
        preset_label: str,
        trim_start: str = "",
        trim_end: str = "",
        on_progress: Optional[Callable[[float, str], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        Process input_path using preset_label (and optional trim range) into output_dir.
        Returns the full path of the generated file on success.
        """
        self._cancelled = False
        ffmpeg_exe = resolve_ffmpeg_path()
        if not ffmpeg_exe:
            raise RuntimeError("Bundled FFmpeg engine not found.")

        src = Path(input_path)
        if not src.is_file():
            raise RuntimeError(f"Source file not found: {input_path}")

        if preset_label not in SUPPORTED_CONVERSIONS:
            raise RuntimeError(f"Unsupported studio preset: {preset_label}")

        ext, codec_args = SUPPORTED_CONVERSIONS[preset_label]
        out_folder = Path(output_dir)
        out_folder.mkdir(parents=True, exist_ok=True)

        suffix_tag = ""
        if "Compress" in preset_label:
            suffix_tag = "_compressed"
        elif "Normalize" in preset_label:
            suffix_tag = "_normalized"
        elif "Mute" in preset_label:
            suffix_tag = "_muted"
        elif trim_start or trim_end:
            suffix_tag = "_clip"

        base_stem = f"{src.stem}{suffix_tag}"
        dest = out_folder / f"{base_stem}.{ext}"
        if dest.resolve() == src.resolve():
            dest = out_folder / f"{base_stem}_processed.{ext}"
        elif dest.exists():
            counter = 1
            while (out_folder / f"{base_stem}_{counter}.{ext}").exists():
                counter += 1
            dest = out_folder / f"{base_stem}_{counter}.{ext}"

        cmd: List[str] = [ffmpeg_exe, "-y", "-hide_banner"]
        if trim_start.strip():
            cmd.extend(["-ss", trim_start.strip()])
        if trim_end.strip():
            cmd.extend(["-to", trim_end.strip()])
        cmd.extend(["-i", str(src), *codec_args, str(dest)])

        if on_log:
            on_log(f"[FFMPEG-STUDIO] {src.name} -> {dest.name} ({preset_label})")

        total_duration = 0.0
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=get_subprocess_creationflags(),
        )
        with self._lock:
            self._active_proc = proc

        tail_lines: List[str] = []
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if self._cancelled:
                    proc.terminate()
                    break

                clean = line.strip()
                if not clean:
                    continue
                tail_lines.append(clean)
                if len(tail_lines) > 25:
                    tail_lines.pop(0)

                if total_duration <= 0:
                    m_dur = DURATION_RE.search(clean)
                    if m_dur:
                        total_duration = _hms_to_seconds(*m_dur.groups())

                m_time = TIME_RE.search(clean)
                if m_time and on_progress:
                    current_sec = _hms_to_seconds(*m_time.groups())
                    if total_duration > 0:
                        ratio = min(0.99, max(0.0, current_sec / total_duration))
                        on_progress(ratio, f"%{ratio * 100:.1f}")
                    else:
                        on_progress(0.5, f"{current_sec:.1f}s")

            ret = proc.wait(timeout=15)
        finally:
            if proc.stdout is not None:
                try:
                    proc.stdout.close()
                except Exception:
                    pass
            with self._lock:
                self._active_proc = None

        if self._cancelled:
            dest.unlink(missing_ok=True)
            raise InterruptedError("Operation cancelled by user.")

        if ret != 0 or not dest.is_file() or dest.stat().st_size == 0:
            dest.unlink(missing_ok=True)
            err_detail = tail_lines[-1] if tail_lines else f"FFmpeg exit code: {ret}"
            raise RuntimeError(f"FFmpeg processing failed: {err_detail}")

        if on_progress:
            on_progress(1.0, "100%")
        if on_log:
            size_mb = dest.stat().st_size / (1024 * 1024)
            on_log(f"[FFMPEG-OK] {dest} ({size_mb:.2f} MB)")

        return str(dest)
