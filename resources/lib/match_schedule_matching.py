# -*- coding: utf-8 -*-
"""Fixture-to-source matching and broadcast association rules."""
from datetime import datetime, timezone
import re
import unicodedata

def _normalise_words(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


def _team_match_terms(team_name):
    words = _normalise_words(team_name)
    words.difference_update(("fc", "cf", "ac", "club", "sc"))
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
    words.difference_update(("fc", "cf", "ac", "club", "sc"))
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
    words.difference_update(("fc", "cf", "ac", "club", "sc", "the", "de", "del", "and"))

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
        ({"columbus", "crew"}, {"crew"}),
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


_COMPETITION_ALIASES = (
    (("laliga", "la liga"), ("laliga", "la liga")),
    (("liga mx",), ("liga mx",)),
    (("premier league", "epl"), ("premier league",)),
    (("champions league",), ("champions league",)),
    (("europa league",), ("europa league",)),
    (("conference league",), ("conference league",)),
    (("serie a",), ("serie a",)),
    (("bundesliga",), ("bundesliga",)),
    (("ligue 1",), ("ligue 1",)),
    (("eredivisie",), ("eredivisie",)),
    (("primeira liga",), ("primeira liga",)),
    (("mls", "major league soccer"), ("major league soccer",)),
    (("copa del rey",), ("copa del rey",)),
    (("libertadores",), ("libertadores",)),
    (("sudamericana",), ("sudamericana",)),
    (("saudi pro league",), ("saudi",)),
    (("super lig",), ("super lig",)),
)


def _normalise_text(value):
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def competition_matches_event(candidate, match):
    """Associate a generic competition feed with a fixture from the same league.

    Generic feeds such as "Laliga" do not name the teams. They are offered only
    when the feed title and the fixture league share an explicit competition
    alias, and the UI labels them as potentially showing another match.
    """
    title = _normalise_text(candidate.get("title"))
    league = _normalise_text("{} {}".format(
        match.get("league") or "", match.get("name") or "",
    ))
    if not title or not league:
        return False
    for feed_aliases, league_aliases in _COMPETITION_ALIASES:
        if (any(alias in title for alias in feed_aliases)
                and any(alias in league for alias in league_aliases)):
            return True
    return False


def matching_competition_candidates(match, candidates):
    """Return generic competition feeds that plausibly cover this fixture."""
    seen = set()
    result = []
    for candidate in candidates or []:
        if candidate.get("match_kind") != "competition":
            continue
        url = str(candidate.get("url") or "").strip()
        if not url or url.casefold() in seen:
            continue
        if not competition_matches_event(candidate, match):
            continue
        seen.add(url.casefold())
        result.append(candidate)
    return result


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
