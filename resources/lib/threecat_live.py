# -*- coding: utf-8 -*-
"""Resolve the official 3Cat Esport3 live HLS stream through CCMA's media API."""
import json
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

GEO_URL = "https://dinamics.ccma.cat/geo.json"
MEDIA_URL = "https://api-media.ccma.cat/pvideo/media.jsp"
CHANNEL_ID = "esport3"
PROFILE = "pc_3cat"


def parse_live_media_payload(payload, geo):
    """Select a CCMA HLS URL valid for the detected geographic profile."""
    if not isinstance(payload, dict):
        raise ValueError("Respuesta multimedia de 3Cat no válida")
    media = payload.get("media")
    if isinstance(media, dict):
        media = [media]
    if not isinstance(media, list):
        raise ValueError("La API de 3Cat no devuelve una lista de medios")

    geo_key = str(geo or "").strip().upper()
    preferences = [geo_key]
    # CCMA's geo endpoint can return TOTS while its media API publishes the
    # actual regional variants. Prefer the national Spain feed, then Catalonia.
    if geo_key in ("TOTS", "ALL", "WORLD"):
        preferences.extend(("CATALUNYA", "ESPANYA", "INT"))

    valid = {}
    returned = []
    for item in media:
        if not isinstance(item, dict):
            continue
        item_geo = str(item.get("geo") or "").strip().upper()
        item_format = str(item.get("format") or "").upper()
        url = str(item.get("url") or "").strip()
        parts = urlsplit(url)
        returned.append({
            "geo": item_geo,
            "format": item_format,
            "host": parts.hostname or "",
        })
        if (
            item_format == "HLS"
            and parts.scheme == "https"
            and parts.hostname
            and not parts.username
            and not parts.password
            and parts.path.lower().endswith(".m3u8")
        ):
            valid.setdefault(item_geo, url)

    for preferred_geo in preferences:
        if preferred_geo in valid:
            return valid[preferred_geo]

    raise ValueError(
        "3Cat no ha devuelto un HLS para geo {!r}; respuestas: {}".format(geo, returned)
    )

def fetch_esport3_stream(timeout=10):
    """Ask CCMA's public geo and media APIs for the Esport3 HLS stream URL."""
    geo_request = Request(
        GEO_URL,
        headers={"User-Agent": "MatchFinder-Kodi/0.10.33", "Accept": "application/json"},
    )
    with urlopen(geo_request, timeout=timeout) as response:
        geo_payload = json.loads(response.read().decode("utf-8", "replace"))
    geo = str((geo_payload or {}).get("geo") or "").strip()
    if not geo:
        raise ValueError("La API geográfica de 3Cat no ha devuelto una ubicación")

    params = urlencode({
        "media": "video",
        "versio": "vast",
        "idint": CHANNEL_ID,
        "profile": PROFILE,
        "desplacament": "0",
    })
    media_request = Request(
        MEDIA_URL + "?" + params,
        headers={"User-Agent": "MatchFinder-Kodi/0.10.33", "Accept": "application/json"},
    )
    with urlopen(media_request, timeout=timeout) as response:
        media_payload = json.loads(response.read().decode("utf-8", "replace"))
    return parse_live_media_payload(media_payload, geo)
