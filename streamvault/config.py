"""
Portable configuration and download history management.
Copyright (c) 2026 Wumpus
"""

from __future__ import annotations

import csv
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

from streamvault import APP_NAME
from streamvault.i18n import SUPPORTED_LANGUAGES, detect_default_language


def get_app_base_dir() -> Path:
    """Return directory containing the portable executable or project root."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def get_portable_data_dir() -> Path:
    """
    Determine writable portable data directory.
    Prefers '<app_dir>/StreamVault_Data' for true USB/folder portability.
    Falls back to LOCALAPPDATA if the application folder is write-protected.
    """
    override = os.environ.get("STREAMVAULT_DATA_DIR")
    if override:
        target = Path(override)
        target.mkdir(parents=True, exist_ok=True)
        return target

    candidate = get_app_base_dir() / f"{APP_NAME}_Data"
    try:
        candidate.mkdir(parents=True, exist_ok=True)
        probe = candidate / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return candidate
    except OSError:
        local_app = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA")
        fallback = (Path(local_app) / APP_NAME) if local_app else (Path.home() / f".{APP_NAME.lower()}")
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def get_default_download_dir() -> str:
    """Return default portable or user Downloads folder."""
    base_dir = get_app_base_dir()
    portable_dl = base_dir / "Downloads"
    try:
        portable_dl.mkdir(parents=True, exist_ok=True)
        probe = portable_dl / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return str(portable_dl)
    except OSError:
        user_dl = Path.home() / "Downloads" / APP_NAME
        user_dl.mkdir(parents=True, exist_ok=True)
        return str(user_dl)


DEFAULT_SETTINGS: Dict[str, Any] = {
    "language": "",
    "theme": "dark",
    "download_dir": "",
    "organize_subfolders": True,
    "max_concurrent_downloads": 2,
    "speed_limit_kbps": 0,
    "filename_template": "title",
    "cookies_file": "",
    "clipboard_monitor": False,
    "embed_metadata": True,
    "embed_thumbnail": True,
    "sponsorblock": False,
    "post_queue_action": "none",
    "default_video_container": "mp4",
    "default_audio_codec": "mp3",
    "default_audio_bitrate": "192",
    "proxy_url": "",
}


class ConfigManager:
    """Thread-safe JSON persistence for settings and completed download history."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self._io_lock = threading.RLock()
        self.data_dir = data_dir or get_portable_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "settings.json"
        self.history_path = self.data_dir / "history.json"
        self.settings: Dict[str, Any] = self.load_settings()

    def is_portable_storage(self) -> bool:
        try:
            return self.data_dir.resolve().is_relative_to(get_app_base_dir().resolve())
        except Exception:
            return False

    def load_settings(self) -> Dict[str, Any]:
        merged = dict(DEFAULT_SETTINGS)
        if not merged["language"]:
            merged["language"] = detect_default_language()
        if not merged["download_dir"]:
            merged["download_dir"] = get_default_download_dir()

        if self.config_path.exists():
            try:
                raw = json.loads(self.config_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    merged.update(raw)
            except Exception:
                pass

        if merged.get("language") not in SUPPORTED_LANGUAGES:
            merged["language"] = detect_default_language()
        if merged.get("theme") not in ("dark", "light"):
            merged["theme"] = "dark"
        if not merged.get("download_dir"):
            merged["download_dir"] = get_default_download_dir()

        try:
            Path(merged["download_dir"]).mkdir(parents=True, exist_ok=True)
        except OSError:
            merged["download_dir"] = get_default_download_dir()

        self.settings = merged
        self.save_settings()
        return merged

    def save_settings(self, updates: Dict[str, Any] | None = None) -> Dict[str, Any]:
        with self._io_lock:
            if updates:
                self.settings.update(updates)
            self.data_dir.mkdir(parents=True, exist_ok=True)
            tmp_path = self.config_path.with_name(f"settings.{uuid.uuid4().hex[:8]}.tmp")
            tmp_path.write_text(
                json.dumps(self.settings, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(self.config_path)
            return dict(self.settings)

    def get(self, key: str, default: Any = None) -> Any:
        return self.settings.get(key, default)

    def load_history(self) -> List[Dict[str, Any]]:
        if not self.history_path.exists():
            return []
        try:
            data = json.loads(self.history_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except Exception:
            pass
        return []

    def append_history(
        self,
        title: str,
        source_url: str,
        output_path: str,
        media_type: str,
        status: str = "completed",
    ) -> None:
        with self._io_lock:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            items = self.load_history()
            record = {
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "title": title,
                "url": source_url,
                "output_path": output_path,
                "media_type": media_type,
                "status": status,
            }
            items.insert(0, record)
            items = items[:400]
            tmp_path = self.history_path.with_name(f"history.{uuid.uuid4().hex[:8]}.tmp")
            tmp_path.write_text(
                json.dumps(items, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp_path.replace(self.history_path)

    def export_history_csv(self, csv_path: str) -> int:
        """Export archive history records to a UTF-8 CSV file. Returns exported count."""
        records = self.load_history()
        target = Path(csv_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Timestamp", "Title", "Format", "Output_Path", "Source_URL", "Status"])
            for rec in records:
                writer.writerow([
                    rec.get("timestamp", ""),
                    rec.get("title", ""),
                    rec.get("media_type", ""),
                    rec.get("output_path", ""),
                    rec.get("url", ""),
                    rec.get("status", ""),
                ])
        return len(records)

    def clear_history(self) -> None:
        with self._io_lock:
            if self.history_path.exists():
                self.history_path.unlink(missing_ok=True)
