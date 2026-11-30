# -*- coding: utf-8 -*-
import re
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s<>\"'\])}]+", re.IGNORECASE)


def extract_links(messages):
    """Return unique web URLs from message text and documented URL buttons."""
    output = []
    seen = set()
    for message in messages:
        candidates = URL_RE.findall(message.get("text", ""))
        candidates.extend(message.get("buttons", []))
        for candidate in candidates:
            url = candidate.strip().rstrip(".,;:!?")
            parsed = urlparse(url)
            if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
                continue
            source = str(message.get("source", ""))
            key = (source, url.lower())
            if key in seen:
                continue
            seen.add(key)
            output.append({
                "url": url,
                "title": "",
                "source": source,
            })
    return output
