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
                "team_filter": "Home",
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


if __name__ == "__main__":
    unittest.main()
