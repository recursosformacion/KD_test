# -*- coding: utf-8 -*-
"""Parsing helpers for M3U-based worldwide channel catalogs."""
import hashlib
import re

from resources.lib.classifier import classify_channel

EXTINF_ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')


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
