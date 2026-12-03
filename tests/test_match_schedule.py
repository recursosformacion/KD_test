# -*- coding: utf-8 -*-
import unittest

from resources.lib.match_schedule import parse_espn_scoreboard, source_matches_event


class MatchScheduleTests(unittest.TestCase):
    def setUp(self):
        self.match = {
            "name": "Barcelona vs. Paris Saint-Germain",
            "home_team": "FC Barcelona",
            "away_team": "Paris Saint-Germain",
            "teams": ["FC Barcelona", "Paris Saint-Germain"],
        }

    def test_matches_source_that_names_both_opponents(self):
        candidate = {"title": "Barcelona vs PSG - live stream", "source_channel": "Football"}
        self.assertTrue(source_matches_event(candidate, self.match))

    def test_rejects_generic_sports_source(self):
        candidate = {"title": "Live football HD", "source_channel": "Sports TV"}
        self.assertFalse(source_matches_event(candidate, self.match))

    def test_rejects_source_that_names_only_one_opponent(self):
        candidate = {"title": "Barcelona live", "source_channel": "Football"}
        self.assertFalse(source_matches_event(candidate, self.match))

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
