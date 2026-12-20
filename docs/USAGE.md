# StreamVault Usage & CLI Guide

StreamVault is a portable native Qt 6 Windows application developed by **Wumpus**. It operates with zero background browsers or web servers and includes an embedded static FFmpeg engine.

---

## 1. Portable Desktop Launch

1. Download `StreamVault.exe` from [GitHub Releases](https://github.com/mertahmet41/StreamVault/releases/latest).
2. Move `StreamVault.exe` to any writable folder or portable USB drive and double-click to start.
3. Configuration (`settings.json`) and archive history (`history.json`) are stored automatically in `StreamVault_Data/` next to the executable.

---

## 2. Drag & Drop Shortcuts

- **Drop a `.txt` file** onto the window to import all URLs directly into the Batch Multi-URL editor.
- **Drop a local video or audio file** (`.mp4`, `.mkv`, `.webm`, `.mov`, `.mp3`, `.wav`, `.flac`) onto the window to load it straight into the Offline FFmpeg Studio Toolbox.
- **Drop a web link** onto the window to populate the Media Download Studio URL field.

---

## 3. Command-Line Interface (CLI)

```powershell
# Print system and bundled FFmpeg diagnostics
StreamVault.exe --diag

# Download 1080p MP4 video with SponsorBlock enabled
StreamVault.exe --cli --url "https://example.org/video" --quality 1080 --container mp4 --sponsorblock

# Extract 320 kbps MP3 audio
StreamVault.exe --cli --url "https://example.org/media" --audio --codec mp3 --bitrate 320

# Offline local video compression with timestamp trimming
StreamVault.exe --cli --convert "C:\Media\recording.mkv" --preset "Video Compress - Balanced (CRF 25)" --trim-start 00:00:10 --trim-end 00:02:00
```
