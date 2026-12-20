# StreamVault

**Language / Dil:** **English** | **[Türkçe (README_TR.md)](README_TR.md)**

[![Release](https://img.shields.io/github/v/release/mertahmet41/StreamVault?label=Release&color=0284c7)](https://github.com/mertahmet41/StreamVault/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%20x64%20Portable-0f172a)](https://github.com/mertahmet41/StreamVault/releases/latest)
[![Framework](https://img.shields.io/badge/UI-Native%20Qt%206%20(C%2B%2B%20Widgets)-0369a1)](#architecture)
[![Languages](https://img.shields.io/badge/Languages-9%20Built--in-0284c7)](#multi-language-interface)
[![License](https://img.shields.io/badge/License-MIT-059669)](LICENSE)

**StreamVault** is a standalone, portable, native Windows desktop application for high-speed media downloading, audio extraction, and offline FFmpeg media engineering, developed by **Wumpus**.

Built exclusively on **Qt 6 (C++ Widgets)**, StreamVault runs with low memory overhead and zero background web views, zero Electron layers, zero local web servers, and zero headless browsers. All stream extraction, signature solving, and static FFmpeg media engines are embedded directly inside the single portable executable.

---

## Key Features

- **True Native Qt 6 Desktop Interface:** High-DPI vector icon rendering (`QPainter`), instant startup, drag-and-drop file/URL handling, and switchable **Studio Dark** and **Professional Light** themes.
- **Zero External Dependencies & True Portability:** Requires no Python or external FFmpeg installation. `StreamVault.exe` runs out of the box from any folder or USB drive and stores settings and history locally inside `StreamVault_Data/`.
- **9 Built-in Interface Languages (Live Switching):** Switch instantly without restarting between **English**, **Turkish (Türkçe)**, **German (Deutsch)**, **Spanish (Español)**, **French (Français)**, **Portuguese (Português)**, **Russian (Русский)**, **Simplified Chinese (简体中文)**, and **Japanese (日本語)**.
- **Media Metadata & Thumbnail Analyzer:** Inspect media title, channel/uploader, duration, available resolutions, playlist item count, and thumbnail preview prior to downloading.
- **Flexible Video, Audio & SponsorBlock Pipeline:**
  - **Video:** Best Quality (Auto), 2160p (4K), 1440p (2K), 1080p, 720p, 480p, 360p in `MP4`, `MKV`, or `WEBM` containers.
  - **Audio:** `MP3` (320 / 256 / 192 / 128 kbps), `FLAC` (lossless), `WAV`, `M4A`, and `OPUS` with automatic ID3 title/artist metadata and embedded cover artwork.
  - **SponsorBlock & Clip Trimming:** Automatically strip sponsor/intro/self-promo segments via SponsorBlock, or download only a specific `HH:MM:SS` start-to-end clip range.
- **Batch Queue & Smart Multi-Season Parametric URL Series:** Import `.txt` link lists, monitor clipboard links, or expand complex suffixed URL patterns (`.../archive-6/season-1/episode-4-hd/`, `s01e01`, `[01-12]`) with an editable `{sezon}`/`{bolum}` template, interactive preview table, and **Smart Auto-Advance** across groups/seasons when intermediate episode counts vary.
- **Standards-Based HTML5 & HLS/DASH Stream Discovery:** Pure-HTTP detection for standard `<video>`, `<source>`, OpenGraph video tags, relative/absolute `.m3u8` (HLS) and `.mpd` (DASH) manifests, and standard embedded `<iframe src>` players with automatic `Origin`/`Referer` header forwarding.
- **Spotify Collection Resolver:** Resolve single Spotify tracks, full albums, and playlists into artist-matched high-bitrate audio downloads.
- **Offline Local FFmpeg Studio Toolbox:** Process local media files without internet connectivity:
  - Format conversion & lossless container remuxing (`MKV <-> MP4`, video to `MP3`/`FLAC`/`WAV`/`M4A`/`OPUS`)
  - Video size compression (`H.264 CRF 25` balanced & `Compact 720p CRF 28`)
  - Broadcast loudness normalization (`EBU R128 loudnorm` for audio and video)
  - Audio track removal (`Mute Video`), animated `GIF` preview generation, and local timestamp cutting.
- **Multi-Threaded Queue & Automation:** Configurable 1-4 concurrent workers, bandwidth speed limiter, `cookies.txt` & proxy support, CSV history export, and post-queue completion actions (open folder, play notification chime, or auto-exit).

---

## Quick Start (Portable EXE)

Download the latest standalone portable executable from GitHub Releases:

- **[Download StreamVault.exe (Latest Release)](https://github.com/mertahmet41/StreamVault/releases/latest)**

Place `StreamVault.exe` in any writable folder and double-click to launch.

---

## Multi-Language Interface

StreamVault includes complete native localization for 9 languages, selectable directly from the sidebar or Settings panel:

| Code | Language | Native Label |
| :--- | :--- | :--- |
| `en` | English | English |
| `tr` | Turkish | Türkçe |
| `de` | German | Deutsch |
| `es` | Spanish | Español |
| `fr` | French | Français |
| `pt` | Portuguese | Português |
| `ru` | Russian | Русский |
| `zh` | Simplified Chinese | 简体中文 |
| `ja` | Japanese | 日本語 |

---

## Architecture

```mermaid
flowchart LR
    subgraph NativeUI ["Qt 6 Native Desktop Layer (9 Languages | Dark & Light)"]
        Studio["Download Studio & Analyzer"]
        Batch["Batch & Parametric Series"]
        Toolbox["Audio & Offline FFmpeg Toolbox"]
        Queue["Concurrent Queue & CSV History"]
        ConfigUI["Portable Settings & Diagnostics"]
    end

    subgraph CoreEngine ["Background Worker Pool"]
        Meta["Metadata, Thumbnail & Spotify Resolver"]
        Stream["yt-dlp + QuickJS + SponsorBlock"]
        FFmpeg["Embedded Static FFmpeg Processor"]
    end

    subgraph PortableFS ["Portable File System"]
        DataDir["StreamVault_Data / settings.json & history.json"]
        OutDir["Downloads / Videos, Music & Processed"]
    end

    Studio --> Meta
    Studio --> Queue
    Batch --> Queue
    Toolbox --> Queue
    Toolbox --> FFmpeg
    Queue --> Stream
    Stream --> FFmpeg
    FFmpeg --> OutDir
    ConfigUI --> DataDir
```

---

## Running and Building from Source

### Prerequisites
- Python 3.10+ (64-bit)
- Windows 10 / 11 (x64)

### Development Setup

```powershell
git clone https://github.com/mertahmet41/StreamVault.git
cd StreamVault

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
python main.py
```

### Automated Test Suite

```powershell
python -m unittest discover -s tests -v
```

### Compiling the Standalone Portable Executable

```powershell
pip install pyinstaller pillow
python build_portable.py
```

The standalone `StreamVault.exe` binary (with embedded static FFmpeg, SSL certificates, and multi-size application icon) is emitted to `dist/StreamVault.exe`.

---

## Documentation

- English Usage & CLI Reference: [docs/USAGE.md](docs/USAGE.md)
- Turkish Usage Guide (Türkçe Kullanım Kılavuzu): [docs/KULLANIM.md](docs/KULLANIM.md)
- Release History & Changelog: [docs/CHANGELOG.md](docs/CHANGELOG.md)

---

## Legal Notice & License

StreamVault is designed for archiving publicly accessible media streams to which the user holds access rights and for processing local media files. It does not circumvent Digital Rights Management (DRM) protection. Users are solely responsible for complying with applicable copyright laws and terms of service.

Licensed under the [MIT License](LICENSE). Copyright (c) 2026 **Wumpus**.

---

## Author

- **Author:** Wumpus
- **GitHub:** [github.com/mertahmet41](https://github.com/mertahmet41)
