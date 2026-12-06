# -*- coding: utf-8 -*-
"""Metadata-only adapter for the public DaddyLive sports schedule.

The parser keeps visible event labels and broadcaster names only. It never
reads href attributes, player pages, embeds, media endpoints or stream URLs.
"""
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from resources.lib.utils import log

SCHEDULE_URL = "https://thedaddy.li/"
# Public mirror maintained outside the add-on. Only the visible #EXTINF title
# and group are read; the following playback URL line is never parsed.
MIRROR_EVENTS_URL = (
    "https://raw.githubusercontent.com/jamie-203/daddylivehd-m3u/main/"
    "daddylive-events.m3u8"
)
CACHE_TTL_SECONDS = 180
STALE_CACHE_TTL_SECONDS = 900
MAX_RESPONSE_BYTES = 3 * 1024 * 1024
USER_AGENT = "MatchFinder-Kodi/0.10.60"
_EVENT_RE = re.compile(
    r"^(?P<time>\d{1,2}:\d{2})\s+.*?\b(?P<league>[^:]{2,90})\s*:\s*"
    r"(?P<home>.+?)\s+vs\.?\s+(?P<away>.+?)\s*$",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"(?P<day>\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(?P<month>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)\s+(?P<year>\d{4})",
    re.IGNORECASE,
)
_MIRROR_EVENT_RE = re.compile(
    r"^(?P<league>.{2,90}?)\s*:\s*(?P<home>.+?)\s+vs\.?\s+(?P<away>.+?)"
    r"(?:\s*\((?P<channel>[^()]*)\))?\s*$",
    re.IGNORECASE,
)
_MIRROR_PAIR_RE = re.compile(
    r"^(?P<home>.+?)\s+vs\.?\s+(?P<away>.+?)"
    r"(?:\s*\((?P<channel>[^()]*)\))?\s*$",
    re.IGNORECASE,
)
_NON_SOCCER_GROUP_MARKERS = (
    "basketball", "am. football", "american football", "motorsport",
    "baseball", "rugby", "tennis", "athletics", "handball", "golf",
    "ice hockey", "sailing", "volleyball", "cricket", "darts", "snooker",
    "boxing", "mma", "wrestling", "cycling", "esports", "formula",
)


def _split_extinf(line):
    """Split #EXTINF metadata from its display title, respecting quotes."""
    quoted = False
    for index, char in enumerate(line):
        if char == '"':
            quoted = not quoted
        elif char == "," and not quoted:
            return line[:index], line[index + 1:].strip()
    return line, ""


def _extinf_attributes(metadata):
    return {
        key.casefold(): value
        for key, value in re.findall(r'([\w-]+)="([^"]*)"', metadata)
    }


def _is_soccer_group(group):
    value = str(group or "").strip().casefold()
    if not value:
        return True
    return not any(marker in value for marker in _NON_SOCCER_GROUP_MARKERS)


def _mirror_title_parts(title):
    """Return (league, home, away, channel) from a mirror event title."""
    text = re.sub(
        r"^\s*(?:soccer|football)\s*\|\s*", "", str(title or "").strip(),
        flags=re.IGNORECASE,
    )
    match = _MIRROR_EVENT_RE.match(text)
    if match:
        league = match.group("league").strip(" ·|-")
    else:
        match = _MIRROR_PAIR_RE.match(text)
        if not match:
            return None
        league = ""
    home = match.group("home").strip(" ·|")
    away = match.group("away").strip(" ·|")
    channel = (match.group("channel") or "").strip().lstrip("#").strip()
    if not home or not away or len(home) > 100 or len(away) > 100:
        return None
    return league, home, away, channel


def _is_http_url(value):
    try:
        parsed = urlsplit(str(value or "").strip())
    except ValueError:
        return False
    return bool(
        parsed.scheme in ("http", "https")
        and parsed.hostname
        and not parsed.username
        and not parsed.password
    )


def _entry_headers(lines):
    """Read only the request headers declared by the playlist entry."""
    headers = {}
    for raw in lines or []:
        line = raw.strip()
        lowered = line.casefold()
        if lowered.startswith("#extvlcopt:http-referrer="):
            value = line.split("=", 1)[1].strip()
            if _is_http_url(value):
                headers["Referer"] = value
        elif lowered.startswith("#extvlcopt:http-user-agent="):
            value = line.split("=", 1)[1].strip()
            if value:
                headers["User-Agent"] = value
    return headers


def parse_daddylive_mirror_playlist(text, observed_at=None):
    """Parse mirror events and pair each announcement with its published URL.

    The URL line is retained so the independent candidate can be offered to the
    user, always labelled as unverified. Nothing is resolved or authenticated
    here; the caller decides whether to attempt playback.
    """
    observed = observed_at or datetime.now(timezone.utc).isoformat()
    rows = []
    seen = set()
    pending = None
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            metadata, title = _split_extinf(line)
            attrs = _extinf_attributes(metadata)
            group = attrs.get("group-title", "")
            parts = (
                _mirror_title_parts(title) if _is_soccer_group(group) else None
            )
            pending = {
                "group": group,
                "parts": parts,
                "extra": [],
            } if parts else None
            continue
        if pending is None:
            continue
        if not line:
            continue
        if line.startswith("#EXTVLCOPT:") or line.startswith("#KODIPROP:"):
            pending["extra"].append(line)
            continue
        if line.startswith("#"):
            continue
        url = line
        entry = pending
        pending = None
        if not _is_http_url(url):
            continue
        league, home, away, channel = entry["parts"]
        key = (
            league.casefold(), home.casefold(), away.casefold(),
            channel.casefold(), url.casefold(),
        )
        if key in seen:
            continue
        seen.add(key)
        digest = hashlib.sha1(
            "{}|{}|{}|{}|{}".format(league, home, away, channel, url)
            .encode("utf-8")
        ).hexdigest()[:12]
        rows.append({
            "id": "daddylive-mirror:{}".format(digest),
            "league": league or entry["group"] or "Fútbol",
            "home_team": home,
            "away_team": away,
            "kickoff_utc": "",
            "kickoff_local": "",
            "sort_key": 0.0,
            "state": "prematch",
            "channels": [channel] if channel else ["DaddyLive"],
            "source": "DaddyLive (espejo público, enlace no verificado)",
            "provider_status": "independent",
            "rights_status": "unknown",
            "time_unknown": True,
            "url": url,
            "url_kind": "direct_candidate",
            "http_headers": _entry_headers(entry["extra"]),
            "observed_at": observed,
        })
    return rows


class _VisibleTextParser(HTMLParser):
    """Extract visible text only; anchor destinations are deliberately ignored."""

    _BLOCKS = {"br", "p", "div", "li", "tr", "td", "section", "article", "h1", "h2", "h3"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines = []
        self.current = []

    def _flush(self):
        value = " ".join(" ".join(self.current).split())
        if value:
            self.lines.append(value)
        self.current = []

    def handle_starttag(self, tag, attrs):
        if tag in self._BLOCKS:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self._BLOCKS or tag == "a":
            self._flush()

    def handle_data(self, data):
        value = " ".join(str(data or "").split())
        if value:
            self.current.append(value)

    def result(self):
        self._flush()
        return self.lines


def _schedule_date(lines):
    for line in lines:
        match = _DATE_RE.search(line)
        if not match:
            continue
        try:
            return datetime.strptime(
                "{} {} {}".format(
                    match.group("day"), match.group("month")[:3], match.group("year")
                ),
                "%d %b %Y",
            ).date()
        except ValueError:
            continue
    return None


def parse_daddylive_schedule(html, observed_at=None):
    """Parse fixture headings and adjacent visible channel labels."""
    parser = _VisibleTextParser()
    parser.feed(str(html or ""))
    lines = parser.result()
    schedule_date = None
    observed = observed_at or datetime.now(timezone.utc).isoformat()
    rows = []
    current = None

    def save():
        if current is None:
            return
        current["channels"] = list(dict.fromkeys(current["channels"]))[:30]
        rows.append(current.copy())

    for line in lines:
        if "schedule time" in line.casefold() or line.strip().endswith("GMT"):
            schedule_date = _schedule_date([line])
            continue
        match = _EVENT_RE.match(line)
        if match:
            save()
            current = None
            if schedule_date is None:
                continue
            try:
                kickoff = datetime.strptime(
                    "{} {}".format(schedule_date.isoformat(), match.group("time")),
                    "%Y-%m-%d %H:%M",
                ).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            home = match.group("home").strip(" ·|")
            away = match.group("away").strip(" ·|")
            if not home or not away or len(home) > 100 or len(away) > 100:
                continue
            current = {
                "id": "{}:{}:{}:{}".format(
                    schedule_date.isoformat(), match.group("time"),
                    home.casefold(), away.casefold(),
                ),
                "league": match.group("league").strip(),
                "home_team": home,
                "away_team": away,
                "kickoff_utc": kickoff.isoformat().replace("+00:00", "Z"),
                "kickoff_local": kickoff.astimezone().strftime("%d/%m %H:%M"),
                "sort_key": kickoff.timestamp(),
                "state": "prematch",
                "channels": [],
                "source": "DaddyLive schedule",
                "provider_status": "independent",
                "rights_status": "unknown",
                "observed_at": observed,
            }
            continue
        if current is None or not line:
            continue
        # Ignore category headings, navigation and generic action labels.
        if len(line) <= 55 and not re.search(r"\b(stream|watch|event|schedule)\b", line, re.I):
            if not re.match(r"^(all |upcoming|today|yesterday|tomorrow)", line, re.I):
                current["channels"].append(line)

    save()
    return [row for row in rows if row["channels"]]


def _read_cache(path):
    if not path or not os.path.isfile(path):
        return None, None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            saved = json.load(handle)
        age = max(0, time.time() - float(saved.get("fetched_at", 0)))
        return saved.get("html"), age
    except (OSError, ValueError, TypeError):
        return None, None


def _write_cache(path, html):
    if not path:
        return
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        os.makedirs(parent)
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump({"fetched_at": time.time(), "html": html}, handle)
    os.replace(temporary, path)


def _fetch_text(url, timeout, accept):
    request = Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": accept,
    })
    with urlopen(request, timeout=max(2, min(int(timeout), 12))) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("La respuesta de DaddyLive supera el límite de tamaño.")
    return raw.decode("utf-8", "replace")


def _compact_soccer_playlist(text):
    """Keep soccer announcements plus their published URL and request headers.

    Non-soccer entries and entries without a valid URL are dropped. The result
    is what gets cached, so unrelated channels from the mirror are not kept.
    """
    output = []
    block = []
    keep = False
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            metadata, title = _split_extinf(line)
            group = _extinf_attributes(metadata).get("group-title", "")
            keep = _is_soccer_group(group) and _mirror_title_parts(title) is not None
            block = [line]
            continue
        if not block:
            continue
        if line.startswith("#EXTVLCOPT:") or line.startswith("#KODIPROP:"):
            block.append(line)
            continue
        if not line or line.startswith("#"):
            continue
        if keep and _is_http_url(line):
            output.extend(block)
            output.append(line)
        block = []
        keep = False
    return "\n".join(output)


def _observed_at(age):
    """Approximate the original fetch time so metadata-only rows can expire."""
    if age is None:
        return datetime.now(timezone.utc).isoformat()
    return datetime.fromtimestamp(
        max(0.0, time.time() - float(age)), timezone.utc
    ).isoformat()


def fetch_daddylive_broadcasts(cache_path=None, timeout=8, **_context):
    """Fetch public schedule metadata with an independent mirror fallback.

    The primary site is often blocked by local networks. When it is unreachable,
    the public events mirror still publishes event titles, groups and candidate
    links. Those links are retained and returned as unverified candidates; the
    add-on labels them as such and never treats them as authorized sources.
    """
    # Do not share TVEvents' cache file: each provider owns an isolated snapshot.
    own_cache = (cache_path + ".daddylive") if cache_path else None
    mirror_cache = (cache_path + ".daddylive-mirror.m3u8") if cache_path else None
    cached_html, age = _read_cache(own_cache)
    if cached_html is not None and age is not None and age <= CACHE_TTL_SECONDS:
        rows = parse_daddylive_schedule(cached_html)
        if rows:
            return rows

    mirror_text, mirror_age = _read_cache(mirror_cache)
    if mirror_text is not None:
        mirror_text = _compact_soccer_playlist(mirror_text)
    if mirror_text is not None and mirror_age is not None and mirror_age <= CACHE_TTL_SECONDS:
        rows = parse_daddylive_mirror_playlist(
            mirror_text, observed_at=_observed_at(mirror_age)
        )
        if rows:
            return rows

    primary_error = None
    try:
        html = _fetch_text(SCHEDULE_URL, timeout, "text/html")
        rows = parse_daddylive_schedule(html)
        if not rows:
            raise ValueError("DaddyLive no devolvió eventos reconocibles en su agenda.")
        _write_cache(own_cache, html)
        return rows
    except Exception as exc:
        primary_error = exc

    try:
        text = _fetch_text(
            MIRROR_EVENTS_URL, timeout,
            "application/vnd.apple.mpegurl, application/x-mpegURL, text/plain, */*",
        )
        metadata_text = _compact_soccer_playlist(text)
        rows = parse_daddylive_mirror_playlist(metadata_text)
        if not rows:
            raise ValueError("El espejo de DaddyLive no devolvió eventos reconocibles.")
        _write_cache(mirror_cache, metadata_text)
        log(
            "DaddyLive: agenda directa no accesible; usando espejo público "
            "({} eventos y enlaces no verificados).".format(len(rows))
        )
        return rows
    except Exception:
        if (
            mirror_text is not None
            and mirror_age is not None
            and mirror_age <= STALE_CACHE_TTL_SECONDS
        ):
            rows = parse_daddylive_mirror_playlist(
                mirror_text, observed_at=_observed_at(mirror_age)
            )
            if rows:
                return rows
        if (
            cached_html is not None
            and age is not None
            and age <= STALE_CACHE_TTL_SECONDS
        ):
            rows = parse_daddylive_schedule(cached_html)
            if rows:
                return rows
        raise primary_error if primary_error is not None else RuntimeError(
            "No se pudo obtener la agenda de DaddyLive."
        )
