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

# URL validation is deliberately separate from any assessment of distribution rights.
# The caller performs DNS/private-network and redirect checks in quality_checker.
def is_http_media_candidate_url(url):
    """Accept a syntactically valid public HTTP(S) candidate; do not infer rights from its host."""
    try:
        parsed = urlsplit(str(url or "").strip())
        return bool(
            parsed.scheme in ("http", "https")
            and parsed.hostname
            and not parsed.username
            and not parsed.password
        )
    except ValueError:
        return False


def is_direct_media_candidate_url(url):
    """True only for URLs Kodi can demux directly, not arbitrary web pages."""
    if not is_http_media_candidate_url(url):
        return False
    try:
        path = urlsplit(str(url or "")).path.casefold()
    except ValueError:
        return False
    return path.endswith((".m3u8", ".mpd", ".mp4", ".mkv", ".ts"))


# Backward-compatible name for older callers. This is not a rights/officiality test.
def is_official_broadcaster_url(url):
    return is_http_media_candidate_url(url)


_COUNTRY_ALIASES = {
    "spain": "spain", "esp": "spain", "espana": "spain",
    "portugal": "portugal", "por": "portugal",
    "germany": "germany", "deutschland": "germany", "deutsch": "germany", "ger": "germany",
    "france": "france", "fra": "france",
    "italy": "italy", "italia": "italy", "ita": "italy",
    "uk": "uk", "gbr": "uk", "england": "uk",
    "ireland": "ireland", "irl": "ireland",
    "romania": "romania", "rou": "romania",
    "serbia": "serbia", "srb": "serbia",
    "croatia": "croatia", "cro": "croatia",
    "bulgaria": "bulgaria", "bul": "bulgaria",
    "hungary": "hungary", "hun": "hungary",
    "poland": "poland", "pol": "poland",
    "turkiye": "turkey", "turkey": "turkey", "tur": "turkey",
    "argentina": "argentina", "arg": "argentina",
    "brazil": "brazil", "brasil": "brazil", "bra": "brazil",
    "mexico": "mexico", "mex": "mexico",
    "colombia": "colombia", "col": "colombia",
    "chile": "chile", "chi": "chile",
    "peru": "peru", "per": "peru",
    "usa": "usa", "us": "usa",
    "uruguay": "uruguay", "uru": "uruguay",
    "venezuela": "venezuela", "ven": "venezuela",
    "ecuador": "ecuador", "ecu": "ecuador",
    "bolivia": "bolivia", "bol": "bolivia",
    "paraguay": "paraguay", "par": "paraguay",
    "netherlands": "netherlands", "ned": "netherlands",
    "belgium": "belgium", "bel": "belgium",
    "austria": "austria", "aut": "austria",
    "switzerland": "switzerland", "sui": "switzerland",
    "denmark": "denmark", "den": "denmark",
    "finland": "finland", "fin": "finland",
    "norway": "norway", "nor": "norway",
    "sweden": "sweden", "swe": "sweden",
    "iceland": "iceland", "ice": "iceland",
    "czech": "czech", "cze": "czech",
    "slovakia": "slovakia", "svk": "slovakia",
    "slovenia": "slovenia", "svn": "slovenia",
    "greece": "greece", "gre": "greece",
    "cyprus": "cyprus", "cyp": "cyprus",
    "malta": "malta", "mlt": "malta",
    "armenia": "armenia", "arm": "armenia",
    "azerbaijan": "azerbaijan", "aze": "azerbaijan",
    "georgia": "georgia", "geo": "georgia",
    "kazakhstan": "kazakhstan", "kaz": "kazakhstan",
    "kyrgyzstan": "kyrgyzstan", "kgz": "kyrgyzstan",
    "tajikistan": "tajikistan", "tjk": "tajikistan",
    "turkmenistan": "turkmenistan", "tkm": "turkmenistan",
    "uzbekistan": "uzbekistan", "uzb": "uzbekistan",
    "moldova": "moldova", "mda": "moldova",
    "estonia": "estonia", "est": "estonia",
    "lithuania": "lithuania", "ltu": "lithuania",
    "latvia": "latvia", "lva": "latvia",
    "russia": "russia", "rus": "russia",
    "ukraine": "ukraine", "ukr": "ukraine",
    "belarus": "belarus", "blr": "belarus",
    "bosnia": "bosnia", "bih": "bosnia",
    "macedonia": "macedonia", "mkd": "macedonia",
    "montenegro": "montenegro", "mne": "montenegro",
    "kosovo": "kosovo", "kos": "kosovo",
    "africa": "africa", "afr": "africa",
    "arab": "arab", "ara": "arab",
    "indonesia": "indonesia", "ina": "indonesia",
    "malaysia": "malaysia", "mys": "malaysia",
    "philippines": "philippines", "phl": "philippines",
    "singapore": "singapore", "sgp": "singapore",
    "thailand": "thailand", "tha": "thailand",
    "vietnam": "vietnam", "vie": "vietnam",
    "china": "china", "chn": "china",
    "japan": "japan", "jpn": "japan",
    "korea": "korea", "kor": "korea",
    "hongkong": "hong kong", "hkg": "hong kong",
    "taiwan": "taiwan", "tpe": "taiwan",
    "india": "india", "ind": "india",
    "pakistan": "pakistan", "pak": "pakistan",
    "bangladesh": "bangladesh", "ban": "bangladesh",
    "nepal": "nepal", "npl": "nepal",
    "maldives": "maldives", "mdl": "maldives",
    "cameroon": "cameroon", "cam": "cameroon",
    "kenya": "kenya", "ken": "kenya",
    "nigeria": "nigeria", "nga": "nigeria",
    "rsa": "south africa", "ghana": "ghana", "gha": "ghana",
    "australia": "australia", "aus": "australia",
    "newzealand": "new zealand", "nzl": "new zealand",
    "canada": "canada", "can": "canada",
}
_COUNTRY_PHRASES = {
    ("united", "kingdom"): "uk",
    ("united", "states"): "usa",
    ("south", "africa"): "south africa",
    ("new", "zealand"): "new zealand",
    ("hong", "kong"): "hong kong",
}


def _name_parts(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    countries = set()
    # Country tags frequently live inside parentheses, e.g. "(Esp)" or
    # "(Por)". Collect them before the brackets are removed from the core name.
    for group in re.findall(r"\(([^)]*)\)|\[([^\]]*)\]", text):
        content = group[0] or group[1]
        content_words = re.findall(r"[a-z0-9]+", content)
        for index in range(len(content_words) - 1):
            phrase = tuple(content_words[index:index + 2])
            if phrase in _COUNTRY_PHRASES:
                countries.add(_COUNTRY_PHRASES[phrase])
        for word in content_words:
            if word in _COUNTRY_ALIASES:
                countries.add(_COUNTRY_ALIASES[word])
    text = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", text)
    text = re.sub(r"\b(?:\d{3,4}p|uhd|fhd|hd|sd|4k)\b", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    words = [word for word in text.split() if word != "3cat"]
    while words:
        if len(words) >= 2 and tuple(words[-2:]) in _COUNTRY_PHRASES:
            countries.add(_COUNTRY_PHRASES[tuple(words[-2:])])
            words = words[:-2]
            continue
        token = words[-1]
        if token in _COUNTRY_ALIASES:
            countries.add(_COUNTRY_ALIASES[token])
            words.pop()
            continue
        break
    return " ".join(words), countries


def _normalise_name(value):
    return _name_parts(value)[0]


_IGNORABLE_MATCH_TOKENS = {"tv", "channel", "live", "plus", "premium", "extra"}
_GENERIC_SINGLE_TOKENS = {
    "sport", "sports", "tv", "live", "channel", "news", "network",
}


def _core_names_match(left, right):
    if not left or not right:
        return False
    if left == right:
        return True
    left_tokens = set(left.split())
    right_tokens = set(right.split())
    if len(left_tokens) == 1 and left_tokens <= _GENERIC_SINGLE_TOKENS:
        return False
    if len(right_tokens) == 1 and right_tokens <= _GENERIC_SINGLE_TOKENS:
        return False
    left_numbers = {token for token in left_tokens if token.isdigit()}
    right_numbers = {token for token in right_tokens if token.isdigit()}
    if left_numbers != right_numbers:
        return False
    if left_tokens < right_tokens:
        return (right_tokens - left_tokens) <= _IGNORABLE_MATCH_TOKENS
    if right_tokens < left_tokens:
        return (left_tokens - right_tokens) <= _IGNORABLE_MATCH_TOKENS
    return False


def channel_region_mismatch(schedule_name, catalogue_name):
    """Return True when the names match but declare different countries."""
    left_core, left_countries = _name_parts(schedule_name)
    right_core, right_countries = _name_parts(catalogue_name)
    return bool(
        left_countries and right_countries
        and left_countries.isdisjoint(right_countries)
        and _core_names_match(left_core, right_core)
    )


def channel_names_match(schedule_name, catalogue_name):
    """Match broadcaster labels without confusing numbers or unrelated regions."""
    left_core, left_countries = _name_parts(schedule_name)
    right_core, right_countries = _name_parts(catalogue_name)
    if not _core_names_match(left_core, right_core):
        return False
    if left_countries and right_countries and left_countries.isdisjoint(right_countries):
        # Same brand across regions is useful only when it is not a bare name
        # such as "Inter", which would collide with an unrelated channel.
        return (
            len(set(left_core.split())) >= 2
            and len(set(right_core.split())) >= 2
        )
    return True


def parse_sports_playlist(text):
    """Parse HTTP(S) sports entries and retain standard VLC HTTP request headers.

    Arbitrary KODIPROP directives are not translated: they can describe inputstream
    configuration that must be handled separately. Standard Referer/User-Agent
    directives are safe to pass through to Kodi as URL request headers.
    """
    rows = []
    pending_name = ""
    pending_headers = {}
    unsupported_properties = False
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            pending_name = line.rsplit(",", 1)[-1].strip()
            pending_headers = {}
            unsupported_properties = False
            for key, value in re.findall(r'([\w-]+)="([^"]*)"', line.split(",", 1)[0]):
                key = key.casefold()
                if key == "http-referrer" and value.startswith(("http://", "https://")):
                    pending_headers["Referer"] = value
                elif key == "http-user-agent" and value:
                    pending_headers["User-Agent"] = value[:512]
        elif line.startswith("#EXTVLCOPT:"):
            option = line[len("#EXTVLCOPT:"):]
            key, separator, value = option.partition("=")
            if separator:
                key = key.strip().casefold()
                value = value.strip()
                if key == "http-referrer" and value.startswith(("http://", "https://")):
                    pending_headers["Referer"] = value
                elif key == "http-user-agent" and value:
                    pending_headers["User-Agent"] = value[:512]
                elif key.startswith("http-"):
                    # Unknown HTTP options may change request semantics; don't
                    # silently drop them and pretend the feed is equivalent.
                    unsupported_properties = True
        elif line.startswith("#KODIPROP:"):
            unsupported_properties = True
        elif line and not line.startswith("#") and pending_name:
            if (not unsupported_properties
                    and line.lower().startswith(("http://", "https://"))):
                rows.append({
                    "name": pending_name,
                    "url": line,
                    "source": "iptv-org",
                    "http_headers": dict(pending_headers),
                })
            pending_name = ""
            pending_headers = {}
            unsupported_properties = False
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
        headers={"User-Agent": "MatchFinder-Kodi/0.10.16", "Accept": "audio/x-mpegurl,text/plain,*/*"},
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
