# -*- coding: utf-8 -*-
"""Import published M3U event candidates without resolving provider player pages."""
import json
import os
import re
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

CACHE_TTL_SECONDS = 300
MAX_PLAYLIST_BYTES = 5 * 1024 * 1024
USER_AGENT = "MatchFinder-Kodi/0.10.34"
DEFAULT_ZERO_STREAMS_URL = "https://raw.githubusercontent.com/Zer0Spce/ZeroStreams/main/playlist.m3u"
SOCCER_GROUP_MARKERS = ("soccer", "football")
def is_known_stale_source(playlist_url):
    """No feed is considered stale solely because its URL is familiar.

    Freshness must be determined from the fetched response and event dates,
    not a permanent URL denylist.
    """
    return False


def _valid_http_url(value):
    try:
        parsed = urlsplit(str(value or "").strip())
        return bool(parsed.scheme in ("http", "https") and parsed.hostname
                    and not parsed.username and not parsed.password)
    except ValueError:
        return False


def _split_extinf(line):
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "," and not quoted:
            return line[:index], line[index + 1:].strip()
    return line, ""


def _attributes(metadata):
    return {key.casefold(): value for key, value in
            re.findall(r'([\w-]+)="([^"]*)"', metadata)}


def _is_soccer_group(group):
    value = str(group or "").strip().casefold()
    if "american" in value or value.startswith("am."):
        return False
    return any(marker in value for marker in SOCCER_GROUP_MARKERS)


def _normalise_event_title(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.findall(r"[a-z0-9]+", text.casefold())


def parse_daddylive_event_playlist(text):
    """Parse soccer M3U rows, including ZeroStreams VLC request headers."""
    candidates = []
    metadata = None
    title = ""
    pending_headers = {}

    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            metadata, title = _split_extinf(line)
            pending_headers = {}
            continue
        if line.startswith("#EXTVLCOPT:"):
            option = line[len("#EXTVLCOPT:"):]
            key, separator, value = option.partition("=")
            if separator:
                normalized = key.strip().casefold()
                # Only standard playback request headers are retained. No cookies,
                # authorization tokens, or arbitrary Kodi properties are imported.
                if normalized == "http-referrer" and _valid_http_url(value):
                    pending_headers["Referer"] = value.strip()
                elif normalized == "http-user-agent" and value.strip():
                    pending_headers["User-Agent"] = value.strip()[:512]
            continue
        if line.startswith("#") or metadata is None:
            continue

        attrs = _attributes(metadata)
        group = attrs.get("group-title", "")
        url = line
        if _is_soccer_group(group) and title and _valid_http_url(url):
            event_title = title.strip()
            # ZeroStreams prefixes titles with the category ("Soccer |").
            event_title = re.sub(r"^Soccer\s*\|\s*", "", event_title, flags=re.I)
            # Older DaddyLive rows append a source name in parentheses.
            channel_match = re.search(r"\(([^()]*)\)\s*$", event_title)
            channel_name = ""
            if channel_match:
                channel_name = channel_match.group(1).strip().lstrip("#").strip()
                event_title = event_title[:channel_match.start()].strip()

            is_zerostreams = "zerostreams." in attrs.get("tvg-id", "").casefold()
            provider = "ZeroStreams" if is_zerostreams else (
                "DaddyLive M3U" if ("football events" in group.casefold() or "soccer events" in group.casefold()) else "M3U externo"
            )
            source = provider
            if channel_name:
                source += " · " + channel_name
            elif re.search(r"\bFeed\s+\d+\b", event_title, re.I):
                feed = re.search(r"\bFeed\s+\d+\b", event_title, re.I).group(0)
                source += " · " + feed

            if event_title:
                candidates.append({
                    "title": event_title,
                    "source_channel": source,
                    "url": url,
                    "status": "pending",
                    "availability": "unknown",
                    "legal_status": "unknown",
                    "provider": "zerostreams_m3u" if provider == "ZeroStreams" else "third_party_m3u",
                    "provider_validation_claim": attrs.get("x-stream-status", "not-stated"),
                    "group": group,
                    "tvg_id": attrs.get("tvg-id", ""),
                    "tvg_logo": attrs.get("tvg-logo", ""),
                    "http_headers": dict(pending_headers),
                    "url_kind": "direct_candidate",
                    "match_kind": (
                        "event"
                        if re.search(r"\bvs\.?\b", event_title, re.IGNORECASE)
                        else "competition"
                    ),
                })
        metadata = None
        title = ""
        pending_headers = {}

    # Keep duplicate URLs, but do not claim that a shared feed belongs to one event.
    url_events = {}
    for candidate in candidates:
        identity = " ".join(_normalise_event_title(candidate.get("title", "")))
        url_events.setdefault(candidate["url"].casefold(), set()).add(identity)
    for candidate in candidates:
        owners = url_events.get(candidate["url"].casefold(), set())
        candidate["source_scope"] = "event" if len(owners) == 1 else "shared"
        candidate["source_scope_reason"] = (
            "" if len(owners) == 1 else
            "La misma URL aparece asociada a varios eventos distintos en el M3U."
        )
    return candidates


def _read_cache(cache_path):
    if not cache_path or not os.path.isfile(cache_path):
        return ""
    try:
        with open(cache_path, "r", encoding="utf-8-sig") as stream:
            return stream.read(MAX_PLAYLIST_BYTES + 1)
    except (OSError, UnicodeError):
        return ""


def _read_http_cache_metadata(cache_path):
    try:
        with open(cache_path + ".http.json", "r", encoding="utf-8") as stream:
            value = json.load(stream)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def _write_http_cache_metadata(cache_path, values):
    temporary = cache_path + ".http.json.tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as stream:
            json.dump(values, stream)
        os.replace(temporary, cache_path + ".http.json")
    except OSError:
        try:
            if os.path.exists(temporary):
                os.remove(temporary)
        except OSError:
            pass


def fetch_event_candidates(playlist_url, cache_path, timeout=10, force=False):
    """Refresh every five minutes, use HTTP validators, and retain last good copy."""
    if not _valid_http_url(playlist_url):
        raise ValueError("La dirección de la lista externa no es HTTP/HTTPS válida.")

    cached_text = _read_cache(cache_path)
    cache_valid = bool(cached_text and len(cached_text.encode("utf-8")) <= MAX_PLAYLIST_BYTES
                       and cached_text.lstrip().startswith("#EXTM3U"))
    if cache_valid:
        try:
            age = time.time() - os.path.getmtime(cache_path)
        except OSError:
            age = CACHE_TTL_SECONDS + 1
        if not force and age < CACHE_TTL_SECONDS:
            return parse_daddylive_event_playlist(cached_text)

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.apple.mpegurl, application/x-mpegURL, text/plain, */*",
    }
    validators = _read_http_cache_metadata(cache_path)
    if cache_valid:
        if validators.get("etag"):
            headers["If-None-Match"] = validators["etag"]
        if validators.get("last_modified"):
            headers["If-Modified-Since"] = validators["last_modified"]

    request = Request(playlist_url, headers=headers)
    try:
        try:
            response = urlopen(request, timeout=max(3, int(timeout or 10)))
        except HTTPError as exc:
            if exc.code == 304 and cache_valid:
                os.utime(cache_path, None)
                return parse_daddylive_event_playlist(cached_text)
            raise
        with response:
            payload = response.read(MAX_PLAYLIST_BYTES + 1)
            new_validators = {
                "etag": response.headers.get("ETag", ""),
                "last_modified": response.headers.get("Last-Modified", ""),
            }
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
        _write_http_cache_metadata(cache_path, new_validators)
        return parse_daddylive_event_playlist(text)
    except Exception:
        if cache_valid:
            return parse_daddylive_event_playlist(cached_text)
        raise
