"""
Portable standalone Windows executable builder for StreamVault.
Bundles native Qt6 widgets, yt-dlp, certifi SSL certificates, custom vector .ico,
and a static FFmpeg binary into a single zero-dependency StreamVault.exe.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def generate_icon(icon_path: Path) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    from streamvault.ui.icons import export_app_ico

    app = QGuiApplication.instance() or QGuiApplication([])
    export_app_ico(icon_path)
    assert app is not None


def stage_ffmpeg_binary(stage_dir: Path) -> Path:
    import imageio_ffmpeg

    src_ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
    if not src_ffmpeg.is_file():
        raise RuntimeError(f"FFmpeg binary bulunamadi: {src_ffmpeg}")

    stage_dir.mkdir(parents=True, exist_ok=True)
    staged = stage_dir / ("ffmpeg.exe" if sys.platform == "win32" else "ffmpeg")
    shutil.copy2(src_ffmpeg, staged)
    return staged


def build() -> None:
    root = Path(__file__).resolve().parent
    build_dir = root / "build"
    dist_dir = root / "dist"
    stage_dir = build_dir / "stage_bin"
    icon_file = build_dir / "assets" / "streamvault.ico"

    print("[1/4] Uygulama ikonu uretiliyor...")
    generate_icon(icon_file)

    print("[2/4] Yerlesik FFmpeg ve imza cozucu motorlar hazirlaniyor...")
    staged_ffmpeg = stage_ffmpeg_binary(stage_dir)
    qjs_src = root / "vendor" / ("qjs.exe" if sys.platform == "win32" else "qjs")
    staged_qjs = None
    if qjs_src.is_file():
        staged_qjs = stage_dir / qjs_src.name
        shutil.copy2(qjs_src, staged_qjs)

    sep = ";" if sys.platform == "win32" else ":"
    excluded_modules = [
        "tkinter",
        "matplotlib",
        "numpy",
        "scipy",
        "cv2",
        "reportlab",
        "PIL",
        "imageio_ffmpeg",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtNetwork",
        "PySide6.QtOpenGL",
        "PySide6.QtPdf",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtXml",
        "PySide6.QtDBus",
        "PySide6.QtDesigner",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "StreamVault",
        "--icon",
        str(icon_file),
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(build_dir / "pyinstaller_work"),
        "--specpath",
        str(build_dir),
        "--add-binary",
        f"{staged_ffmpeg}{sep}bin",
        "--collect-data",
        "certifi",
        "--collect-all",
        "yt_dlp_ejs",
    ]

    if staged_qjs and staged_qjs.is_file():
        cmd.extend(["--add-binary", f"{staged_qjs}{sep}bin"])

    for mod in excluded_modules:
        cmd.extend(["--exclude-module", mod])

    cmd.append(str(root / "main.py"))

    print("[3/4] PyInstaller ile tek dosya tasinabilir StreamVault.exe derleniyor...")
    subprocess.run(cmd, cwd=str(root), check=True)

    exe_path = dist_dir / ("StreamVault.exe" if sys.platform == "win32" else "StreamVault")
    if not exe_path.is_file():
        raise RuntimeError("Derleme tamamlandi ancak StreamVault.exe bulunamadi.")

    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"[4/4] Derleme basarili: {exe_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    build()
