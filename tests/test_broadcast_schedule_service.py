import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from resources.lib.broadcast_schedule_service import load_broadcast_schedule


class FakeRegistry:
    def __init__(self, records):
        self.records = records
        self.calls = []

    def collect(self, record_type, **kwargs):
        self.calls.append((record_type, kwargs))
        return SimpleNamespace(records=list(self.records), diagnostics=[])


class BroadcastScheduleServiceTests(unittest.TestCase):
    def test_fetches_broadcast_metadata_and_retains_future_announcements(self):
        rows = [{
            "id": "event-1",
            "home_team": "Home",
            "away_team": "Away",
            "channels": ["Channel One"],
        }]
        registry = FakeRegistry(rows)

        with tempfile.TemporaryDirectory() as cache_dir:
            with patch(
                "resources.lib.broadcast_schedule.retain_future_broadcasts",
                return_value=[dict(rows[0], schedule_state="scheduled"),
            ]) as retain:
                broadcasts, scheduled = load_broadcast_schedule(
                    registry,
                    cache_dir=cache_dir,
                    timeout=12,
                    team_filter="Home",
                )

        self.assertEqual(broadcasts, rows)
        self.assertEqual(scheduled[0]["schedule_state"], "scheduled")
        self.assertEqual(registry.calls, [(
            "broadcast",
            {
                "cache_path": os.path.join(cache_dir, "spanish_broadcasts.json"),
                "timeout": 12,
                "team_filter": "",
                "include_all_channels": True,
            },
        )])
        retain.assert_called_once_with(
            rows,
            cache_path=os.path.join(cache_dir, "scheduled_broadcasts.json"),
        )


    def test_filter_keeps_only_pending_schedule_rows_without_duplicate_groups(self):
        from resources.lib.broadcast_schedule_service import filter_visible_scheduled_broadcasts

        scheduled = [
            {"id": "1", "home_team": "Home A", "away_team": "Away A",
             "kickoff_utc": "2026-12-05T18:00Z", "schedule_state": "scheduled"},
            {"id": "2", "home_team": "Home B", "away_team": "Away B",
             "kickoff_utc": "2026-12-05T19:00Z", "schedule_state": "precheck"},
            {"id": "3", "home_team": "Home C", "away_team": "Away C",
             "kickoff_utc": "2026-12-05T20:00Z", "schedule_state": "complete"},
        ]
        playable = [(dict(scheduled[0]), [{"url": "not-inspected"}])]
        unverified = [(dict(scheduled[1]), [{"url": "also-not-inspected"}])]

        visible = filter_visible_scheduled_broadcasts(scheduled, playable, unverified)

        self.assertEqual([row["id"] for row in visible], [])

    def test_filter_can_limit_scheduled_rows_to_selected_fixture(self):
        from resources.lib.broadcast_schedule_service import filter_visible_scheduled_broadcasts

        scheduled = [
            {"id": "1", "home_team": "Home A", "away_team": "Away A",
             "kickoff_utc": "2026-12-05T18:00Z", "schedule_state": "scheduled"},
            {"id": "2", "home_team": "Home B", "away_team": "Away B",
             "kickoff_utc": "2026-12-05T19:00Z", "schedule_state": "awaiting_stream"},
        ]
        selected = dict(scheduled[1])

        visible = filter_visible_scheduled_broadcasts(
            scheduled, selected_match=selected,
        )

        self.assertEqual([row["id"] for row in visible], ["2"])

    def test_missing_kickoff_is_borrowed_from_matching_fixture(self):
        rows = [{
            "id": "daddylive-1",
            "home_team": "FC Barcelona",
            "away_team": "Celta Vigo",
            "channels": ["DaddyLive"],
            "state": "prematch",
            "time_unknown": True,
            "observed_at": "2026-12-06T09:00:00+00:00",
        }]
        fixtures = [{
            "home_team": "Barcelona",
            "away_team": "Celta Vigo",
            "kickoff_utc": "2026-12-06T20:00:00Z",
            "kickoff_local": "06/12 21:00",
            "sort_key": 100.0,
            "league": "LaLiga",
        }]
        registry = FakeRegistry(rows)

        with tempfile.TemporaryDirectory() as cache_dir:
            with patch(
                "resources.lib.broadcast_schedule.retain_future_broadcasts",
                return_value=[],
            ):
                broadcasts, _scheduled = load_broadcast_schedule(
                    registry,
                    cache_dir=cache_dir,
                    fixtures=fixtures,
                )

        self.assertEqual(broadcasts[0]["kickoff_utc"], "2026-12-06T20:00:00Z")
        self.assertEqual(broadcasts[0]["kickoff_local"], "06/12 21:00")
        self.assertEqual(broadcasts[0]["league"], "LaLiga")

    def test_time_unknown_row_matches_selected_fixture_by_teams(self):
        from resources.lib.broadcast_schedule_service import filter_visible_scheduled_broadcasts

        metadata_row = {
            "id": "daddylive-1",
            "home_team": "Barcelona",
            "away_team": "Celta Vigo",
            "kickoff_utc": "",
            "schedule_state": "scheduled",
            "time_unknown": True,
        }
        regular_row = dict(metadata_row, id="tv-1", time_unknown=False)
        selected = {
            "home_team": "Barcelona",
            "away_team": "Celta Vigo",
            "kickoff_utc": "2026-12-06T20:00:00Z",
        }

        visible = filter_visible_scheduled_broadcasts(
            [metadata_row, regular_row], selected_match=selected,
        )

        self.assertEqual([row["id"] for row in visible], ["daddylive-1"])


if __name__ == "__main__":
    unittest.main()
