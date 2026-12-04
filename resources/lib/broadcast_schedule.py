# -*- coding: utf-8 -*-
"""Spanish football TV listings from TVEvents.org's structured JSON API.

This module reports broadcaster metadata only. It does not resolve or play streams.
"""
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timezone
from urllib.request import Request, urlopen

API_URL = "https://tvevents.org/api/v1/matches?sport=soccer&limit=250"
CACHE_TTL_SECONDS = 60
STALE_CACHE_TTL_SECONDS = 900


def _normalise(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(char for char in text if not unicodedata.combining(char)).casefold()


def _is_spanish_channel(channel_name):
    """Accept only channels explicitly tagged for Spain by the provider."""
    name = str(channel_name or "").strip()
    normal = _normalise(name)
    if normal.endswith("(esp)") or normal.endswith("(spain)"):
        return True
    # Esport3 is a uniquely named public Catalan broadcaster; its identity
    # already establishes Spain even when the schedule omits a country suffix.
    if normal in ("esport3", "3cat esport3", "esport3 3cat"):
        return True
    return "espana" in normal or "spain" in normal


def _team_tokens(value):
    words = set(re.findall(r"[a-z0-9]+", _normalise(value)))
    words.difference_update(("fc", "cf", "ac", "club", "football", "futbol"))
    if "barcelona" in words:
        words.add("barca")
    return words


def _team_filter_matches(team_name, team_filter):
    wanted = _team_tokens(team_filter)
    actual = _team_tokens(team_name)
    return bool(wanted and (wanted.issubset(actual) or ("barca" in wanted and "barcelona" in actual)))


def _local_time(iso_text):
    raw = str(iso_text or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone()


def parse_tvevents_payload(payload, team_filter=""):
    """Return upcoming/live matches with Spain-tagged channels only."""
    if not isinstance(payload, dict) or payload.get("ok") is False:
        raise ValueError("Respuesta no válida de TVEvents")
    events = payload.get("matches")
    if not isinstance(events, list):
        raise ValueError("La respuesta de TVEvents no contiene una lista de partidos")

    result = []
    for event in events:
        if not isinstance(event, dict):
            continue
        state = str(event.get("status") or "").casefold()
        if state not in ("prematch", "live"):
            continue

        home = str(event.get("home_team") or "").strip()
        away = str(event.get("away_team") or "").strip()
        if not home or not away:
            continue
        if team_filter and not (
            _team_filter_matches(home, team_filter)
            or _team_filter_matches(away, team_filter)
        ):
            continue

        channels = []
        seen = set()
        for channel in event.get("tv_channels") or []:
            label = str(channel or "").strip()
            key = label.casefold()
            if label and key not in seen and _is_spanish_channel(label):
                seen.add(key)
                channels.append(label)
        if not channels:
            continue

        kickoff_utc = str(event.get("kickoff_utc") or "")
        local_dt = _local_time(kickoff_utc)
        result.append({
            "id": str(event.get("id") or ""),
            "league": str(event.get("league") or "Fútbol"),
            "home_team": home,
            "away_team": away,
            "kickoff_utc": kickoff_utc,
            "kickoff_local": local_dt.strftime("%d/%m %H:%M") if local_dt else "",
            "sort_key": local_dt.timestamp() if local_dt else 0.0,
            "state": state,
            "channels": channels,
            "match_url": str(event.get("match_url") or ""),
            "source": "TVEvents.org",
        })

    result.sort(key=lambda item: (0 if item["state"] == "live" else 1, item["sort_key"]))
    return result


def _read_cache(cache_path):
    if not cache_path or not os.path.isfile(cache_path):
        return None, None
    try:
        with open(cache_path, "r", encoding="utf-8") as handle:
            saved = json.load(handle)
        return saved.get("payload"), max(0, time.time() - float(saved.get("fetched_at", 0)))
    except (OSError, ValueError, TypeError):
        return None, None


def _write_cache(cache_path, payload):
    if not cache_path:
        return
    directory = os.path.dirname(cache_path)
    if directory and not os.path.isdir(directory):
        os.makedirs(directory)
    temporary = cache_path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump({"fetched_at": time.time(), "payload": payload}, handle, ensure_ascii=False)
    os.replace(temporary, cache_path)


def fetch_spanish_broadcasts(cache_path=None, timeout=10, team_filter=""):
    """Fetch the current feed; cache for 60s and use at most 15-minute-old fallback."""
    cached_payload, cache_age = _read_cache(cache_path)
    if cached_payload is not None and cache_age is not None and cache_age <= CACHE_TTL_SECONDS:
        return parse_tvevents_payload(cached_payload, team_filter=team_filter)

    request = Request(
        API_URL,
        headers={
            "User-Agent": "MatchFinder-Kodi/0.10.5",
            "Accept": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", "replace"))
        # Validate before replacing a previously good cache.
        parsed = parse_tvevents_payload(payload, team_filter=team_filter)
        _write_cache(cache_path, payload)
        return parsed
    except Exception:
        if cached_payload is not None and cache_age is not None and cache_age <= STALE_CACHE_TTL_SECONDS:
            parsed = parse_tvevents_payload(cached_payload, team_filter=team_filter)
            for item in parsed:
                item["stale"] = True
            return parsed
        raise
