import unittest
from types import SimpleNamespace
from unittest.mock import patch

from resources.lib.match_schedule_service import load_fixture_schedule


class FakeRegistry:
    def __init__(self, records):
        self.records = records
        self.calls = []

    def collect(self, record_type, **kwargs):
        self.calls.append((record_type, kwargs))
        return SimpleNamespace(records=list(self.records), diagnostics=[])


class MatchScheduleServiceTests(unittest.TestCase):
    def setUp(self):
        self.records = [
            {"id": "1", "home_team": "FC Barcelona", "away_team": "Girona"},
            {"id": "2", "home_team": "Real Madrid", "away_team": "Sevilla"},
        ]

    def test_loads_complete_fixture_list_with_expected_provider_context(self):
        registry = FakeRegistry(self.records)

        matches, selected = load_fixture_schedule(
            registry,
            team_filter="FC Barcelona",
            cache_dir="/tmp/cache",
        )

        self.assertEqual([row["id"] for row in matches], ["1", "2"])
        self.assertIsNone(selected)
        self.assertEqual(registry.calls, [(
            "fixture",
            {
                "team_filter": "FC Barcelona",
                "timeout": 10,
                "cache_dir": "/tmp/cache",
            },
        )])

    def test_applies_club_filter_locally(self):
        registry = FakeRegistry(self.records)

        matches, selected = load_fixture_schedule(
            registry,
            team_only=True,
            club="FC Barcelona",
        )

        self.assertEqual([row["id"] for row in matches], ["1"])
        self.assertIsNone(selected)

    def test_detail_lookup_uses_complete_agenda_and_returns_one_match(self):
        registry = FakeRegistry(self.records)

        matches, selected = load_fixture_schedule(
            registry,
            today_only=True,
            match_id="2",
        )

        self.assertEqual([row["id"] for row in matches], ["2"])
        self.assertEqual(selected["home_team"], "Real Madrid")

    def test_missing_detail_id_returns_empty_selection(self):
        registry = FakeRegistry(self.records)

        matches, selected = load_fixture_schedule(registry, match_id="missing")

        self.assertEqual(matches, [])
        self.assertIsNone(selected)

    def test_today_filter_is_not_applied_to_detail_lookup(self):
        registry = FakeRegistry(self.records)

        with patch(
            "resources.lib.match_schedule.matches_on_local_date",
            side_effect=AssertionError("today filter must not run for details"),
        ):
            matches, selected = load_fixture_schedule(
                registry,
                today_only=True,
                match_id="1",
            )

        self.assertEqual([row["id"] for row in matches], ["1"])
        self.assertIsNotNone(selected)

    def test_today_filter_applies_to_agenda_view(self):
        registry = FakeRegistry(self.records)

        with patch(
            "resources.lib.match_schedule.matches_on_local_date",
            return_value=[self.records[1]],
        ) as filter_today:
            matches, selected = load_fixture_schedule(
                registry,
                today_only=True,
            )

        filter_today.assert_called_once_with(self.records)
        self.assertEqual([row["id"] for row in matches], ["2"])
        self.assertIsNone(selected)


if __name__ == "__main__":
    unittest.main()
