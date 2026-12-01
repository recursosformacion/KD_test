# -*- coding: utf-8 -*-
import re
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s<>\"'\])}]+", re.IGNORECASE)
TME_LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/([A-Za-z][A-Za-z0-9_]{3,31})(?:/|\b)",
    re.IGNORECASE,
)
MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z][A-Za-z0-9_]{3,31})\b")

TELEGRAM_HOSTS = {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}
RESERVED_TME_PATHS = {
    "addlist", "addstickers", "addtheme", "bg", "boost", "c", "contact",
    "iv", "joinchat", "login", "proxy", "s", "setlanguage", "share", "socks",
}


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
            if parsed.netloc.lower() in TELEGRAM_HOSTS:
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


def extract_channel_references(messages):
    """Extract public Telegram channel usernames (t.me/... or @user) from messages.

    Useful for automatically detecting backup channels announced by admins.
    """
    discovered = []
    seen = set()
    for message in messages:
        source = str(message.get("source", "")).lstrip("@").casefold()
        blob = [message.get("text", "") or ""]
        blob.extend(message.get("buttons", []) or [])
        for text in blob:
            for match in TME_LINK_RE.findall(text):
                username = match.casefold()
                if username in RESERVED_TME_PATHS or username == source or username in seen:
                    continue
                seen.add(username)
                discovered.append(username)
            for match in MENTION_RE.findall(text):
                username = match.casefold()
                if username in RESERVED_TME_PATHS or username == source or username in seen:
                    continue
                seen.add(username)
                discovered.append(username)
    return discovered
