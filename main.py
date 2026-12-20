"""
StreamVault - Primary Application Entry Point.
Copyright (c) 2026 Wumpus
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path


def _ensure_safe_std_streams() -> None:
    """
    In PyInstaller --windowed (--noconsole) builds on Windows, sys.stdout and sys.stderr
    are None. Guard against NoneType stream crashes.
    """
    if sys.stdout is None:
        sys.stdout = io.StringIO()
    else:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    if sys.stderr is None:
        sys.stderr = io.StringIO()
    else:
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _run_self_test(report_file: str = "") -> int:
    """Automated headless UI, 9-language localization, theme, and engine verification."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import yt_dlp
    from PySide6.QtWidgets import QApplication

    from streamvault import APP_AUTHOR, APP_NAME, APP_VERSION
    from streamvault.config import ConfigManager
    from streamvault.ffmpeg_manager import get_ffmpeg_diagnostics
    from streamvault.i18n import SUPPORTED_LANGUAGES
    from streamvault.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    cfg = ConfigManager()
    win = MainWindow(config=cfg)

    for page_idx in range(win.pages.count()):
        win._switch_page(page_idx)

    for lang_code in SUPPORTED_LANGUAGES:
        win.apply_language(lang_code)

    win.apply_theme("light")
    win.apply_theme("dark")
    win.apply_language("tr")

    ff = get_ffmpeg_diagnostics()
    payload = {
        "app": APP_NAME,
        "version": APP_VERSION,
        "author": APP_AUTHOR,
        "pages": win.pages.count(),
        "languages_verified": list(SUPPORTED_LANGUAGES.keys()),
        "portable_storage": cfg.is_portable_storage(),
        "ytdlp_version": getattr(yt_dlp.version, "__version__", ""),
        "ffmpeg_available": ff["available"],
        "ffmpeg_path": ff["path"],
        "ffmpeg_version": ff["version"],
        "status": "OK" if ff["available"] == "Evet" and win.pages.count() == 5 else "FAIL",
    }
    win.close()
    app.quit()

    serialized = json.dumps(payload, ensure_ascii=False, indent=2)
    if report_file:
        Path(report_file).write_text(serialized, encoding="utf-8")
    print(serialized)
    return 0 if payload["status"] == "OK" else 1


def main() -> int:
    _ensure_safe_std_streams()

    if "--version" in sys.argv:
        from streamvault import APP_AUTHOR, APP_NAME, APP_VERSION
        print(f"{APP_NAME} v{APP_VERSION} ({APP_AUTHOR})")
        return 0

    if "--self-test" in sys.argv:
        out_path = ""
        if "--self-test-out" in sys.argv:
            idx = sys.argv.index("--self-test-out")
            if idx + 1 < len(sys.argv):
                out_path = sys.argv[idx + 1]
        return _run_self_test(out_path)

    if "--cli" in sys.argv or "--diag" in sys.argv:
        from streamvault.cli import run_cli
        return run_cli(sys.argv[1:])

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from streamvault import APP_NAME, APP_VERSION
    from streamvault.ui.main_window import MainWindow

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
