# -*- coding: utf-8 -*-
import json
import os
import tempfile
from datetime import datetime, timezone
import unittest
from unittest import mock

from resources.lib import broadcast_schedule as broadcasts


SAMPLE = {
    "ok": True,
    "meta": {"date_et": "2026-12-03", "count": 1, "total_for_date": 1},
    "matches": [{
        "id": 3929618,
        "sport": "soccer",
        "league": "Spanish LaLiga",
        "country": "Spain",
        "home_team": "Deportivo Alavés",
        "away_team": "Espanyol",
        "kickoff_utc": "2026-12-04T20:00:00Z",
        "status": "prematch",
        "match_url": "https://tvevents.org/Soccer.php/Deportivo-Alaves---Espanyol/446142/",
        "tv_channels": [
            "LaLiga TV Bar (Esp)",
            "M+ LaLiga (Esp)",
            "DAZN Portugal",
            "Sky Sports Main Event (Gbr)",
            "LaLiga TV Bar (Esp)",
        ],
    }, {
        "id": 100,
        "league": "English Premier League",
        "home_team": "Arsenal",
        "away_team": "Chelsea",
        "kickoff_utc": "2026-12-04T21:00:00Z",
        "status": "prematch",
        "tv_channels": ["Sky Sports (Gbr)", "DAZN Portugal"],
    }, {
        "id": 101,
        "league": "Spanish LaLiga",
        "home_team": "Barcelona",
        "away_team": "Celta Vigo",
        "kickoff_utc": "2026-12-04T21:00:00Z",
        "status": "finished",
        "tv_channels": ["M+ LaLiga (Esp)"],
    }],
}


class BroadcastScheduleTests(unittest.TestCase):
    def test_only_live_or_upcoming_matches_with_spanish_channels_are_returned(self):
        result = broadcasts.parse_tvevents_payload(SAMPLE)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["id"], "3929618")
        self.assertEqual(result[0]["channels"], ["LaLiga TV Bar (Esp)", "M+ LaLiga (Esp)"])
        self.assertEqual(result[0]["home_team"], "Deportivo Alavés")

    def test_worldwide_mode_keeps_foreign_broadcasters(self):
        sample = dict(SAMPLE)
        event = dict(SAMPLE["matches"][0])
        event["tv_channels"] = ["Sky Sports Main Event (Gbr)", "M+ LaLiga (Esp)"]
        sample["matches"] = [event]
        local_only = broadcasts.parse_tvevents_payload(sample)
        worldwide = broadcasts.parse_tvevents_payload(sample, include_all_channels=True)
        self.assertNotIn("Sky Sports Main Event (Gbr)", local_only[0]["channels"])
        self.assertIn("Sky Sports Main Event (Gbr)", worldwide[0]["channels"])

    def test_team_filter_matches_barcelona_alias(self):
        sample = dict(SAMPLE)
        sample["matches"] = [dict(SAMPLE["matches"][0], home_team="FC Barcelona")]
        result = broadcasts.parse_tvevents_payload(sample, team_filter="Barça")
        self.assertEqual(len(result), 1)

    def test_barcelona_filter_excludes_espanyol_barcelona(self):
        sample = dict(SAMPLE)
        sample["matches"] = [
            dict(SAMPLE["matches"][0], home_team="FC Barcelona", away_team="Celta Vigo"),
            dict(SAMPLE["matches"][0], id=999, home_team="Espanyol Barcelona", away_team="Getafe"),
        ]
        result = broadcasts.parse_tvevents_payload(sample, team_filter="Barcelona")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["home_team"], "FC Barcelona")

    def test_country_suffix_is_not_confused_with_foreign_channels(self):
        self.assertTrue(broadcasts._is_spanish_channel("LaLiga TV Bar (Esp)"))
        self.assertTrue(broadcasts._is_spanish_channel("DAZN España"))
        self.assertTrue(broadcasts._is_spanish_channel("Esport3"))
        self.assertFalse(broadcasts._is_spanish_channel("DAZN Portugal"))
        self.assertFalse(broadcasts._is_spanish_channel("Sky Sports Main Event (Gbr)"))

    def test_invalid_payload_is_rejected(self):
        with self.assertRaises(ValueError):
            broadcasts.parse_tvevents_payload({"ok": False})

    def test_fresh_cache_avoids_second_network_request(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_path = os.path.join(directory, "broadcasts.json")
            response = mock.MagicMock()
            response.__enter__.return_value.read.return_value = json.dumps(SAMPLE).encode("utf-8")
            with mock.patch.object(broadcasts, "urlopen", return_value=response) as request:
                first = broadcasts.fetch_spanish_broadcasts(cache_path=cache_path)
                second = broadcasts.fetch_spanish_broadcasts(cache_path=cache_path)
            self.assertEqual(len(first), 1)
            self.assertEqual(len(second), 1)
            request.assert_called_once()



    def test_future_broadcast_is_retained_until_kickoff_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_path = os.path.join(directory, "scheduled.json")
            announced = [{
                "id": "future-1",
                "home_team": "Barcelona",
                "away_team": "Celta Vigo",
                "kickoff_utc": "2026-12-04T20:00:00Z",
                "channels": ["Esport3"],
                "state": "prematch",
            }]
            before_window = datetime(2026, 12, 4, 19, 44, 59, tzinfo=timezone.utc)
            at_window = datetime(2026, 12, 4, 19, 45, tzinfo=timezone.utc)
            before = datetime(2026, 12, 4, 19, 59, tzinfo=timezone.utc)
            at_start = datetime(2026, 12, 4, 20, 0, tzinfo=timezone.utc)
            after = datetime(2026, 12, 4, 20, 1, tzinfo=timezone.utc)
            after_grace = datetime(2026, 12, 4, 20, 11, tzinfo=timezone.utc)
            self.assertEqual(
                broadcasts.retain_future_broadcasts(announced, cache_path, before_window)[0]["schedule_state"],
                "scheduled",
            )
            self.assertEqual(
                broadcasts.retain_future_broadcasts([], cache_path, at_window)[0]["schedule_state"],
                "precheck",
            )
            self.assertEqual(
                broadcasts.retain_future_broadcasts([], cache_path, before)[0]["schedule_state"],
                "precheck",
            )
            self.assertEqual(
                broadcasts.retain_future_broadcasts([], cache_path, at_start)[0]["schedule_state"],
                "awaiting_stream",
            )
            self.assertEqual(
                broadcasts.retain_future_broadcasts([], cache_path, after)[0]["schedule_state"],
                "awaiting_stream",
            )
            self.assertEqual(broadcasts.retain_future_broadcasts([], cache_path, after_grace), [])

    def test_future_announcement_does_not_need_a_playable_url(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_path = os.path.join(directory, "scheduled.json")
            row = {
                "id": "future-2",
                "home_team": "Barcelona",
                "away_team": "Celta Vigo",
                "kickoff_utc": "2026-12-04T21:00:00Z",
                "channels": ["Esport3"],
                "state": "prematch",
            }
            result = broadcasts.retain_future_broadcasts(
                [row], cache_path,
                datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc),
            )
            self.assertEqual(result[0]["id"], "future-2")
            self.assertEqual(result[0]["schedule_state"], "scheduled")
            self.assertNotIn("url", result[0])

    def test_time_unknown_announcement_is_retained_without_kickoff(self):
        with tempfile.TemporaryDirectory() as directory:
            cache_path = os.path.join(directory, "scheduled.json")
            now = datetime(2026, 12, 6, 10, 0, tzinfo=timezone.utc)
            fresh = {
                "id": "meta-1",
                "home_team": "Barcelona",
                "away_team": "Celta Vigo",
                "channels": ["DaddyLive"],
                "state": "prematch",
                "time_unknown": True,
                "observed_at": "2026-12-06T09:00:00+00:00",
            }
            expired = dict(
                fresh, id="meta-old", observed_at="2026-12-04T09:00:00+00:00"
            )
            result = broadcasts.retain_future_broadcasts(
                [fresh, expired], cache_path, now
            )

        self.assertEqual([row["id"] for row in result], ["meta-1"])
        self.assertEqual(result[0]["schedule_state"], "scheduled")

if __name__ == "__main__":
    unittest.main()
