# -*- coding: utf-8 -*-
import unittest
from datetime import datetime, timezone

from resources.lib.match_schedule import MATCH_SCHEDULE_CACHE_TTL_SECONDS, parse_espn_scoreboard, source_matches_event, matching_stream_candidates, matching_unverified_candidates, broadcast_matches_event, broadcast_stream_matches_event, team_name_matches_filter, candidates_without_event_match, matches_on_local_date, _mark_stale_live_matches_completed


class MatchScheduleTests(unittest.TestCase):
    def test_espn_calendar_cache_is_three_minutes(self):
        self.assertEqual(MATCH_SCHEDULE_CACHE_TTL_SECONDS, 180)

    def test_stale_live_fixture_is_marked_completed_after_four_hours(self):
        now_ts = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc).timestamp()
        matches = [{
            "state": "in",
            "kickoff_utc": "2026-12-04T19:00:00Z",
        }]
        _mark_stale_live_matches_completed(matches, now_ts=now_ts)
        self.assertEqual(matches[0]["state"], "post")

    def test_recent_live_fixture_is_not_marked_completed(self):
        now_ts = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc).timestamp()
        matches = [{
            "state": "in",
            "kickoff_utc": "2026-12-04T22:30:00Z",
        }]
        _mark_stale_live_matches_completed(matches, now_ts=now_ts)
        self.assertEqual(matches[0]["state"], "in")

    def test_espn_explicit_completion_overrides_live_state(self):
        payload = {
            "events": [{
                "id": "finished-1",
                "name": "Barcelona vs Celta",
                "date": "2026-12-04T20:00:00Z",
                "status": {"type": {
                    "state": "in",
                    "completed": True,
                    "shortDetail": "Final",
                }},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Celta Vigo"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload)[0]
        self.assertEqual(event["state"], "post")

    def test_parser_exposes_local_date_and_time_for_today_view(self):
        payload = {
            "events": [{
                "id": "12345",
                "name": "Barcelona vs. PSG",
                "date": "2026-12-05T20:00:00Z",
                "status": {"type": {"state": "pre", "shortDetail": "Scheduled"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Paris Saint-Germain"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload, "Champions League")[0]
        self.assertRegex(event["kickoff_date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertRegex(event["kickoff_time"], r"^\d{2}:\d{2}$")
        self.assertTrue(event["kickoff_local"].endswith(event["kickoff_time"]))

    def test_today_filter_uses_the_local_kickoff_date(self):
        matches = [
            {"kickoff_date": "2026-12-05", "name": "Hoy"},
            {"kickoff_date": "2026-12-06", "name": "Mañana"},
        ]
        self.assertEqual(
            [match["name"] for match in matches_on_local_date(matches, "2026-12-05")],
            ["Hoy"],
        )
        self.assertEqual(matches_on_local_date(matches, "2026-12-07"), [])

    def test_live_match_started_before_midnight_stays_in_the_today_view(self):
        matches = [
            {"kickoff_date": "2026-12-04", "state": "in", "name": "En directo"},
            {"kickoff_date": "2026-12-04", "state": "post", "name": "Terminado"},
        ]
        self.assertEqual(
            [match["name"] for match in matches_on_local_date(matches, "2026-12-05")],
            ["En directo"],
        )

    def test_malformed_kickoff_date_does_not_break_the_agenda(self):
        payload = {
            "events": [{
                "id": "1",
                "name": "Barcelona vs. PSG",
                "date": "not-a-date",
                "status": {"type": {"state": "pre"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Paris Saint-Germain"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload)[0]
        self.assertEqual(event["kickoff_date"], "")
        self.assertEqual(event["kickoff_utc"], "not-a-date")

    def test_espanyol_barcelona_is_not_confused_with_fc_barcelona(self):
        match = {
            "home_team": "Espanyol Barcelona",
            "away_team": "Paris Saint-Germain",
            "teams": ["Espanyol Barcelona", "Paris Saint-Germain"],
        }
        candidate = {"title": "Barcelona vs PSG - live stream", "source_channel": "Football"}
        self.assertFalse(source_matches_event(candidate, match))

    def test_parser_keeps_event_identity_and_home_away_teams(self):
        payload = {
            "events": [{
                "id": "12345",
                "name": "Barcelona vs. PSG",
                "date": "2026-12-03T20:00:00Z",
                "status": {"type": {"state": "pre", "shortDetail": "Scheduled"}},
                "competitions": [{
                    "competitors": [
                        {"homeAway": "home", "team": {"displayName": "FC Barcelona"}},
                        {"homeAway": "away", "team": {"displayName": "Paris Saint-Germain"}},
                    ]
                }],
            }]
        }
        event = parse_espn_scoreboard(payload, "Champions League")[0]
        self.assertEqual(event["id"], "12345")
        self.assertEqual(event["home_team"], "FC Barcelona")
        self.assertEqual(event["away_team"], "Paris Saint-Germain")
        self.assertEqual(event["teams"], ["FC Barcelona", "Paris Saint-Germain"])


if __name__ == "__main__":
    unittest.main()
