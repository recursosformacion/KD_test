# -*- coding: utf-8 -*-
"""Metadata-only adapter for the public DaddyLive sports schedule.

The parser keeps visible event labels and broadcaster names only. It never
reads href attributes, player pages, embeds, media endpoints or stream URLs.
"""
import json
import os
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.request import Request, urlopen

SCHEDULE_URL = "https://thedaddy.li/"
CACHE_TTL_SECONDS = 180
STALE_CACHE_TTL_SECONDS = 900
MAX_RESPONSE_BYTES = 3 * 1024 * 1024
USER_AGENT = "MatchFinder-Kodi/0.10.49"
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


def fetch_daddylive_broadcasts(cache_path=None, timeout=8, **_context):
    """Fetch public schedule text with short TTL and bounded stale fallback."""
    # Do not share TVEvents' cache file: each provider owns an isolated snapshot.
    own_cache = (cache_path + ".daddylive") if cache_path else None
    cached_html, age = _read_cache(own_cache)
    if cached_html is not None and age is not None and age <= CACHE_TTL_SECONDS:
        return parse_daddylive_schedule(cached_html)

    request = Request(SCHEDULE_URL, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html",
    })
    try:
        with urlopen(request, timeout=max(2, min(int(timeout), 12))) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
        if len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("La agenda de DaddyLive supera el límite de tamaño.")
        html = raw.decode("utf-8", "replace")
        rows = parse_daddylive_schedule(html)
        if not rows:
            raise ValueError("DaddyLive no devolvió eventos reconocibles en su agenda.")
        _write_cache(own_cache, html)
        return rows
    except Exception:
        if cached_html is not None and age is not None and age <= STALE_CACHE_TTL_SECONDS:
            return parse_daddylive_schedule(cached_html)
        raise
