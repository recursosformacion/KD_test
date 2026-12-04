# -*- coding: utf-8 -*-
"""Public sports-channel catalogue used to match scheduled broadcasters to playable feeds.

The source is a public M3U channel index, not an event scraper. A channel is
considered for a fixture only when TVEvents explicitly lists that broadcaster.
"""
import os
import re
import time
import unicodedata
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

SPORTS_PLAYLIST_URL = "https://iptv-org.github.io/iptv/categories/sports.m3u"
CACHE_TTL_SECONDS = 900

# Direct feeds are eligible for automatic playback only when hosted by a
# broadcaster's own domain. Community playlist entries on unrelated hosts
# remain useful as catalogue metadata, but are not trusted as playable sources.
OFFICIAL_BROADCASTER_DOMAINS = (
    "rtve.es",
    "ccma.cat",
    "3cat.cat",
    "eitb.eus",
    "cartv.es",
    "crtvg.gal",
    "tvg.gal",
    "rtpa.es",
    "ib3.org",
    "cmmplay.es",
    "canalextremadura.es",
)


def is_official_broadcaster_url(url):
    """Return true only for HTTPS URLs on a recognised broadcaster domain."""
    try:
        parsed = urlsplit(str(url or "").strip())
        host = (parsed.hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    return bool(
        parsed.scheme == "https"
        and host
        and any(host == domain or host.endswith("." + domain)
                for domain in OFFICIAL_BROADCASTER_DOMAINS)
    )


def _normalise_name(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    text = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", text)
    text = re.sub(r"\b(?:\d{3,4}p|uhd|fhd|hd|sd|4k)\b", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    words = [word for word in text.split() if word != "3cat"]
    country_suffixes = {
        "spain", "esp", "portugal", "germany", "deutschland", "france",
        "italy", "italia", "uk", "ireland", "romania", "serbia",
        "croatia", "bulgaria", "hungary", "poland", "turkiye", "turkey",
        "argentina", "brazil", "brasil", "mexico", "colombia", "chile",
        "peru", "usa", "united", "kingdom",
    }
    while words and words[-1] in country_suffixes:
        words.pop()
    if len(words) >= 2 and words[-2:] == ["united", "kingdom"]:
        words = words[:-2]
    return " ".join(words)


def channel_names_match(schedule_name, catalogue_name):
    """Match broadcaster labels conservatively, avoiding generic one-word matches."""
    left = _normalise_name(schedule_name)
    right = _normalise_name(catalogue_name)
    if not left or not right:
        return False
    return left == right


def parse_sports_playlist(text):
    """Parse direct HTTP(S) entries; skip plugin links and entries needing VLC headers."""
    rows = []
    pending_name = ""
    needs_headers = False
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            pending_name = line.rsplit(",", 1)[-1].strip()
            lowered = line.casefold()
            needs_headers = "http-user-agent=" in lowered or "http-referrer=" in lowered
        elif line.startswith("#EXTVLCOPT:") or line.startswith("#KODIPROP:"):
            needs_headers = True
        elif line and not line.startswith("#") and pending_name:
            if not needs_headers and line.lower().startswith(("http://", "https://")):
                rows.append({"name": pending_name, "url": line, "source": "iptv-org"})
            pending_name = ""
            needs_headers = False
    return rows


def fetch_sports_channels(cache_path=None, timeout=12, force=False):
    """Fetch and cache the public sports-channel M3U for 15 minutes."""
    if cache_path and not force and os.path.isfile(cache_path):
        try:
            age = time.time() - os.path.getmtime(cache_path)
            if 0 <= age <= CACHE_TTL_SECONDS:
                with open(cache_path, "r", encoding="utf-8") as handle:
                    cached = parse_sports_playlist(handle.read())
                if cached:
                    return cached
        except (OSError, UnicodeError):
            pass

    request = Request(
        SPORTS_PLAYLIST_URL,
        headers={"User-Agent": "MatchFinder-Kodi/0.10.13", "Accept": "audio/x-mpegurl,text/plain,*/*"},
    )
    with urlopen(request, timeout=timeout) as response:
        payload = response.read().decode("utf-8", "replace")
    rows = parse_sports_playlist(payload)
    if cache_path:
        directory = os.path.dirname(cache_path)
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        temporary = cache_path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(temporary, cache_path)
    return rows
