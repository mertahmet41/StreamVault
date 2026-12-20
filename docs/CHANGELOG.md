# Changelog / Değişiklik Günlüğü

All notable changes to **StreamVault** (maintained by **Wumpus**) are documented in this file.

---

## [8.1.0] - 2026-12-20

### Smart Multi-Group Sequential Engine & Generic HLS/HTML5 Stream Discovery
- **Smart Group/Season Auto-Advance (`enqueue_smart_sequence`):** When downloading across multi-group or multi-season URL ranges (e.g., Group 2 Item 3 through Group 4 Item 1), StreamVault now detects the end of each intermediate group automatically upon encountering unavailable items and advances seamlessly to `Item 1` of the next group until reaching the target endpoint.
- **Complex Suffixed URL Template Parser & Editable Template Field:** Improved parametric URL template detection to preserve parent slug identifiers and trailing quality/revision suffixes (e.g., `.../collection-6/season-{sezon}/episode-{bolum}-hd/`) while exposing an editable URL template field in the UI.
- **Standards-Based HTML5 / HLS (`.m3u8`) / DASH (`.mpd`) Discovery:** Enhanced pure-HTTP stream discovery for standard self-hosted HTML5 players (`<video>`, `<source>`, OpenGraph `og:video`, relative/absolute `.m3u8` and `.mpd` manifests, JSON player configs, and standard `<iframe src>` embeds) with automatic `Referer` and `Origin` header propagation in both the Media Analyzer and Download Queue.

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
