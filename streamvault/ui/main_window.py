"""
Main Qt6 Desktop Application Window for StreamVault.
Implements a native studio interface with multi-threaded download management,
metadata analysis, batch/sequence processing, and offline FFmpeg conversion.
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
from PySide6.QtGui import QAction, QClipboard, QColor, QFont, QPixmap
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

from streamvault import APP_NAME, APP_TITLE, APP_VERSION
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
from streamvault.ui.icons import create_app_icon, make_vector_icon, render_brand_pixmap
from streamvault.ui.theme import STUDIO_DARK_QSS

QUALITY_MAP = {
    "En Iyi Kalite (Otomatik)": "best",
    "2160p (4K Ultra HD)": "2160",
    "1440p (2K QHD)": "1440",
    "1080p (Full HD)": "1080",
    "720p (HD)": "720",
    "480p (SD)": "480",
    "360p (Dusuk Boyut)": "360",
}

FILENAME_TEMPLATE_MAP = {
    "Sadece Medya Basligi": "title",
    "Kanal Adi - Medya Basligi": "uploader_title",
    "Yukleme Tarihi - Medya Basligi": "date_title",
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
    """StreamVault primary studio window."""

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
        self.converter = LocalMediaConverter()
        self._last_converted_file: str = ""
        self._last_clipboard_seen: str = ""
        self._sequence_preview_items: List[Tuple[str, int, int]] = []
        self._row_by_task_id: Dict[str, int] = {}

        self.setWindowTitle(f"{APP_TITLE} v{APP_VERSION} (Portable)")
        self.setWindowIcon(create_app_icon())
        self.resize(1120, 760)
        self.setMinimumSize(960, 660)
        self.setStyleSheet(STUDIO_DARK_QSS)

        self.download_manager = DownloadManager(
            config=self.config,
            on_task_updated=lambda task: self.sig_task_updated.emit(task),
            on_log=lambda msg: self.sig_log_message.emit(msg),
        )

        self._connect_signals()
        self._build_layout()
        self.refresh_history_table()
        self.refresh_diagnostics()
        self._setup_clipboard_watcher()
        self.append_log(f"[SISTEM] {APP_NAME} v{APP_VERSION} hazir. Veri dizini: {self.config.data_dir}")

    def _connect_signals(self) -> None:
        self.sig_task_updated.connect(self._on_task_updated_ui)
        self.sig_log_message.connect(self.append_log)
        self.sig_analysis_ready.connect(self._on_analysis_ready_ui)
        self.sig_analysis_failed.connect(self._on_analysis_failed_ui)
        self.sig_conv_progress.connect(self._on_conv_progress_ui)
        self.sig_conv_finished.connect(self._on_conv_finished_ui)
        self.sig_conv_failed.connect(self._on_conv_failed_ui)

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
                self.lbl_global_status.setText("Panodan medya baglantisi algilandi ve giris alanina yerlestirildi.")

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
        sidebar.setFixedWidth(232)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 18, 14, 16)
        layout.setSpacing(8)

        # Brand Header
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
        lbl_sub = QLabel(f"MEDIA STUDIO v{APP_VERSION}")
        lbl_sub.setObjectName("BrandSubtitle")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)
        brand_row.addLayout(title_col, 1)
        layout.addLayout(brand_row)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("color: #1E293B; background-color: #1E293B; max-height: 1px; margin: 8px 0;")
        layout.addWidget(sep)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)

        nav_specs = [
            ("Medya Indir", "download", 0),
            ("Toplu ve Sirali", "batch", 1),
            ("Ses ve Donusturucu", "audio", 2),
            ("Kuyruk ve Gecmis", "queue", 3),
            ("Ayarlar ve Sistem", "settings", 4),
        ]

        self.nav_buttons: List[QPushButton] = []
        for label, icon_name, page_idx in nav_specs:
            btn = QPushButton(f"  {label}")
            btn.setProperty("navButton", True)
            btn.setCheckable(True)
            btn.setIcon(make_vector_icon(icon_name, "#94A3B8", 18))
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav_group.addButton(btn, page_idx)
            self.nav_buttons.append(btn)
            layout.addWidget(btn)

        self.nav_buttons[0].setChecked(True)
        self.nav_buttons[0].setIcon(make_vector_icon("download", "#38BDF8", 18))
        self.nav_group.idClicked.connect(self._switch_page)

        layout.addStretch(1)

        self.lbl_active_badge = QLabel("Aktif Indirme: 0")
        self.lbl_active_badge.setObjectName("BadgePill")
        self.lbl_active_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.lbl_active_badge)

        btn_open_dl = QPushButton("  Indirilenler Klasoru")
        btn_open_dl.setIcon(make_vector_icon("folder", "#CBD5E1", 17))
        btn_open_dl.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open_dl.clicked.connect(self.open_downloads_folder)
        layout.addWidget(btn_open_dl)

        return sidebar

    def _switch_page(self, index: int) -> None:
        icon_names = ["download", "batch", "audio", "queue", "settings"]
        for idx, btn in enumerate(self.nav_buttons):
            col = "#38BDF8" if idx == index else "#94A3B8"
            btn.setIcon(make_vector_icon(icon_names[idx], col, 18))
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

        self.lbl_global_status = QLabel("Hazir. Indirmek veya donusturmek istediginiz medyayi secin.")
        self.lbl_global_status.setProperty("muted", True)
        bar_row.addWidget(self.lbl_global_status, 1)

        self.global_progress = QProgressBar()
        self.global_progress.setFixedWidth(210)
        self.global_progress.setFixedHeight(16)
        self.global_progress.setRange(0, 100)
        self.global_progress.setValue(0)
        bar_row.addWidget(self.global_progress)

        self.btn_toggle_console = QPushButton("  Teknik Gunluk")
        self.btn_toggle_console.setIcon(make_vector_icon("terminal", "#CBD5E1", 16))
        self.btn_toggle_console.setCheckable(True)
        self.btn_toggle_console.clicked.connect(self._toggle_console)
        bar_row.addWidget(self.btn_toggle_console)

        self.btn_stop_all_footer = QPushButton("  Tumunu Durdur")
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
        btn_copy_log = QPushButton("Gunlugu Kopyala")
        btn_copy_log.clicked.connect(lambda: QApplication.clipboard().setText(self.txt_console.toPlainText()))
        btn_clear_log = QPushButton("Gunlugu Temizle")
        btn_clear_log.clicked.connect(self.txt_console.clear)
        console_btns.addWidget(btn_copy_log)
        console_btns.addWidget(btn_clear_log)
        console_layout.addLayout(console_btns)

        self.console_container.setVisible(False)
        vbox.addWidget(self.console_container)

        return panel

    def _toggle_console(self, checked: bool) -> None:
        self.console_container.setVisible(checked)

    # ------------------------------------------------------------------
    # Page 1: Single / Playlist Media Download & Analyzer
    # ------------------------------------------------------------------

    def _build_single_download_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 20, 24, 16)
        vbox.setSpacing(14)

        hdr = QLabel("Medya Indirme Studyosu")
        hdr.setProperty("sectionTitle", True)
        desc = QLabel(
            "Tekil video, ses akisi veya oynatma listesi baglantisini analiz edin, "
            "cozunurluk ve kapsayici formatini secerek indirme kuyruguna ekleyin."
        )
        desc.setProperty("sectionDesc", True)
        desc.setWordWrap(True)
        vbox.addWidget(hdr)
        vbox.addWidget(desc)

        # URL Card
        url_card = QFrame()
        url_card.setProperty("card", True)
        url_layout = QVBoxLayout(url_card)
        url_layout.setContentsMargins(16, 14, 16, 14)
        url_layout.setSpacing(10)

        lbl_url = QLabel("Kaynak Baglantisi (URL)")
        lbl_url.setProperty("cardHeader", True)
        url_layout.addWidget(lbl_url)

        url_row = QHBoxLayout()
        url_row.setSpacing(8)
        self.input_single_url = QLineEdit()
        self.input_single_url.setPlaceholderText("https://www.youtube.com/watch?v=... veya dogrudan medya akis baglantisi")
        self.input_single_url.setMinimumHeight(36)
        self.input_single_url.returnPressed.connect(self.start_url_analysis)
        url_row.addWidget(self.input_single_url, 1)

        btn_paste = QPushButton("Yapistir")
        btn_paste.setMinimumHeight(36)
        btn_paste.clicked.connect(self._paste_to_single_url)
        url_row.addWidget(btn_paste)

        self.btn_analyze = QPushButton("  Analiz Et")
        self.btn_analyze.setMinimumHeight(36)
        self.btn_analyze.setIcon(make_vector_icon("search", "#E2E8F0", 16))
        self.btn_analyze.clicked.connect(self.start_url_analysis)
        url_row.addWidget(self.btn_analyze)

        url_layout.addLayout(url_row)
        vbox.addWidget(url_card)

        # Metadata Preview Card
        self.preview_card = QFrame()
        self.preview_card.setObjectName("PreviewCard")
        prev_hbox = QHBoxLayout(self.preview_card)
        prev_hbox.setContentsMargins(14, 12, 14, 12)
        prev_hbox.setSpacing(14)

        self.lbl_thumb = QLabel("ONIZLEME YOK")
        self.lbl_thumb.setFixedSize(192, 108)
        self.lbl_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_thumb.setStyleSheet(
            "background-color: #0B0F17; border: 1px solid #1E293B; border-radius: 6px; color: #64748B; font-size: 11px; font-weight: 700;"
        )
        prev_hbox.addWidget(self.lbl_thumb)

        meta_col = QVBoxLayout()
        meta_col.setSpacing(4)
        self.lbl_meta_title = QLabel("Henuz medya analiz edilmedi")
        self.lbl_meta_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #F8FAFC;")
        self.lbl_meta_title.setWordWrap(True)

        self.lbl_meta_sub = QLabel("Baglantiyi analiz etmeden dogrudan kuyruga da ekleyebilirsiniz.")
        self.lbl_meta_sub.setProperty("muted", True)
        self.lbl_meta_sub.setWordWrap(True)

        self.lbl_meta_formats = QLabel("Kaynak: --  |  Sure: --:--  |  Mevcut Cozunurlukler: --")
        self.lbl_meta_formats.setStyleSheet("color: #38BDF8; font-size: 12px; font-weight: 600;")

        meta_col.addWidget(self.lbl_meta_title)
        meta_col.addWidget(self.lbl_meta_sub)
        meta_col.addStretch(1)
        meta_col.addWidget(self.lbl_meta_formats)
        prev_hbox.addLayout(meta_col, 1)
        vbox.addWidget(self.preview_card)

        # Format & Options Card
        opts_card = QFrame()
        opts_card.setProperty("card", True)
        opts_grid = QGridLayout(opts_card)
        opts_grid.setContentsMargins(16, 14, 16, 14)
        opts_grid.setHorizontalSpacing(14)
        opts_grid.setVerticalSpacing(10)

        opts_grid.addWidget(QLabel("Indirme Modu:"), 0, 0)
        self.combo_single_mode = QComboBox()
        self.combo_single_mode.addItems(["Video + Ses", "Sadece Ses (Ses Ayristirma)"])
        self.combo_single_mode.currentIndexChanged.connect(self._on_single_mode_changed)
        opts_grid.addWidget(self.combo_single_mode, 0, 1)

        opts_grid.addWidget(QLabel("Video Cozunurlugu:"), 0, 2)
        self.combo_single_quality = QComboBox()
        self.combo_single_quality.addItems(list(QUALITY_MAP.keys()))
        opts_grid.addWidget(self.combo_single_quality, 0, 3)

        opts_grid.addWidget(QLabel("Kapsayici / Codec:"), 1, 0)
        self.combo_single_container = QComboBox()
        self.combo_single_container.addItems(["MP4", "MKV", "WEBM"])
        opts_grid.addWidget(self.combo_single_container, 1, 1)

        opts_grid.addWidget(QLabel("Ozel Dosya Adi (Opsiyonel):"), 1, 2)
        self.input_single_filename = QLineEdit()
        self.input_single_filename.setPlaceholderText("Bos birakilirsa orijinal medya basligi kullanilir")
        opts_grid.addWidget(self.input_single_filename, 1, 3)

        opts_grid.addWidget(QLabel("Kesit Baslangic (Opsiyonel):"), 2, 0)
        self.input_clip_start = QLineEdit()
        self.input_clip_start.setPlaceholderText("00:00:00")
        opts_grid.addWidget(self.input_clip_start, 2, 1)

        opts_grid.addWidget(QLabel("Kesit Bitis (Opsiyonel):"), 2, 2)
        self.input_clip_end = QLineEdit()
        self.input_clip_end.setPlaceholderText("00:02:30")
        opts_grid.addWidget(self.input_clip_end, 2, 3)

        checks_row = QHBoxLayout()
        self.chk_single_playlist = QCheckBox("Oynatma listesi baglantisi ise tum listeyi indir")
        self.chk_single_subs = QCheckBox("Mevcut altyazilari indir (TR / EN)")
        checks_row.addWidget(self.chk_single_playlist)
        checks_row.addWidget(self.chk_single_subs)
        checks_row.addStretch(1)
        opts_grid.addLayout(checks_row, 3, 0, 1, 4)

        opts_grid.setColumnStretch(1, 1)
        opts_grid.setColumnStretch(3, 1)
        vbox.addWidget(opts_card)

        self.btn_enqueue_single = QPushButton("  Kuyruga Ekle ve Indirmeyi Baslat")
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
            QMessageBox.warning(self, "Eksik Bilgi", "Lutfen analiz edilecek medya baglantisini girin.")
            return

        self.btn_analyze.setEnabled(False)
        self.btn_analyze.setText("Analiz Ediliyor...")
        self.lbl_global_status.setText("Medya ust verileri sorgulaniyor...")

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
        self.btn_analyze.setText("  Analiz Et")

        self.lbl_meta_title.setText(analysis.title)
        pl_note = f"Oynatma Listesi ({analysis.entry_count} Oge)" if analysis.is_playlist else "Tekil Medya"
        self.lbl_meta_sub.setText(f"Yayinci / Kanal: {analysis.uploader}   |   Tur: {pl_note}")

        res_str = ", ".join(f"{h}p" for h in analysis.available_heights[:6]) if analysis.available_heights else "Otomatik Akis"
        self.lbl_meta_formats.setText(
            f"Cozumleyici: {analysis.extractor}   |   Sure: {analysis.duration_str}   |   Cozunurlukler: {res_str}"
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
                self.lbl_thumb.setText("ONIZLEME HAZIR")
        else:
            self.lbl_thumb.setPixmap(QPixmap())
            self.lbl_thumb.setText(analysis.extractor.upper()[:14])

        self.lbl_global_status.setText(f"Analiz tamamlandi: {analysis.title}")

    def _on_analysis_failed_ui(self, error_msg: str) -> None:
        self.btn_analyze.setEnabled(True)
        self.btn_analyze.setText("  Analiz Et")
        self.lbl_meta_title.setText("Analiz sirasinda bilgi alinamadi")
        self.lbl_meta_sub.setText(error_msg)
        self.lbl_global_status.setText("Analiz tamamlanamadi; dogrudan indirmeyi deneyebilirsiniz.")

    def enqueue_single_download(self) -> None:
        url = self.input_single_url.text().strip()
        if not url:
            QMessageBox.warning(self, "Eksik Bilgi", "Lutfen indirilecek medya baglantisini girin.")
            return

        clip_s = self.input_clip_start.text().strip()
        clip_e = self.input_clip_end.text().strip()
        try:
            if clip_s:
                validate_timestamp(clip_s)
            if clip_e:
                validate_timestamp(clip_e)
        except ValueError as err:
            QMessageBox.warning(self, "Gecersiz Zaman Araligi", str(err))
            return

        audio_only = self.combo_single_mode.currentIndex() == 1
        container_choice = self.combo_single_container.currentText()
        quality_code = QUALITY_MAP.get(self.combo_single_quality.currentText(), "best")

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
        if known_title in ("Henuz medya analiz edilmedi", "Analiz sirasinda bilgi alinamadi"):
            known_title = "Baglanti Bekleniyor"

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
            clip_start=clip_s,
            clip_end=clip_e,
        )
        added = self.download_manager.enqueue(task)
        self.lbl_global_status.setText(f"{len(added)} oge indirme kuyruguna eklendi.")
        self.nav_buttons[3].click()

    # ------------------------------------------------------------------
    # Page 2: Batch List & Parametric URL Sequence
    # ------------------------------------------------------------------

    def _build_batch_sequence_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 20, 24, 16)
        vbox.setSpacing(12)

        hdr = QLabel("Toplu ve Parametrik Indirme")
        hdr.setProperty("sectionTitle", True)
        desc = QLabel(
            "Birden fazla baglantiyi tek seferde kuyruga aktarin veya ardisik numarali medya "
            "adreslerinden otomatik URL serisi olusturun."
        )
        desc.setProperty("sectionDesc", True)
        vbox.addWidget(hdr)
        vbox.addWidget(desc)

        tabs = QTabWidget()

        # Sub-tab 1: Multi-URL Batch
        tab_multi = QWidget()
        m_vbox = QVBoxLayout(tab_multi)
        m_vbox.setContentsMargins(16, 14, 16, 14)
        m_vbox.setSpacing(10)

        top_tools = QHBoxLayout()
        top_tools.addWidget(QLabel("Her satira bir medya baglantisi girin:"))
        top_tools.addStretch(1)

        btn_load_txt = QPushButton("TXT Dosyasindan Yukle")
        btn_load_txt.clicked.connect(self._import_batch_txt)
        btn_paste_batch = QPushButton("Panodan Ekle")
        btn_paste_batch.clicked.connect(self._paste_batch_urls)
        btn_clear_batch = QPushButton("Temizle")
        btn_clear_batch.clicked.connect(lambda: self.txt_batch_urls.clear())

        top_tools.addWidget(btn_load_txt)
        top_tools.addWidget(btn_paste_batch)
        top_tools.addWidget(btn_clear_batch)
        m_vbox.addLayout(top_tools)

        self.txt_batch_urls = QPlainTextEdit()
        self.txt_batch_urls.setPlaceholderText(
            "https://www.youtube.com/watch?v=...\nhttps://vimeo.com/...\nhttps://example.org/media/file.mp4"
        )
        m_vbox.addWidget(self.txt_batch_urls, 1)

        b_opts = QHBoxLayout()
        b_opts.addWidget(QLabel("Cikti Formati:"))
        self.combo_batch_profile = QComboBox()
        self.combo_batch_profile.addItems([
            "Video MP4 - En Iyi Kalite",
            "Video MP4 - 1080p Full HD",
            "Video MP4 - 720p HD",
            "Video MKV - En Iyi Kalite",
            "Ses MP3 - 320 kbps",
            "Ses MP3 - 192 kbps",
            "Ses FLAC - Kayipsiz",
        ])
        b_opts.addWidget(self.combo_batch_profile)
        b_opts.addStretch(1)

        btn_start_batch = QPushButton("  Tum Listeyi Kuyruga Ekle")
        btn_start_batch.setProperty("btnRole", "primary")
        btn_start_batch.setMinimumHeight(38)
        btn_start_batch.setIcon(make_vector_icon("batch", "#FFFFFF", 17))
        btn_start_batch.clicked.connect(self.enqueue_batch_urls)
        b_opts.addWidget(btn_start_batch)
        m_vbox.addLayout(b_opts)

        tabs.addTab(tab_multi, "Coklu Baglanti Listesi")

        # Sub-tab 2: Parametric Sequence Generator
        tab_seq = QWidget()
        s_vbox = QVBoxLayout(tab_seq)
        s_vbox.setContentsMargins(16, 14, 16, 14)
        s_vbox.setSpacing(10)

        seq_row = QHBoxLayout()
        self.input_seq_url = QLineEdit()
        self.input_seq_url.setPlaceholderText(
            "Ornek: https://arsiv.ornek.org/egitim/modul-01/ders-01.mp4 veya https://site.com/koleksiyon-s01e01"
        )
        self.input_seq_url.setMinimumHeight(34)
        self.input_seq_url.textChanged.connect(self._auto_parse_sequence_url)
        seq_row.addWidget(self.input_seq_url, 1)

        btn_parse_seq = QPushButton("Sablonu Cozumle")
        btn_parse_seq.setMinimumHeight(34)
        btn_parse_seq.clicked.connect(self._auto_parse_sequence_url)
        seq_row.addWidget(btn_parse_seq)
        s_vbox.addLayout(seq_row)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        grid.addWidget(QLabel("Koleksiyon / Klasor Adi:"), 0, 0)
        self.input_seq_name = QLineEdit("Koleksiyon")
        grid.addWidget(self.input_seq_name, 0, 1, 1, 3)

        self.lbl_seq_status = QLabel("Sablon Durumu: Ornek baglanti bekleniyor.")
        self.lbl_seq_status.setStyleSheet("color: #38BDF8; font-weight: 600;")
        grid.addWidget(self.lbl_seq_status, 0, 4, 1, 4)

        grid.addWidget(QLabel("Baslangic Grubu/Sezon:"), 1, 0)
        self.spin_g_start = QSpinBox()
        self.spin_g_start.setRange(1, 999)
        self.spin_g_start.setValue(1)
        grid.addWidget(self.spin_g_start, 1, 1)

        grid.addWidget(QLabel("Baslangic Bolumu/No:"), 1, 2)
        self.spin_i_start = QSpinBox()
        self.spin_i_start.setRange(1, 9999)
        self.spin_i_start.setValue(1)
        grid.addWidget(self.spin_i_start, 1, 3)

        grid.addWidget(QLabel("Bitis Grubu/Sezon:"), 1, 4)
        self.spin_g_end = QSpinBox()
        self.spin_g_end.setRange(1, 999)
        self.spin_g_end.setValue(1)
        grid.addWidget(self.spin_g_end, 1, 5)

        grid.addWidget(QLabel("Bitis Bolumu/No:"), 1, 6)
        self.spin_i_end = QSpinBox()
        self.spin_i_end.setRange(1, 9999)
        self.spin_i_end.setValue(5)
        grid.addWidget(self.spin_i_end, 1, 7)

        s_vbox.addLayout(grid)

        self.table_seq_preview = QTableWidget(0, 3)
        self.table_seq_preview.setHorizontalHeaderLabels(["Sira", "Kaydedilecek Dosya Adi", "Hedef Baglanti"])
        self.table_seq_preview.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table_seq_preview.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table_seq_preview.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table_seq_preview.verticalHeader().setVisible(False)
        self.table_seq_preview.setAlternatingRowColors(True)
        self.table_seq_preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        s_vbox.addWidget(self.table_seq_preview, 1)

        seq_actions = QHBoxLayout()
        btn_preview_seq = QPushButton("Seriyi Tabloda Onizle")
        btn_preview_seq.clicked.connect(self.preview_url_sequence)
        seq_actions.addWidget(btn_preview_seq)
        seq_actions.addStretch(1)

        btn_enqueue_seq = QPushButton("  Olusturulan Seriyi Kuyruga Ekle")
        btn_enqueue_seq.setProperty("btnRole", "success")
        btn_enqueue_seq.setMinimumHeight(38)
        btn_enqueue_seq.clicked.connect(self.enqueue_url_sequence)
        seq_actions.addWidget(btn_enqueue_seq)
        s_vbox.addLayout(seq_actions)

        tabs.addTab(tab_seq, "Parametrik URL Serisi")
        vbox.addWidget(tabs, 1)
        return page

    def _import_batch_txt(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Baglanti Listesi Sec",
            "",
            "Metin Dosyalari (*.txt);;Tum Dosyalar (*.*)",
        )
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
            QMessageBox.warning(self, "Bos Liste", "Lutfen en az bir gecerli medya baglantisi girin.")
            return

        prof = self.combo_batch_profile.currentText()
        mode = "audio" if prof.startswith("Ses") else "video"
        quality = "1080" if "1080p" in prof else ("720" if "720p" in prof else "best")
        container = "mkv" if "MKV" in prof else "mp4"
        acodec = "flac" if "FLAC" in prof else "mp3"
        abitrate = "320" if "320" in prof else "192"

        total_added = 0
        for link in lines:
            task = DownloadTask(
                url=link,
                mode=mode,
                quality=quality,
                container=container,
                audio_codec=acodec,
                audio_bitrate=abitrate,
            )
            total_added += len(self.download_manager.enqueue(task))

        self.lbl_global_status.setText(f"Toplu listeden {total_added} oge kuyruga eklendi.")
        self.nav_buttons[3].click()

    def _auto_parse_sequence_url(self) -> None:
        url = self.input_seq_url.text().strip()
        if len(url) < 8:
            return
        tmpl, g_val, i_val, clean_name = parse_sequence_template(url)
        if tmpl and i_val is not None:
            gv = g_val or 1
            self.input_seq_name.setText(clean_name)
            self.spin_g_start.setValue(gv)
            self.spin_g_end.setValue(gv)
            self.spin_i_start.setValue(i_val)
            self.spin_i_end.setValue(min(9999, i_val + 4))
            self.lbl_seq_status.setText(f"Sablon Algilandi: {clean_name} (Grup {gv}, Baslangic {i_val})")
        else:
            self.lbl_seq_status.setText("Sablon Durumu: Baglantida ardisik numara algilanamadi.")

    def preview_url_sequence(self) -> bool:
        url = self.input_seq_url.text().strip()
        tmpl, _, _, _ = parse_sequence_template(url)
        if not tmpl:
            QMessageBox.warning(self, "Sablon Hatasi", "Girilen baglantidan ardisik numara sablonu cikarilamadi.")
            return False

        gs, is_ = self.spin_g_start.value(), self.spin_i_start.value()
        ge, ie = self.spin_g_end.value(), self.spin_i_end.value()
        if (ge < gs) or (ge == gs and ie < is_):
            QMessageBox.warning(self, "Aralik Hatasi", "Bitis degerleri baslangic degerlerinden kucuk olamaz.")
            return False

        items = expand_url_sequence(tmpl, gs, is_, ge, ie)
        self._sequence_preview_items = items
        col_name = sanitize_filename(self.input_seq_name.text().strip(), "Koleksiyon")

        self.table_seq_preview.setRowCount(len(items))
        for row_idx, (gen_url, g_num, i_num) in enumerate(items):
            fname = f"{col_name}_G{g_num:02d}_B{i_num:02d}"
            self.table_seq_preview.setItem(row_idx, 0, QTableWidgetItem(str(row_idx + 1)))
            self.table_seq_preview.setItem(row_idx, 1, QTableWidgetItem(fname))
            self.table_seq_preview.setItem(row_idx, 2, QTableWidgetItem(gen_url))

        self.lbl_seq_status.setText(f"{len(items)} baglanti uretildi ve onizlemeye hazir.")
        return True

    def enqueue_url_sequence(self) -> None:
        if not self._sequence_preview_items:
            if not self.preview_url_sequence():
                return
        if not self._sequence_preview_items:
            return

        col_name = sanitize_filename(self.input_seq_name.text().strip(), "Koleksiyon")
        for gen_url, g_num, i_num in self._sequence_preview_items:
            fname = f"{col_name}_G{g_num:02d}_B{i_num:02d}"
            sub = os.path.join(col_name, f"Grup_{g_num:02d}")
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

        count = len(self._sequence_preview_items)
        self._sequence_preview_items = []
        self.lbl_global_status.setText(f"{count} sirali baglanti kuyruga eklendi.")
        self.nav_buttons[3].click()

    # ------------------------------------------------------------------
    # Page 3: Audio Studio & Offline Local FFmpeg Converter
    # ------------------------------------------------------------------

    def _build_audio_converter_page(self) -> QWidget:
        page = QWidget()
        vbox = QVBoxLayout(page)
        vbox.setContentsMargins(24, 20, 24, 16)
        vbox.setSpacing(14)

        hdr = QLabel("Ses Studyosu ve Yerel Donusturucu")
        hdr.setProperty("sectionTitle", True)
        desc = QLabel(
            "Cevrimici kaynaklardan (YouTube, SoundCloud, Spotify parca/album/liste) yuksek kaliteli ses "
            "ayristirin veya bilgisayarinizdaki medya dosyalarini cevrimdisi FFmpeg motoruyla donusturun."
        )
        desc.setProperty("sectionDesc", True)
        desc.setWordWrap(True)
        vbox.addWidget(hdr)
        vbox.addWidget(desc)

        # Card 1: Online Audio Extractor
        online_card = QFrame()
        online_card.setProperty("card", True)
        o_vbox = QVBoxLayout(online_card)
        o_vbox.setContentsMargins(16, 14, 16, 14)
        o_vbox.setSpacing(10)

        o_title = QLabel("Cevrimici Ses ve Muzik Ayristirici")
        o_title.setProperty("cardHeader", True)
        o_vbox.addWidget(o_title)

        self.input_audio_url = QLineEdit()
        self.input_audio_url.setMinimumHeight(36)
        self.input_audio_url.setPlaceholderText(
            "https://open.spotify.com/track/... veya playlist/... veya https://www.youtube.com/watch?v=..."
        )
        o_vbox.addWidget(self.input_audio_url)

        o_opts = QHBoxLayout()
        o_opts.setSpacing(12)
        o_opts.addWidget(QLabel("Ses Formati:"))
        self.combo_audio_codec = QComboBox()
        self.combo_audio_codec.addItems(["MP3", "FLAC", "WAV", "M4A", "OPUS"])
        o_opts.addWidget(self.combo_audio_codec)

        o_opts.addWidget(QLabel("Bit Hizi (Bitrate):"))
        self.combo_audio_bitrate = QComboBox()
        self.combo_audio_bitrate.addItems(["320 kbps", "256 kbps", "192 kbps", "128 kbps"])
        self.combo_audio_bitrate.setCurrentIndex(0)
        o_opts.addWidget(self.combo_audio_bitrate)

        self.chk_audio_playlist = QCheckBox("Oynatma listesinin tamamini indir")
        self.chk_audio_playlist.setChecked(True)
        o_opts.addWidget(self.chk_audio_playlist)
        o_opts.addStretch(1)

        btn_dl_audio = QPushButton("  Ses Olarak Indir")
        btn_dl_audio.setProperty("btnRole", "primary")
        btn_dl_audio.setMinimumHeight(38)
        btn_dl_audio.setIcon(make_vector_icon("audio", "#FFFFFF", 17))
        btn_dl_audio.clicked.connect(self.enqueue_audio_extraction)
        o_opts.addWidget(btn_dl_audio)
        o_vbox.addLayout(o_opts)
        vbox.addWidget(online_card)

        # Card 2: Offline Local File Converter
        conv_card = QFrame()
        conv_card.setProperty("card", True)
        c_vbox = QVBoxLayout(conv_card)
        c_vbox.setContentsMargins(16, 14, 16, 14)
        c_vbox.setSpacing(10)

        c_title = QLabel("Yerel Medya Dosyasi Donusturucu (Cevrimdisi Yerlesik FFmpeg)")
        c_title.setProperty("cardHeader", True)
        c_vbox.addWidget(c_title)

        file_row = QHBoxLayout()
        self.input_local_file = QLineEdit()
        self.input_local_file.setMinimumHeight(35)
        self.input_local_file.setPlaceholderText("Bilgisayarinizdan video veya ses dosyasi secin (.mp4, .mkv, .webm, .mov, .wav, .flac...)")
        file_row.addWidget(self.input_local_file, 1)

        btn_pick_local = QPushButton("Dosya Sec")
        btn_pick_local.setMinimumHeight(35)
        btn_pick_local.clicked.connect(self._pick_local_media_file)
        file_row.addWidget(btn_pick_local)
        c_vbox.addLayout(file_row)

        c_opts = QHBoxLayout()
        c_opts.setSpacing(12)
        c_opts.addWidget(QLabel("Hedef Profil:"))
        self.combo_conv_preset = QComboBox()
        self.combo_conv_preset.addItems(list(SUPPORTED_CONVERSIONS.keys()))
        self.combo_conv_preset.setMinimumWidth(230)
        c_opts.addWidget(self.combo_conv_preset)
        c_opts.addStretch(1)

        self.btn_start_conv = QPushButton("Donusturmeyi Baslat")
        self.btn_start_conv.setProperty("btnRole", "success")
        self.btn_start_conv.setMinimumHeight(36)
        self.btn_start_conv.clicked.connect(self.start_local_conversion)
        c_opts.addWidget(self.btn_start_conv)

        self.btn_cancel_conv = QPushButton("Iptal")
        self.btn_cancel_conv.setProperty("btnRole", "danger")
        self.btn_cancel_conv.setMinimumHeight(36)
        self.btn_cancel_conv.setEnabled(False)
        self.btn_cancel_conv.clicked.connect(self.converter.cancel)
        c_opts.addWidget(self.btn_cancel_conv)

        self.btn_reveal_conv = QPushButton("Ciktiyi Goster")
        self.btn_reveal_conv.setMinimumHeight(36)
        self.btn_reveal_conv.setEnabled(False)
        self.btn_reveal_conv.clicked.connect(
            lambda: open_path_in_os(self._last_converted_file, reveal_in_folder=True)
        )
        c_opts.addWidget(self.btn_reveal_conv)
        c_vbox.addLayout(c_opts)

        self.conv_progress = QProgressBar()
        self.conv_progress.setRange(0, 100)
        self.conv_progress.setValue(0)
        self.conv_progress.setFixedHeight(16)
        c_vbox.addWidget(self.conv_progress)

        self.lbl_conv_status = QLabel("Hazir. Cevrimdisi donusturme internet baglantisi gerektirmez.")
        self.lbl_conv_status.setProperty("muted", True)
        c_vbox.addWidget(self.lbl_conv_status)

        vbox.addWidget(conv_card)
        vbox.addStretch(1)
        return page

    def enqueue_audio_extraction(self) -> None:
        url = self.input_audio_url.text().strip()
        if not url:
            QMessageBox.warning(self, "Eksik Bilgi", "Lutfen bir video, muzik veya Spotify baglantisi girin.")
            return

        codec = self.combo_audio_codec.currentText().strip().lower()
        bitrate = self.combo_audio_bitrate.currentText().split()[0].strip()

        task = DownloadTask(
            url=url,
            mode="audio",
            audio_codec=codec,
            audio_bitrate=bitrate,
            allow_playlist=self.chk_audio_playlist.isChecked(),
        )
        added = self.download_manager.enqueue(task)
        self.lbl_global_status.setText(f"{len(added)} ses gorevi kuyruga eklendi.")
        self.nav_buttons[3].click()

    def _pick_local_media_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Donusturulecek Medya Dosyasini Sec",
            self.config.get("download_dir", ""),
            "Medya Dosyalari (*.mp4 *.mkv *.webm *.mov *.avi *.flv *.ts *.mp3 *.m4a *.wav *.flac *.ogg *.opus);;Tum Dosyalar (*.*)",
        )
        if path:
            self.input_local_file.setText(path)

    def start_local_conversion(self) -> None:
        src = self.input_local_file.text().strip()
        if not src or not os.path.isfile(src):
            QMessageBox.warning(self, "Dosya Bulunamadi", "Lutfen gecerli bir yerel medya dosyasi secin.")
            return

        preset = self.combo_conv_preset.currentText()
        out_base = Path(self.config.get("download_dir"))
        out_dir = str(out_base / "Donusturulenler") if self.config.get("organize_subfolders", True) else str(out_base)

        self.btn_start_conv.setEnabled(False)
        self.btn_cancel_conv.setEnabled(True)
        self.btn_reveal_conv.setEnabled(False)
        self.conv_progress.setValue(0)
        self.lbl_conv_status.setText("Donusturme baslatildi...")

        def worker() -> None:
            try:
                out_file = self.converter.convert_file(
                    input_path=src,
                    output_dir=out_dir,
                    preset_label=preset,
                    on_progress=lambda ratio, txt: self.sig_conv_progress.emit(ratio, txt),
                    on_log=lambda msg: self.sig_log_message.emit(msg),
                )
                self.sig_conv_finished.emit(out_file)
            except Exception as exc:
                self.sig_conv_failed.emit(str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _on_conv_progress_ui(self, ratio: float, status_txt: str) -> None:
        self.conv_progress.setValue(int(ratio * 100))
        self.lbl_conv_status.setText(status_txt)

    def _on_conv_finished_ui(self, out_file: str) -> None:
        self._last_converted_file = out_file
        self.btn_start_conv.setEnabled(True)
        self.btn_cancel_conv.setEnabled(False)
        self.btn_reveal_conv.setEnabled(True)
        self.conv_progress.setValue(100)
        self.lbl_conv_status.setText(f"Tamamlandi: {out_file}")
        self.config.append_history(
            title=Path(out_file).name,
            source_url="Yerel Dosya Donusumu",
            output_path=out_file,
            media_type=self.combo_conv_preset.currentText(),
            status="Tamamlandi",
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
        vbox.setContentsMargins(24, 20, 24, 16)
        vbox.setSpacing(12)

        hdr = QLabel("Indirme Kuyrugu ve Gecmis")
        hdr.setProperty("sectionTitle", True)
        desc = QLabel(
            "Aktif indirmeleri canli hiz, boyut ve ilerleme durumuyla izleyin; tamamlanan dosyalari dogrudan acin."
        )
        desc.setProperty("sectionDesc", True)
        vbox.addWidget(hdr)
        vbox.addWidget(desc)

        self.queue_tabs = QTabWidget()

        # Tab 1: Active Queue
        q_tab = QWidget()
        q_vbox = QVBoxLayout(q_tab)
        q_vbox.setContentsMargins(14, 12, 14, 12)
        q_vbox.setSpacing(10)

        q_tools = QHBoxLayout()
        btn_open_file = QPushButton("Dosyayi Ac")
        btn_open_file.clicked.connect(lambda: self._open_selected_queue_item(reveal=False))
        btn_reveal_file = QPushButton("Klasorde Goster")
        btn_reveal_file.clicked.connect(lambda: self._open_selected_queue_item(reveal=True))
        btn_retry_sel = QPushButton("Secileni Tekrar Dene")
        btn_retry_sel.clicked.connect(self._retry_selected_queue_item)
        btn_cancel_sel = QPushButton("Secileni Durdur")
        btn_cancel_sel.setProperty("btnRole", "danger")
        btn_cancel_sel.clicked.connect(self._cancel_selected_queue_item)
        btn_clear_done = QPushButton("Tamamlananlari Temizle")
        btn_clear_done.clicked.connect(self._clear_finished_queue_items)

        q_tools.addWidget(btn_open_file)
        q_tools.addWidget(btn_reveal_file)
        q_tools.addWidget(btn_retry_sel)
        q_tools.addWidget(btn_cancel_sel)
        q_tools.addStretch(1)
        q_tools.addWidget(btn_clear_done)
        q_vbox.addLayout(q_tools)

        self.table_queue = QTableWidget(0, 7)
        self.table_queue.setHorizontalHeaderLabels([
            "Medya Basligi", "Format", "Ilerleme", "Hiz", "Boyut", "Kalan", "Durum"
        ])
        qh = self.table_queue.horizontalHeader()
        qh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        qh.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        qh.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table_queue.setColumnWidth(2, 155)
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

        self.queue_tabs.addTab(q_tab, "Aktif Kuyruk")

        # Tab 2: Persistent History
        h_tab = QWidget()
        h_vbox = QVBoxLayout(h_tab)
        h_vbox.setContentsMargins(14, 12, 14, 12)
        h_vbox.setSpacing(10)

        h_tools = QHBoxLayout()
        btn_h_open = QPushButton("Dosyayi Ac")
        btn_h_open.clicked.connect(lambda: self._open_selected_history_item(reveal=False))
        btn_h_reveal = QPushButton("Klasorde Goster")
        btn_h_reveal.clicked.connect(lambda: self._open_selected_history_item(reveal=True))
        btn_h_clear = QPushButton("Gecmisi Temizle")
        btn_h_clear.clicked.connect(self._clear_history)

        h_tools.addWidget(btn_h_open)
        h_tools.addWidget(btn_h_reveal)
        h_tools.addStretch(1)
        h_tools.addWidget(btn_h_clear)
        h_vbox.addLayout(h_tools)

        self.table_history = QTableWidget(0, 4)
        self.table_history.setHorizontalHeaderLabels(["Tarih", "Baslik", "Tur / Format", "Kayit Yolu"])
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

        self.queue_tabs.addTab(h_tab, "Indirme Gecmisi")
        vbox.addWidget(self.queue_tabs, 1)
        return page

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
            self.table_queue.setItem(row, 6, QTableWidgetItem(task.status))

        title_cell = self.table_queue.item(row, 0)
        if title_cell:
            title_cell.setText(task.title)
            if task.error_message:
                title_cell.setToolTip(task.error_message)
            elif task.output_path:
                title_cell.setToolTip(task.output_path)

        wrap = self.table_queue.cellWidget(row, 2)
        if wrap:
            bar = wrap.findChild(QProgressBar)
            if bar:
                bar.setValue(int(task.progress * 100))

        for col_idx, val in ((3, task.speed_text), (4, task.size_text), (5, task.eta_text), (6, task.status)):
            cell = self.table_queue.item(row, col_idx)
            if cell:
                cell.setText(val)

        status_cell = self.table_queue.item(row, 6)
        if status_cell:
            color_map = {
                "Tamamlandi": "#10B981",
                "Indiriliyor": "#38BDF8",
                "Isleniyor": "#F59E0B",
                "Hata": "#EF4444",
                "Iptal Edildi": "#94A3B8",
            }
            status_cell.setForeground(QColor(color_map.get(task.status, "#CBD5E1")))
            if task.error_message:
                status_cell.setToolTip(task.error_message)

        self._refresh_global_progress()
        if task.status == "Tamamlandi":
            self.refresh_history_table()

    def _refresh_global_progress(self) -> None:
        all_tasks = self.download_manager.get_all_tasks()
        active = [
            t for t in all_tasks
            if t.status in ("Bekliyor", "Cozumleniyor", "Indiriliyor", "Isleniyor")
        ]
        self.lbl_active_badge.setText(f"Aktif Indirme: {len(active)}")

        if active:
            avg = sum(t.progress for t in active) / len(active)
            self.global_progress.setValue(int(avg * 100))
            lead = active[0]
            self.lbl_global_status.setText(
                f"{lead.status}: {lead.title[:58]} ({lead.speed_text})"
            )
        else:
            if all_tasks and all(t.status == "Tamamlandi" for t in all_tasks):
                self.global_progress.setValue(100)
                self.lbl_global_status.setText("Kuyruktaki tum islemler tamamlandi.")
            else:
                self.global_progress.setValue(0)

    def _selected_queue_task_ids(self) -> List[str]:
        rows = sorted({idx.row() for idx in self.table_queue.selectedIndexes()})
        ids: List[str] = []
        for r in rows:
            item = self.table_queue.item(r, 0)
            if item:
                tid = item.data(Qt.ItemDataRole.UserRole)
                if tid:
                    ids.append(str(tid))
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
        else:
            QMessageBox.information(self, "Dosya Hazir Degil", "Secilen ogenin cikti dosyasi henuz mevcut degil.")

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
        else:
            QMessageBox.warning(self, "Dosya Bulunamadi", "Kayitli dosya diskten tasinmis veya silinmis.")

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
        vbox.setContentsMargins(24, 20, 24, 16)
        vbox.setSpacing(14)

        hdr = QLabel("Ayarlar ve Sistem Tanilama")
        hdr.setProperty("sectionTitle", True)
        desc = QLabel(
            "Tasinabilir depolama dizinini, eszamanli is parcacigi sayisini, ag kurallarini "
            "ve gomulu medya motorlarinin durumunu yonetin."
        )
        desc.setProperty("sectionDesc", True)
        vbox.addWidget(hdr)
        vbox.addWidget(desc)

        # Storage & Behavior Card
        cfg_card = QFrame()
        cfg_card.setProperty("card", True)
        grid = QGridLayout(cfg_card)
        grid.setContentsMargins(16, 14, 16, 14)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("Varsayilan Indirme Klasoru:"), 0, 0)
        self.input_cfg_dir = QLineEdit(str(self.config.get("download_dir", "")))
        grid.addWidget(self.input_cfg_dir, 0, 1, 1, 2)
        btn_browse_dir = QPushButton("Gozat")
        btn_browse_dir.clicked.connect(self._browse_download_dir)
        grid.addWidget(btn_browse_dir, 0, 3)

        grid.addWidget(QLabel("Dosya Adlandirma Sablonu:"), 1, 0)
        self.combo_cfg_template = QComboBox()
        self.combo_cfg_template.addItems(list(FILENAME_TEMPLATE_MAP.keys()))
        cur_tmpl = self.config.get("filename_template", "title")
        for idx, val in enumerate(FILENAME_TEMPLATE_MAP.values()):
            if val == cur_tmpl:
                self.combo_cfg_template.setCurrentIndex(idx)
                break
        grid.addWidget(self.combo_cfg_template, 1, 1)

        grid.addWidget(QLabel("Eszamanli Indirme Sayisi:"), 1, 2)
        self.spin_cfg_workers = QSpinBox()
        self.spin_cfg_workers.setRange(1, 4)
        self.spin_cfg_workers.setValue(int(self.config.get("max_concurrent_downloads", 2)))
        grid.addWidget(self.spin_cfg_workers, 1, 3)

        grid.addWidget(QLabel("Hiz Siniri (KB/s, 0 = Sinirsiz):"), 2, 0)
        self.spin_cfg_speed = QSpinBox()
        self.spin_cfg_speed.setRange(0, 500_000)
        self.spin_cfg_speed.setSingleStep(500)
        self.spin_cfg_speed.setValue(int(self.config.get("speed_limit_kbps", 0)))
        grid.addWidget(self.spin_cfg_speed, 2, 1)

        grid.addWidget(QLabel("Proxy Sunucusu (Opsiyonel):"), 2, 2)
        self.input_cfg_proxy = QLineEdit(str(self.config.get("proxy_url", "")))
        self.input_cfg_proxy.setPlaceholderText("http://127.0.0.1:8080 veya socks5://...")
        grid.addWidget(self.input_cfg_proxy, 2, 3)

        grid.addWidget(QLabel("Cerez Dosyasi (cookies.txt):"), 3, 0)
        self.input_cfg_cookies = QLineEdit(str(self.config.get("cookies_file", "")))
        self.input_cfg_cookies.setPlaceholderText("Oturum gerektiren acik akislar icin Netscape cookies.txt yolu")
        grid.addWidget(self.input_cfg_cookies, 3, 1, 1, 2)
        btn_pick_cookies = QPushButton("Dosya Sec")
        btn_pick_cookies.clicked.connect(self._browse_cookies_file)
        grid.addWidget(btn_pick_cookies, 3, 3)

        self.chk_cfg_subfolders = QCheckBox("Medyalari otomatik kategori alt klasorlerine ayir (Videolar / Muzikler / Donusturulenler)")
        self.chk_cfg_subfolders.setChecked(bool(self.config.get("organize_subfolders", True)))
        grid.addWidget(self.chk_cfg_subfolders, 4, 0, 1, 4)

        self.chk_cfg_metadata = QCheckBox("Ses dosyalarina baslik ve sanatci ust verilerini (ID3 / Metadata) otomatik yaz")
        self.chk_cfg_metadata.setChecked(bool(self.config.get("embed_metadata", True)))
        grid.addWidget(self.chk_cfg_metadata, 5, 0, 1, 4)

        self.chk_cfg_clipboard = QCheckBox("Pano izleyiciyi etkinlestir (Kopyalanan medya baglantisini giris alanina otomatik aktar)")
        self.chk_cfg_clipboard.setChecked(bool(self.config.get("clipboard_monitor", False)))
        grid.addWidget(self.chk_cfg_clipboard, 6, 0, 1, 4)

        btn_save_cfg = QPushButton("Ayarlari Kaydet ve Uygula")
        btn_save_cfg.setProperty("btnRole", "success")
        btn_save_cfg.setMinimumHeight(38)
        btn_save_cfg.clicked.connect(self.save_settings_ui)
        grid.addWidget(btn_save_cfg, 7, 0, 1, 2)

        grid.setColumnStretch(1, 1)
        vbox.addWidget(cfg_card)

        # System Diagnostics Card
        diag_card = QFrame()
        diag_card.setProperty("card", True)
        d_vbox = QVBoxLayout(diag_card)
        d_vbox.setContentsMargins(16, 14, 16, 14)
        d_vbox.setSpacing(6)

        d_hdr = QLabel("Sistem ve Gomulu Motor Tanilama")
        d_hdr.setProperty("cardHeader", True)
        d_vbox.addWidget(d_hdr)

        self.lbl_diag_info = QLabel("")
        self.lbl_diag_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_diag_info.setStyleSheet("color: #CBD5E1; font-family: Consolas, monospace; font-size: 12px;")
        self.lbl_diag_info.setWordWrap(True)
        d_vbox.addWidget(self.lbl_diag_info)

        vbox.addWidget(diag_card)
        vbox.addStretch(1)

        scroll.setWidget(page)
        return scroll

    def _browse_download_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            "Indirme Klasorunu Sec",
            self.input_cfg_dir.text().strip() or self.config.get("download_dir", ""),
        )
        if chosen:
            self.input_cfg_dir.setText(chosen)

    def _browse_cookies_file(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Netscape cookies.txt Dosyasi Sec",
            "",
            "Metin Dosyalari (*.txt);;Tum Dosyalar (*.*)",
        )
        if chosen:
            self.input_cfg_cookies.setText(chosen)

    def save_settings_ui(self) -> None:
        dl_dir = self.input_cfg_dir.text().strip()
        if not dl_dir:
            QMessageBox.warning(self, "Gecersiz Klasor", "Lutfen gecerli bir indirme klasoru yolu belirtin.")
            return
        try:
            Path(dl_dir).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, "Klasor Hatasi", f"Belirtilen klasor olusturulamadi:\n{exc}")
            return

        tmpl_key = FILENAME_TEMPLATE_MAP.get(self.combo_cfg_template.currentText(), "title")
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
        })
        self.download_manager.update_concurrency(workers)
        self.refresh_diagnostics()
        self.lbl_global_status.setText("Ayarlar kaydedildi ve etkinlestirildi.")
        QMessageBox.information(self, "Ayarlar Kaydedildi", "Tum yapilandirma degisiklikleri basariyla kaydedildi.")

    def refresh_diagnostics(self) -> None:
        ff = get_ffmpeg_diagnostics()
        ytdlp_ver = getattr(yt_dlp.version, "__version__", "Bilinmiyor")
        storage_mode = "Tasinabilir Dizin (Portable)" if self.config.is_portable_storage() else "Kullanici Profili (Fallback)"
        lines = [
            f"Uygulama Surumu   : {APP_NAME} v{APP_VERSION} (Native Qt6 C++ Masaustu Arayuzu)",
            f"Depolama Modu     : {storage_mode}",
            f"Yapilandirma Yolu : {self.config.data_dir}",
            f"Indirme Klasoru   : {self.config.get('download_dir')}",
            f"Cekirdek Motor    : yt-dlp {ytdlp_ver}",
            f"FFmpeg Durumu     : {ff['available']} ({ff['version']})",
            f"FFmpeg Dosya Yolu : {ff['path']}",
        ]
        self.lbl_diag_info.setText("\n".join(lines))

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
                "Aktif Indirmeler Mevcut",
                "Devam eden indirme islemleri var. Tumunu durdurup cikmak istiyor musunuz?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.download_manager.cancel_all()
        self.converter.cancel()
        event.accept()
