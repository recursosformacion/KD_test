# -*- coding: utf-8 -*-
"""Import event-specific football candidates from a third-party M3U playlist.

This module only reads published M3U metadata. It does not resolve player pages,
decrypt tokens, proxy media, or probe streams. Every imported URL remains pending
until the user selects it in MatchFinder.
"""
import os
import re
import time
import unicodedata
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

CACHE_TTL_SECONDS = 300
MAX_PLAYLIST_BYTES = 5 * 1024 * 1024
USER_AGENT = "MatchFinder-Kodi/0.10.33"
SOCCER_GROUP_MARKERS = ("soccer", "football events")
KNOWN_STALE_SOURCE_URLS = frozenset({
    "https://raw.githubusercontent.com/jamie-203/daddylivehd-m3u/main/daddylive-events.m3u8",
})


def is_known_stale_source(playlist_url):
    """Reject the archived DaddyLive snapshot last updated on 2025-09-21."""
    return str(playlist_url or "").strip().casefold() in KNOWN_STALE_SOURCE_URLS


def _valid_http_url(value):
    try:
        parsed = urlsplit(str(value or "").strip())
        return bool(
            parsed.scheme in ("http", "https")
            and parsed.hostname
            and not parsed.username
            and not parsed.password
        )
    except ValueError:
        return False


def _split_extinf(line):
    """Split #EXTINF metadata and display title at the first unquoted comma."""
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "," and not quoted:
            return line[:index], line[index + 1:].strip()
    return line, ""


def _attributes(metadata):
    return {
        key.casefold(): value
        for key, value in re.findall(r'([\w-]+)="([^"]*)"', metadata)
    }


def _is_soccer_group(group):
    value = str(group or "").strip().casefold()
    if "american" in value or value.startswith("am."):
        return False
    return any(marker in value for marker in SOCCER_GROUP_MARKERS)


def parse_daddylive_event_playlist(text):
    """Return unverified event-specific soccer candidates from an M3U document."""
    candidates = []
    metadata = None
    title = ""
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            metadata, title = _split_extinf(line)
            continue
        if line.startswith("#"):
            continue
        if metadata is None:
            continue

        attrs = _attributes(metadata)
        group = attrs.get("group-title", "")
        url = line
        if _is_soccer_group(group) and title and _valid_http_url(url):
            event_title = title.strip()
            channel_name = ""
            channel_match = re.search(r"\(([^()]*)\)\s*$", event_title)
            if channel_match:
                channel_name = channel_match.group(1).strip().lstrip("#").strip()
                event_title = event_title[:channel_match.start()].strip()
            if event_title:
                source = "DaddyLive M3U"
                if channel_name:
                    source += " · " + channel_name
                candidates.append({
                    "title": event_title,
                    "source_channel": source,
                    "url": url,
                    "status": "pending",
                    "availability": "unknown",
                    "provider": "third_party_m3u",
                    "tvg_id": attrs.get("tvg-id", ""),
                    "tvg_logo": attrs.get("tvg-logo", ""),
                })
        metadata = None
        title = ""

    # A URL repeated under different event titles is ambiguous: the M3U metadata
    # does not prove that it is the stream for any one of those fixtures. Keep the
    # rows for diagnostics, but explicitly classify them as shared/ambiguous.
    url_events = {}
    for candidate in candidates:
        identity = " ".join(_normalise_event_title(candidate.get("title", "")))
        url_events.setdefault(candidate["url"].casefold(), set()).add(identity)

    for candidate in candidates:
        owners = url_events.get(candidate["url"].casefold(), set())
        candidate["source_scope"] = "event" if len(owners) == 1 else "shared"
        candidate["source_scope_reason"] = (
            "" if len(owners) == 1
            else "La misma URL aparece asociada a varios eventos distintos en el M3U."
        )
    return candidates


def _normalise_event_title(value):
    """Stable token identity for comparing event labels attached to one URL."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.findall(r"[a-z0-9]+", text.casefold())


def _read_cache(cache_path):
    if not cache_path or not os.path.isfile(cache_path):
        return ""
    try:
        with open(cache_path, "r", encoding="utf-8-sig") as stream:
            return stream.read(MAX_PLAYLIST_BYTES + 1)
    except (OSError, UnicodeError):
        return ""


def fetch_event_candidates(playlist_url, cache_path, timeout=10, force=False):
    """Fetch a public M3U feed with a five-minute cache and stale-cache fallback."""
    if not _valid_http_url(playlist_url):
        raise ValueError("La dirección de la lista externa no es HTTP/HTTPS válida.")

    cached_text = _read_cache(cache_path)
    if cached_text and len(cached_text.encode("utf-8")) <= MAX_PLAYLIST_BYTES:
        try:
            age = time.time() - os.path.getmtime(cache_path)
        except OSError:
            age = CACHE_TTL_SECONDS + 1
        if not force and age < CACHE_TTL_SECONDS:
            return parse_daddylive_event_playlist(cached_text)

    request = Request(
        playlist_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.apple.mpegurl, application/x-mpegURL, text/plain, */*",
        },
    )
    try:
        with urlopen(request, timeout=max(3, int(timeout or 10))) as response:
            payload = response.read(MAX_PLAYLIST_BYTES + 1)
        if len(payload) > MAX_PLAYLIST_BYTES:
            raise ValueError("La lista externa supera el límite de 5 MB.")
        text = payload.decode("utf-8-sig", "replace")
        if not text.lstrip().startswith("#EXTM3U"):
            raise ValueError("La respuesta externa no contiene una lista M3U válida.")
        directory = os.path.dirname(os.path.abspath(cache_path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        temporary = cache_path + ".tmp"
        with open(temporary, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, cache_path)
        return parse_daddylive_event_playlist(text)
    except Exception:
        if cached_text and len(cached_text.encode("utf-8")) <= MAX_PLAYLIST_BYTES:
            return parse_daddylive_event_playlist(cached_text)
        raise
