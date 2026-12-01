# -*- coding: utf-8 -*-
"""Fetch legal free-to-air DTT TV and Radio channels from TDTChannels (national + regional)."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from urllib.request import Request, urlopen

from resources.lib.classifier import classify_channel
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


def _stable_id(prefix, seed):
    digest = hashlib.sha1(str(seed).encode("utf-8", "replace")).hexdigest()[:12]
    return "{}_{}".format(prefix, digest)


def _probe_url(url, timeout=4):
    """Return True if a stream URL responds with HTTP < 400."""
    for method in ("HEAD", "GET"):
        try:
            headers = {"User-Agent": "Kodi/21.3", "Accept": "*/*"}
            if method == "GET":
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
    if not candidate_urls:
        return None
    if probe_fn is None:
        return candidate_urls[0]
    for url in candidate_urls:
        if probe_fn(url):
            return url
    return None


def _parse_tdtchannels_payload(
    payload,
    ambits,
    allowed_formats,
    group_name,
    is_radio=False,
    country_filter="Spain",
    include_regional=False,
    probe_fn=None,
):
    """Extract playable channels from a TDTChannels JSON payload.

    When include_regional=True, regional/autonomic ambits are included alongside
    national ones, preserving each ambit as the channel's `region`.
    """
    raw_items = []
    for country in payload.get("countries", []):
        country_name = (country.get("name") or "").strip()
        if country_filter and country_name != country_filter:
            continue
        ambits_list = country.get("ambits", [])
        if include_regional:
            selected_ambits = ambits_list
        else:
            ambits_by_name = {a.get("name"): a for a in ambits_list if a.get("name")}
            selected_ambits = [ambits_by_name[name] for name in ambits if name in ambits_by_name]

        for ambit in selected_ambits:
            ambit_name = (ambit.get("name") or "").strip()
            if not ambit_name or ambit_name == "Streaming":
                continue
            is_national_ambit = ambit_name in ambits or ambit_name == "Eventuales"
            region = "Nacional" if is_national_ambit else ambit_name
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
                _, topic = classify_channel(
                    title=name,
                    source_group=ambit_name,
                    is_radio=is_radio,
                    source_type="official",
                    is_terrestrial=not is_radio,
                )
                raw_items.append({
                    "title": name,
                    "urls": urls,
                    "group": group_name,
                    "category": group_name,
                    "topic": topic,
                    "country": country_name,
                    "region": region,
                    "language": "es" if country_name == "Spain" else "",
                    "tvg_id": (channel.get("epg_id") or "").strip(),
                    "tvg_logo": (channel.get("logo") or "").strip(),
                    "is_radio": is_radio,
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
        prefix = "tdtr" if is_radio else "tdt"
        m3u_group = (
            group_name
            if is_radio or not item["region"]
            else "{} - {}".format(group_name, item["region"])
        )
        entries.append({
            "identifier": _stable_id(prefix, "{}|{}|{}".format(item["country"], item["region"], item["title"])),
            "display_name": item["title"],
            "url": chosen_url,
            "stream_url": chosen_url,
            "title": item["title"],
            "quality": "",
            "group": m3u_group,
            "category": item["category"],
            "topic": item["topic"],
            "country": item["country"],
            "region": item["region"],
            "language": item["language"],
            "tvg_id": item["tvg_id"],
            "tvg_logo": item["tvg_logo"],
            "is_radio": item["is_radio"],
            "source": "tdtchannels",
            "source_type": "official",
            "availability": "hls" if ".m3u8" in key else "direct_stream",
        })
    return entries


def parse_spanish_national_channels(payload, probe_fn=None, include_regional=False):
    """Extract playable m3u8 Spanish TV channels (group 'TDT')."""
    return _parse_tdtchannels_payload(
        payload,
        NATIONAL_TV_AMBITS,
        TV_PLAYABLE_FORMATS,
        group_name="TDT",
        is_radio=False,
        country_filter="Spain",
        include_regional=include_regional,
        probe_fn=probe_fn,
    )


def parse_spanish_radio_channels(payload, probe_fn=None, include_regional=False):
    """Extract playable Spanish radio stations (group 'RADIOS', is_radio=True)."""
    return _parse_tdtchannels_payload(
        payload,
        NATIONAL_RADIO_AMBITS,
        RADIO_PLAYABLE_FORMATS,
        group_name="RADIOS",
        is_radio=True,
        country_filter="Spain",
        include_regional=include_regional,
        probe_fn=probe_fn,
    )


def _fetch_json(url, timeout):
    request = Request(
        url,
        headers={"User-Agent": "MatchFinder-Kodi/0.8", "Accept": "application/json"},
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def fetch_spanish_national_channels(timeout=10, include_regional=False):
    """Download, verify and return working Spanish TV channels ('TDT')."""
    try:
        payload = _fetch_json(TDTCHANNELS_TV_JSON, timeout)
        channels = parse_spanish_national_channels(
            payload,
            probe_fn=lambda u: _probe_url(u, timeout=min(5, timeout)),
            include_regional=include_regional,
        )
        log("Canales TDT verificados: {}".format(len(channels)))
        return channels
    except Exception as exc:
        log("No se pudieron cargar los canales TDT: {}".format(exc))
        return []


def fetch_spanish_radio_channels(timeout=10, include_regional=False):
    """Download, verify and return working Spanish radio channels ('RADIOS')."""
    try:
        payload = _fetch_json(TDTCHANNELS_RADIO_JSON, timeout)
        radios = parse_spanish_radio_channels(
            payload,
            probe_fn=lambda u: _probe_url(u, timeout=min(5, timeout)),
            include_regional=include_regional,
        )
        log("Radios verificadas: {}".format(len(radios)))
        return radios
    except Exception as exc:
        log("No se pudieron cargar las radios: {}".format(exc))
        return []
