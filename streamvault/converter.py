"""
Native offline media format converter powered by bundled FFmpeg.
Supports converting local video and audio files without internet connectivity.
"""

import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Callable, Optional

from streamvault.ffmpeg_manager import get_subprocess_creationflags, resolve_ffmpeg_path

DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
TIME_RE = re.compile(r"time=\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def _hms_to_seconds(hours: str, minutes: str, seconds: str) -> float:
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


SUPPORTED_CONVERSIONS = {
    "MP3 (320 kbps)": ("mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "320k"]),
    "MP3 (192 kbps)": ("mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "192k"]),
    "MP3 (128 kbps)": ("mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "128k"]),
    "M4A / AAC (256 kbps)": ("m4a", ["-vn", "-c:a", "aac", "-b:a", "256k"]),
    "FLAC (Kayipsiz Ses)": ("flac", ["-vn", "-c:a", "flac"]),
    "WAV (PCM 16-bit)": ("wav", ["-vn", "-c:a", "pcm_s16le"]),
    "OPUS (160 kbps)": ("opus", ["-vn", "-c:a", "libopus", "-b:a", "160k"]),
    "MP4 (H.264 + AAC Uyumlu)": ("mp4", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]),
    "MP4 (Hizli Kopya / Remux)": ("mp4", ["-c", "copy", "-movflags", "+faststart"]),
    "MKV (Hizli Kopya / Remux)": ("mkv", ["-c", "copy"]),
}


class LocalMediaConverter:
    """Thread-safe FFmpeg local file converter with live progress and instant cancellation."""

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
        on_progress: Optional[Callable[[float, str], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        Convert input_path using the given preset_label and write into output_dir.
        Returns the full path of the converted file on success, or raises RuntimeError.
        """
        self._cancelled = False
        ffmpeg_exe = resolve_ffmpeg_path()
        if not ffmpeg_exe:
            raise RuntimeError("Yerlesik FFmpeg motoru bulunamadi.")

        src = Path(input_path)
        if not src.is_file():
            raise RuntimeError(f"Kaynak dosya bulunamadi: {input_path}")

        if preset_label not in SUPPORTED_CONVERSIONS:
            raise RuntimeError(f"Desteklenmeyen donusturme profili: {preset_label}")

        ext, codec_args = SUPPORTED_CONVERSIONS[preset_label]
        out_folder = Path(output_dir)
        out_folder.mkdir(parents=True, exist_ok=True)

        dest = out_folder / f"{src.stem}.{ext}"
        if dest.resolve() == src.resolve():
            dest = out_folder / f"{src.stem}_converted.{ext}"
        elif dest.exists():
            counter = 1
            while (out_folder / f"{src.stem}_{counter}.{ext}").exists():
                counter += 1
            dest = out_folder / f"{src.stem}_{counter}.{ext}"

        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-i",
            str(src),
            *codec_args,
            str(dest),
        ]

        if on_log:
            on_log(f"[DONUSTURUCU] Baslatildi: {src.name} -> {dest.name}")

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

        tail_lines: list[str] = []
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
                        on_progress(ratio, f"Donusturuluyor: %{ratio * 100:.1f}")
                    else:
                        on_progress(0.5, f"Donusturuluyor: {current_sec:.1f} sn")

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
            if dest.exists():
                try:
                    dest.unlink()
                except OSError:
                    pass
            raise InterruptedError("Donusturme islemi kullanici tarafindan iptal edildi.")

        if ret != 0 or not dest.is_file() or dest.stat().st_size == 0:
            err_detail = tail_lines[-1] if tail_lines else f"FFmpeg cikis kodu: {ret}"
            raise RuntimeError(f"Donusturme basarisiz oldu: {err_detail}")

        if on_progress:
            on_progress(1.0, "Donusturme tamamlandi.")
        if on_log:
            size_mb = dest.stat().st_size / (1024 * 1024)
            on_log(f"[TAMAMLANDI] Cikti hazir: {dest} ({size_mb:.2f} MB)")

        return str(dest)
