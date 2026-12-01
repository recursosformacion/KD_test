# -*- coding: utf-8 -*-
"""Fetch legal free-to-air Spanish national DTT TV and Radio channels from TDTChannels."""
from concurrent.futures import ThreadPoolExecutor
import json
from urllib.request import Request, urlopen

from resources.lib.utils import log

TDTCHANNELS_TV_JSON = "https://www.tdtchannels.com/lists/tv.json"
TDTCHANNELS_RADIO_JSON = "https://www.tdtchannels.com/lists/radio.json"

NATIONAL_TV_AMBITS = (
    "Generalistas",
    "Informativos",
    "Deportivos",
    "Infantiles",
)
NATIONAL_RADIO_AMBITS = (
    "Populares",
    "Musicales",
    "Deportivas",
)

TV_PLAYABLE_FORMATS = {"m3u8"}
RADIO_PLAYABLE_FORMATS = {"aac", "mp3", "m3u8", "ogg"}


def _probe_url(url, timeout=4):
    """Return True if a stream URL responds with HTTP < 400."""
    for method in ("HEAD", "GET"):
        try:
            headers = {"User-Agent": "Kodi/21.3", "Accept": "*/*"}
            if method == "GET":
                # Avoid pulling data from continuous audio/video streams.
                headers["Range"] = "bytes=0-1023"
            req = Request(url, headers=headers, method=method)
            with urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if status < 400:
                    return True
        except Exception:
            if method == "GET":
                return False
    return False


def _pick_working_url(candidate_urls, probe_fn=None):
    """Return the first URL that passes probe_fn (or candidate_urls[0] if probe_fn is None)."""
    if not candidate_urls:
        return None
    if probe_fn is None:
        return candidate_urls[0]
    for url in candidate_urls:
        if probe_fn(url):
            return url
    return None


def _parse_tdtchannels_payload(payload, ambits, allowed_formats, group_name, probe_fn=None):
    """Extract playable Spanish channels from a TDTChannels JSON payload."""
    spain = None
    for country in payload.get("countries", []):
        if country.get("name") == "Spain":
            spain = country
            break
    if not spain:
        return []

    ambits_by_name = {
        ambit.get("name"): ambit
        for ambit in spain.get("ambits", [])
        if ambit.get("name")
    }

    raw_items = []
    for ambit_name in ambits:
        ambit = ambits_by_name.get(ambit_name)
        if not ambit:
            continue
        for channel in ambit.get("channels", []):
            name = (channel.get("name") or "").strip()
            if not name:
                continue
            urls = []
            seen_local = set()
            for option in channel.get("options", []):
                fmt = (option.get("format") or "").strip().lower()
                url = (option.get("url") or "").strip()
                if fmt in allowed_formats and url and url.lower() not in seen_local:
                    seen_local.add(url.lower())
                    urls.append(url)
            if not urls:
                continue
            raw_items.append({
                "title": name,
                "urls": urls,
                "group": group_name,
                "tvg_id": (channel.get("epg_id") or "").strip(),
                "tvg_logo": (channel.get("logo") or "").strip(),
            })

    if probe_fn is not None and len(raw_items) > 1:
        with ThreadPoolExecutor(max_workers=12) as pool:
            resolved_urls = list(pool.map(lambda it: _pick_working_url(it["urls"], probe_fn), raw_items))
    else:
        resolved_urls = [_pick_working_url(it["urls"], probe_fn) for it in raw_items]

    entries = []
    seen_urls = set()
    for item, chosen_url in zip(raw_items, resolved_urls):
        if not chosen_url:
            continue
        key = chosen_url.lower()
        if key in seen_urls:
            continue
        seen_urls.add(key)
        entries.append({
            "url": chosen_url,
            "title": item["title"],
            "quality": "",
            "group": item["group"],
            "tvg_id": item["tvg_id"],
            "tvg_logo": item["tvg_logo"],
            "source": "tdtchannels",
        })
    return entries


def parse_spanish_national_channels(payload, probe_fn=None):
    """Extract playable m3u8 Spanish national TV channels (group 'TDT')."""
    return _parse_tdtchannels_payload(
        payload,
        NATIONAL_TV_AMBITS,
        TV_PLAYABLE_FORMATS,
        group_name="TDT",
        probe_fn=probe_fn,
    )


def parse_spanish_radio_channels(payload, probe_fn=None):
    """Extract playable Spanish national radio stations (group 'RADIOS')."""
    return _parse_tdtchannels_payload(
        payload,
        NATIONAL_RADIO_AMBITS,
        RADIO_PLAYABLE_FORMATS,
        group_name="RADIOS",
        probe_fn=probe_fn,
    )


def _fetch_json(url, timeout):
    request = Request(
        url,
        headers={"User-Agent": "MatchFinder-Kodi/0.7", "Accept": "application/json"},
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def fetch_spanish_national_channels(timeout=10):
    """Download, verify and return working Spanish national TV channels ('TDT')."""
    try:
        payload = _fetch_json(TDTCHANNELS_TV_JSON, timeout)
        channels = parse_spanish_national_channels(
            payload,
            probe_fn=lambda u: _probe_url(u, timeout=min(5, timeout)),
        )
        log("Canales TDT nacionales verificados: {}".format(len(channels)))
        return channels
    except Exception as exc:
        log("No se pudieron cargar los canales TDT nacionales: {}".format(exc))
        return []


def fetch_spanish_radio_channels(timeout=10):
    """Download, verify and return working Spanish national radio channels ('RADIOS')."""
    try:
        payload = _fetch_json(TDTCHANNELS_RADIO_JSON, timeout)
        radios = parse_spanish_radio_channels(
            payload,
            probe_fn=lambda u: _probe_url(u, timeout=min(5, timeout)),
        )
        log("Radios nacionales verificadas: {}".format(len(radios)))
        return radios
    except Exception as exc:
        log("No se pudieron cargar las radios nacionales: {}".format(exc))
        return []
