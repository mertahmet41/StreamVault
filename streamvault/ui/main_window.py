"""
Main Qt6 Desktop Application Window for StreamVault v8.0.
Features 9-language live localization, Dark/Light studio themes, SponsorBlock,
cover art embedding, drag-and-drop media/URL handling, post-queue automation,
CSV archive export, and an offline FFmpeg media engineering toolbox.
Copyright (c) 2026 Wumpus
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yt_dlp
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QClipboard, QColor, QDragEnterEvent, QDropEvent, QFont, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from streamvault import APP_AUTHOR, APP_NAME, APP_TITLE, APP_VERSION
from streamvault.config import ConfigManager
from streamvault.converter import SUPPORTED_CONVERSIONS, LocalMediaConverter
from streamvault.core import (
    DownloadManager,
    DownloadTask,
    MediaAnalysis,
    analyze_media_url,
    expand_url_sequence,
    parse_sequence_template,
    sanitize_filename,
    validate_timestamp,
)
from streamvault.ffmpeg_manager import get_ffmpeg_diagnostics
from streamvault.i18n import SUPPORTED_LANGUAGES, Translator
from streamvault.ui.icons import create_app_icon, make_vector_icon, render_brand_pixmap
from streamvault.ui.theme import get_theme_stylesheet

QUALITY_CODES = ["best", "2160", "1440", "1080", "720", "480", "360"]
QUALITY_I18N_KEYS = ["q_best", "q_2160", "q_1440", "q_1080", "q_720", "q_480", "q_360"]

TEMPLATE_CODES = ["title", "uploader_title", "date_title"]
TEMPLATE_I18N_KEYS = ["tmpl_title", "tmpl_uploader", "tmpl_date"]

POST_ACTION_CODES = ["none", "open_dir", "beep", "exit"]
POST_ACTION_I18N_KEYS = ["post_none", "post_open_dir", "post_beep", "post_exit"]

LOCAL_MEDIA_EXTS = {
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".flv", ".ts",
    ".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus",
}


def open_path_in_os(target_path: str, reveal_in_folder: bool = False) -> None:
    """Open file or reveal file in native OS file explorer."""
    p = Path(target_path)
    if not p.exists():
        return
    if sys.platform == "win32":
        if reveal_in_folder and p.is_file():
            subprocess.Popen(["explorer", f"/select,{str(p.resolve())}"])
        else:
            os.startfile(str(p.resolve()))
    elif sys.platform == "darwin":
        if reveal_in_folder and p.is_file():
            subprocess.Popen(["open", "-R", str(p.resolve())])
        else:
            subprocess.Popen(["open", str(p.resolve())])
    else:
        folder = str(p.resolve().parent if (reveal_in_folder and p.is_file()) else p.resolve())
        subprocess.Popen(["xdg-open", folder])


class MainWindow(QMainWindow):
    """StreamVault primary native studio window."""

    sig_task_updated = Signal(object)
    sig_log_message = Signal(str)
    sig_analysis_ready = Signal(object)
    sig_analysis_failed = Signal(str)
    sig_conv_progress = Signal(float, str)
    sig_conv_finished = Signal(str)
    sig_conv_failed = Signal(str)

    def __init__(self, config: Optional[ConfigManager] = None) -> None:
        super().__init__()
        self.config = config or ConfigManager()
        self.i18n = Translator(str(self.config.get("language", "tr")))
        self.converter = LocalMediaConverter()

        self._last_converted_file: str = ""
        self._last_clipboard_seen: str = ""
        self._sequence_preview_items: List[Tuple[str, int, int]] = []
        self._row_by_task_id: Dict[str, int] = {}
        self._had_active_downloads: bool = False
        self._updating_lang_combos: bool = False

        self.setWindowTitle(f"{APP_TITLE} v{APP_VERSION} - {APP_AUTHOR}")
        self.setWindowIcon(create_app_icon())
        self.resize(1160, 780)
        self.setMinimumSize(980, 680)
        self.setAcceptDrops(True)
        self.setStyleSheet(get_theme_stylesheet(str(self.config.get("theme", "dark"))))

        self.download_manager = DownloadManager(
            config=self.config,
            on_task_updated=lambda task: self.sig_task_updated.emit(task),
            on_log=lambda msg: self.sig_log_message.emit(msg),
        )

        self._connect_signals()
        self._build_layout()
        self.retranslate_ui()
        self.refresh_history_table()
        self.refresh_diagnostics()
        self._setup_clipboard_watcher()
        self.append_log(
            f"[SYSTEM] {APP_NAME} v{APP_VERSION} ({APP_AUTHOR}) ready. Data dir: {self.config.data_dir}"
        )

    def t(self, key: str, **kwargs: object) -> str:
        return self.i18n.t(key, **kwargs)

    def _connect_signals(self) -> None:
        self.sig_task_updated.connect(self._on_task_updated_ui)
        self.sig_log_message.connect(self.append_log)
        self.sig_analysis_ready.connect(self._on_analysis_ready_ui)
        self.sig_analysis_failed.connect(self._on_analysis_failed_ui)
        self.sig_conv_progress.connect(self._on_conv_progress_ui)
        self.sig_conv_finished.connect(self._on_conv_finished_ui)
        self.sig_conv_failed.connect(self._on_conv_failed_ui)

    # ------------------------------------------------------------------
    # Drag & Drop Support
    # ------------------------------------------------------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        mime = event.mimeData()
        if mime.hasUrls() or mime.hasText():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        mime = event.mimeData()
        if mime.hasUrls():
            for qurl in mime.urls():
                if qurl.isLocalFile():
                    local_p = Path(qurl.toLocalFile())
                    if local_p.suffix.lower() == ".txt" and local_p.is_file():
                        content = local_p.read_text(encoding="utf-8", errors="replace").strip()
                        if content:
                            cur = self.txt_batch_urls.toPlainText().strip()
                            self.txt_batch_urls.setPlainText(f"{cur}\n{content}".strip() if cur else content)
                            self.nav_buttons[1].click()
                            self.batch_tabs.setCurrentIndex(1)
                            return
                    elif local_p.suffix.lower() in LOCAL_MEDIA_EXTS and local_p.is_file():
                        self.input_local_file.setText(str(local_p))
                        self.nav_buttons[2].click()
                        return
                else:
                    url_str = qurl.toString().strip()
                    if url_str.startswith(("http://", "https://")):
                        self.input_single_url.setText(url_str)
                        self.nav_buttons[0].click()
                        return

        if mime.hasText():
            raw = mime.text().strip()
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip().startswith(("http://", "https://"))]
            if len(lines) > 1:
                cur = self.txt_batch_urls.toPlainText().strip()
                joined = "\n".join(lines)
                self.txt_batch_urls.setPlainText(f"{cur}\n{joined}".strip() if cur else joined)
                self.nav_buttons[1].click()
            elif len(lines) == 1:
                self.input_single_url.setText(lines[0])
                self.nav_buttons[0].click()

    def _setup_clipboard_watcher(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard:
            clipboard.dataChanged.connect(self._on_clipboard_changed)

    def _on_clipboard_changed(self) -> None:
        if not self.config.get("clipboard_monitor", False):
            return
        clipboard = QApplication.clipboard()
        if not clipboard:
            return
        text = (clipboard.text(QClipboard.Mode.Clipboard) or "").strip()
        if not text or text == self._last_clipboard_seen:
            return
        if text.startswith(("http://", "https://")) and "\n" not in text and len(text) < 500:
            self._last_clipboard_seen = text
            if not self.input_single_url.text().strip():
                self.input_single_url.setText(text)

    # ------------------------------------------------------------------
    # Live Language & Theme Switching
    # ------------------------------------------------------------------

    def apply_language(self, lang_code: str) -> None:
        if lang_code not in SUPPORTED_LANGUAGES:
            return
        self.i18n.set_language(lang_code)
        self.config.save_settings({"language": lang_code})

        self._updating_lang_combos = True
        try:
            lang_keys = list(SUPPORTED_LANGUAGES.keys())
            idx = lang_keys.index(lang_code)
            self.combo_sidebar_lang.setCurrentIndex(idx)
            self.combo_cfg_lang.setCurrentIndex(idx)
        finally:
            self._updating_lang_combos = False

        self.retranslate_ui()
        self.refresh_diagnostics()

    def apply_theme(self, theme_code: str) -> None:
        clean = "light" if theme_code == "light" else "dark"
        self.config.save_settings({"theme": clean})
        self.setStyleSheet(get_theme_stylesheet(clean))
        self._switch_page(self.pages.currentIndex())

    # ------------------------------------------------------------------
    # Layout Construction
    # ------------------------------------------------------------------

    def _build_layout(self) -> None:
        root = QWidget()
        root.setObjectName("RootContainer")
        self.setCentralWidget(root)

        outer_vbox = QVBoxLayout(root)
        outer_vbox.setContentsMargins(0, 0, 0, 0)
        outer_vbox.setSpacing(0)

        body_hbox = QHBoxLayout()
        body_hbox.setContentsMargins(0, 0, 0, 0)
        body_hbox.setSpacing(0)

        self.sidebar = self._build_sidebar()
        body_hbox.addWidget(self.sidebar)

        self.pages = QStackedWidget()
        self.page_single = self._build_single_download_page()
        self.page_batch = self._build_batch_sequence_page()
        self.page_audio = self._build_audio_converter_page()
        self.page_queue = self._build_queue_history_page()
        self.page_settings = self._build_settings_page()

        self.pages.addWidget(self.page_single)
        self.pages.addWidget(self.page_batch)
        self.pages.addWidget(self.page_audio)
        self.pages.addWidget(self.page_queue)
        self.pages.addWidget(self.page_settings)

        body_hbox.addWidget(self.pages, 1)
        outer_vbox.addLayout(body_hbox, 1)

        self.bottom_panel = self._build_bottom_panel()
        outer_vbox.addWidget(self.bottom_panel)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(240)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 18, 14, 16)
        layout.setSpacing(8)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo_lbl = QLabel()
        logo_lbl.setPixmap(render_brand_pixmap(38))
        logo_lbl.setFixedSize(38, 38)
        brand_row.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        lbl_title = QLabel("STREAMVAULT")
        lbl_title.setObjectName("BrandTitle")
        lbl_sub = QLabel(f"STUDIO v{APP_VERSION} | {APP_AUTHOR.upper()}")
        lbl_sub.setObjectName("BrandSubtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        brand_row.addLayout(title_col, 1)
        layout.addLayout(brand_row)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #1E293B; background-color: #1E293B; max-height: 1px; margin: 6px 0;")
        layout.addWidget(sep)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        self._nav_icons = ["download", "batch", "audio", "queue", "settings"]
        self.nav_buttons: List[QPushButton] = []
        for idx, icon_name in enumerate(self._nav_icons):
            btn = QPushButton("")
            btn.setProperty("navButton", True)
            btn.setCheckable(True)
            btn.setIcon(make_vector_icon(icon_name, "#94A3B8", 18))
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav_group.addButton(btn, idx)
            self.nav_buttons.append(btn)
            layout.addWidget(btn)

        self.nav_buttons[0].setChecked(True)
        self.nav_buttons[0].setIcon(make_vector_icon("download", "#0284C7", 18))
        self.nav_group.idClicked.connect(self._switch_page)

        layout.addStretch(1)

        # Quick Sidebar Language Switcher
        self.combo_sidebar_lang = QComboBox()
        for code, display in SUPPORTED_LANGUAGES.items():
            self.combo_sidebar_lang.addItem(f"{code.upper()} - {display}", code)
        cur_lang = str(self.config.get("language", "tr"))
        if cur_lang in SUPPORTED_LANGUAGES:
            self.combo_sidebar_lang.setCurrentIndex(list(SUPPORTED_LANGUAGES.keys()).index(cur_lang))
        self.combo_sidebar_lang.currentIndexChanged.connect(self._on_sidebar_lang_changed)
        layout.addWidget(self.combo_sidebar_lang)

        self.lbl_active_badge = QLabel("")
        self.lbl_active_badge.setObjectName("BadgePill")
        self.lbl_active_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_active_badge)

        self.btn_open_dl_sidebar = QPushButton("")
        self.btn_open_dl_sidebar.setIcon(make_vector_icon("folder", "#64748B", 17))
        self.btn_open_dl_sidebar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_dl_sidebar.clicked.connect(self.open_downloads_folder)
        layout.addWidget(self.btn_open_dl_sidebar)

        return sidebar

    def _on_sidebar_lang_changed(self, idx: int) -> None:
        if self._updating_lang_combos or idx < 0:
            return
        code = self.combo_sidebar_lang.itemData(idx)
        if code:
            self.apply_language(str(code))

    def _switch_page(self, index: int) -> None:
        is_light = self.config.get("theme") == "light"
        inactive_col = "#475569" if is_light else "#94A3B8"
        active_col = "#0284C7" if is_light else "#38BDF8"
        for idx, btn in enumerate(self.nav_buttons):
            col = active_col if idx == index else inactive_col
            btn.setIcon(make_vector_icon(self._nav_icons[idx], col, 18))
        self.pages.setCurrentIndex(index)
        if index == 3:
            self.refresh_history_table()
        elif index == 4:
            self.refresh_diagnostics()

    def _build_bottom_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("BottomStatusPanel")
        vbox = QVBoxLayout(panel)
        vbox.setContentsMargins(16, 10, 16, 10)
        vbox.setSpacing(8)

        bar_row = QHBoxLayout()
        bar_row.setSpacing(12)

        self.lbl_global_status = QLabel("")
        self.lbl_global_status.setProperty("muted", True)
        bar_row.addWidget(self.lbl_global_status, 1)

        self.global_progress = QProgressBar()
        self.global_progress.setFixedWidth(210)
        self.global_progress.setFixedHeight(16)
        self.global_progress.setRange(0, 100)
        self.global_progress.setValue(0)
        bar_row.addWidget(self.global_progress)

        self.btn_toggle_console = QPushButton("")
        self.btn_toggle_console.setIcon(make_vector_icon("terminal", "#64748B", 16))
        self.btn_toggle_console.setCheckable(True)
        self.btn_toggle_console.clicked.connect(lambda checked: self.console_container.setVisible(checked))
        bar_row.addWidget(self.btn_toggle_console)

        self.btn_stop_all_footer = QPushButton("")
        self.btn_stop_all_footer.setProperty("btnRole", "danger")
        self.btn_stop_all_footer.setIcon(make_vector_icon("stop", "#FFFFFF", 15))
        self.btn_stop_all_footer.clicked.connect(self.download_manager.cancel_all)
        bar_row.addWidget(self.btn_stop_all_footer)

        vbox.addLayout(bar_row)

        self.console_container = QWidget()
        console_layout = QVBoxLayout(self.console_container)
        console_layout.setContentsMargins(0, 4, 0, 0)
        console_layout.setSpacing(6)

        self.txt_console = QPlainTextEdit()
        self.txt_console.setReadOnly(True)
        self.txt_console.setFixedHeight(125)
        self.txt_console.setFont(QFont("Consolas", 10))
        console_layout.addWidget(self.txt_console)

        console_btns = QHBoxLayout()
        console_btns.addStretch(1)
        self.btn_copy_log = QPushButton("")
        self.btn_copy_log.clicked.connect(lambda: QApplication.clipboard().setText(self.txt_console.toPlainText()))
        self.btn_clear_log = QPushButton("")
        self.btn_clear_log.clicked.connect(self.txt_console.clear)
        console_btns.addWidget(self.btn_copy_log)
        console_btns.addWidget(self.btn_clear_log)
        console_layout.addLayout(console_btns)

        self.console_container.setVisible(False)
        vbox.addWidget(self.console_container)

        return panel

    # ------------------------------------------------------------------
    # Page 1: Single / Playlist Media Download & Analyzer
    # ------------------------------------------------------------------

    def _build_single_download_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 18, 24, 14)
        vbox.setSpacing(12)

        self.lbl_p1_title = QLabel("")
        self.lbl_p1_title.setProperty("sectionTitle", True)
        self.lbl_p1_desc = QLabel("")
        self.lbl_p1_desc.setProperty("sectionDesc", True)
        self.lbl_p1_desc.setWordWrap(True)
        vbox.addWidget(self.lbl_p1_title)
        vbox.addWidget(self.lbl_p1_desc)

        url_card = QFrame()
        url_card.setProperty("card", True)
        url_layout = QVBoxLayout(url_card)
        url_layout.setContentsMargins(16, 12, 16, 12)
        url_layout.setSpacing(8)

        self.lbl_source_url = QLabel("")
        self.lbl_source_url.setProperty("cardHeader", True)
        url_layout.addWidget(self.lbl_source_url)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.input_single_url = QLineEdit()
        self.input_single_url.setMinimumHeight(36)
        self.input_single_url.returnPressed.connect(self.start_url_analysis)
        url_row.addWidget(self.input_single_url, 1)

        self.btn_paste_single = QPushButton("")
        self.btn_paste_single.setMinimumHeight(36)
        self.btn_paste_single.clicked.connect(self._paste_to_single_url)
        url_row.addWidget(self.btn_paste_single)

        self.btn_analyze = QPushButton("")
        self.btn_analyze.setMinimumHeight(36)
        self.btn_analyze.setIcon(make_vector_icon("search", "#64748B", 16))
        self.btn_analyze.clicked.connect(self.start_url_analysis)
        url_row.addWidget(self.btn_analyze)

        url_layout.addLayout(url_row)
        vbox.addWidget(url_card)

        self.preview_card = QFrame()
        self.preview_card.setObjectName("PreviewCard")
        prev_hbox = QHBoxLayout(self.preview_card)
        prev_hbox.setContentsMargins(14, 10, 14, 10)
        prev_hbox.setSpacing(14)

        self.lbl_thumb = QLabel("")
        self.lbl_thumb.setFixedSize(188, 106)
        self.lbl_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_thumb.setStyleSheet(
            "background-color: #0B0F17; border: 1px solid #1E293B; border-radius: 6px; color: #64748B; font-size: 11px; font-weight: 700;"
        )
        prev_hbox.addWidget(self.lbl_thumb)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(4)
        self.lbl_meta_title = QLabel("")
        self.lbl_meta_title.setStyleSheet("font-size: 14px; font-weight: 700;")
        self.lbl_meta_title.setWordWrap(True)

        self.lbl_meta_sub = QLabel("")
        self.lbl_meta_sub.setProperty("muted", True)
        self.lbl_meta_sub.setWordWrap(True)

        self.lbl_meta_formats = QLabel("")
        self.lbl_meta_formats.setStyleSheet("color: #0284C7; font-size: 12px; font-weight: 600;")

        meta_col.addWidget(self.lbl_meta_title)
        meta_col.addWidget(self.lbl_meta_sub)
        meta_col.addStretch(1)
        meta_col.addWidget(self.lbl_meta_formats)
        prev_hbox.addLayout(meta_col, 1)
        vbox.addWidget(self.preview_card)

        opts_card = QFrame()
        opts_card.setProperty("card", True)
        opts_grid = QGridLayout(opts_card)
        opts_grid.setContentsMargins(16, 12, 16, 12)
        opts_grid.setHorizontalSpacing(14)
        opts_grid.setVerticalSpacing(9)

        self.lbl_mode = QLabel("")
        opts_grid.addWidget(self.lbl_mode, 0, 0)
        self.combo_single_mode = QComboBox()
        self.combo_single_mode.addItems(["", ""])
        self.combo_single_mode.currentIndexChanged.connect(self._on_single_mode_changed)
        opts_grid.addWidget(self.combo_single_mode, 0, 1)

        self.lbl_quality = QLabel("")
        opts_grid.addWidget(self.lbl_quality, 0, 2)
        self.combo_single_quality = QComboBox()
        for _ in QUALITY_CODES:
            self.combo_single_quality.addItem("")
        opts_grid.addWidget(self.combo_single_quality, 0, 3)

        self.lbl_container = QLabel("")
        opts_grid.addWidget(self.lbl_container, 1, 0)
        self.combo_single_container = QComboBox()
        self.combo_single_container.addItems(["MP4", "MKV", "WEBM"])
        opts_grid.addWidget(self.combo_single_container, 1, 1)

        self.lbl_custom_name = QLabel("")
        opts_grid.addWidget(self.lbl_custom_name, 1, 2)
        self.input_single_filename = QLineEdit()
        opts_grid.addWidget(self.input_single_filename, 1, 3)

        self.lbl_clip_start = QLabel("")
        opts_grid.addWidget(self.lbl_clip_start, 2, 0)
        self.input_clip_start = QLineEdit()
        self.input_clip_start.setPlaceholderText("00:00:00")
        opts_grid.addWidget(self.input_clip_start, 2, 1)

        self.lbl_clip_end = QLabel("")
        opts_grid.addWidget(self.lbl_clip_end, 2, 2)
        self.input_clip_end = QLineEdit()
        self.input_clip_end.setPlaceholderText("00:02:30")
        opts_grid.addWidget(self.input_clip_end, 2, 3)

        checks_grid = QGridLayout()
        self.chk_single_playlist = QCheckBox("")
        self.chk_single_subs = QCheckBox("")
        self.chk_single_sponsorblock = QCheckBox("")
        self.chk_single_sponsorblock.setChecked(bool(self.config.get("sponsorblock", False)))
        self.chk_single_thumb = QCheckBox("")
        self.chk_single_thumb.setChecked(bool(self.config.get("embed_thumbnail", True)))

        checks_grid.addWidget(self.chk_single_playlist, 0, 0)
        checks_grid.addWidget(self.chk_single_subs, 0, 1)
        checks_grid.addWidget(self.chk_single_sponsorblock, 1, 0)
        checks_grid.addWidget(self.chk_single_thumb, 1, 1)
        opts_grid.addLayout(checks_grid, 3, 0, 1, 4)

        opts_grid.setColumnStretch(1, 1)
        opts_grid.setColumnStretch(3, 1)
        vbox.addWidget(opts_card)

        self.btn_enqueue_single = QPushButton("")
        self.btn_enqueue_single.setProperty("btnRole", "primary")
        self.btn_enqueue_single.setMinimumHeight(42)
        self.btn_enqueue_single.setIcon(make_vector_icon("download", "#FFFFFF", 18))
        self.btn_enqueue_single.clicked.connect(self.enqueue_single_download)
        vbox.addWidget(self.btn_enqueue_single)

        vbox.addStretch(1)
        return page

    def _on_single_mode_changed(self, idx: int) -> None:
        audio_only = idx == 1
        self.combo_single_quality.setEnabled(not audio_only)
        self.chk_single_subs.setEnabled(not audio_only)
        self.combo_single_container.clear()
        if audio_only:
            self.combo_single_container.addItems(["MP3 (320 kbps)", "MP3 (192 kbps)", "FLAC", "WAV", "M4A", "OPUS"])
        else:
            self.combo_single_container.addItems(["MP4", "MKV", "WEBM"])

    def _paste_to_single_url(self) -> None:
        cb = QApplication.clipboard()
        if cb and cb.text():
            self.input_single_url.setText(cb.text().strip())

    def start_url_analysis(self) -> None:
        url = self.input_single_url.text().strip()
        if not url:
            QMessageBox.warning(self, self.t("msg_missing_title"), self.t("msg_missing_url"))
            return

        self.btn_analyze.setEnabled(False)
        self.btn_analyze.setText(self.t("btn_analyzing"))

        cookies = str(self.config.get("cookies_file", "") or "")
        proxy = str(self.config.get("proxy_url", "") or "")

        def worker() -> None:
            try:
                res = analyze_media_url(url, cookies_file=cookies, proxy_url=proxy)
                self.sig_analysis_ready.emit(res)
            except Exception as exc:
                self.sig_analysis_failed.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_analysis_ready_ui(self, analysis: MediaAnalysis) -> None:
        self.btn_analyze.setEnabled(True)
        self.btn_analyze.setText(f"  {self.t('btn_analyze')}")

        self.lbl_meta_title.setText(analysis.title)
        self.lbl_meta_sub.setText(f"{analysis.uploader}  ({analysis.entry_count})")

        res_str = ", ".join(f"{h}p" for h in analysis.available_heights[:6]) if analysis.available_heights else "Auto"
        self.lbl_meta_formats.setText(
            self.t("meta_formats_line", ext=analysis.extractor, dur=analysis.duration_str, res=res_str)
        )

        if analysis.is_playlist:
            self.chk_single_playlist.setChecked(True)

        if analysis.thumbnail_bytes:
            pix = QPixmap()
            if pix.loadFromData(analysis.thumbnail_bytes):
                scaled = pix.scaled(
                    self.lbl_thumb.size(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.lbl_thumb.setText("")
                self.lbl_thumb.setPixmap(scaled)
            else:
                self.lbl_thumb.setPixmap(QPixmap())
                self.lbl_thumb.setText("OK")
        else:
            self.lbl_thumb.setPixmap(QPixmap())
            self.lbl_thumb.setText(analysis.extractor.upper()[:14])

        self.lbl_global_status.setText(analysis.title)

    def _on_analysis_failed_ui(self, error_msg: str) -> None:
        self.btn_analyze.setEnabled(True)
        self.btn_analyze.setText(f"  {self.t('btn_analyze')}")
        self.lbl_meta_sub.setText(error_msg)

    def enqueue_single_download(self) -> None:
        url = self.input_single_url.text().strip()
        if not url:
            QMessageBox.warning(self, self.t("msg_missing_title"), self.t("msg_missing_url"))
            return

        clip_s = self.input_clip_start.text().strip()
        clip_e = self.input_clip_end.text().strip()
        try:
            if clip_s:
                validate_timestamp(clip_s)
            if clip_e:
                validate_timestamp(clip_e)
        except ValueError as err:
            QMessageBox.warning(self, self.t("msg_missing_title"), str(err))
            return

        audio_only = self.combo_single_mode.currentIndex() == 1
        container_choice = self.combo_single_container.currentText()
        q_idx = max(0, self.combo_single_quality.currentIndex())
        quality_code = QUALITY_CODES[q_idx] if q_idx < len(QUALITY_CODES) else "best"

        audio_codec = "mp3"
        audio_bitrate = "192"
        container = "mp4"

        if audio_only:
            if "320" in container_choice:
                audio_codec, audio_bitrate = "mp3", "320"
            elif "192" in container_choice:
                audio_codec, audio_bitrate = "mp3", "192"
            else:
                audio_codec = container_choice.strip().lower()
                audio_bitrate = "256"
        else:
            container = container_choice.strip().lower()

        known_title = self.lbl_meta_title.text()
        if not known_title or known_title == self.t("meta_idle_title"):
            known_title = "Queued Media"

        task = DownloadTask(
            url=url,
            title=known_title,
            mode="audio" if audio_only else "video",
            quality=quality_code,
            container=container,
            audio_codec=audio_codec,
            audio_bitrate=audio_bitrate,
            custom_filename=self.input_single_filename.text().strip(),
            allow_playlist=self.chk_single_playlist.isChecked(),
            subtitles=self.chk_single_subs.isChecked(),
            sponsorblock=self.chk_single_sponsorblock.isChecked(),
            embed_thumbnail=self.chk_single_thumb.isChecked(),
            clip_start=clip_s,
            clip_end=clip_e,
        )
        self.download_manager.enqueue(task)
        self.nav_buttons[3].click()

    # ------------------------------------------------------------------
    # Page 2: Batch List & Parametric URL Sequence
    # ------------------------------------------------------------------

    def _build_batch_sequence_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 18, 24, 14)
        vbox.setSpacing(12)

        self.lbl_p2_title = QLabel("")
        self.lbl_p2_title.setProperty("sectionTitle", True)
        self.lbl_p2_desc = QLabel("")
        self.lbl_p2_desc.setProperty("sectionDesc", True)
        self.lbl_p2_desc.setWordWrap(True)
        vbox.addWidget(self.lbl_p2_title)
        vbox.addWidget(self.lbl_p2_desc)

        self.batch_tabs = QTabWidget()

        # Tab 1 (Primary): Parametric URL Series / Multi-Season Sequential Downloader
        tab_seq = QWidget()
        s_vbox = QVBoxLayout(tab_seq)
        s_vbox.setContentsMargins(16, 12, 16, 12)
        s_vbox.setSpacing(8)

        seq_row = QHBoxLayout()
        self.input_seq_url = QLineEdit()
        self.input_seq_url.setMinimumHeight(34)
        self.input_seq_url.textChanged.connect(self._auto_parse_sequence_url)
        seq_row.addWidget(self.input_seq_url, 1)

        self.btn_parse_seq = QPushButton("")
        self.btn_parse_seq.setMinimumHeight(34)
        self.btn_parse_seq.clicked.connect(self._auto_parse_sequence_url)
        seq_row.addWidget(self.btn_parse_seq)
        s_vbox.addLayout(seq_row)

        tmpl_row = QHBoxLayout()
        self.lbl_detected_tmpl = QLabel("")
        tmpl_row.addWidget(self.lbl_detected_tmpl)
        self.input_seq_template = QLineEdit()
        self.input_seq_template.setPlaceholderText("https://archive.example.org/series/title/season-{sezon}/episode-{bolum}/")
        tmpl_row.addWidget(self.input_seq_template, 1)
        s_vbox.addLayout(tmpl_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.lbl_col_name = QLabel("")
        grid.addWidget(self.lbl_col_name, 0, 0)
        self.input_seq_name = QLineEdit("Collection")
        grid.addWidget(self.input_seq_name, 0, 1, 1, 3)

        self.lbl_max_per_group = QLabel("")
        grid.addWidget(self.lbl_max_per_group, 0, 4)
        self.spin_max_per_group = QSpinBox()
        self.spin_max_per_group.setRange(1, 500)
        self.spin_max_per_group.setValue(24)
        grid.addWidget(self.spin_max_per_group, 0, 5)

        self.lbl_seq_status = QLabel("")
        self.lbl_seq_status.setStyleSheet("color: #0284C7; font-weight: 600;")
        grid.addWidget(self.lbl_seq_status, 0, 6, 1, 2)

        self.lbl_g_start = QLabel("")
        grid.addWidget(self.lbl_g_start, 1, 0)
        self.spin_g_start = QSpinBox()
        self.spin_g_start.setRange(1, 999)
        self.spin_g_start.setValue(1)
        grid.addWidget(self.spin_g_start, 1, 1)

        self.lbl_i_start = QLabel("")
        grid.addWidget(self.lbl_i_start, 1, 2)
        self.spin_i_start = QSpinBox()
        self.spin_i_start.setRange(1, 9999)
        self.spin_i_start.setValue(1)
        grid.addWidget(self.spin_i_start, 1, 3)

        self.lbl_g_end = QLabel("")
        grid.addWidget(self.lbl_g_end, 1, 4)
        self.spin_g_end = QSpinBox()
        self.spin_g_end.setRange(1, 999)
        self.spin_g_end.setValue(1)
        grid.addWidget(self.spin_g_end, 1, 5)

        self.lbl_i_end = QLabel("")
        grid.addWidget(self.lbl_i_end, 1, 6)
        self.spin_i_end = QSpinBox()
        self.spin_i_end.setRange(1, 9999)
        self.spin_i_end.setValue(5)
        grid.addWidget(self.spin_i_end, 1, 7)

        s_vbox.addLayout(grid)

        self.chk_smart_advance = QCheckBox("")
        self.chk_smart_advance.setChecked(True)
        s_vbox.addWidget(self.chk_smart_advance)

        self.table_seq_preview = QTableWidget(0, 3)
        self.table_seq_preview.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table_seq_preview.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table_seq_preview.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table_seq_preview.verticalHeader().setVisible(False)
        self.table_seq_preview.setAlternatingRowColors(True)
        self.table_seq_preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        s_vbox.addWidget(self.table_seq_preview, 1)

        seq_actions = QHBoxLayout()
        self.btn_preview_seq = QPushButton("")
        self.btn_preview_seq.clicked.connect(self.preview_url_sequence)
        seq_actions.addWidget(self.btn_preview_seq)
        seq_actions.addStretch(1)

        self.btn_enqueue_seq = QPushButton("")
        self.btn_enqueue_seq.setProperty("btnRole", "success")
        self.btn_enqueue_seq.setMinimumHeight(38)
        self.btn_enqueue_seq.clicked.connect(self.enqueue_url_sequence)
        seq_actions.addWidget(self.btn_enqueue_seq)
        s_vbox.addLayout(seq_actions)

        self.batch_tabs.addTab(tab_seq, "")

        # Tab 2: Multi-URL Batch List
        tab_multi = QWidget()
        m_vbox = QVBoxLayout(tab_multi)
        m_vbox.setContentsMargins(16, 14, 16, 14)
        m_vbox.setSpacing(10)

        top_tools = QHBoxLayout()
        self.lbl_one_per_line = QLabel("")
        top_tools.addWidget(self.lbl_one_per_line)
        top_tools.addStretch(1)

        self.btn_load_txt = QPushButton("")
        self.btn_load_txt.clicked.connect(self._import_batch_txt)
        self.btn_paste_batch = QPushButton("")
        self.btn_paste_batch.clicked.connect(self._paste_batch_urls)
        self.btn_clear_batch = QPushButton("")
        self.btn_clear_batch.clicked.connect(lambda: self.txt_batch_urls.clear())

        top_tools.addWidget(self.btn_load_txt)
        top_tools.addWidget(self.btn_paste_batch)
        top_tools.addWidget(self.btn_clear_batch)
        m_vbox.addLayout(top_tools)

        self.txt_batch_urls = QPlainTextEdit()
        self.txt_batch_urls.setPlaceholderText(
            "https://www.youtube.com/watch?v=...\nhttps://vimeo.com/...\nhttps://example.org/media/stream.m3u8"
        )
        m_vbox.addWidget(self.txt_batch_urls, 1)

        b_opts = QHBoxLayout()
        self.lbl_output_profile = QLabel("")
        b_opts.addWidget(self.lbl_output_profile)
        self.combo_batch_profile = QComboBox()
        self.combo_batch_profile.addItems([
            "Video MP4 - Auto Best",
            "Video MP4 - 1080p Full HD",
            "Video MP4 - 720p HD",
            "Video MKV - Auto Best",
            "Audio MP3 - 320 kbps",
            "Audio MP3 - 192 kbps",
            "Audio FLAC - Lossless",
        ])
        b_opts.addWidget(self.combo_batch_profile)
        b_opts.addStretch(1)

        self.btn_start_batch = QPushButton("")
        self.btn_start_batch.setProperty("btnRole", "primary")
        self.btn_start_batch.setMinimumHeight(38)
        self.btn_start_batch.setIcon(make_vector_icon("batch", "#FFFFFF", 17))
        self.btn_start_batch.clicked.connect(self.enqueue_batch_urls)
        b_opts.addWidget(self.btn_start_batch)
        m_vbox.addLayout(b_opts)

        self.batch_tabs.addTab(tab_multi, "")
        vbox.addWidget(self.batch_tabs, 1)
        return page

    def _import_batch_txt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "TXT", "", "Text (*.txt);;All (*.*)")
        if path and os.path.isfile(path):
            content = Path(path).read_text(encoding="utf-8", errors="replace")
            existing = self.txt_batch_urls.toPlainText().strip()
            combined = f"{existing}\n{content}".strip() if existing else content.strip()
            self.txt_batch_urls.setPlainText(combined)

    def _paste_batch_urls(self) -> None:
        cb = QApplication.clipboard()
        if cb and cb.text():
            existing = self.txt_batch_urls.toPlainText().strip()
            combined = f"{existing}\n{cb.text().strip()}".strip() if existing else cb.text().strip()
            self.txt_batch_urls.setPlainText(combined)

    def enqueue_batch_urls(self) -> None:
        lines = [
            ln.strip()
            for ln in self.txt_batch_urls.toPlainText().splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        if not lines:
            QMessageBox.warning(self, self.t("msg_missing_title"), self.t("msg_missing_url"))
            return

        prof = self.combo_batch_profile.currentText()
        mode = "audio" if prof.startswith("Audio") else "video"
        quality = "1080" if "1080p" in prof else ("720" if "720p" in prof else "best")
        container = "mkv" if "MKV" in prof else "mp4"
        acodec = "flac" if "FLAC" in prof else "mp3"
        abitrate = "320" if "320" in prof else "192"

        for link in lines:
            task = DownloadTask(
                url=link,
                mode=mode,
                quality=quality,
                container=container,
                audio_codec=acodec,
                audio_bitrate=abitrate,
                sponsorblock=bool(self.config.get("sponsorblock", False)),
                embed_thumbnail=bool(self.config.get("embed_thumbnail", True)),
            )
            self.download_manager.enqueue(task)

        self.nav_buttons[3].click()

    def _resolve_active_sequence_template(self) -> Optional[str]:
        manual = self.input_seq_template.text().strip()
        if manual and ("{bolum" in manual or "{item" in manual):
            return manual
        url = self.input_seq_url.text().strip()
        tmpl, _, _, _ = parse_sequence_template(url)
        if tmpl:
            self.input_seq_template.setText(tmpl)
        return tmpl

    def _auto_parse_sequence_url(self) -> None:
        url = self.input_seq_url.text().strip()
        if len(url) < 8:
            return
        tmpl, g_val, i_val, clean_name = parse_sequence_template(url)
        if tmpl and i_val is not None:
            gv = g_val or 1
            self.input_seq_template.setText(tmpl)
            self.input_seq_name.setText(clean_name)
            self.spin_g_start.setValue(gv)
            self.spin_g_end.setValue(gv)
            self.spin_i_start.setValue(i_val)
            self.spin_i_end.setValue(min(9999, i_val + 4))
            self.lbl_seq_status.setText(self.t("seq_detected", name=clean_name, g=gv, i=i_val))
        else:
            self.lbl_seq_status.setText(self.t("seq_failed"))

    def preview_url_sequence(self) -> bool:
        tmpl = self._resolve_active_sequence_template()
        if not tmpl:
            QMessageBox.warning(self, self.t("msg_missing_title"), self.t("seq_failed"))
            return False

        gs, is_ = self.spin_g_start.value(), self.spin_i_start.value()
        ge, ie = self.spin_g_end.value(), self.spin_i_end.value()
        if (ge < gs) or (ge == gs and ie < is_):
            return False

        max_per_g = self.spin_max_per_group.value()
        items = expand_url_sequence(tmpl, gs, is_, ge, ie, items_per_group=max_per_g)
        self._sequence_preview_items = items
        col_name = sanitize_filename(self.input_seq_name.text().strip(), "Collection")

        self.table_seq_preview.setRowCount(len(items))
        for row_idx, (gen_url, g_num, i_num) in enumerate(items):
            fname = f"{col_name}_G{g_num:02d}_E{i_num:02d}"
            self.table_seq_preview.setItem(row_idx, 0, QTableWidgetItem(str(row_idx + 1)))
            self.table_seq_preview.setItem(row_idx, 1, QTableWidgetItem(fname))
            self.table_seq_preview.setItem(row_idx, 2, QTableWidgetItem(gen_url))

        self.lbl_seq_status.setText(self.t("seq_ready", count=len(items)))
        return True

    def enqueue_url_sequence(self) -> None:
        tmpl = self._resolve_active_sequence_template()
        if not tmpl:
            QMessageBox.warning(self, self.t("msg_missing_title"), self.t("seq_failed"))
            return

        gs, is_ = self.spin_g_start.value(), self.spin_i_start.value()
        ge, ie = self.spin_g_end.value(), self.spin_i_end.value()
        if (ge < gs) or (ge == gs and ie < is_):
            return

        col_name = sanitize_filename(self.input_seq_name.text().strip(), "Collection")
        if self.chk_smart_advance.isChecked():
            self.download_manager.enqueue_smart_sequence(
                template_url=tmpl,
                collection_name=col_name,
                group_start=gs,
                item_start=is_,
                group_end=ge,
                item_end=ie,
                max_items_per_group=max(self.spin_max_per_group.value(), ie, is_),
            )
            self.nav_buttons[3].click()
            return

        if not self._sequence_preview_items and not self.preview_url_sequence():
            return
        if not self._sequence_preview_items:
            return

        for gen_url, g_num, i_num in self._sequence_preview_items:
            fname = f"{col_name}_G{g_num:02d}_E{i_num:02d}"
            sub = os.path.join(col_name, f"Group_{g_num:02d}")
            task = DownloadTask(
                url=gen_url,
                title=fname,
                mode="video",
                quality="best",
                container="mp4",
                subfolder=sub,
                custom_filename=fname,
            )
            self.download_manager.enqueue(task)

        self._sequence_preview_items = []
        self.nav_buttons[3].click()

    # ------------------------------------------------------------------
    # Page 3: Audio Studio & Offline FFmpeg Toolbox
    # ------------------------------------------------------------------

    def _build_audio_converter_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 18, 24, 14)
        vbox.setSpacing(12)

        self.lbl_p3_title = QLabel("")
        self.lbl_p3_title.setProperty("sectionTitle", True)
        self.lbl_p3_desc = QLabel("")
        self.lbl_p3_desc.setProperty("sectionDesc", True)
        self.lbl_p3_desc.setWordWrap(True)
        vbox.addWidget(self.lbl_p3_title)
        vbox.addWidget(self.lbl_p3_desc)

        online_card = QFrame()
        online_card.setProperty("card", True)
        o_vbox = QVBoxLayout(online_card)
        o_vbox.setContentsMargins(16, 12, 16, 12)
        o_vbox.setSpacing(10)

        self.lbl_card_online_audio = QLabel("")
        self.lbl_card_online_audio.setProperty("cardHeader", True)
        o_vbox.addWidget(self.lbl_card_online_audio)

        self.input_audio_url = QLineEdit()
        self.input_audio_url.setMinimumHeight(36)
        self.input_audio_url.setPlaceholderText(
            "https://open.spotify.com/track/... | album/... | playlist/... | https://www.youtube.com/watch?v=..."
        )
        o_vbox.addWidget(self.input_audio_url)

        o_opts = QHBoxLayout()
        o_opts.setSpacing(12)
        self.lbl_audio_codec = QLabel("")
        o_opts.addWidget(self.lbl_audio_codec)
        self.combo_audio_codec = QComboBox()
        self.combo_audio_codec.addItems(["MP3", "FLAC", "WAV", "M4A", "OPUS"])
        o_opts.addWidget(self.combo_audio_codec)

        self.lbl_bitrate = QLabel("")
        o_opts.addWidget(self.lbl_bitrate)
        self.combo_audio_bitrate = QComboBox()
        self.combo_audio_bitrate.addItems(["320 kbps", "256 kbps", "192 kbps", "128 kbps"])
        self.combo_audio_bitrate.setCurrentIndex(0)
        o_opts.addWidget(self.combo_audio_bitrate)

        self.chk_audio_playlist = QCheckBox("")
        self.chk_audio_playlist.setChecked(True)
        o_opts.addWidget(self.chk_audio_playlist)
        o_opts.addStretch(1)

        self.btn_dl_audio = QPushButton("")
        self.btn_dl_audio.setProperty("btnRole", "primary")
        self.btn_dl_audio.setMinimumHeight(38)
        self.btn_dl_audio.setIcon(make_vector_icon("audio", "#FFFFFF", 17))
        self.btn_dl_audio.clicked.connect(self.enqueue_audio_extraction)
        o_opts.addWidget(self.btn_dl_audio)
        o_vbox.addLayout(o_opts)
        vbox.addWidget(online_card)

        conv_card = QFrame()
        conv_card.setProperty("card", True)
        c_vbox = QVBoxLayout(conv_card)
        c_vbox.setContentsMargins(16, 12, 16, 12)
        c_vbox.setSpacing(10)

        self.lbl_card_offline_studio = QLabel("")
        self.lbl_card_offline_studio.setProperty("cardHeader", True)
        c_vbox.addWidget(self.lbl_card_offline_studio)

        file_row = QHBoxLayout()
        self.input_local_file = QLineEdit()
        self.input_local_file.setMinimumHeight(35)
        file_row.addWidget(self.input_local_file, 1)

        self.btn_pick_local = QPushButton("")
        self.btn_pick_local.setMinimumHeight(35)
        self.btn_pick_local.clicked.connect(self._pick_local_media_file)
        file_row.addWidget(self.btn_pick_local)
        c_vbox.addLayout(file_row)

        trim_row = QHBoxLayout()
        self.lbl_studio_op = QLabel("")
        trim_row.addWidget(self.lbl_studio_op)
        self.combo_conv_preset = QComboBox()
        self.combo_conv_preset.addItems(list(SUPPORTED_CONVERSIONS.keys()))
        self.combo_conv_preset.setMinimumWidth(250)
        trim_row.addWidget(self.combo_conv_preset)

        self.lbl_local_trim = QLabel("")
        trim_row.addWidget(self.lbl_local_trim)
        self.input_local_trim_start = QLineEdit()
        self.input_local_trim_start.setPlaceholderText("00:00:00")
        self.input_local_trim_start.setFixedWidth(85)
        self.input_local_trim_end = QLineEdit()
        self.input_local_trim_end.setPlaceholderText("00:00:30")
        self.input_local_trim_end.setFixedWidth(85)
        trim_row.addWidget(self.input_local_trim_start)
        trim_row.addWidget(self.input_local_trim_end)
        trim_row.addStretch(1)
        c_vbox.addLayout(trim_row)

        c_opts = QHBoxLayout()
        c_opts.setSpacing(10)
        self.btn_start_conv = QPushButton("")
        self.btn_start_conv.setProperty("btnRole", "success")
        self.btn_start_conv.setMinimumHeight(36)
        self.btn_start_conv.clicked.connect(self.start_local_conversion)
        c_opts.addWidget(self.btn_start_conv)

        self.btn_cancel_conv = QPushButton("")
        self.btn_cancel_conv.setProperty("btnRole", "danger")
        self.btn_cancel_conv.setMinimumHeight(36)
        self.btn_cancel_conv.setEnabled(False)
        self.btn_cancel_conv.clicked.connect(self.converter.cancel)
        c_opts.addWidget(self.btn_cancel_conv)

        self.btn_reveal_conv = QPushButton("")
        self.btn_reveal_conv.setMinimumHeight(36)
        self.btn_reveal_conv.setEnabled(False)
        self.btn_reveal_conv.clicked.connect(
            lambda: open_path_in_os(self._last_converted_file, reveal_in_folder=True)
        )
        c_opts.addWidget(self.btn_reveal_conv)
        c_opts.addStretch(1)
        c_vbox.addLayout(c_opts)

        self.conv_progress = QProgressBar()
        self.conv_progress.setRange(0, 100)
        self.conv_progress.setValue(0)
        self.conv_progress.setFixedHeight(16)
        c_vbox.addWidget(self.conv_progress)

        self.lbl_conv_status = QLabel("")
        self.lbl_conv_status.setProperty("muted", True)
        c_vbox.addWidget(self.lbl_conv_status)

        vbox.addWidget(conv_card)
        vbox.addStretch(1)
        return page

    def enqueue_audio_extraction(self) -> None:
        url = self.input_audio_url.text().strip()
        if not url:
            QMessageBox.warning(self, self.t("msg_missing_title"), self.t("msg_missing_url"))
            return

        codec = self.combo_audio_codec.currentText().strip().lower()
        bitrate = self.combo_audio_bitrate.currentText().split()[0].strip()

        task = DownloadTask(
            url=url,
            mode="audio",
            audio_codec=codec,
            audio_bitrate=bitrate,
            allow_playlist=self.chk_audio_playlist.isChecked(),
            embed_thumbnail=bool(self.config.get("embed_thumbnail", True)),
        )
        self.download_manager.enqueue(task)
        self.nav_buttons[3].click()

    def _pick_local_media_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Media",
            self.config.get("download_dir", ""),
            "Media (*.mp4 *.mkv *.webm *.mov *.avi *.flv *.ts *.mp3 *.m4a *.wav *.flac *.ogg *.opus);;All (*.*)",
        )
        if path:
            self.input_local_file.setText(path)

    def start_local_conversion(self) -> None:
        src = self.input_local_file.text().strip()
        if not src or not os.path.isfile(src):
            QMessageBox.warning(self, self.t("msg_missing_title"), src or "File not found")
            return

        ts = self.input_local_trim_start.text().strip()
        te = self.input_local_trim_end.text().strip()
        try:
            if ts:
                validate_timestamp(ts)
            if te:
                validate_timestamp(te)
        except ValueError as err:
            QMessageBox.warning(self, self.t("msg_missing_title"), str(err))
            return

        preset = self.combo_conv_preset.currentText()
        out_base = Path(self.config.get("download_dir"))
        out_dir = str(out_base / "Processed") if self.config.get("organize_subfolders", True) else str(out_base)

        self.btn_start_conv.setEnabled(False)
        self.btn_cancel_conv.setEnabled(True)
        self.btn_reveal_conv.setEnabled(False)
        self.conv_progress.setValue(0)
        self.lbl_conv_status.setText(self.t("status_processing"))

        def worker() -> None:
            try:
                out_file = self.converter.convert_file(
                    input_path=src,
                    output_dir=out_dir,
                    preset_label=preset,
                    trim_start=ts,
                    trim_end=te,
                    on_progress=lambda ratio, txt: self.sig_conv_progress.emit(ratio, txt),
                    on_log=lambda msg: self.sig_log_message.emit(msg),
                )
                self.sig_conv_finished.emit(out_file)
            except Exception as exc:
                self.sig_conv_failed.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_conv_progress_ui(self, ratio: float, status_txt: str) -> None:
        self.conv_progress.setValue(int(ratio * 100))
        self.lbl_conv_status.setText(f"{self.t('status_processing')}: {status_txt}")

    def _on_conv_finished_ui(self, out_file: str) -> None:
        self._last_converted_file = out_file
        self.btn_start_conv.setEnabled(True)
        self.btn_cancel_conv.setEnabled(False)
        self.btn_reveal_conv.setEnabled(True)
        self.conv_progress.setValue(100)
        self.lbl_conv_status.setText(f"{self.t('status_completed')}: {out_file}")
        self.config.append_history(
            title=Path(out_file).name,
            source_url="Offline FFmpeg Studio",
            output_path=out_file,
            media_type=self.combo_conv_preset.currentText(),
            status="completed",
        )

    def _on_conv_failed_ui(self, err: str) -> None:
        self.btn_start_conv.setEnabled(True)
        self.btn_cancel_conv.setEnabled(False)
        self.lbl_conv_status.setText(err)

    # ------------------------------------------------------------------
    # Page 4: Active Download Queue & Persistent History
    # ------------------------------------------------------------------

    def _build_queue_history_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 18, 24, 14)
        vbox.setSpacing(12)

        self.lbl_p4_title = QLabel("")
        self.lbl_p4_title.setProperty("sectionTitle", True)
        self.lbl_p4_desc = QLabel("")
        self.lbl_p4_desc.setProperty("sectionDesc", True)
        self.lbl_p4_desc.setWordWrap(True)
        vbox.addWidget(self.lbl_p4_title)
        vbox.addWidget(self.lbl_p4_desc)

        self.queue_tabs = QTabWidget()

        q_tab = QWidget()
        q_vbox = QVBoxLayout(q_tab)
        q_vbox.setContentsMargins(14, 12, 14, 12)
        q_vbox.setSpacing(10)

        q_tools = QHBoxLayout()
        self.btn_open_file = QPushButton("")
        self.btn_open_file.clicked.connect(lambda: self._open_selected_queue_item(reveal=False))
        self.btn_reveal_file = QPushButton("")
        self.btn_reveal_file.clicked.connect(lambda: self._open_selected_queue_item(reveal=True))
        self.btn_retry_sel = QPushButton("")
        self.btn_retry_sel.clicked.connect(self._retry_selected_queue_item)
        self.btn_cancel_sel = QPushButton("")
        self.btn_cancel_sel.setProperty("btnRole", "danger")
        self.btn_cancel_sel.clicked.connect(self._cancel_selected_queue_item)
        self.btn_clear_done = QPushButton("")
        self.btn_clear_done.clicked.connect(self._clear_finished_queue_items)

        q_tools.addWidget(self.btn_open_file)
        q_tools.addWidget(self.btn_reveal_file)
        q_tools.addWidget(self.btn_retry_sel)
        q_tools.addWidget(self.btn_cancel_sel)
        q_tools.addStretch(1)

        self.lbl_after_done = QLabel("")
        q_tools.addWidget(self.lbl_after_done)
        self.combo_post_action = QComboBox()
        for code in POST_ACTION_CODES:
            self.combo_post_action.addItem("", code)
        cur_post = str(self.config.get("post_queue_action", "none"))
        if cur_post in POST_ACTION_CODES:
            self.combo_post_action.setCurrentIndex(POST_ACTION_CODES.index(cur_post))
        self.combo_post_action.currentIndexChanged.connect(
            lambda idx: self.config.save_settings({"post_queue_action": POST_ACTION_CODES[max(0, idx)]})
        )
        q_tools.addWidget(self.combo_post_action)
        q_tools.addWidget(self.btn_clear_done)
        q_vbox.addLayout(q_tools)

        self.table_queue = QTableWidget(0, 7)
        qh = self.table_queue.horizontalHeader()
        qh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        qh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        qh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table_queue.setColumnWidth(2, 150)
        qh.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        qh.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        qh.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        qh.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        self.table_queue.verticalHeader().setVisible(False)
        self.table_queue.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_queue.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_queue.setAlternatingRowColors(True)
        self.table_queue.cellDoubleClicked.connect(lambda _r, _c: self._open_selected_queue_item(reveal=False))
        q_vbox.addWidget(self.table_queue, 1)

        self.queue_tabs.addTab(q_tab, "")

        h_tab = QWidget()
        h_vbox = QVBoxLayout(h_tab)
        h_vbox.setContentsMargins(14, 12, 14, 12)
        h_vbox.setSpacing(10)

        h_tools = QHBoxLayout()
        self.btn_h_open = QPushButton("")
        self.btn_h_open.clicked.connect(lambda: self._open_selected_history_item(reveal=False))
        self.btn_h_reveal = QPushButton("")
        self.btn_h_reveal.clicked.connect(lambda: self._open_selected_history_item(reveal=True))
        self.btn_export_csv = QPushButton("")
        self.btn_export_csv.clicked.connect(self._export_history_csv_ui)
        self.btn_h_clear = QPushButton("")
        self.btn_h_clear.clicked.connect(self._clear_history)

        h_tools.addWidget(self.btn_h_open)
        h_tools.addWidget(self.btn_h_reveal)
        h_tools.addWidget(self.btn_export_csv)
        h_tools.addStretch(1)
        h_tools.addWidget(self.btn_h_clear)
        h_vbox.addLayout(h_tools)

        self.table_history = QTableWidget(0, 4)
        hh = self.table_history.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table_history.verticalHeader().setVisible(False)
        self.table_history.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_history.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_history.setAlternatingRowColors(True)
        self.table_history.cellDoubleClicked.connect(lambda _r, _c: self._open_selected_history_item(reveal=False))
        h_vbox.addWidget(self.table_history, 1)

        self.queue_tabs.addTab(h_tab, "")
        vbox.addWidget(self.queue_tabs, 1)
        return page

    def _translate_status(self, status_code: str) -> str:
        key = f"status_{status_code}"
        translated = self.t(key)
        return translated if translated != key else status_code

    def _on_task_updated_ui(self, task: DownloadTask) -> None:
        row = self._row_by_task_id.get(task.task_id)
        if row is None:
            row = self.table_queue.rowCount()
            self.table_queue.insertRow(row)
            self.table_queue.setRowHeight(row, 36)
            self._row_by_task_id[task.task_id] = row

            title_item = QTableWidgetItem(task.title)
            title_item.setData(Qt.ItemDataRole.UserRole, task.task_id)
            self.table_queue.setItem(row, 0, title_item)

            badge = (
                f"{task.audio_codec.upper()} {task.audio_bitrate}k"
                if task.mode == "audio"
                else f"{task.container.upper()} ({task.quality})"
            )
            self.table_queue.setItem(row, 1, QTableWidgetItem(badge))

            pbar = QProgressBar()
            pbar.setRange(0, 100)
            pbar.setValue(0)
            pbar.setFixedHeight(18)
            pbar_wrap = QWidget()
            pw_lay = QVBoxLayout(pbar_wrap)
            pw_lay.setContentsMargins(6, 6, 6, 6)
            pw_lay.addWidget(pbar)
            self.table_queue.setCellWidget(row, 2, pbar_wrap)

            self.table_queue.setItem(row, 3, QTableWidgetItem(task.speed_text))
            self.table_queue.setItem(row, 4, QTableWidgetItem(task.size_text))
            self.table_queue.setItem(row, 5, QTableWidgetItem(task.eta_text))
            self.table_queue.setItem(row, 6, QTableWidgetItem(""))

        title_cell = self.table_queue.item(row, 0)
        if title_cell:
            title_cell.setText(task.title)
            title_cell.setToolTip(task.error_message or task.output_path or task.url)

        wrap = self.table_queue.cellWidget(row, 2)
        if wrap:
            bar = wrap.findChild(QProgressBar)
            if bar:
                bar.setValue(int(task.progress * 100))

        status_label = self._translate_status(task.status)
        for col_idx, val in ((3, task.speed_text), (4, task.size_text), (5, task.eta_text), (6, status_label)):
            cell = self.table_queue.item(row, col_idx)
            if cell:
                cell.setText(val)

        status_cell = self.table_queue.item(row, 6)
        if status_cell:
            status_cell.setData(Qt.ItemDataRole.UserRole, task.status)
            color_map = {
                "completed": "#10B981",
                "downloading": "#0284C7",
                "processing": "#D97706",
                "error": "#EF4444",
                "cancelled": "#64748B",
            }
            status_cell.setForeground(QColor(color_map.get(task.status, "#64748B")))
            if task.error_message:
                status_cell.setToolTip(task.error_message)

        self._refresh_global_progress()
        if task.status == "completed":
            self.refresh_history_table()

    def _refresh_global_progress(self) -> None:
        all_tasks = self.download_manager.get_all_tasks()
        active = [
            t for t in all_tasks
            if t.status in ("queued", "resolving", "downloading", "processing")
        ]
        self.lbl_active_badge.setText(self.t("active_tasks", count=len(active)))

        if active:
            self._had_active_downloads = True
            avg = sum(t.progress for t in active) / len(active)
            self.global_progress.setValue(int(avg * 100))
            lead = active[0]
            self.lbl_global_status.setText(
                f"{self._translate_status(lead.status)}: {lead.title[:58]} ({lead.speed_text})"
            )
        else:
            if self._had_active_downloads and all_tasks:
                self._had_active_downloads = False
                self.global_progress.setValue(100)
                self._trigger_post_queue_action()
            elif not all_tasks:
                self.global_progress.setValue(0)

    def _trigger_post_queue_action(self) -> None:
        action = str(self.config.get("post_queue_action", "none"))
        if action == "open_dir":
            self.open_downloads_folder()
        elif action == "beep":
            QApplication.beep()
        elif action == "exit":
            self.close()

    def _selected_queue_task_ids(self) -> List[str]:
        rows = sorted({idx.row() for idx in self.table_queue.selectedIndexes()})
        ids: List[str] = []
        for r in rows:
            item = self.table_queue.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole):
                ids.append(str(item.data(Qt.ItemDataRole.UserRole)))
        return ids

    def _cancel_selected_queue_item(self) -> None:
        for tid in self._selected_queue_task_ids():
            self.download_manager.cancel_task(tid)

    def _retry_selected_queue_item(self) -> None:
        for tid in self._selected_queue_task_ids():
            self.download_manager.retry_task(tid)

    def _open_selected_queue_item(self, reveal: bool = False) -> None:
        tids = self._selected_queue_task_ids()
        if not tids:
            return
        task = self.download_manager.get_task(tids[0])
        if task and task.output_path and os.path.exists(task.output_path):
            open_path_in_os(task.output_path, reveal_in_folder=reveal)

    def _clear_finished_queue_items(self) -> None:
        self.download_manager.clear_finished()
        remaining = self.download_manager.get_all_tasks()
        self.table_queue.setRowCount(0)
        self._row_by_task_id.clear()
        for t in remaining:
            self._on_task_updated_ui(t)
        self._refresh_global_progress()

    def refresh_history_table(self) -> None:
        records = self.config.load_history()
        self.table_history.setRowCount(len(records))
        for r_idx, rec in enumerate(records):
            self.table_history.setItem(r_idx, 0, QTableWidgetItem(str(rec.get("timestamp", ""))))
            self.table_history.setItem(r_idx, 1, QTableWidgetItem(str(rec.get("title", ""))))
            self.table_history.setItem(r_idx, 2, QTableWidgetItem(str(rec.get("media_type", ""))))
            self.table_history.setItem(r_idx, 3, QTableWidgetItem(str(rec.get("output_path", ""))))

    def _open_selected_history_item(self, reveal: bool = False) -> None:
        rows = sorted({idx.row() for idx in self.table_history.selectedIndexes()})
        if not rows:
            return
        path_item = self.table_history.item(rows[0], 3)
        if path_item and os.path.exists(path_item.text()):
            open_path_in_os(path_item.text(), reveal_in_folder=reveal)

    def _export_history_csv_ui(self) -> None:
        default_csv = str(Path(self.config.get("download_dir", "")) / "streamvault_history.csv")
        target, _ = QFileDialog.getSaveFileName(self, "CSV", default_csv, "CSV (*.csv)")
        if target:
            count = self.config.export_history_csv(target)
            self.lbl_global_status.setText(f"CSV ({count}): {target}")

    def _clear_history(self) -> None:
        self.config.clear_history()
        self.refresh_history_table()

    # ------------------------------------------------------------------
    # Page 5: Settings & Live System Diagnostics
    # ------------------------------------------------------------------

    def _build_settings_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 18, 24, 14)
        vbox.setSpacing(14)

        self.lbl_p5_title = QLabel("")
        self.lbl_p5_title.setProperty("sectionTitle", True)
        self.lbl_p5_desc = QLabel("")
        self.lbl_p5_desc.setProperty("sectionDesc", True)
        self.lbl_p5_desc.setWordWrap(True)
        vbox.addWidget(self.lbl_p5_title)
        vbox.addWidget(self.lbl_p5_desc)

        cfg_card = QFrame()
        cfg_card.setProperty("card", True)
        grid = QGridLayout(cfg_card)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        self.lbl_cfg_lang = QLabel("")
        grid.addWidget(self.lbl_cfg_lang, 0, 0)
        self.combo_cfg_lang = QComboBox()
        for code, display in SUPPORTED_LANGUAGES.items():
            self.combo_cfg_lang.addItem(f"{display} ({code.upper()})", code)
        cur_lang = str(self.config.get("language", "tr"))
        if cur_lang in SUPPORTED_LANGUAGES:
            self.combo_cfg_lang.setCurrentIndex(list(SUPPORTED_LANGUAGES.keys()).index(cur_lang))
        self.combo_cfg_lang.currentIndexChanged.connect(self._on_cfg_lang_changed)
        grid.addWidget(self.combo_cfg_lang, 0, 1)

        self.lbl_cfg_theme = QLabel("")
        grid.addWidget(self.lbl_cfg_theme, 0, 2)
        self.combo_cfg_theme = QComboBox()
        self.combo_cfg_theme.addItem("", "dark")
        self.combo_cfg_theme.addItem("", "light")
        self.combo_cfg_theme.setCurrentIndex(1 if self.config.get("theme") == "light" else 0)
        self.combo_cfg_theme.currentIndexChanged.connect(
            lambda idx: self.apply_theme("light" if idx == 1 else "dark")
        )
        grid.addWidget(self.combo_cfg_theme, 0, 3)

        self.lbl_cfg_dir = QLabel("")
        grid.addWidget(self.lbl_cfg_dir, 1, 0)
        self.input_cfg_dir = QLineEdit(str(self.config.get("download_dir", "")))
        grid.addWidget(self.input_cfg_dir, 1, 1, 1, 2)
        self.btn_browse_dir = QPushButton("")
        self.btn_browse_dir.clicked.connect(self._browse_download_dir)
        grid.addWidget(self.btn_browse_dir, 1, 3)

        self.lbl_cfg_tmpl = QLabel("")
        grid.addWidget(self.lbl_cfg_tmpl, 2, 0)
        self.combo_cfg_template = QComboBox()
        for code in TEMPLATE_CODES:
            self.combo_cfg_template.addItem("", code)
        cur_tmpl = str(self.config.get("filename_template", "title"))
        if cur_tmpl in TEMPLATE_CODES:
            self.combo_cfg_template.setCurrentIndex(TEMPLATE_CODES.index(cur_tmpl))
        grid.addWidget(self.combo_cfg_template, 2, 1)

        self.lbl_cfg_workers = QLabel("")
        grid.addWidget(self.lbl_cfg_workers, 2, 2)
        self.spin_cfg_workers = QSpinBox()
        self.spin_cfg_workers.setRange(1, 4)
        self.spin_cfg_workers.setValue(int(self.config.get("max_concurrent_downloads", 2)))
        grid.addWidget(self.spin_cfg_workers, 2, 3)

        self.lbl_cfg_speed = QLabel("")
        grid.addWidget(self.lbl_cfg_speed, 3, 0)
        self.spin_cfg_speed = QSpinBox()
        self.spin_cfg_speed.setRange(0, 500_000)
        self.spin_cfg_speed.setSingleStep(500)
        self.spin_cfg_speed.setValue(int(self.config.get("speed_limit_kbps", 0)))
        grid.addWidget(self.spin_cfg_speed, 3, 1)

        self.lbl_cfg_proxy = QLabel("")
        grid.addWidget(self.lbl_cfg_proxy, 3, 2)
        self.input_cfg_proxy = QLineEdit(str(self.config.get("proxy_url", "")))
        self.input_cfg_proxy.setPlaceholderText("http://127.0.0.1:8080 | socks5://...")
        grid.addWidget(self.input_cfg_proxy, 3, 3)

        self.lbl_cfg_cookies = QLabel("")
        grid.addWidget(self.lbl_cfg_cookies, 4, 0)
        self.input_cfg_cookies = QLineEdit(str(self.config.get("cookies_file", "")))
        self.input_cfg_cookies.setPlaceholderText("Netscape cookies.txt")
        grid.addWidget(self.input_cfg_cookies, 4, 1, 1, 2)
        self.btn_pick_cookies = QPushButton("")
        self.btn_pick_cookies.clicked.connect(self._browse_cookies_file)
        grid.addWidget(self.btn_pick_cookies, 4, 3)

        self.chk_cfg_subfolders = QCheckBox("")
        self.chk_cfg_subfolders.setChecked(bool(self.config.get("organize_subfolders", True)))
        grid.addWidget(self.chk_cfg_subfolders, 5, 0, 1, 4)

        self.chk_cfg_metadata = QCheckBox("")
        self.chk_cfg_metadata.setChecked(bool(self.config.get("embed_metadata", True)))
        grid.addWidget(self.chk_cfg_metadata, 6, 0, 1, 4)

        self.chk_cfg_clipboard = QCheckBox("")
        self.chk_cfg_clipboard.setChecked(bool(self.config.get("clipboard_monitor", False)))
        grid.addWidget(self.chk_cfg_clipboard, 7, 0, 1, 4)

        self.btn_save_cfg = QPushButton("")
        self.btn_save_cfg.setProperty("btnRole", "success")
        self.btn_save_cfg.setMinimumHeight(38)
        self.btn_save_cfg.clicked.connect(self.save_settings_ui)
        grid.addWidget(self.btn_save_cfg, 8, 0, 1, 2)

        grid.setColumnStretch(1, 1)
        vbox.addWidget(cfg_card)

        diag_card = QFrame()
        diag_card.setProperty("card", True)
        d_vbox = QVBoxLayout(diag_card)
        d_vbox.setContentsMargins(16, 12, 16, 12)
        d_vbox.setSpacing(6)

        self.lbl_card_diag = QLabel("")
        self.lbl_card_diag.setProperty("cardHeader", True)
        d_vbox.addWidget(self.lbl_card_diag)

        self.lbl_diag_info = QLabel("")
        self.lbl_diag_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_diag_info.setFont(QFont("Consolas", 10))
        self.lbl_diag_info.setWordWrap(True)
        d_vbox.addWidget(self.lbl_diag_info)

        vbox.addWidget(diag_card)
        vbox.addStretch(1)

        scroll.setWidget(page)
        return scroll

    def _on_cfg_lang_changed(self, idx: int) -> None:
        if self._updating_lang_combos or idx < 0:
            return
        code = self.combo_cfg_lang.itemData(idx)
        if code:
            self.apply_language(str(code))

    def _browse_download_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Folder", self.input_cfg_dir.text().strip() or self.config.get("download_dir", "")
        )
        if chosen:
            self.input_cfg_dir.setText(chosen)

    def _browse_cookies_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, "cookies.txt", "", "Text (*.txt);;All (*.*)")
        if chosen:
            self.input_cfg_cookies.setText(chosen)

    def save_settings_ui(self) -> None:
        dl_dir = self.input_cfg_dir.text().strip()
        if not dl_dir:
            return
        Path(dl_dir).mkdir(parents=True, exist_ok=True)

        tmpl_idx = max(0, self.combo_cfg_template.currentIndex())
        tmpl_key = TEMPLATE_CODES[tmpl_idx]
        workers = self.spin_cfg_workers.value()

        self.config.save_settings({
            "download_dir": dl_dir,
            "filename_template": tmpl_key,
            "max_concurrent_downloads": workers,
            "speed_limit_kbps": self.spin_cfg_speed.value(),
            "proxy_url": self.input_cfg_proxy.text().strip(),
            "cookies_file": self.input_cfg_cookies.text().strip(),
            "organize_subfolders": self.chk_cfg_subfolders.isChecked(),
            "embed_metadata": self.chk_cfg_metadata.isChecked(),
            "clipboard_monitor": self.chk_cfg_clipboard.isChecked(),
            "sponsorblock": self.chk_single_sponsorblock.isChecked(),
            "embed_thumbnail": self.chk_single_thumb.isChecked(),
        })
        self.download_manager.update_concurrency(workers)
        self.refresh_diagnostics()
        QMessageBox.information(self, self.t("msg_saved_title"), self.t("msg_saved_body"))

    def refresh_diagnostics(self) -> None:
        ff = get_ffmpeg_diagnostics()
        ytdlp_ver = getattr(yt_dlp.version, "__version__", "Unknown")
        storage_mode = "Portable" if self.config.is_portable_storage() else "User Profile Fallback"
        lang_label = SUPPORTED_LANGUAGES.get(self.i18n.lang, self.i18n.lang)
        lines = [
            f"Application    : {APP_NAME} v{APP_VERSION} (Native Qt 6 C++ Widgets)",
            f"Author         : {APP_AUTHOR} (Copyright (c) 2026 {APP_AUTHOR} - MIT License)",
            f"Language       : {lang_label} ({self.i18n.lang.upper()})",
            f"Storage Mode   : {storage_mode} ({self.config.data_dir})",
            f"Download Dir   : {self.config.get('download_dir')}",
            f"Stream Engine  : yt-dlp {ytdlp_ver}",
            f"FFmpeg Engine  : {ff['version']}",
            f"FFmpeg Binary  : {ff['path']}",
        ]
        self.lbl_diag_info.setText("\n".join(lines))

    # ------------------------------------------------------------------
    # Dynamic Live Retranslation Across All 9 Languages
    # ------------------------------------------------------------------

    def retranslate_ui(self) -> None:
        nav_keys = ["nav_download", "nav_batch", "nav_audio", "nav_queue", "nav_settings"]
        for idx, key in enumerate(nav_keys):
            self.nav_buttons[idx].setText(f"  {self.t(key)}")

        active_cnt = len([
            t for t in self.download_manager.get_all_tasks()
            if t.status in ("queued", "resolving", "downloading", "processing")
        ])
        self.lbl_active_badge.setText(self.t("active_tasks", count=active_cnt))
        self.btn_open_dl_sidebar.setText(f"  {self.t('open_downloads')}")

        self.lbl_global_status.setText(self.t("status_ready"))
        self.btn_toggle_console.setText(f"  {self.t('tech_console')}")
        self.btn_stop_all_footer.setText(f"  {self.t('stop_all')}")
        self.btn_copy_log.setText(self.t("copy_log"))
        self.btn_clear_log.setText(self.t("clear_log"))

        # Page 1
        self.lbl_p1_title.setText(self.t("p1_title"))
        self.lbl_p1_desc.setText(self.t("p1_desc"))
        self.lbl_source_url.setText(self.t("source_url"))
        self.input_single_url.setPlaceholderText(self.t("url_placeholder"))
        self.btn_paste_single.setText(self.t("btn_paste"))
        self.btn_analyze.setText(f"  {self.t('btn_analyze')}")
        if not self.lbl_thumb.pixmap() or self.lbl_thumb.pixmap().isNull():
            self.lbl_thumb.setText(self.t("no_preview"))
        self.lbl_meta_title.setText(self.t("meta_idle_title"))
        self.lbl_meta_sub.setText(self.t("meta_idle_sub"))
        self.lbl_meta_formats.setText(self.t("meta_formats_line", ext="--", dur="--:--", res="--"))

        self.lbl_mode.setText(self.t("lbl_mode"))
        self.combo_single_mode.setItemText(0, self.t("mode_video"))
        self.combo_single_mode.setItemText(1, self.t("mode_audio"))

        self.lbl_quality.setText(self.t("lbl_quality"))
        for idx, qk in enumerate(QUALITY_I18N_KEYS):
            self.combo_single_quality.setItemText(idx, self.t(qk))

        self.lbl_container.setText(self.t("lbl_container"))
        self.lbl_custom_name.setText(self.t("lbl_custom_name"))
        self.input_single_filename.setPlaceholderText(self.t("ph_custom_name"))
        self.lbl_clip_start.setText(self.t("lbl_clip_start"))
        self.lbl_clip_end.setText(self.t("lbl_clip_end"))
        self.chk_single_playlist.setText(self.t("chk_playlist"))
        self.chk_single_subs.setText(self.t("chk_subtitles"))
        self.chk_single_sponsorblock.setText(self.t("chk_sponsorblock"))
        self.chk_single_thumb.setText(self.t("chk_embed_thumb"))
        self.btn_enqueue_single.setText(f"  {self.t('btn_enqueue_main')}")

        # Page 2
        self.lbl_p2_title.setText(self.t("p2_title"))
        self.lbl_p2_desc.setText(self.t("p2_desc"))
        self.batch_tabs.setTabText(0, self.t("tab_param_seq"))
        self.batch_tabs.setTabText(1, self.t("tab_multi_list"))
        self.lbl_detected_tmpl.setText(self.t("lbl_detected_tmpl"))
        self.lbl_max_per_group.setText(self.t("lbl_max_per_group"))
        self.chk_smart_advance.setText(self.t("chk_smart_advance"))
        self.lbl_one_per_line.setText(self.t("lbl_one_per_line"))
        self.btn_load_txt.setText(self.t("btn_load_txt"))
        self.btn_paste_batch.setText(self.t("btn_paste_add"))
        self.btn_clear_batch.setText(self.t("btn_clear"))
        self.lbl_output_profile.setText(self.t("lbl_output_profile"))
        self.btn_start_batch.setText(f"  {self.t('btn_enqueue_batch')}")
        self.input_seq_url.setPlaceholderText(self.t("ph_seq_url"))
        self.btn_parse_seq.setText(self.t("btn_parse_seq"))
        self.lbl_col_name.setText(self.t("lbl_col_name"))
        self.lbl_seq_status.setText(self.t("seq_idle"))
        self.lbl_g_start.setText(self.t("lbl_g_start"))
        self.lbl_i_start.setText(self.t("lbl_i_start"))
        self.lbl_g_end.setText(self.t("lbl_g_end"))
        self.lbl_i_end.setText(self.t("lbl_i_end"))
        self.table_seq_preview.setHorizontalHeaderLabels([
            self.t("col_index"), self.t("col_target_name"), self.t("col_target_url")
        ])
        self.btn_preview_seq.setText(self.t("btn_preview_seq"))
        self.btn_enqueue_seq.setText(f"  {self.t('btn_enqueue_seq')}")

        # Page 3
        self.lbl_p3_title.setText(self.t("p3_title"))
        self.lbl_p3_desc.setText(self.t("p3_desc"))
        self.lbl_card_online_audio.setText(self.t("card_online_audio"))
        self.lbl_audio_codec.setText(self.t("lbl_audio_codec"))
        self.lbl_bitrate.setText(self.t("lbl_bitrate"))
        self.chk_audio_playlist.setText(self.t("chk_playlist"))
        self.btn_dl_audio.setText(f"  {self.t('btn_dl_audio')}")
        self.lbl_card_offline_studio.setText(self.t("card_offline_studio"))
        self.input_local_file.setPlaceholderText(self.t("ph_local_file"))
        self.btn_pick_local.setText(self.t("btn_pick_file"))
        self.lbl_studio_op.setText(self.t("lbl_studio_op"))
        self.lbl_local_trim.setText(self.t("lbl_local_trim"))
        self.btn_start_conv.setText(self.t("btn_run_studio"))
        self.btn_cancel_conv.setText(self.t("btn_cancel"))
        self.btn_reveal_conv.setText(self.t("btn_reveal_out"))
        self.lbl_conv_status.setText(self.t("studio_idle"))

        # Page 4
        self.lbl_p4_title.setText(self.t("p4_title"))
        self.lbl_p4_desc.setText(self.t("p4_desc"))
        self.queue_tabs.setTabText(0, self.t("tab_active_queue"))
        self.queue_tabs.setTabText(1, self.t("tab_history"))
        self.btn_open_file.setText(self.t("btn_open_file"))
        self.btn_reveal_file.setText(self.t("btn_reveal_folder"))
        self.btn_retry_sel.setText(self.t("btn_retry"))
        self.btn_cancel_sel.setText(self.t("btn_stop_sel"))
        self.btn_clear_done.setText(self.t("btn_clear_done"))
        self.lbl_after_done.setText(self.t("lbl_after_done"))
        for idx, pk in enumerate(POST_ACTION_I18N_KEYS):
            self.combo_post_action.setItemText(idx, self.t(pk))

        self.table_queue.setHorizontalHeaderLabels([
            self.t("col_title"),
            self.t("col_format"),
            self.t("col_progress"),
            self.t("col_speed"),
            self.t("col_size"),
            self.t("col_eta"),
            self.t("col_status"),
        ])
        for row_idx in range(self.table_queue.rowCount()):
            scell = self.table_queue.item(row_idx, 6)
            if scell and scell.data(Qt.ItemDataRole.UserRole):
                scell.setText(self._translate_status(str(scell.data(Qt.ItemDataRole.UserRole))))

        self.btn_h_open.setText(self.t("btn_open_file"))
        self.btn_h_reveal.setText(self.t("btn_reveal_folder"))
        self.btn_export_csv.setText(self.t("btn_export_csv"))
        self.btn_h_clear.setText(self.t("btn_clear_hist"))
        self.table_history.setHorizontalHeaderLabels([
            self.t("col_date"), self.t("col_title"), self.t("col_format"), self.t("col_path")
        ])

        # Page 5
        self.lbl_p5_title.setText(self.t("p5_title"))
        self.lbl_p5_desc.setText(self.t("p5_desc"))
        self.lbl_cfg_lang.setText(self.t("lbl_language"))
        self.lbl_cfg_theme.setText(self.t("lbl_theme"))
        self.combo_cfg_theme.setItemText(0, self.t("theme_dark"))
        self.combo_cfg_theme.setItemText(1, self.t("theme_light"))
        self.lbl_cfg_dir.setText(self.t("lbl_dl_dir"))
        self.btn_browse_dir.setText(self.t("btn_browse"))
        self.lbl_cfg_tmpl.setText(self.t("lbl_name_tmpl"))
        for idx, tk in enumerate(TEMPLATE_I18N_KEYS):
            self.combo_cfg_template.setItemText(idx, self.t(tk))
        self.lbl_cfg_workers.setText(self.t("lbl_workers"))
        self.lbl_cfg_speed.setText(self.t("lbl_speed_cap"))
        self.lbl_cfg_proxy.setText(self.t("lbl_proxy"))
        self.lbl_cfg_cookies.setText(self.t("lbl_cookies"))
        self.btn_pick_cookies.setText(self.t("btn_pick_file"))
        self.chk_cfg_subfolders.setText(self.t("chk_subfolders"))
        self.chk_cfg_metadata.setText(self.t("chk_metadata"))
        self.chk_cfg_clipboard.setText(self.t("chk_clipboard"))
        self.btn_save_cfg.setText(self.t("btn_save_settings"))
        self.lbl_card_diag.setText(self.t("card_diagnostics"))

    # ------------------------------------------------------------------
    # General Helpers & Lifecycle
    # ------------------------------------------------------------------

    def open_downloads_folder(self) -> None:
        dl = self.config.get("download_dir", "")
        if dl:
            Path(dl).mkdir(parents=True, exist_ok=True)
            open_path_in_os(dl)

    def append_log(self, message: str) -> None:
        self.txt_console.appendPlainText(message)

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self.download_manager.has_active_tasks():
            ans = QMessageBox.question(
                self,
                self.t("msg_exit_active_title"),
                self.t("msg_exit_active_body"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.download_manager.cancel_all()
        self.converter.cancel()
        event.accept()
