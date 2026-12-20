"""
Core media acquisition, metadata analysis, URL sequence expansion,
and multi-threaded download queue engine for StreamVault.
Operates natively without any background web browser or WebView dependency.
Copyright (c) 2026 Wumpus
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
import html
import json
import os
import re
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import yt_dlp

from streamvault.config import ConfigManager
from streamvault.ffmpeg_manager import (
    get_subprocess_creationflags,
    resolve_ffmpeg_path,
    resolve_qjs_path,
)

WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)


class DownloadCancelledError(Exception):
    """Raised internally to abort an active transfer immediately on user request."""


def _build_ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def sanitize_filename(name: Optional[str], default: str = "medya") -> str:
    """Clean arbitrary strings or URLs into valid cross-platform filenames."""
    if not name or not isinstance(name, str):
        return default

    stripped = name.strip()
    if not stripped:
        return default

    # Keep yt-dlp output templates intact when passed explicitly
    if "%(" in stripped and ")s" in stripped:
        return stripped

    if stripped.startswith(("http://", "https://")):
        parsed = urllib.parse.urlparse(stripped)
        tail = parsed.path.rstrip("/").split("/")[-1]
        stripped = urllib.parse.unquote(tail) if tail else default

    # Strip Windows illegal characters and ASCII control bytes
    cleaned = re.sub(r'[\\/*?:"<>|\x00-\x1f]', "", stripped)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")

    if not cleaned:
        return default

    stem = cleaned.split(".")[0].upper()
    if stem in WINDOWS_RESERVED_NAMES:
        cleaned = f"_{cleaned}"

    return cleaned[:180]


def format_duration(seconds: Optional[float | int]) -> str:
    """Convert duration in seconds into HH:MM:SS or MM:SS."""
    if seconds is None or seconds < 0:
        return "--:--"
    total = int(seconds)
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def format_bytes(num_bytes: Optional[float | int]) -> str:
    """Format byte size into human-readable units."""
    if not num_bytes or num_bytes <= 0:
        return "--"
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if val < 1024.0 or unit == "GB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} GB"


def validate_timestamp(ts: str) -> Optional[str]:
    """Validate HH:MM:SS or MM:SS clip timestamp string."""
    clean = ts.strip()
    if not clean:
        return None
    if re.fullmatch(r"(?:\d{1,2}:)?\d{1,2}:\d{2}(?:\.\d+)?", clean):
        return clean
    raise ValueError(f"Gecersiz zaman damgasi formati: '{ts}' (Ornek: 00:01:30)")


def _make_padded_placeholder(field_name: str, orig_digits: str) -> str:
    if len(orig_digits) > 1 and orig_digits.startswith("0"):
        return "{" + f"{field_name}:0{len(orig_digits)}d" + "}"
    return "{" + field_name + "}"


def parse_sequence_template(sample_url: str) -> Tuple[Optional[str], Optional[int], Optional[int], str]:
    """
    Analyze a structured sequential media URL and extract:
      (template_url, group_index, item_index, clean_collection_title)
    Strictly preserves domain digits and query parameters outside the sequence token.
    """
    if not sample_url or not sample_url.strip():
        return None, None, None, "Koleksiyon"

    raw = sample_url.strip()

    # Bracket range syntax support: https://example.com/file-[01-10].mp4
    m_bracket = re.search(r"\[(\d+)-(\d+)\]", raw)
    if m_bracket:
        start_s = m_bracket.group(1)
        placeholder = _make_padded_placeholder("bolum", start_s)
        tmpl = raw[:m_bracket.start()] + placeholder + raw[m_bracket.end():]
        parsed_b = urllib.parse.urlsplit(raw)
        name_guess = Path(parsed_b.path).stem.split("[")[0].strip("-_ ") or "Koleksiyon"
        return tmpl, 1, int(start_s), sanitize_filename(name_guess.title(), "Koleksiyon")

    parsed = urllib.parse.urlsplit(raw)
    target = parsed.path if (parsed.path and parsed.path != "/") else parsed.query
    decoded = urllib.parse.unquote(target)

    g_val: Optional[int] = None
    i_val: Optional[int] = None
    g_span: Optional[Tuple[int, int]] = None
    i_span: Optional[Tuple[int, int]] = None
    g_orig = ""
    i_orig = ""

    # 1. Compact S01E02 / s1e2
    m_se = re.search(r"[sS](\d+)[eE](\d+)", decoded)
    if m_se:
        g_orig, i_orig = m_se.group(1), m_se.group(2)
        g_val, i_val = int(g_orig), int(i_orig)
        g_span, i_span = m_se.span(1), m_se.span(2)

    # 2. Compact 1x02
    if g_val is None:
        m_x = re.search(r"(?:^|[\/\-_])(\d+)[xX](\d+)(?:[\/\-_.]|$)", decoded)
        if m_x:
            g_orig, i_orig = m_x.group(1), m_x.group(2)
            g_val, i_val = int(g_orig), int(i_orig)
            g_span, i_span = m_x.span(1), m_x.span(2)

    # 3. Explicit group/season and episode/part/lesson keywords (handles suffixed tokens like episode-4-hd15)
    if g_val is None or i_val is None:
        m_g_pre = re.search(
            r"(?:^|[\/\-_])(\d+)[-_]?(?:sezon|season|modul|module)(?=[\/\-_.]|$)",
            decoded,
            re.IGNORECASE,
        )
        m_g_post = re.search(
            r"(?:^|[\/\-_])(?:sezon|season|modul|module)[-_]?(\d+)(?=[\/\-_.]|$)",
            decoded,
            re.IGNORECASE,
        )

        m_i_pre = re.search(
            r"(?:^|[\/\-_])(\d+)[-_]?(?:bolum|bölüm|episode|ep|part|ders|lesson)(?=[\/\-_.]|$)",
            decoded,
            re.IGNORECASE,
        )
        m_i_post = re.search(
            r"(?:^|[\/\-_])(?:bolum|bölüm|episode|ep|part|ders|lesson)[-_]?(\d+)(?=[\/\-_.]|$)",
            decoded,
            re.IGNORECASE,
        )

        if g_val is None:
            if m_g_pre:
                g_orig, g_val, g_span = m_g_pre.group(1), int(m_g_pre.group(1)), m_g_pre.span(1)
            elif m_g_post:
                g_orig, g_val, g_span = m_g_post.group(1), int(m_g_post.group(1)), m_g_post.span(1)

        if i_val is None:
            if m_i_pre:
                i_orig, i_val, i_span = m_i_pre.group(1), int(m_i_pre.group(1)), m_i_pre.span(1)
            elif m_i_post:
                i_orig, i_val, i_span = m_i_post.group(1), int(m_i_post.group(1)), m_i_post.span(1)

    if i_val is not None and g_val is None:
        g_val = 1
        g_span = None

    # 4. Numeric fallback inside path only (never touches hostname digits)
    if i_val is None:
        nums = list(re.finditer(r"\d+", decoded))
        if len(nums) >= 2:
            gm, im = nums[-2], nums[-1]
            g_orig, i_orig = gm.group(0), im.group(0)
            g_val, i_val = int(g_orig), int(i_orig)
            g_span, i_span = gm.span(0), im.span(0)
        elif len(nums) == 1:
            im = nums[0]
            i_orig = im.group(0)
            g_val, i_val = 1, int(i_orig)
            g_span, i_span = None, im.span(0)
        else:
            return None, None, None, "Koleksiyon"

    replacements: List[Tuple[int, int, str]] = []
    if i_span:
        replacements.append((i_span[0], i_span[1], _make_padded_placeholder("bolum", i_orig)))
    if g_span and g_span != i_span:
        replacements.append((g_span[0], g_span[1], _make_padded_placeholder("sezon", g_orig)))

    replacements.sort(key=lambda item: item[0], reverse=True)
    rebuilt = decoded
    for start_idx, end_idx, token in replacements:
        rebuilt = rebuilt[:start_idx] + token + rebuilt[end_idx:]

    if parsed.path and parsed.path != "/":
        template_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, rebuilt, parsed.query, parsed.fragment))
    else:
        template_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, rebuilt, parsed.fragment))

    # Derive clean collection title by inspecting segments from deepest to shallowest
    segments = [seg for seg in decoded.strip("/").split("/") if seg]
    skip_words = {
        "media", "videos", "video", "watch", "stream", "series",
        "dizi", "diziler", "courses", "course", "files", "belgesel", "arsiv", "izle",
    }
    clean_title = "Koleksiyon"
    for seg in reversed(segments):
        cand = re.sub(r"\.(html|htm|php|mp4|mkv|m3u8|webm|mp3)$", "", seg, flags=re.IGNORECASE)
        if cand.lower() in skip_words:
            continue
        # If this segment is purely a season/episode segment (e.g. 'bolum-4-hd15' or 'sezon-1'), skip to parent slug
        if re.match(r"^(?:\d+[-_]?)?(?:sezon|season|modul|module|bolum|bölüm|episode|ep|part|ders|lesson)[-_]?\d+", cand, re.IGNORECASE):
            continue
        cand = re.sub(r"(\d+)?[-_]?(sezon|season|modul|module)[-_]?(\d+)?", "", cand, flags=re.IGNORECASE)
        cand = re.sub(r"(\d+)?[-_]?(bolum|bölüm|episode|ep|part|ders|lesson)[-_]?(\d+)?(?:[-_][a-zA-Z]{1,4}\d*)?", "", cand, flags=re.IGNORECASE)
        cand = re.sub(r"[sS]\d+[eE]\d+", "", cand)
        cand = re.sub(r"\d+[xX]\d+", "", cand)
        cand = re.sub(r"(?:^|[-_])(izle|watch|hd\d*|full|1080p|720p)(?=[-_]|$)", "", cand, flags=re.IGNORECASE)
        cand = re.sub(r"[-_]\d+$", "", cand)
        cand = re.sub(r"\d+", "", cand)
        cand = re.sub(r"[-_]+", " ", cand).strip()
        if cand and cand.lower() not in skip_words:
            clean_title = sanitize_filename(cand.title(), default="Koleksiyon")
            break

    return template_url, g_val, i_val, clean_title


def format_sequence_url(template_url: str, group_num: int, item_num: int) -> str:
    """Safely format a URL template containing {sezon} and/or {bolum} placeholders."""
    try:
        return template_url.format(sezon=group_num, bolum=item_num, group=group_num, item=item_num)
    except Exception:
        out = re.sub(r"\{sezon(?::[^}]+)?\}", str(group_num), template_url)
        out = re.sub(r"\{bolum(?::[^}]+)?\}", str(item_num), out)
        return out


def expand_url_sequence(
    template_url: str,
    group_start: int,
    item_start: int,
    group_end: int,
    item_end: int,
    items_per_group: int = 24,
) -> List[Tuple[str, int, int]]:
    """Expand a parsed URL template across the requested group/item range."""
    results: List[Tuple[str, int, int]] = []
    has_group_token = ("{sezon" in template_url) or ("{group" in template_url)

    if not has_group_token or group_start == group_end:
        if item_end < item_start:
            return results
        for b_num in range(item_start, item_end + 1):
            formatted = format_sequence_url(template_url, group_start, b_num)
            results.append((formatted, group_start, b_num))
            if len(results) >= 500:
                break
        return results

    for s_num in range(group_start, group_end + 1):
        start_b = item_start if s_num == group_start else 1
        end_b = item_end if s_num == group_end else max(start_b, items_per_group)
        for b_num in range(start_b, end_b + 1):
            formatted = format_sequence_url(template_url, s_num, b_num)
            results.append((formatted, s_num, b_num))
            if len(results) >= 500:
                return results
    return results


def resolve_spotify_queries(url: str) -> List[Tuple[str, str]]:
    """
    Resolve Spotify track, album, or playlist URLs into (display_title, ytsearch_query)
    pairs using public Spotify embed/oEmbed metadata over standard HTTPS (no browser).
    """
    ctx = _build_ssl_context()
    parsed = urllib.parse.urlparse(url.strip())
    parts = [p for p in parsed.path.strip("/").split("/") if p and not p.startswith("intl-")]

    # 1. Try Spotify public embed JSON (__NEXT_DATA__) for rich artist + multi-track support
    if len(parts) >= 2 and parts[0] in ("track", "album", "playlist"):
        kind, item_id = parts[0], parts[1]
        embed_url = f"https://open.spotify.com/embed/{kind}/{item_id}"
        try:
            req = urllib.request.Request(embed_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
                page_html = resp.read().decode("utf-8", errors="replace")
            m_next = re.search(
                r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                page_html,
                re.DOTALL,
            )
            if m_next:
                payload = json.loads(m_next.group(1))
                entity = (
                    payload.get("props", {})
                    .get("pageProps", {})
                    .get("state", {})
                    .get("data", {})
                    .get("entity", {})
                )
                if kind == "track":
                    t_name = entity.get("title") or entity.get("name")
                    artists = entity.get("artists") or []
                    artist_str = ", ".join(a.get("name", "") for a in artists if a.get("name"))
                    if not artist_str:
                        artist_str = entity.get("subtitle", "")
                    if t_name:
                        full_label = f"{artist_str} - {t_name}".strip(" -")
                        return [(full_label, f"ytsearch1:{full_label} official audio")]
                else:
                    track_list = entity.get("trackList") or []
                    resolved: List[Tuple[str, str]] = []
                    for tr in track_list[:100]:
                        t_title = (tr.get("title") or "").strip()
                        t_sub = (tr.get("subtitle") or "").replace("\xa0", " ").strip()
                        if t_title:
                            full_label = f"{t_sub} - {t_title}".strip(" -")
                            resolved.append((full_label, f"ytsearch1:{full_label} official audio"))
                    if resolved:
                        return resolved
        except Exception:
            pass

    # 2. Fallback to Spotify public oEmbed endpoint
    try:
        oembed_url = f"https://open.spotify.com/oembed?url={urllib.parse.quote(url.strip(), safe='')}"
        req = urllib.request.Request(oembed_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        title = (data.get("title") or "").strip()
        if title:
            return [(title, f"ytsearch1:{title} audio")]
    except Exception:
        pass

    return [(url.strip(), url.strip())]


def resolve_spotify_title(url: str) -> str:
    """Convenience helper returning the primary search title for a Spotify link."""
    pairs = resolve_spotify_queries(url)
    if pairs:
        title, _ = pairs[0]
        if title and title != url.strip():
            return f"{title} audio"
    return url.strip()


AD_OR_NON_MEDIA_PATTERNS = (
    "doubleclick",
    "googleads",
    "googlesyndication",
    "googletagmanager",
    "adservice",
    "analytics",
    "facebook.com/plugins",
    "disqus.com",
    "recaptcha",
    "cloudflare.com/cdn-cgi",
)


def _extract_streams_from_html(base_url: str, raw_html: str) -> List[str]:
    """Extract standard HTML5 <video>/<source>, OpenGraph video, and HLS/DASH/MP4 manifest URLs."""
    text = html.unescape(raw_html)
    text = text.replace(r"\/", "/").replace(r"\u002F", "/").replace(r"\u0026", "&")

    found: List[str] = []
    seen: set[str] = set()

    def _add(cand: str) -> None:
        cleaned = cand.strip().strip("\"'<>\\ ")
        if not cleaned or cleaned.startswith(("blob:", "data:", "javascript:", "mailto:")):
            return
        full = urllib.parse.urljoin(base_url, cleaned)
        if not full.startswith(("http://", "https://")):
            return
        low = full.lower()
        if any(bad in low for bad in AD_OR_NON_MEDIA_PATTERNS):
            return
        if full not in seen:
            seen.add(full)
            found.append(full)

    patterns = (
        # 1. Explicit HLS (.m3u8) and DASH (.mpd) manifests (absolute or relative)
        r'["\']([^"\'<>\\\s]+?\.(?:m3u8|mpd)(?:\?[^"\'<>\\\s]*)?)["\']',
        r'(https?://[^\s"\'<>\\]+?\.(?:m3u8|mpd)(?:\?[^\s"\'<>\\]*)?)',
        # 2. HTML5 <source> and <video> tags
        r'<source[^>]+src=["\']([^"\']+)["\']',
        r'<video[^>]+src=["\']([^"\']+)["\']',
        # 3. OpenGraph video metadata tags
        r'<meta[^>]+property=["\']og:video(?::secure_url|:url)?["\'][^>]+content=["\']([^"\']+)["\']',
        # 4. Standard JSON/JS player source fields (Video.js, HLS.js, Plyr, JWPlayer)
        r'(?:file|src|source|hls|stream|video_url)\s*["\']?\s*:\s*["\']([^"\']+\.(?:m3u8|mpd|mp4|webm|m4v)(?:\?[^"\']*)?)["\']',
        # 5. Direct MP4/WebM links
        r'(https?://[^\s"\'<>\\]+?\.(?:mp4|webm)(?:\?[^\s"\'<>\\]*)?)',
    )

    for pat in patterns:
        for match in re.finditer(pat, text, re.IGNORECASE):
            _add(match.group(1))

    return found


def _extract_embed_iframes(base_url: str, raw_html: str) -> List[str]:
    """Extract standard HTML5 <iframe src='...'> player URLs (excluding ads/widgets)."""
    text = html.unescape(raw_html).replace(r"\/", "/")
    iframes: List[str] = []
    seen: set[str] = set()
    for match in re.finditer(
        r'<iframe[^>]+(?:data-src|src)=["\']([^"\']+)["\']',
        text,
        re.IGNORECASE,
    ):
        raw_src = match.group(1).strip()
        if not raw_src or raw_src.startswith(("javascript:", "about:", "data:")):
            continue
        full = urllib.parse.urljoin(base_url, raw_src)
        low = full.lower()
        if not full.startswith(("http://", "https://")):
            continue
        if any(bad in low for bad in AD_OR_NON_MEDIA_PATTERNS):
            continue
        if full not in seen and full != base_url:
            seen.add(full)
            iframes.append(full)
    return iframes[:5]


def discover_media_candidates(page_url: str) -> List[Tuple[str, str]]:
    """
    Standard pure-HTTP inspection for pages hosting HTML5 <video>/<source>,
    HLS (.m3u8) / DASH (.mpd) manifests, or standard embedded player iframes.
    Returns an ordered list of (candidate_media_url, referer_url) pairs.
    Strictly uses standard HTTP requests without headless browsers or DRM/anti-bot bypass.
    """
    low_url = page_url.lower().split("?")[0]
    if low_url.endswith((".mp4", ".m3u8", ".mpd", ".mkv", ".webm", ".mp3", ".flac", ".wav")):
        return [(page_url, page_url)]

    ctx = _build_ssl_context()
    candidates: List[Tuple[str, str]] = []

    def _fetch_html(target_url: str, referer: str = "") -> Tuple[str, str, str]:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }
        if referer:
            headers["Referer"] = referer
        req = urllib.request.Request(target_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            ctype = resp.headers.get("Content-Type", "").lower()
            final_u = resp.geturl()
            if any(mct in ctype for mct in ("video/", "audio/", "mpegurl", "dash+xml")):
                return final_u, ctype, ""
            body = resp.read(768_000).decode("utf-8", errors="replace")
            return final_u, ctype, body

    try:
        final_page, ctype, body = _fetch_html(page_url)
        if not body and any(mct in ctype for mct in ("video/", "audio/", "mpegurl", "dash+xml")):
            return [(final_page, page_url)]

        for stream_url in _extract_streams_from_html(final_page, body):
            candidates.append((stream_url, final_page))

        # Inspect standard embedded <iframe src="..."> players up to 1 hop
        for iframe_url in _extract_embed_iframes(final_page, body):
            try:
                if_final, if_ctype, if_body = _fetch_html(iframe_url, referer=final_page)
                if not if_body and any(mct in if_ctype for mct in ("video/", "audio/", "mpegurl", "dash+xml")):
                    candidates.append((if_final, final_page))
                    continue
                for nested_stream in _extract_streams_from_html(if_final, if_body):
                    candidates.append((nested_stream, if_final))
            except Exception:
                pass
            # Also keep the iframe URL itself as a candidate in case yt-dlp supports the embed provider natively
            candidates.append((iframe_url, final_page))
    except Exception:
        pass

    return candidates


def discover_direct_media_url(page_url: str) -> Optional[str]:
    """Return primary discovered direct stream or embed URL from a standard HTML5 page."""
    cands = discover_media_candidates(page_url)
    return cands[0][0] if cands else None


@dataclasses.dataclass
class MediaAnalysis:
    url: str
    title: str
    uploader: str
    duration_str: str
    is_playlist: bool
    entry_count: int
    available_heights: List[int]
    thumbnail_bytes: Optional[bytes] = None
    extractor: str = ""


def analyze_media_url(url: str, cookies_file: str = "", proxy_url: str = "") -> MediaAnalysis:
    """Fetch metadata, available video resolutions, and thumbnail image without downloading."""
    clean_url = url.strip()
    if not clean_url:
        raise ValueError("Analiz icin gecerli bir baglanti girin.")

    if "spotify.com" in clean_url.lower():
        tracks = resolve_spotify_queries(clean_url)
        first_title = tracks[0][0] if tracks else "Spotify Medya"
        return MediaAnalysis(
            url=clean_url,
            title=first_title if len(tracks) == 1 else f"Spotify Koleksiyonu ({len(tracks)} Parca)",
            uploader="Spotify",
            duration_str="--:--",
            is_playlist=len(tracks) > 1,
            entry_count=len(tracks),
            available_heights=[],
            thumbnail_bytes=None,
            extractor="SpotifyMetadata",
        )

    ydl_opts: Dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": "in_playlist",
        "socket_timeout": 15,
    }
    qjs_exe = resolve_qjs_path()
    if qjs_exe:
        ydl_opts["js_runtimes"] = {"quickjs": {"path": qjs_exe}}
    if cookies_file and os.path.isfile(cookies_file):
        ydl_opts["cookiefile"] = cookies_file
    if proxy_url:
        ydl_opts["proxy"] = proxy_url

    info = None
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(clean_url, download=False)
    except Exception as primary_exc:
        cands = discover_media_candidates(clean_url)
        for cand_url, ref_url in cands:
            if cand_url == clean_url:
                continue
            try:
                fallback_opts = dict(ydl_opts)
                parsed_ref = urllib.parse.urlsplit(ref_url)
                origin = f"{parsed_ref.scheme}://{parsed_ref.netloc}" if parsed_ref.scheme and parsed_ref.netloc else ""
                hdrs = {"User-Agent": USER_AGENT, "Referer": ref_url}
                if origin:
                    hdrs["Origin"] = origin
                fallback_opts["http_headers"] = hdrs
                with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                    info = ydl.extract_info(cand_url, download=False)
                if info:
                    break
            except Exception:
                continue
        if not info:
            raise primary_exc

    if not info:
        raise RuntimeError("Medya bilgisi alinamadi.")

    is_pl = info.get("_type") in ("playlist", "multi_video") or "entries" in info
    entries = list(info.get("entries") or []) if is_pl else []
    title = info.get("title") or sanitize_filename(clean_url)
    uploader = info.get("uploader") or info.get("channel") or info.get("extractor_key") or "Bilinmiyor"
    duration_str = format_duration(info.get("duration"))
    extractor = info.get("extractor_key") or info.get("extractor") or "Genel"

    heights = set()
    for fmt in info.get("formats") or []:
        h = fmt.get("height")
        if isinstance(h, int) and h >= 144:
            heights.add(h)
    sorted_heights = sorted(heights, reverse=True)

    thumb_bytes: Optional[bytes] = None
    thumb_url = info.get("thumbnail")
    if not thumb_url and entries and isinstance(entries[0], dict):
        thumbs = entries[0].get("thumbnails") or []
        if thumbs:
            thumb_url = thumbs[-1].get("url")

    if thumb_url and isinstance(thumb_url, str) and thumb_url.startswith(("http://", "https://")):
        try:
            req = urllib.request.Request(thumb_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=6, context=_build_ssl_context()) as resp:
                thumb_bytes = resp.read(2_500_000)
        except Exception:
            thumb_bytes = None

    return MediaAnalysis(
        url=clean_url,
        title=title,
        uploader=uploader,
        duration_str=duration_str,
        is_playlist=is_pl,
        entry_count=len(entries) if is_pl else 1,
        available_heights=sorted_heights,
        thumbnail_bytes=thumb_bytes,
        extractor=extractor,
    )


@dataclasses.dataclass
class DownloadTask:
    url: str
    title: str = "Queued Media"
    mode: str = "video"               # "video" or "audio"
    quality: str = "best"             # "best", "2160", "1440", "1080", "720", "480", "360"
    container: str = "mp4"            # "mp4", "mkv", "webm"
    audio_codec: str = "mp3"          # "mp3", "m4a", "flac", "wav", "opus"
    audio_bitrate: str = "192"        # "320", "256", "192", "128"
    output_dir: str = ""
    subfolder: str = ""
    custom_filename: str = ""
    allow_playlist: bool = False
    subtitles: bool = False
    sponsorblock: bool = False
    embed_thumbnail: bool = False
    clip_start: str = ""
    clip_end: str = ""
    referer_url: str = ""

    # Runtime state managed by DownloadManager
    task_id: str = dataclasses.field(default_factory=lambda: uuid.uuid4().hex[:10])
    status: str = "queued"
    progress: float = 0.0
    speed_text: str = "--"
    eta_text: str = "--"
    size_text: str = "--"
    output_path: str = ""
    error_message: str = ""
    cancel_event: threading.Event = dataclasses.field(default_factory=threading.Event, repr=False)
    active_proc: Optional[subprocess.Popen] = dataclasses.field(default=None, repr=False)


class _SilentYtdlpLogger:
    def __init__(self, log_fn: Optional[Callable[[str], None]] = None) -> None:
        self._log_fn = log_fn

    def debug(self, msg: str) -> None:
        if msg.startswith("[debug] "):
            return

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        if self._log_fn and msg:
            self._log_fn(f"[UYARI] {msg}")

    def error(self, msg: str) -> None:
        if self._log_fn and msg:
            self._log_fn(f"[HATA] {msg}")


class DownloadManager:
    """
    Concurrent worker pool executing DownloadTask items with live progress callbacks,
    bundled FFmpeg audio/video post-processing, and instant cancellation.
    """

    def __init__(
        self,
        config: ConfigManager,
        on_task_updated: Optional[Callable[[DownloadTask], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.config = config
        self.on_task_updated = on_task_updated
        self.on_log = on_log

        self._lock = threading.Lock()
        self._tasks: Dict[str, DownloadTask] = {}
        self._task_order: List[str] = []
        self._seq_cancel_events: List[threading.Event] = []
        max_workers = max(1, min(4, int(self.config.get("max_concurrent_downloads", 2))))
        self._executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="StreamVaultWorker",
        )

    def _emit_log(self, text: str) -> None:
        if self.on_log:
            self.on_log(text)

    def _emit_update(self, task: DownloadTask) -> None:
        if self.on_task_updated:
            self.on_task_updated(task)

    def update_concurrency(self, max_workers: int) -> None:
        """Apply new concurrency pool size for subsequent batches when queue is idle."""
        clamped = max(1, min(4, int(max_workers)))
        if not self.has_active_tasks():
            old_exec = self._executor
            self._executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=clamped,
                thread_name_prefix="StreamVaultWorker",
            )
            old_exec.shutdown(wait=False)

    def get_all_tasks(self) -> List[DownloadTask]:
        with self._lock:
            return [self._tasks[tid] for tid in self._task_order if tid in self._tasks]

    def get_task(self, task_id: str) -> Optional[DownloadTask]:
        with self._lock:
            return self._tasks.get(task_id)

    def has_active_tasks(self) -> bool:
        with self._lock:
            return any(
                t.status in ("queued", "resolving", "downloading", "processing")
                for t in self._tasks.values()
            )

    def enqueue(self, task: DownloadTask) -> List[DownloadTask]:
        """
        Enqueue a DownloadTask. Automatically expands multi-track Spotify albums/playlists
        into individual track tasks so every track downloads reliably.
        """
        raw_url = task.url.strip()
        if "spotify.com" in raw_url.lower():
            resolved_pairs = resolve_spotify_queries(raw_url)
            if len(resolved_pairs) > 1:
                created: List[DownloadTask] = []
                for display_title, search_query in resolved_pairs:
                    cloned = DownloadTask(
                        url=search_query,
                        title=display_title,
                        mode="audio",
                        audio_codec=task.audio_codec,
                        audio_bitrate=task.audio_bitrate,
                        output_dir=task.output_dir,
                        subfolder=task.subfolder or "Music",
                        custom_filename=sanitize_filename(display_title),
                        embed_thumbnail=task.embed_thumbnail,
                    )
                    created.extend(self.enqueue(cloned))
                return created
            elif len(resolved_pairs) == 1:
                display_title, search_query = resolved_pairs[0]
                task.url = search_query
                if task.title in ("Queued Media", "Baglanti Bekleniyor", raw_url):
                    task.title = display_title

        with self._lock:
            self._tasks[task.task_id] = task
            self._task_order.append(task.task_id)

        self._emit_update(task)
        self._executor.submit(self._execute_task, task)
        return [task]

    def cancel_task(self, task_id: str) -> None:
        task = self.get_task(task_id)
        if not task:
            return
        task.cancel_event.set()
        proc = task.active_proc
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
        if task.status in ("queued", "resolving", "downloading", "processing"):
            task.status = "cancelling"
            self._emit_update(task)

    def cancel_all(self) -> None:
        with self._lock:
            seq_events = list(self._seq_cancel_events)
        for ev in seq_events:
            ev.set()
        for task in self.get_all_tasks():
            if task.status in ("queued", "resolving", "downloading", "processing"):
                self.cancel_task(task.task_id)

    def enqueue_smart_sequence(
        self,
        template_url: str,
        collection_name: str,
        group_start: int,
        item_start: int,
        group_end: int,
        item_end: int,
        max_items_per_group: int = 60,
        max_consecutive_misses: int = 2,
        quality: str = "best",
        container: str = "mp4",
        fetcher_override: Optional[Callable[[DownloadTask], None]] = None,
    ) -> threading.Event:
        """
        Walk a multi-group/season URL template sequentially from (group_start, item_start)
        to (group_end, item_end). Automatically advances to (curr_group + 1, 1) when
        max_consecutive_misses unavailable items indicate the current group has ended.
        Returns a cancel_event that aborts the sequence immediately when set.
        """
        seq_cancel = threading.Event()
        with self._lock:
            self._seq_cancel_events.append(seq_cancel)

        clean_col = sanitize_filename(collection_name, "Collection")
        has_group_token = ("{sezon" in template_url) or ("{group" in template_url)

        def _coordinator() -> None:
            curr_g, curr_i = group_start, item_start
            misses = 0
            total_processed = 0
            self._emit_log(
                f"[SEQUENCE] Smart series started: {clean_col} "
                f"(G{group_start:02d}E{item_start:02d} -> G{group_end:02d}E{item_end:02d})"
            )

            try:
                while not seq_cancel.is_set() and total_processed < 500:
                    if curr_g > group_end or (curr_g == group_end and curr_i > item_end):
                        break

                    url = format_sequence_url(template_url, curr_g, curr_i)
                    fname = f"{clean_col}_G{curr_g:02d}_E{curr_i:02d}"
                    sub = os.path.join(clean_col, f"Group_{curr_g:02d}")

                    task = DownloadTask(
                        url=url,
                        title=fname,
                        mode="video",
                        quality=quality,
                        container=container,
                        subfolder=sub,
                        custom_filename=fname,
                        sponsorblock=bool(self.config.get("sponsorblock", False)),
                    )
                    with self._lock:
                        self._tasks[task.task_id] = task
                        self._task_order.append(task.task_id)
                    self._emit_update(task)

                    if seq_cancel.is_set():
                        task.status = "cancelled"
                        self._emit_update(task)
                        break

                    if fetcher_override is not None:
                        fetcher_override(task)
                    else:
                        self._execute_task(task)

                    total_processed += 1

                    if task.status == "cancelled" or seq_cancel.is_set():
                        break

                    if task.status == "completed":
                        misses = 0
                    else:
                        misses += 1

                    if curr_g == group_end and curr_i >= item_end:
                        break

                    # Advance to next group/season when consecutive misses hit threshold or cap reached
                    if (misses >= max_consecutive_misses or curr_i >= max_items_per_group):
                        if has_group_token and curr_g < group_end:
                            self._emit_log(
                                f"[SEQUENCE] Advancing from Group {curr_g} to Group {curr_g + 1}, Item 1."
                            )
                            curr_g += 1
                            curr_i = 1
                            misses = 0
                            continue
                        elif misses >= max_consecutive_misses:
                            self._emit_log("[SEQUENCE] End of available items reached.")
                            break

                    curr_i += 1
            finally:
                with self._lock:
                    if seq_cancel in self._seq_cancel_events:
                        self._seq_cancel_events.remove(seq_cancel)
                self._emit_log(f"[SEQUENCE] Smart series finished: {clean_col}")

        threading.Thread(target=_coordinator, name="StreamVaultSmartSeq", daemon=True).start()
        return seq_cancel

    def retry_task(self, task_id: str) -> None:
        task = self.get_task(task_id)
        if not task or task.status not in ("error", "cancelled"):
            return
        task.cancel_event.clear()
        task.status = "queued"
        task.progress = 0.0
        task.speed_text = "--"
        task.eta_text = "--"
        task.error_message = ""
        self._emit_update(task)
        self._executor.submit(self._execute_task, task)

    def clear_finished(self) -> None:
        with self._lock:
            keep_ids = [
                tid
                for tid in self._task_order
                if tid in self._tasks
                and self._tasks[tid].status not in ("completed", "cancelled", "error")
            ]
            removed = set(self._task_order) - set(keep_ids)
            for rid in removed:
                self._tasks.pop(rid, None)
            self._task_order = keep_ids

    def _resolve_target_dir(self, task: DownloadTask) -> Path:
        base = Path(task.output_dir or self.config.get("download_dir"))
        organize = bool(self.config.get("organize_subfolders", True))
        if task.subfolder:
            target = base / sanitize_filename(task.subfolder, "Media")
        elif organize:
            category = "Music" if task.mode == "audio" else "Videos"
            target = base / category
        else:
            target = base
        target.mkdir(parents=True, exist_ok=True)
        return target

    def _build_output_template(self, target_dir: Path, task: DownloadTask) -> str:
        if task.custom_filename:
            clean = sanitize_filename(task.custom_filename)
            return str(target_dir / f"{clean}.%(ext)s")

        tmpl_style = self.config.get("filename_template", "title")
        if tmpl_style == "uploader_title":
            return str(target_dir / "%(uploader,channel|Medya)s - %(title).140B.%(ext)s")
        if tmpl_style == "date_title":
            return str(target_dir / "%(upload_date>%Y-%m-%d|Tarihsiz)s - %(title).140B.%(ext)s")
        return str(target_dir / "%(title).160B.%(ext)s")

    def _transcode_audio_with_ffmpeg(
        self,
        task: DownloadTask,
        ffmpeg_exe: str,
        raw_file: Path,
        target_dir: Path,
        meta_title: str,
        meta_artist: str,
    ) -> Path:
        """
        Deterministically transcode downloaded raw audio stream into the user's chosen
        audio format using bundled FFmpeg directly (requires no ffprobe executable).
        """
        codec = task.audio_codec.lower()
        bitrate = f"{task.audio_bitrate}k"
        target_dir.mkdir(parents=True, exist_ok=True)

        codec_map = {
            "mp3": ("mp3", ["-c:a", "libmp3lame", "-b:a", bitrate, "-id3v2_version", "3"]),
            "m4a": ("m4a", ["-c:a", "aac", "-b:a", bitrate]),
            "flac": ("flac", ["-c:a", "flac"]),
            "wav": ("wav", ["-c:a", "pcm_s16le"]),
            "opus": ("opus", ["-c:a", "libopus", "-b:a", bitrate]),
        }
        ext, codec_flags = codec_map.get(codec, codec_map["mp3"])

        out_file = target_dir / f"{raw_file.stem}.{ext}"
        if out_file.resolve() == raw_file.resolve():
            temp_out = target_dir / f"{raw_file.stem}.__transcode__.{ext}"
        else:
            temp_out = out_file

        cmd: List[str] = [ffmpeg_exe, "-y", "-hide_banner"]
        if task.clip_start:
            cmd.extend(["-ss", task.clip_start])
        if task.clip_end:
            cmd.extend(["-to", task.clip_end])

        cmd.extend(["-i", str(raw_file), "-vn", *codec_flags])

        if self.config.get("embed_metadata", True):
            if meta_title:
                cmd.extend(["-metadata", f"title={meta_title}"])
            if meta_artist:
                cmd.extend(["-metadata", f"artist={meta_artist}"])

        cmd.append(str(temp_out))

        task.status = "processing"
        task.speed_text = "FFmpeg"
        task.eta_text = "--"
        self._emit_update(task)

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=get_subprocess_creationflags(),
        )
        task.active_proc = proc
        try:
            out_log, _ = proc.communicate()
        finally:
            task.active_proc = None

        if task.cancel_event.is_set():
            temp_out.unlink(missing_ok=True)
            raise DownloadCancelledError("Kullanici tarafindan iptal edildi.")

        if proc.returncode != 0 or not temp_out.is_file() or temp_out.stat().st_size == 0:
            temp_out.unlink(missing_ok=True)
            tail = (out_log or "").strip().splitlines()[-1:] or ["FFmpeg ses donusturme hatasi"]
            raise RuntimeError(tail[0])

        if temp_out != out_file:
            raw_file.unlink(missing_ok=True)
            temp_out.replace(out_file)
        else:
            if raw_file.exists() and raw_file.resolve() != out_file.resolve():
                raw_file.unlink(missing_ok=True)

        return out_file

    def _trim_video_clip_with_ffmpeg(
        self,
        task: DownloadTask,
        ffmpeg_exe: str,
        video_file: Path,
    ) -> Path:
        """Trim downloaded video file to [clip_start, clip_end] when requested."""
        if not task.clip_start and not task.clip_end:
            return video_file

        trimmed = video_file.with_name(f"{video_file.stem}_kesit{video_file.suffix}")
        cmd: List[str] = [ffmpeg_exe, "-y", "-hide_banner"]
        if task.clip_start:
            cmd.extend(["-ss", task.clip_start])
        if task.clip_end:
            cmd.extend(["-to", task.clip_end])
        cmd.extend(["-i", str(video_file), "-c", "copy", "-movflags", "+faststart", str(trimmed)])

        task.status = "processing"
        self._emit_update(task)
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=get_subprocess_creationflags(),
        )
        task.active_proc = proc
        try:
            proc.communicate()
        finally:
            task.active_proc = None

        if task.cancel_event.is_set():
            trimmed.unlink(missing_ok=True)
            raise DownloadCancelledError("Kullanici tarafindan iptal edildi.")

        if proc.returncode == 0 and trimmed.is_file() and trimmed.stat().st_size > 0:
            video_file.unlink(missing_ok=True)
            return trimmed
        trimmed.unlink(missing_ok=True)
        return video_file

    def _run_single_download(self, task: DownloadTask, target_url: str, target_dir: Path, ffmpeg_exe: Optional[str]) -> str:
        downloaded_files: List[Path] = []

        def progress_hook(d: Dict[str, Any]) -> None:
            if task.cancel_event.is_set():
                raise DownloadCancelledError("Kullanici tarafindan iptal edildi.")

            st = d.get("status")
            info_dict = d.get("info_dict") or {}
            live_title = info_dict.get("title")
            if live_title and task.title in ("Queued Media", "Baglanti Bekleniyor", task.url):
                task.title = str(live_title)

            if st == "downloading":
                task.status = "downloading"
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                done = d.get("downloaded_bytes") or 0
                spd = d.get("speed")
                eta = d.get("eta")

                task.speed_text = f"{spd / (1024 * 1024):.2f} MB/s" if spd else "--"
                task.eta_text = format_duration(eta) if isinstance(eta, (int, float)) else "--"
                task.size_text = format_bytes(total or done)

                if total and total > 0:
                    task.progress = min(0.98, max(0.0, float(done) / float(total)))
                else:
                    frag_idx = d.get("fragment_index")
                    frag_cnt = d.get("fragment_count")
                    if frag_idx and frag_cnt:
                        task.progress = min(0.98, float(frag_idx) / float(frag_cnt))
                    else:
                        task.progress = 0.5
                self._emit_update(task)

            elif st == "finished":
                fn = d.get("filename")
                if fn:
                    downloaded_files.append(Path(fn))
                task.progress = 0.98
                task.status = "processing"
                self._emit_update(task)

        ydl_opts: Dict[str, Any] = {
            "outtmpl": self._build_output_template(target_dir, task),
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "retries": 4,
            "fragment_retries": 5,
            "socket_timeout": 30,
            "windowsfilenames": True,
            "trim_file_name": 180,
            "noplaylist": not task.allow_playlist,
            "progress_hooks": [progress_hook],
            "logger": _SilentYtdlpLogger(self._emit_log),
            "http_headers": {"User-Agent": USER_AGENT},
        }

        if task.referer_url:
            ydl_opts["http_headers"]["Referer"] = task.referer_url
            parsed_ref = urllib.parse.urlsplit(task.referer_url)
            if parsed_ref.scheme and parsed_ref.netloc:
                ydl_opts["http_headers"]["Origin"] = f"{parsed_ref.scheme}://{parsed_ref.netloc}"

        if ffmpeg_exe:
            ydl_opts["ffmpeg_location"] = ffmpeg_exe

        qjs_exe = resolve_qjs_path()
        if qjs_exe:
            ydl_opts["js_runtimes"] = {"quickjs": {"path": qjs_exe}}

        speed_kbps = int(self.config.get("speed_limit_kbps", 0) or 0)
        if speed_kbps > 0:
            ydl_opts["ratelimit"] = speed_kbps * 1024

        cookies_file = str(self.config.get("cookies_file", "") or "").strip()
        if cookies_file and os.path.isfile(cookies_file):
            ydl_opts["cookiefile"] = cookies_file

        proxy_url = str(self.config.get("proxy_url", "") or "").strip()
        if proxy_url:
            ydl_opts["proxy"] = proxy_url

        if task.subtitles and task.mode == "video":
            ydl_opts["writesubtitles"] = True
            ydl_opts["subtitleslangs"] = ["tr", "en", "de", "es", "fr"]

        if task.sponsorblock and ffmpeg_exe:
            sb_cats = ["sponsor", "selfpromo", "interaction"]
            ydl_opts["postprocessors"] = [
                {"key": "SponsorBlock", "categories": sb_cats, "when": "after_filter"},
                {
                    "key": "ModifyChapters",
                    "remove_sponsor_segments": set(sb_cats),
                    "force_keyframes": False,
                },
            ]

        if task.mode == "audio":
            ydl_opts["format"] = "bestaudio/best"
        else:
            container = (task.container or "mp4").lower()
            height_cap = ""
            if task.quality.isdigit():
                height_cap = f"[height<={task.quality}]"

            if ffmpeg_exe:
                if container == "mp4":
                    fmt = (
                        f"bestvideo{height_cap}[ext=mp4]+bestaudio[ext=m4a]/"
                        f"bestvideo{height_cap}+bestaudio/best{height_cap}/best"
                    )
                else:
                    fmt = f"bestvideo{height_cap}+bestaudio/best{height_cap}/best"
                ydl_opts["format"] = fmt
                ydl_opts["merge_output_format"] = container
            else:
                ydl_opts["format"] = f"best{height_cap}[ext=mp4]/best{height_cap}/best"

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target_url, download=True)
            if not info:
                raise RuntimeError("Medya kaynagi cozumlenemedi.")

            entries: List[Dict[str, Any]] = []
            if "entries" in info and info["entries"] is not None:
                entries = [e for e in info["entries"] if isinstance(e, dict)]
            else:
                entries = [info]

            if entries:
                primary_title = entries[0].get("title")
                if primary_title and (not task.custom_filename):
                    task.title = (
                        f"{info.get('title', primary_title)} ({len(entries)} oge)"
                        if len(entries) > 1
                        else str(primary_title)
                    )

            final_outputs: List[Path] = []
            for entry in entries:
                if task.cancel_event.is_set():
                    raise DownloadCancelledError("Kullanici tarafindan iptal edildi.")

                req_downloads = entry.get("requested_downloads") or []
                candidate_path: Optional[Path] = None
                if req_downloads and req_downloads[0].get("filepath"):
                    candidate_path = Path(req_downloads[0]["filepath"])
                else:
                    prepared = Path(ydl.prepare_filename(entry))
                    if prepared.exists():
                        candidate_path = prepared
                    else:
                        # Check merged container extension
                        merged_cand = prepared.with_suffix(f".{task.container.lower()}")
                        if merged_cand.exists():
                            candidate_path = merged_cand

                if not candidate_path and downloaded_files:
                    for df in reversed(downloaded_files):
                        if df.exists():
                            candidate_path = df
                            break

                if candidate_path and candidate_path.exists():
                    if task.mode == "audio" and ffmpeg_exe:
                        meta_title = str(entry.get("track") or entry.get("title") or candidate_path.stem)
                        meta_artist = str(entry.get("artist") or entry.get("uploader") or entry.get("channel") or "")
                        converted = self._transcode_audio_with_ffmpeg(
                            task=task,
                            ffmpeg_exe=ffmpeg_exe,
                            raw_file=candidate_path,
                            target_dir=target_dir,
                            meta_title=meta_title,
                            meta_artist=meta_artist,
                        )
                        if task.embed_thumbnail:
                            self._embed_audio_cover_art(converted, entry.get("thumbnail"))
                        final_outputs.append(converted)
                    elif task.mode == "video" and ffmpeg_exe and (task.clip_start or task.clip_end):
                        trimmed = self._trim_video_clip_with_ffmpeg(task, ffmpeg_exe, candidate_path)
                        final_outputs.append(trimmed)
                    else:
                        final_outputs.append(candidate_path)

        if not final_outputs:
            # Locate newest file in target_dir fallback
            existing = [df for df in downloaded_files if df.exists()]
            if existing:
                final_outputs.append(existing[-1])

        if not final_outputs:
            raise RuntimeError("Cikti dosyasi olusturulamadi.")

        last_file = final_outputs[-1]
        task.size_text = format_bytes(last_file.stat().st_size)
        return str(last_file)

    def _embed_audio_cover_art(self, audio_path: Path, thumb_url: Optional[str]) -> None:
        """Embed cover artwork into MP3, FLAC, or M4A audio files using pure-Python Mutagen."""
        if not thumb_url or not isinstance(thumb_url, str) or not thumb_url.startswith(("http://", "https://")):
            return
        try:
            req = urllib.request.Request(thumb_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=6, context=_build_ssl_context()) as resp:
                img_bytes = resp.read(2_500_000)
                mime = resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip() or "image/jpeg"
            if not img_bytes:
                return

            ext = audio_path.suffix.lower()
            if ext == ".mp3":
                from mutagen.id3 import APIC, ID3
                from mutagen.mp3 import MP3
                audio = MP3(str(audio_path), ID3=ID3)
                if audio.tags is None:
                    audio.add_tags()
                assert audio.tags is not None
                audio.tags.add(APIC(encoding=3, mime=mime, type=3, desc="Cover", data=img_bytes))
                audio.save(v2_version=3)
            elif ext == ".flac":
                from mutagen.flac import FLAC, Picture
                audio_f = FLAC(str(audio_path))
                pic = Picture()
                pic.type = 3
                pic.mime = mime
                pic.data = img_bytes
                audio_f.add_picture(pic)
                audio_f.save()
            elif ext == ".m4a":
                from mutagen.mp4 import MP4, MP4Cover
                audio_m = MP4(str(audio_path))
                fmt = MP4Cover.FORMAT_PNG if "png" in mime.lower() else MP4Cover.FORMAT_JPEG
                audio_m["covr"] = [MP4Cover(img_bytes, imageformat=fmt)]
                audio_m.save()
        except Exception:
            pass

    def _execute_task(self, task: DownloadTask) -> None:
        if task.cancel_event.is_set():
            task.status = "cancelled"
            self._emit_update(task)
            return

        task.status = "resolving"
        task.progress = 0.02
        self._emit_update(task)

        ffmpeg_exe = resolve_ffmpeg_path()
        target_dir = self._resolve_target_dir(task)
        self._emit_log(f"[QUEUE] Starting ({task.mode.upper()}): {task.url}")

        try:
            if task.clip_start:
                validate_timestamp(task.clip_start)
            if task.clip_end:
                validate_timestamp(task.clip_end)

            try:
                final_path = self._run_single_download(task, task.url, target_dir, ffmpeg_exe)
            except DownloadCancelledError:
                raise
            except Exception as primary_err:
                if task.cancel_event.is_set():
                    raise DownloadCancelledError("Cancelled by user.")
                cands: List[Tuple[str, str]] = []
                if task.url.startswith(("http://", "https://")) and not any(
                    host in task.url.lower()
                    for host in ("youtube.com", "youtu.be", "spotify.com")
                ):
                    cands = discover_media_candidates(task.url)

                recovered_path: Optional[str] = None
                for cand_url, ref_url in cands:
                    if cand_url == task.url:
                        continue
                    if task.cancel_event.is_set():
                        raise DownloadCancelledError("Cancelled by user.")
                    try:
                        self._emit_log(f"[STREAM] Testing discovered stream: {cand_url}")
                        task.referer_url = ref_url
                        recovered_path = self._run_single_download(task, cand_url, target_dir, ffmpeg_exe)
                        if recovered_path:
                            break
                    except DownloadCancelledError:
                        raise
                    except Exception:
                        continue

                if recovered_path:
                    final_path = recovered_path
                else:
                    raise primary_err

            task.output_path = final_path
            task.progress = 1.0
            task.status = "completed"
            task.speed_text = "--"
            task.eta_text = "00:00"

            media_badge = f"{task.audio_codec.upper()} {task.audio_bitrate}k" if task.mode == "audio" else f"{task.container.upper()} ({task.quality})"
            self.config.append_history(
                title=task.title,
                source_url=task.url,
                output_path=final_path,
                media_type=media_badge,
                status="completed",
            )
            self._emit_update(task)
            self._emit_log(f"[COMPLETED] {task.title} -> {final_path}")

        except DownloadCancelledError:
            task.status = "cancelled"
            task.speed_text = "--"
            task.eta_text = "--"
            self._emit_update(task)
            self._emit_log(f"[CANCELLED] {task.title}")

        except Exception as exc:
            err_msg = str(exc).strip()
            err_msg = re.sub(r"\x1b\[[0-9;]*m", "", err_msg)
            task.status = "error"
            task.error_message = err_msg
            task.speed_text = "--"
            task.eta_text = "--"
            self._emit_update(task)
            self._emit_log(f"[ERROR] {task.title}: {err_msg}")
