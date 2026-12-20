# Changelog / Değişiklik Günlüğü

All notable changes to **StreamVault** (maintained by **Wumpus**) are documented in this file.

---

## [8.0.0] - 2026-12-20

### Multi-Language Localization & Bilingual Documentation
- Added instant live localization across **9 languages** without requiring an application restart: Turkish (`tr`), English (`en`), German (`de`), Spanish (`es`), French (`fr`), Portuguese (`pt`), Russian (`ru`), Simplified Chinese (`zh`), and Japanese (`ja`).
- Added quick sidebar language switcher synchronized with Settings.
- Split documentation into dedicated English ([README.md](../README.md), [docs/USAGE.md](USAGE.md)) and Turkish ([README_TR.md](../README_TR.md), [docs/KULLANIM.md](KULLANIM.md)) editions.
- Standardized project author and MIT copyright attribution exclusively to **Wumpus**.

### New Studio Features
- **SponsorBlock Integration:** Automatically strip sponsor, self-promotion, and interaction segments during video downloads using the embedded FFmpeg engine.
- **Embedded Audio Cover Artwork:** Automatically embed album/thumbnail cover art into MP3, FLAC, and M4A extractions via Mutagen.
- **Expanded Offline FFmpeg Studio Toolbox:**
  - Video size compression (`CRF 25 Balanced` and `Compact 720p CRF 28`)
  - Broadcast EBU R128 loudness normalization (`loudnorm`) for both audio and video files
  - Audio track removal (`Mute Video`) and animated `GIF` generation
  - Local start/end timestamp trimming across all offline operations.
- **Drag & Drop Workflow:** Drop `.txt` link lists, local media files, or web URLs directly onto the application window.
- **Post-Queue Automation & CSV Export:** Configure automatic actions when active downloads complete (open folder, play chime, or exit application) and export archive history to UTF-8 CSV spreadsheets.
- **Switchable Dark & Light Studio Themes:** Added live-switchable **Studio Dark** and **Professional Light** Qt 6 stylesheets.

---

## [7.0.0] - 2026-12-20
- Rebranded project to **StreamVault** and migrated to a native **Qt 6 (PySide6 C++ Widgets)** desktop architecture with zero background web views or headless browsers.
- Bundled static FFmpeg and QuickJS signature solver inside a single portable `StreamVault.exe`.
- Enforced strict zero-emoji compliance across UI, source code, and documentation.

## [6.0.1] - 2026-10-15
- URL parser hotfixes and portable prototype adjustments.

## [6.0.0] - 2026-10-14
- Initial desktop GUI prototype.

## [5.0.0] - 2026-10-14
- Core filename sanitization and progress hook fixes.

## [4.5.0] - 2026-05-31
- Initial command-line release.
