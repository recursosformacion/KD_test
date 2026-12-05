# -*- coding: utf-8 -*-
"""Official broadcaster landing pages for announced linear TV channels.

These URLs open the broadcaster's own web player. They are not direct media
URLs and must never be labelled as match-specific streams.
"""
import re
import unicodedata


OFFICIAL_CHANNEL_PAGES = (
    (("dazn", "dazn 1", "dazn 2", "dazn 3", "dazn 4"), "DAZN España",
     "https://www.dazn.com/es-ES/home"),
    (("movistar plus", "m laliga", "m laliga 2", "m laliga 3",
      "m liga de campeones", "m liga de campeones 2", "m deportes"), "Movistar Plus+",
     "https://www.movistarplus.es/directo"),
    (("amazon prime video", "prime video"), "Amazon Prime Video",
     "https://www.primevideo.com/"),
    (("esport3", "3cat esport3", "esport 3"), "3Cat Esport3",
     "https://www.3cat.cat/3cat/directes/esport3/"),
    (("teledeporte", "tdp"), "RTVE Teledeporte",
     "https://www.rtve.es/play/videos/directo/canales-lineales/tdp/"),
    (("rtve en directo", "rtve deportes", "rtve play deportes"), "RTVE Directos",
     "https://www.rtve.es/play/videos/directo/"),
    (("telemadrid", "telemadrid internacional"), "Telemadrid",
     "https://www.telemadrid.es/emision-en-directo/"),
    (("etb1", "etb1on"), "EITB ETB1",
     "https://www.eitb.eus/es/television/etb1/"),
    (("etb2", "etb2on"), "EITB ETB2",
     "https://www.eitb.eus/es/television/etb2/"),
    (("tv3", "3cat tv3"), "3Cat TV3",
     "https://www.3cat.cat/3cat/directes/tv3/"),
)


def _normalise(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def official_broadcaster_page(channel_name):
    """Return a known official web player for an explicitly matched channel."""
    wanted = _normalise(channel_name)
    wanted = " ".join(
        token for token in wanted.split()
        if token not in {"esp", "espana", "spain", "hd", "sd"}
    )
    if not wanted:
        return None
    for aliases, label, url in OFFICIAL_CHANNEL_PAGES:
        if wanted in aliases:
            return {"label": label, "url": url, "kind": "official_channel_page"}
    return None
