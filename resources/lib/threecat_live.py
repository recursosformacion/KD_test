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
    """Select the HLS URL explicitly returned for this geographic profile."""
    if not isinstance(payload, dict):
        raise ValueError("Respuesta multimedia de 3Cat no válida")
    media = payload.get("media")
    if isinstance(media, dict):
        media = [media]
    if not isinstance(media, list):
        raise ValueError("La API de 3Cat no devuelve una lista de medios")

    for item in media:
        if not isinstance(item, dict):
            continue
        if str(item.get("geo") or "") != str(geo or ""):
            continue
        if str(item.get("format") or "").upper() != "HLS":
            continue
        url = str(item.get("url") or "").strip()
        parts = urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.hostname
            and not parts.username
            and not parts.password
            and parts.path.lower().endswith(".m3u8")
        ):
            # The URL comes directly from CCMA's official media API. Follow
            # Streamlink's current integration: validate HTTPS + HLS suffix,
            # rather than assuming CCMA will always use one CDN hostname.
            return url
    returned = [
        {
            "geo": str(item.get("geo") or ""),
            "format": str(item.get("format") or ""),
            "host": (urlsplit(str(item.get("url") or "")).hostname or ""),
        }
        for item in media if isinstance(item, dict)
    ]
    raise ValueError(
        "3Cat no ha devuelto un HLS para geo {!r}; respuestas: {}".format(geo, returned)
    )


def fetch_esport3_stream(timeout=10):
    """Ask CCMA's public geo and media APIs for the Esport3 HLS stream URL."""
    geo_request = Request(
        GEO_URL,
        headers={"User-Agent": "MatchFinder-Kodi/0.10.7", "Accept": "application/json"},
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
        headers={"User-Agent": "MatchFinder-Kodi/0.10.7", "Accept": "application/json"},
    )
    with urlopen(media_request, timeout=timeout) as response:
        media_payload = json.loads(response.read().decode("utf-8", "replace"))
    return parse_live_media_payload(media_payload, geo)
