# -*- coding: utf-8 -*-
"""Fetch upcoming and live football match schedules (ESPN public scoreboard JSON)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
import re
import unicodedata
from urllib.request import Request, urlopen

from resources.lib.utils import log

ESPN_SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"

DEFAULT_LEAGUES = (
    ("esp.1", "LaLiga"),
    ("esp.copa_del_rey", "Copa del Rey"),
    ("uefa.champions", "Champions League"),
    ("uefa.europa", "Europa League"),
    ("eng.1", "Premier League"),
    ("ita.1", "Serie A"),
    ("ger.1", "Bundesliga"),
    ("fra.1", "Ligue 1"),
    ("esp.2", "LaLiga Hypermotion"),
    ("esp.w.1", "Liga F"),
    ("eng.2", "EFL Championship"),
    ("ned.1", "Eredivisie"),
    ("por.1", "Primeira Liga"),
    ("usa.1", "MLS"),
    ("mex.1", "Liga MX"),
    ("uefa.europa.conf", "Conference League"),
    ("uefa.nations", "UEFA Nations League"),
    ("fifa.world", "Mundial"),
)


def _parse_utc_to_local(iso_text):
    """Convert an ISO UTC timestamp (e.g. '2026-12-02T20:30Z') to local datetime."""
    raw = str(iso_text or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()


def parse_espn_scoreboard(payload, league_label=""):
    """Parse ESPN soccer scoreboard JSON into normalized match dicts."""
    if not isinstance(payload, dict):
        return []
    league_name = (
        league_label
        or (payload.get("leagues") or [{}])[0].get("name")
        or ""
    )
    matches = []
    for event in payload.get("events", []) or []:
        name = (event.get("name") or event.get("shortName") or "").strip()
        if not name:
            continue
        kickoff_utc = event.get("date") or ""
        local_dt = _parse_utc_to_local(kickoff_utc)
        status_type = (event.get("status") or {}).get("type") or {}
        state = (status_type.get("state") or "").lower()  # pre, in, post
        # ESPN can leave a stale state=in in cached/monthly responses after
        # the event has actually completed. Its explicit completion flag wins.
        if status_type.get("completed") is True:
            state = "post"
        detail = (status_type.get("shortDetail") or status_type.get("description") or "").strip()

        competitors = ((event.get("competitions") or [{}])[0].get("competitors") or [])
        teams = []
        for competitor in competitors:
            team = competitor.get("team") or {}
            team_name = (team.get("displayName") or team.get("name") or "").strip()
            if team_name:
                teams.append(team_name)
        home_team = next((team.get("displayName") or team.get("name") or ""
                          for competitor in competitors if competitor.get("homeAway") == "home"
                          for team in [competitor.get("team") or {}]), "")
        away_team = next((team.get("displayName") or team.get("name") or ""
                          for competitor in competitors if competitor.get("homeAway") == "away"
                          for team in [competitor.get("team") or {}]), "")
        matches.append({
            "id": str(event.get("id") or ""),
            "name": name,
            "teams": teams,
            "home_team": home_team,
            "away_team": away_team,
            "league": league_name,
            "kickoff_utc": kickoff_utc,
            "kickoff_local": local_dt.strftime("%d/%m %H:%M") if local_dt else "",
            "kickoff_date": local_dt.strftime("%Y-%m-%d") if local_dt else "",
            "kickoff_time": local_dt.strftime("%H:%M") if local_dt else "",
            "sort_key": local_dt.timestamp() if local_dt else 0.0,
            "state": state,
            "status_detail": detail,
        })
    return matches


def local_date_value(moment=None):
    """Return the device-local calendar date (YYYY-MM-DD) for a datetime or now."""
    if moment is None:
        moment = datetime.now().astimezone()
    elif moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone().strftime("%Y-%m-%d")


def match_local_date(match):
    """Return the fixture's kickoff date in the device-local timezone."""
    value = str((match or {}).get("kickoff_date") or "").strip()
    if value:
        return value
    local_dt = _parse_utc_to_local((match or {}).get("kickoff_utc"))
    return local_dt.strftime("%Y-%m-%d") if local_dt else ""


def matches_on_local_date(matches, target_date=None):
    """Keep fixtures played on target_date (today by default), using local time.

    Matches that are still live are retained even when their local kickoff fell
    on the previous day, so a fixture starting before midnight never disappears
    from the "today" view while it is still being played.
    """
    wanted = str(target_date or local_date_value()).strip()
    if not wanted:
        return list(matches or [])
    return [
        match for match in matches or []
        if str(match.get("state") or "").casefold() == "in"
        or match_local_date(match) == wanted
    ]


MATCH_SCHEDULE_CACHE_TTL_SECONDS = 180


def _read_league_cache(cache_path):
    if not cache_path or not os.path.isfile(cache_path):
        return None
    try:
        if datetime.now().timestamp() - os.path.getmtime(cache_path) > MATCH_SCHEDULE_CACHE_TTL_SECONDS:
            return None
        with open(cache_path, "r", encoding="utf-8") as stream:
            payload = json.load(stream)
        return payload if isinstance(payload, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def _write_league_cache(cache_path, payload):
    if not cache_path:
        return
    temporary = cache_path + ".tmp"
    try:
        parent = os.path.dirname(os.path.abspath(cache_path))
        if not os.path.isdir(parent):
            os.makedirs(parent)
        with open(temporary, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False)
        os.replace(temporary, cache_path)
    except OSError:
        try:
            if os.path.exists(temporary):
                os.remove(temporary)
        except OSError:
            pass


def _fetch_league(slug, label, timeout=8, cache_dir=None):
    """Fetch a league calendar, reusing an identical request for one hour."""
    now = datetime.now().astimezone()
    months = [(now.year, now.month)]
    if now.day >= 25:
        next_month = 1 if now.month == 12 else now.month + 1
        next_year = now.year + 1 if now.month == 12 else now.year
        months.append((next_year, next_month))

    all_rows = []
    safe_slug = re.sub(r"[^a-zA-Z0-9_.-]", "_", slug)
    for year, month in months:
        cache_path = (
            os.path.join(cache_dir, "match_schedule_{}_{:04d}{:02d}.json")
            .format(safe_slug, year, month)
            if cache_dir else ""
        )
        payload = _read_league_cache(cache_path)
        if payload is None:
            url = "{}?dates={:04d}{:02d}&limit=500".format(
                ESPN_SCOREBOARD_URL.format(slug=slug), year, month
            )
            try:
                req = Request(
                    url,
                    headers={"User-Agent": "MatchFinder-Kodi/0.10.17", "Accept": "application/json"},
                )
                with urlopen(req, timeout=timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8", "replace"))
                if not isinstance(payload, dict):
                    raise ValueError("ESPN no devolvió un objeto JSON de agenda.")
                _write_league_cache(cache_path, payload)
            except Exception as exc:
                # A stale snapshot is preferable to an empty agenda during a
                # temporary provider outage; it is never treated as fresh.
                stale = None
                if cache_path and os.path.isfile(cache_path):
                    try:
                        with open(cache_path, "r", encoding="utf-8") as stream:
                            stale = json.load(stream)
                    except (OSError, ValueError, UnicodeError):
                        stale = None
                if isinstance(stale, dict):
                    payload = stale
                else:
                    log("No se pudo cargar agenda para {} ({:04d}-{:02d}): {}".format(
                        label, year, month, exc))
                    continue
        all_rows.extend(parse_espn_scoreboard(payload, league_label=label))
    return all_rows



def _normalise_words(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


def _team_match_terms(team_name):
    words = _normalise_words(team_name)
    words.difference_update(("fc", "cf", "ac", "club"))
    if "barcelona" in words:
        words.discard("barca")
    elif words == {"barca"}:
        words = {"barcelona"}
    if "paris" in words and ("saint" in words or "germain" in words):
        words.add("psg")
    if "manchester" in words and "united" in words:
        words.add("manutd")
    return {word for word in words if len(word) >= 3}


def _canonical_team_filter_tokens(value):
    words = _normalise_words(value)
    words.difference_update(("fc", "cf", "ac", "club"))
    if "barcelona" in words:
        words.discard("barca")
    elif words == {"barca"}:
        words = {"barcelona"}
    return words


def team_name_matches_filter(team_name, team_filter):
    """Match a club identity, not another team sharing one city token."""
    wanted = _canonical_team_filter_tokens(team_filter)
    actual = _canonical_team_filter_tokens(team_name)
    return bool(wanted and actual and wanted == actual)


def _team_identity_matches(team_name, haystack):
    """Match full team identities, including explicit aliases used by fixture feeds."""
    words = _normalise_words(team_name)
    words.difference_update(("fc", "cf", "ac", "club", "the", "de", "del", "and"))

    if not words:
        return False

    # Provider feeds often abbreviate well-known club names. Aliases are
    # deliberately explicit: never fall back to a single generic token such as
    # "Real", "United", "City" or "Racing". Matching a complete alias set also
    # keeps "Espanyol Barcelona" distinct from "FC Barcelona".
    aliases = (
        ({"barcelona"}, {"barca"}),
        ({"paris", "saint", "germain"}, {"psg"}),
        ({"manchester", "united"}, {"man", "utd"}, {"man", "united"}, {"manutd"}),
        ({"manchester", "city"}, {"man", "city"}),
        ({"borussia", "monchengladbach"}, {"mgladbach"}, {"gladbach"}),
        ({"nottingham", "forest"}, {"nottingham"}),
        ({"new", "england", "revolution"}, {"new", "england"}),
        ({"sporting", "lisbon"}, {"sporting", "cp"}),
        ({"afc", "bournemouth"}, {"bournemouth"}),
        ({"hull", "city"}, {"hull"}),
        ({"leeds", "united"}, {"leeds"}),
        ({"ipswich", "town"}, {"ipswich"}),
        ({"brighton", "hove", "albion"}, {"brighton"}),
        ({"como", "1907"}, {"como"}),
        ({"bayer", "04", "leverkusen"}, {"bayer", "leverkusen"}, {"leverkusen"}),
        ({"queens", "park", "rangers"}, {"qpr"}),
        ({"rayo", "vallecano"}, {"rayo"}),
    )
    for variants in aliases:
        if words in variants:
            return any(variant.issubset(haystack) for variant in variants)

    return words.issubset(haystack)


def _parse_timestamp_seconds(value):
    """Parse Unix seconds/milliseconds or an ISO-8601 timestamp."""
    if value in (None, ""):
        return None
    try:
        numeric = float(value)
        if numeric > 100000000000:
            numeric /= 1000.0
        if numeric > 0:
            return numeric
    except (TypeError, ValueError):
        pass
    try:
        raw = str(value).strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        parsed = datetime.fromisoformat(raw)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except (TypeError, ValueError, OverflowError):
        return None


def _watchfooty_pair_matches(candidate, match, max_kickoff_delta_seconds=14400):
    """Require both structured opponents and a nearby kickoff for WatchFooty rows."""
    source_home = str(candidate.get("event_home") or "").strip()
    source_away = str(candidate.get("event_away") or "").strip()
    if not source_home or not source_away:
        return None

    match_home = str(match.get("home_team") or "").strip()
    match_away = str(match.get("away_team") or "").strip()
    if not match_home or not match_away:
        teams = match.get("teams") or []
        if len(teams) >= 2:
            match_home, match_away = str(teams[0]), str(teams[1])
    if not match_home or not match_away:
        return False

    source_words = [_normalise_words(source_home), _normalise_words(source_away)]
    home_words = _normalise_words(match_home)
    away_words = _normalise_words(match_away)
    direct = (
        _team_identity_matches(match_home, source_words[0])
        and _team_identity_matches(match_away, source_words[1])
    )
    reversed_pair = (
        _team_identity_matches(match_home, source_words[1])
        and _team_identity_matches(match_away, source_words[0])
    )
    if not (direct or reversed_pair):
        return False

    source_time = _parse_timestamp_seconds(candidate.get("event_timestamp"))
    match_time = _parse_timestamp_seconds(match.get("kickoff_utc"))
    # Structured team names alone are not enough: the same clubs can meet
    # more than once, so require a timestamp on both sides.
    if source_time is None or match_time is None:
        return False
    return abs(source_time - match_time) <= max_kickoff_delta_seconds


def source_matches_event(candidate, match):
    """Associate a source only when it identifies both opponents and the fixture."""
    if candidate.get("provider") == "watchfooty_api" or (
        candidate.get("event_home") and candidate.get("event_away")
    ):
        structured_match = _watchfooty_pair_matches(candidate, match)
        return bool(structured_match)

    haystack = _normalise_words("{} {}".format(
        candidate.get("title", ""), candidate.get("source_channel", "")
    ))
    home_name = match.get("home_team") or ""
    away_name = match.get("away_team") or ""
    if not home_name or not away_name:
        teams = match.get("teams") or []
        if len(teams) >= 2:
            home_name, away_name = teams[0], teams[1]
    return bool(
        home_name and away_name
        and _team_identity_matches(home_name, haystack)
        and _team_identity_matches(away_name, haystack)
    )



def matching_stream_candidates(match, candidates):
    """Return all active, direct playable candidates that identify both opponents."""
    playable = []
    for candidate in candidates or []:
        if candidate.get("status") != "active":
            continue
        if candidate.get("availability") not in ("hls", "direct_stream"):
            continue
        # A linear broadcaster feed is not proof of an event-specific stream.
        source_label = str(candidate.get("source_channel") or "").casefold()
        if (
            candidate.get("source_kind") == "linear_channel"
            or source_label.startswith("iptv-org")
            or source_label == "3cat esport3"
        ):
            continue
        url = str(candidate.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            continue
        if source_matches_event(candidate, match):
            playable.append(candidate)
    playable.sort(key=lambda item: (
        0 if item.get("availability") == "hls" else 1,
        (item.get("title") or "").casefold(),
        (item.get("source_channel") or "").casefold(),
        (item.get("url") or "").casefold(),
    ))
    return playable




def matching_unverified_candidates(match, candidates):
    """Return pending third-party HTTP candidates without probing them.

    A URL can be associated with multiple fixtures; association is evaluated
    independently for each match. Media validation is deferred until playback.
    """
    pending = []
    seen = set()
    rows = list(candidates or [])
    for candidate in rows:
        if candidate.get("status") != "pending":
            continue
        url = str(candidate.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            continue
        key = url.casefold()
        # A URL may legitimately serve multiple fixtures. Evaluate association
        # independently per match; deduplicate only inside this match's list.
        if key in seen or not source_matches_event(candidate, match):
            continue
        seen.add(key)
        pending.append(candidate)
    pending.sort(key=lambda item: (
        (item.get("title") or "").casefold(),
        (item.get("source_channel") or "").casefold(),
    ))
    return pending



def candidates_without_event_match(candidates, matches):
    """Return pending candidates that cannot be tied to any listed fixture."""
    rows = list(candidates or [])
    fixtures = list(matches or [])
    return [
        row for row in rows
        if not any(matching_unverified_candidates(match, [row]) for match in fixtures)
    ]


def broadcast_matches_event(broadcast, match):
    """Match a TV broadcast row to an ESPN fixture using both opponents."""
    candidate = {
        "title": "{} {}".format(
            broadcast.get("home_team") or "",
            broadcast.get("away_team") or "",
        ),
        "source_channel": "",
    }
    return source_matches_event(candidate, match)


def broadcast_stream_matches_event(broadcast, match, max_kickoff_delta_seconds=14400):
    """Accept a linear-channel stream only while both schedules mark the same match live."""
    if str(broadcast.get("state") or "").casefold() != "live":
        return False
    if str(match.get("state") or "").casefold() != "in":
        return False
    if not broadcast_matches_event(broadcast, match):
        return False

    broadcast_time = str(broadcast.get("kickoff_utc") or "").strip()
    match_time = str(match.get("kickoff_utc") or "").strip()
    if not broadcast_time or not match_time:
        return False
    try:
        def parse_utc(value):
            if value.endswith("Z"):
                value = value[:-1] + "+00:00"
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)

        delta = abs((parse_utc(broadcast_time) - parse_utc(match_time)).total_seconds())
    except (TypeError, ValueError):
        return False
    return delta <= max_kickoff_delta_seconds


def _mark_stale_live_matches_completed(matches, now_ts=None):
    """Turn stale ESPN state=in rows into completed fixtures after four hours."""
    if now_ts is None:
        now_ts = datetime.now(timezone.utc).timestamp()
    for match in matches or []:
        if str(match.get("state") or "").casefold() != "in":
            continue
        kickoff_ts = _parse_timestamp_seconds(match.get("kickoff_utc"))
        if kickoff_ts is not None and now_ts - kickoff_ts > 4 * 60 * 60:
            match["state"] = "post"
    return matches


def fetch_upcoming_matches(team_filter="", leagues=None, timeout=8, cache_dir=None):
    """Fetch upcoming/live matches; identical league/month requests are cached for three minutes."""
    target_leagues = list(leagues or DEFAULT_LEAGUES)
    all_matches = []
    with ThreadPoolExecutor(max_workers=min(6, len(target_leagues) or 1)) as pool:
        futures = [
            pool.submit(_fetch_league, slug, label, timeout, cache_dir)
            for slug, label in target_leagues
        ]
        for fut in futures:
            try:
                all_matches.extend(fut.result())
            except Exception as exc:
                # One broken league must not hide the rest of the agenda.
                log("No se pudo procesar una competición de ESPN: {}".format(exc))

    # Do not show completed fixtures from the monthly calendar.
    # ESPN's monthly endpoint may retain state=in after a match has ended,
    # especially when a stale cache is used during a provider outage. A
    # football fixture cannot reasonably remain live four hours after kickoff.
    _mark_stale_live_matches_completed(all_matches)

    # Retain live games and every not-yet-started fixture in the queried window.
    all_matches = [
        match for match in all_matches
        if str(match.get("state") or "").casefold() != "post"
    ]

    needle = (team_filter or "").strip()
    if needle:
        all_matches = [
            match for match in all_matches
            if (
                team_name_matches_filter(match.get("home_team") or "", needle)
                or team_name_matches_filter(match.get("away_team") or "", needle)
                or any(team_name_matches_filter(team, needle) for team in match.get("teams") or [])
            )
        ]

    # Live matches first, then chronological by kickoff time.
    all_matches.sort(key=lambda m: (0 if m["state"] == "in" else 1, m["sort_key"], m["name"]))
    return all_matches
