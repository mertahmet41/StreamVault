"""
FFmpeg binary discovery and diagnostic helpers for portable execution.
Ensures bundled FFmpeg works out-of-the-box without requiring system PATH setup.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, Optional

from streamvault.config import get_app_base_dir


def get_subprocess_creationflags() -> int:
    """Prevent flashing console windows when spawning FFmpeg from a GUI executable on Windows."""
    if sys.platform == "win32":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return 0


def resolve_ffmpeg_path() -> Optional[str]:
    """
    Locate FFmpeg binary in priority order:
    1. External portable override: <app_dir>/bin/ffmpeg.exe or <app_dir>/ffmpeg.exe
    2. PyInstaller bundle directory: <sys._MEIPASS>/bin/ffmpeg.exe
    3. Bundled imageio-ffmpeg package binary
    4. System PATH fallback
    """
    exe_name = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
    base_dir = get_app_base_dir()

    candidates = [
        base_dir / "bin" / exe_name,
        base_dir / exe_name,
    ]

    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp = Path(meipass)
        candidates.extend([
            mp / "bin" / exe_name,
            mp / exe_name,
        ])

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    try:
        import imageio_ffmpeg
        pkg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        if pkg_exe and os.path.isfile(pkg_exe):
            return pkg_exe
    except Exception:
        pass

    which_exe = shutil.which("ffmpeg")
    if which_exe and os.path.isfile(which_exe):
        return which_exe

    return None


def resolve_ffprobe_path() -> Optional[str]:
    """Locate ffprobe if available next to ffmpeg or in system PATH."""
    exe_name = "ffprobe.exe" if sys.platform == "win32" else "ffprobe"
    ffmpeg_bin = resolve_ffmpeg_path()
    if ffmpeg_bin:
        sibling = Path(ffmpeg_bin).resolve().parent / exe_name
        if sibling.is_file():
            return str(sibling)

    which_probe = shutil.which("ffprobe")
    if which_probe and os.path.isfile(which_probe):
        return which_probe
    return None


def resolve_qjs_path() -> Optional[str]:
    """
    Locate lightweight QuickJS binary used by yt-dlp-ejs signature solver.
    Searches portable bin/, PyInstaller _MEIPASS/bin/, project vendor/, and PATH.
    """
    exe_name = "qjs.exe" if sys.platform == "win32" else "qjs"
    base_dir = get_app_base_dir()
    candidates = [
        base_dir / "bin" / exe_name,
        base_dir / "vendor" / exe_name,
        base_dir / exe_name,
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp = Path(meipass)
        candidates.extend([
            mp / "bin" / exe_name,
            mp / exe_name,
        ])

    for cand in candidates:
        if cand.is_file():
            return str(cand)

    which_qjs = shutil.which("qjs")
    if which_qjs and os.path.isfile(which_qjs):
        return which_qjs
    return None


def get_ffmpeg_diagnostics() -> Dict[str, str]:
    """Return FFmpeg path, availability status, and version string."""
    path = resolve_ffmpeg_path()
    if not path:
        return {
            "available": "Hayir",
            "path": "Bulunamadi",
            "version": "Yok",
        }

    version_line = "Bilinmiyor"
    try:
        proc = subprocess.run(
            [path, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            creationflags=get_subprocess_creationflags(),
        )
        if proc.stdout:
            first = proc.stdout.splitlines()[0].strip()
            if first:
                version_line = first
    except Exception as exc:
        version_line = f"Surum okunamadi ({exc})"

    return {
        "available": "Evet",
        "path": path,
        "version": version_line,
    }
