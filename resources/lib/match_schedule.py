# -*- coding: utf-8 -*-
"""Fetch upcoming and live football match schedules (ESPN public scoreboard JSON)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
import re
from urllib.request import Request, urlopen

from resources.lib.utils import log
from resources.lib.match_schedule_matching import (
    _parse_timestamp_seconds,
    broadcast_matches_event,
    broadcast_stream_matches_event,
    candidates_without_event_match,
    competition_matches_event,
    matching_competition_candidates,
    matching_stream_candidates,
    matching_unverified_candidates,
    source_matches_event,
    team_name_matches_filter,
)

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
