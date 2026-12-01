# -*- coding: utf-8 -*-
"""Extract media URLs and classify Telegram references (channels, messages, invites)."""
import re
from urllib.parse import urlparse

URL_RE = re.compile(r"https?://[^\s<>\"'\])}]+", re.IGNORECASE)
BARE_TME_RE = re.compile(
    r"(?<![A-Za-z0-9_./])(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me|telegram\.dog)/[^\s<>\"'\])}]+",
    re.IGNORECASE,
)
MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z][A-Za-z0-9_]{3,31})\b")
USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")

TELEGRAM_HOSTS = {
    "t.me", "www.t.me", "telegram.me", "www.telegram.me",
    "telegram.dog", "www.telegram.dog",
}
RESERVED_TME_PATHS = {
    "addlist", "addstickers", "addtheme", "bg", "boost", "contact",
    "giftcode", "iv", "login", "nft", "proxy", "setlanguage", "share", "socks",
}


def _clean_url(raw):
    return str(raw or "").strip().rstrip(".,;:!?")


def classify_telegram_link(raw):
    """Classify a Telegram URL or @mention into channel, message, invite or other.

    Returns a dict with 'kind' in:
      - 'public_channel'       (username)
      - 'message_link'         (username, message_id)
      - 'private_message_link' (channel_id, message_id)
      - 'invite'               (invite_hash)
      - 'other'                (reason)
    """
    value = _clean_url(raw)
    if not value:
        return {"kind": "other", "reason": "empty", "url": ""}

    if value.startswith("@"):
        username = value[1:]
        if not USERNAME_RE.match(username):
            return {"kind": "other", "reason": "invalid_username", "url": value}
        low = username.casefold()
        if low.endswith("bot"):
            return {"kind": "other", "reason": "bot", "url": value, "username": low}
        return {
            "kind": "public_channel",
            "username": low,
            "url": "https://t.me/{}".format(low),
        }

    normalized = value if "://" in value else "https://" + value
    parsed = urlparse(normalized)
    if parsed.netloc.lower() not in TELEGRAM_HOSTS:
        return {"kind": "other", "reason": "not_telegram", "url": value}

    segments = [seg for seg in parsed.path.strip("/").split("/") if seg]
    if not segments:
        return {"kind": "other", "reason": "root", "url": normalized}

    first = segments[0]
    first_low = first.casefold()

    # 4.3 Private invitations: t.me/+HASH or t.me/joinchat/HASH
    if first.startswith("+") and len(first) > 1:
        return {
            "kind": "invite",
            "invite_hash": first[1:],
            "url": normalized,
        }
    if first_low == "joinchat":
        if len(segments) >= 2 and segments[1]:
            return {
                "kind": "invite",
                "invite_hash": segments[1],
                "url": normalized,
            }
        return {"kind": "other", "reason": "empty_invite", "url": normalized}

    # 4.2 Private channel message links: t.me/c/<channel_id>/<msg_id>
    if first_low == "c":
        if len(segments) >= 3 and segments[1].isdigit() and segments[2].isdigit():
            return {
                "kind": "private_message_link",
                "channel_id": "-100" + segments[1],
                "message_id": int(segments[2]),
                "url": normalized,
            }
        return {"kind": "other", "reason": "private_channel_ref", "url": normalized}

    # 4.4 Reserved non-channel Telegram paths
    if first_low in RESERVED_TME_PATHS:
        return {"kind": "other", "reason": first_low, "url": normalized}

    # Web preview format: t.me/s/<username> or t.me/s/<username>/<msg_id>
    if first_low == "s":
        if len(segments) < 2:
            return {"kind": "other", "reason": "empty_preview", "url": normalized}
        segments = segments[1:]
        first = segments[0]
        first_low = first.casefold()

    if not USERNAME_RE.match(first):
        return {"kind": "other", "reason": "invalid_username", "url": normalized}

    if first_low.endswith("bot"):
        return {"kind": "other", "reason": "bot", "url": normalized, "username": first_low}

    # 4.2 Public channel message link: t.me/<username>/<msg_id>
    if len(segments) >= 2 and segments[1].isdigit():
        return {
            "kind": "message_link",
            "username": first_low,
            "message_id": int(segments[1]),
            "url": normalized,
        }

    # 4.1 Public channel link: t.me/<username>
    return {
        "kind": "public_channel",
        "username": first_low,
        "url": "https://t.me/{}".format(first_low),
    }


def extract_links(messages):
    """Return unique non-Telegram web URLs from message text and URL buttons.

    Telegram links (channels, message links, invites) are excluded so they are
    never mistaken for media playback URLs.
    """
    output = []
    seen = set()
    for message in messages:
        candidates = URL_RE.findall(message.get("text", "") or "")
        candidates.extend(message.get("buttons", []) or [])
        for candidate in candidates:
            url = _clean_url(candidate)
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
                "message_text": message.get("text", "") or "",
            })
    return output


def extract_telegram_references(messages):
    """Extract and classify all Telegram references found in messages.

    Returns a structured dict with keys:
      'public_channels', 'message_links', 'private_message_links', 'invites', 'other'.
    """
    result = {
        "public_channels": [],
        "message_links": [],
        "private_message_links": [],
        "invites": [],
        "other": [],
    }
    seen_public = set()
    seen_msg = set()
    seen_priv_msg = set()
    seen_invites = set()
    seen_other = set()

    for message in messages:
        source = str(message.get("source", "")).lstrip("@").casefold()
        blobs = [message.get("text", "") or ""]
        blobs.extend(message.get("buttons", []) or [])

        raw_refs = []
        for text in blobs:
            raw_refs.extend(BARE_TME_RE.findall(text))
            raw_refs.extend("@" + m for m in MENTION_RE.findall(text))

        for raw in raw_refs:
            info = classify_telegram_link(raw)
            kind = info["kind"]
            if kind == "public_channel":
                username = info["username"]
                if username == source or username in seen_public:
                    continue
                seen_public.add(username)
                result["public_channels"].append({
                    "username": username,
                    "url": info["url"],
                    "source": source,
                })
            elif kind == "message_link":
                username = info["username"]
                msg_key = (username, info["message_id"])
                if msg_key not in seen_msg:
                    seen_msg.add(msg_key)
                    result["message_links"].append({
                        "username": username,
                        "message_id": info["message_id"],
                        "url": info["url"],
                        "source": source,
                    })
                # A message link also identifies its public channel as a candidate.
                if username != source and username not in seen_public:
                    seen_public.add(username)
                    result["public_channels"].append({
                        "username": username,
                        "url": "https://t.me/{}".format(username),
                        "source": source,
                    })
            elif kind == "private_message_link":
                key = (info["channel_id"], info["message_id"])
                if key not in seen_priv_msg:
                    seen_priv_msg.add(key)
                    result["private_message_links"].append({
                        "channel_id": info["channel_id"],
                        "message_id": info["message_id"],
                        "url": info["url"],
                        "source": source,
                    })
            elif kind == "invite":
                h = info["invite_hash"]
                if h not in seen_invites:
                    seen_invites.add(h)
                    result["invites"].append({
                        "invite_hash": h,
                        "url": info["url"],
                        "source": source,
                    })
            else:
                key = (info.get("url", ""), info.get("reason", ""))
                if key not in seen_other and info.get("url"):
                    seen_other.add(key)
                    result["other"].append({
                        "url": info["url"],
                        "reason": info.get("reason", ""),
                        "source": source,
                    })
    return result


def extract_channel_references(messages):
    """Return deduplicated public channel usernames referenced in messages."""
    refs = extract_telegram_references(messages)
    return [item["username"] for item in refs["public_channels"]]
