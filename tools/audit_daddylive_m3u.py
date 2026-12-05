#!/usr/bin/env python3
"""Audit published football-event M3U metadata against ESPN fixtures.

This checks metadata association only. It never requests candidate stream URLs.
"""
import os
import sys
import tempfile
from urllib.parse import urlsplit

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from resources.lib.match_schedule import (
    fetch_upcoming_matches,
    matching_unverified_candidates,
)
from resources.lib.third_party_m3u import fetch_event_candidates

FEED_URL = (
    "https://raw.githubusercontent.com/jamie-203/daddylivehd-m3u/main/"
    "daddylive-events.m3u8"
)


def main():
    matches = fetch_upcoming_matches(timeout=12)
    if not matches:
        raise SystemExit("ESPN did not return any upcoming/live fixtures")

    with tempfile.TemporaryDirectory(prefix="matchfinder-m3u-audit-") as directory:
        candidates = fetch_event_candidates(
            FEED_URL,
            cache_path=os.path.join(directory, "events.m3u8"),
            timeout=15,
            force=True,
        )

    associated = []
    for match in matches:
        sources = matching_unverified_candidates(match, candidates)
        if sources:
            associated.append((match, sources))

    distinct_urls = {str(row.get("url") or "").casefold() for row in candidates}
    shared_rows = sum(1 for row in candidates if row.get("source_scope") == "shared")
    print("ESPN fixtures checked: {}".format(len(matches)))
    print("Feed event rows: {}".format(len(candidates)))
    print("Distinct candidate URLs: {}".format(len(distinct_urls)))
    print("Rows classified as shared/ambiguous: {}".format(shared_rows))
    print("ESPN fixtures with at least one event-associated candidate: {}".format(
        len(associated)
    ))
    print("ESPN fixtures without a candidate: {}".format(len(matches) - len(associated)))
    event_titles = list(dict.fromkeys(str(row.get("title") or "") for row in candidates))
    print("Distinct event titles in feed: {}".format(len(event_titles)))
    target_fixtures = [
        match for match in matches
        if any("barcelona" in str(match.get(field) or "").casefold()
               or "celta" in str(match.get(field) or "").casefold()
               for field in ("home_team", "away_team"))
    ]
    for match in target_fixtures:
        target_sources = matching_unverified_candidates(match, candidates)
        print("TARGET FIXTURE: {} | {} | {} | {} candidate(s)".format(
            match.get("kickoff_local") or "",
            match.get("home_team") or "",
            match.get("away_team") or "",
            len(target_sources),
        ))
    related_titles = [
        title for title in event_titles
        if "barcelona" in title.casefold() or "celta" in title.casefold()
    ]
    print("Feed titles mentioning Barcelona/Celta: {}".format(
        " || ".join(related_titles[:30]) if related_titles else "none"
    ))
    for match, sources in associated:
        print("MATCH: {} | {} | {} | {} candidate(s)".format(
            match.get("kickoff_local") or "",
            match.get("home_team") or "",
            match.get("away_team") or "",
            len(sources),
        ))
        for source in sources:
            # Never write provider playback URLs into public Actions logs.
            host = urlsplit(str(source.get("url") or "")).hostname or "host desconocido"
            print("  CANDIDATE: {} | host={}".format(
                source.get("source_channel") or "",
                host,
            ))

    if not candidates:
        raise SystemExit("Feed reachable but no football event candidates were parsed")
    if not associated:
        print("First ESPN fixtures:")
        for match in matches[:20]:
            print("  ESPN: {} vs {}".format(
                match.get("home_team") or "", match.get("away_team") or ""
            ))
        print("First feed event titles:")
        for title in dict.fromkeys(str(row.get("title") or "") for row in candidates):
            print("  FEED: {}".format(title))
            if len(set(str(row.get("title") or "") for row in candidates)) >= 20 and title == list(dict.fromkeys(str(row.get("title") or "") for row in candidates))[19]:
                break
        raise SystemExit(
            "No DaddyLive event metadata matches the current ESPN fixture list; "
            "the feed is stale or its team naming is incompatible."
        )
    print("PASS: metadata audit completed; no candidate URL was probed.")


if __name__ == "__main__":
    main()
