# -*- coding: utf-8 -*-
"""Extensible worldwide discovery sources (TDTChannels, IPTV-org, Radio Browser)."""
import hashlib
import json
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_COUNTRIES_CACHE = {"ts": 0.0, "data": None}
_COUNTRY_M3U_CACHE = {}  # code -> (ts, m3u_text)
COUNTRIES_CACHE_TTL = 1800
COUNTRY_M3U_CACHE_TTL = 600

from resources.lib.classifier import classify_channel, expand_search_terms, normalize_category
from resources.lib.utils import log

IPTV_ORG_COUNTRIES_URL = "https://iptv-org.github.io/api/countries.json"
IPTV_ORG_COUNTRY_M3U_URL = "https://iptv-org.github.io/iptv/countries/{code}.m3u"
RADIO_BROWSER_MIRRORS = (
    "https://de1.api.radio-browser.info",
    "https://fr1.api.radio-browser.info",
    "https://at1.api.radio-browser.info",
)

EXTINF_ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')

# Compact fallback list used only if countries.json cannot be fetched.
FALLBACK_COUNTRIES = (
    {"code": "ES", "name": "Spain", "languages": ["spa"]},
    {"code": "FR", "name": "France", "languages": ["fra"]},
    {"code": "PT", "name": "Portugal", "languages": ["por"]},
    {"code": "GB", "name": "United Kingdom", "languages": ["eng"]},
    {"code": "IT", "name": "Italy", "languages": ["ita"]},
    {"code": "DE", "name": "Germany", "languages": ["deu"]},
    {"code": "US", "name": "United States", "languages": ["eng"]},
    {"code": "MX", "name": "Mexico", "languages": ["spa"]},
    {"code": "AR", "name": "Argentina", "languages": ["spa"]},
    {"code": "BR", "name": "Brazil", "languages": ["por"]},
    {"code": "CO", "name": "Colombia", "languages": ["spa"]},
    {"code": "CL", "name": "Chile", "languages": ["spa"]},
)


def _stable_id(prefix, seed):
    digest = hashlib.sha1(str(seed).encode("utf-8", "replace")).hexdigest()[:12]
    return "{}_{}".format(prefix, digest)


def _http_get_text(url, timeout=10):
    req = Request(
        url,
        headers={"User-Agent": "MatchFinder-Kodi/0.8", "Accept": "*/*"},
    )
    with urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def parse_m3u_catalog(m3u_text, country="", region="", language="", source="iptv-org"):
    """Parse an M3U playlist into normalized worldwide catalog channel dicts."""
    items = []
    seen_urls = set()
    pending = None

    for raw_line in (m3u_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#EXTINF:"):
            attrs = dict(EXTINF_ATTR_RE.findall(line))
            title = line.rsplit(",", 1)[-1].strip() if "," in line else ""
            pending = {
                "title": title,
                "tvg_id": attrs.get("tvg-id", "").strip(),
                "tvg_logo": attrs.get("tvg-logo", "").strip(),
                "group_title": attrs.get("group-title", "").strip(),
                "is_radio": attrs.get("radio", "").strip().lower() in ("true", "1", "yes"),
            }
        elif not line.startswith("#") and pending is not None:
            url = line
            key = url.lower()
            if key not in seen_urls and url.lower().startswith(("http://", "https://")):
                seen_urls.add(key)
                title = pending["title"] or "Canal"
                group_title = pending["group_title"]
                category, topic = classify_channel(
                    title=title,
                    source_group=group_title,
                    is_radio=pending["is_radio"],
                    source_type="directory",
                    is_terrestrial=group_title.lower() in ("general", "public", "national", "regional", "tdt"),
                )
                items.append({
                    "identifier": _stable_id(source.replace("-", ""), "{}|{}".format(country, url)),
                    "display_name": title,
                    "title": title,
                    "url": url,
                    "stream_url": url,
                    "country": country,
                    "region": region,
                    "language": language,
                    "category": category,
                    "topic": topic,
                    "source": source,
                    "source_type": "directory",
                    "tvg_id": pending["tvg_id"],
                    "tvg_logo": pending["tvg_logo"],
                    "is_radio": category == "RADIOS" or pending["is_radio"],
                    "group": category,
                    "availability": "unknown",
                })
            pending = None
    return items


class CatalogSource:
    """Base interface for pluggable worldwide discovery sources."""
    name = "base"

    def search(self, query=None, country_code=None, country_name=None,
               region=None, language=None, category=None, topic=None,
               limit=40, offset=0, timeout=10):
        raise NotImplementedError


class IPTVOrgSource(CatalogSource):
    """Worldwide free-to-air TV directory powered by iptv-org."""
    name = "iptv-org"

    def list_countries(self, timeout=10):
        now = time.monotonic()
        if _COUNTRIES_CACHE["data"] is not None and (now - _COUNTRIES_CACHE["ts"]) < COUNTRIES_CACHE_TTL:
            return list(_COUNTRIES_CACHE["data"])
        try:
            data = json.loads(_http_get_text(IPTV_ORG_COUNTRIES_URL, timeout=timeout))
            countries = [
                {
                    "code": (c.get("code") or "").upper(),
                    "name": (c.get("name") or "").strip(),
                    "languages": c.get("languages") or [],
                }
                for c in data
                if c.get("code") and c.get("name")
            ]
            sorted_countries = sorted(countries, key=lambda c: c["name"])
            _COUNTRIES_CACHE["ts"] = now
            _COUNTRIES_CACHE["data"] = sorted_countries
            return list(sorted_countries)
        except Exception as exc:
            log("No se pudo descargar lista de países IPTV-org: {}".format(exc))
            return list(FALLBACK_COUNTRIES)

    def search(self, query=None, country_code=None, country_name=None,
               region=None, language=None, category=None, topic=None,
               limit=40, offset=0, timeout=10):
        if category and normalize_category(category) == "RADIOS":
            return []
        if not country_code:
            return []
        code = country_code.strip().lower()
        now = time.monotonic()
        cached = _COUNTRY_M3U_CACHE.get(code)
        if cached and (now - cached[0]) < COUNTRY_M3U_CACHE_TTL:
            text = cached[1]
        else:
            url = IPTV_ORG_COUNTRY_M3U_URL.format(code=code)
            try:
                text = _http_get_text(url, timeout=timeout)
                _COUNTRY_M3U_CACHE[code] = (now, text)
            except Exception as exc:
                log("Error descargando catálogo IPTV-org ({}): {}".format(code, exc))
                return []

        items = parse_m3u_catalog(
            text,
            country=country_name or country_code.upper(),
            region=region or "",
            language=language or "",
            source=self.name,
        )
        return _filter_and_paginate(
            items,
            query=query,
            category=category,
            topic=topic,
            limit=limit,
            offset=offset,
        )


class RadioBrowserSource(CatalogSource):
    """Worldwide radio directory powered by Radio Browser API."""
    name = "radio-browser"

    def search(self, query=None, country_code=None, country_name=None,
               region=None, language=None, category=None, topic=None,
               limit=40, offset=0, timeout=10):
        if category and normalize_category(category) != "RADIOS":
            return []

        params = {
            "hidebroken": "true",
            "order": "clickcount",
            "reverse": "true",
            "limit": max(1, min(int(limit), 100)),
            "offset": max(0, int(offset)),
        }
        if country_code:
            params["countrycode"] = country_code.strip().upper()
        if region:
            params["state"] = region.strip()
        if language:
            params["language"] = language.strip().lower()
        if query:
            params["name"] = query.strip()
        elif topic and topic != "Otros":
            params["tag"] = topic.strip().lower()

        qs = urlencode(params)
        stations = None
        for mirror in RADIO_BROWSER_MIRRORS:
            try:
                raw = _http_get_text("{}/json/stations/search?{}".format(mirror, qs), timeout=timeout)
                stations = json.loads(raw)
                break
            except Exception as exc:
                log("Radio Browser mirror {} falló: {}".format(mirror, exc))

        if not stations:
            return []

        results = []
        seen_urls = set()
        for st in stations:
            url = (st.get("url_resolved") or st.get("url") or "").strip()
            name = (st.get("name") or "").strip()
            if not url or not name or url.lower() in seen_urls:
                continue
            seen_urls.add(url.lower())
            tags = st.get("tags") or ""
            _, detected_topic = classify_channel(title=name, source_group=tags, is_radio=True)
            results.append({
                "identifier": _stable_id("rb", st.get("stationuuid") or url),
                "display_name": name,
                "title": name,
                "url": url,
                "stream_url": url,
                "country": (st.get("country") or country_name or "").strip(),
                "region": (st.get("state") or "").strip(),
                "language": (st.get("language") or "").strip(),
                "category": "RADIOS",
                "topic": detected_topic,
                "source": self.name,
                "source_type": "directory",
                "tvg_id": "",
                "tvg_logo": (st.get("favicon") or "").strip(),
                "is_radio": True,
                "group": "RADIOS",
                "availability": "direct_stream",
            })
        return results


def _filter_and_paginate(items, query=None, category=None, topic=None, limit=40, offset=0):
    target_cat = normalize_category(category) if category else None
    target_topic = (topic or "").strip().casefold()
    terms = [t.casefold() for t in expand_search_terms(query)] if query else []

    filtered = []
    for item in items:
        if target_cat and item.get("category") != target_cat:
            continue
        if target_topic and (item.get("topic") or "").casefold() != target_topic:
            continue
        if terms:
            haystack = "{} {} {} {}".format(
                item.get("display_name", ""),
                item.get("topic", ""),
                item.get("region", ""),
                item.get("country", ""),
            ).casefold()
            if not any(term in haystack for term in terms):
                continue
        filtered.append(item)

    start = max(0, int(offset))
    end = start + max(1, min(int(limit), 200))
    return filtered[start:end]


class CatalogRegistry:
    """Coordinates multiple pluggable discovery sources without coupling core logic."""
    def __init__(self, providers=None):
        self._providers = list(providers) if providers is not None else [
            IPTVOrgSource(),
            RadioBrowserSource(),
        ]

    def register(self, provider):
        self._providers.append(provider)

    @property
    def providers(self):
        return list(self._providers)

    def list_countries(self, timeout=10):
        for provider in self._providers:
            if hasattr(provider, "list_countries"):
                return provider.list_countries(timeout=timeout)
        return list(FALLBACK_COUNTRIES)

    def search_worldwide(
        self,
        query=None,
        country_code=None,
        country_name=None,
        region=None,
        language=None,
        category=None,
        topic=None,
        limit=40,
        offset=0,
        timeout=10,
    ):
        collected = []
        seen_urls = set()
        for provider in self._providers:
            try:
                batch = provider.search(
                    query=query,
                    country_code=country_code,
                    country_name=country_name,
                    region=region,
                    language=language,
                    category=category,
                    topic=topic,
                    limit=limit,
                    offset=offset,
                    timeout=timeout,
                )
            except Exception as exc:
                log("Error en proveedor {}: {}".format(getattr(provider, "name", provider), exc))
                continue
            for item in batch:
                key = (item.get("url") or "").lower()
                if key and key in seen_urls:
                    continue
                if key:
                    seen_urls.add(key)
                collected.append(item)
                if len(collected) >= limit:
                    return collected
        return collected
