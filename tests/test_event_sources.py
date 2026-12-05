import unittest

from resources.lib.event_sources import EventSourceRegistry


class EventSourceRegistryTests(unittest.TestCase):
    def test_collects_and_normalizes_multiple_metadata_providers(self):
        registry = EventSourceRegistry()
        registry.register("fixture_feed", "fixture", lambda **kwargs: [{
            "id": 42,
            "league": "League",
            "home_team": "Home FC",
            "away_team": "Away FC",
            "kickoff_utc": "2026-12-05T20:00:00Z",
            "teams": ["Home FC", "Away FC"],
            "url": "https://example.invalid/play",
        }])
        registry.register("broadcaster_feed", "broadcast", lambda **kwargs: [{
            "id": "b1",
            "home_team": "Home FC",
            "away_team": "Away FC",
            "kickoff_utc": "2026-12-05T20:00:00Z",
            "channels": ["Channel One", " channel one ", "Channel Two"],
            "match_url": "https://example.invalid/event",
        }])

        fixtures = registry.collect("fixture", timeout=5)
        broadcasts = registry.collect("broadcast", timeout=5)

        self.assertEqual(len(fixtures.records), 1)
        self.assertEqual(fixtures.records[0]["provider_id"], "fixture_feed")
        self.assertEqual(fixtures.records[0]["record_type"], "fixture")
        self.assertNotIn("url", fixtures.records[0])
        self.assertEqual(fixtures.records[0]["teams"], ["Home FC", "Away FC"])
        self.assertEqual(fixtures.diagnostics[0]["status"], "ok")
        self.assertEqual(fixtures.diagnostics[0]["accepted"], 1)

        self.assertEqual(len(broadcasts.records), 1)
        self.assertEqual(
            broadcasts.records[0]["channels"],
            ["Channel One", "Channel Two"],
        )
        self.assertNotIn("match_url", broadcasts.records[0])
        self.assertEqual(broadcasts.records[0]["provider_id"], "broadcaster_feed")

    def test_provider_failure_does_not_block_other_providers(self):
        registry = EventSourceRegistry()
        registry.register(
            "broken",
            "fixture",
            lambda **kwargs: (_ for _ in ()).throw(RuntimeError("offline")),
        )
        registry.register("healthy", "fixture", lambda **kwargs: [{
            "id": "ok",
            "home_team": "A",
            "away_team": "B",
        }])

        result = registry.collect("fixture")

        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.records[0]["provider_id"], "healthy")
        self.assertEqual(
            [item["status"] for item in result.diagnostics],
            ["error", "ok"],
        )
        self.assertEqual(result.diagnostics[0]["error"], "offline")

    def test_disabled_provider_is_reported_without_being_called(self):
        called = []
        registry = EventSourceRegistry()
        registry.register(
            "paused",
            "broadcast",
            lambda **kwargs: called.append(True) or [],
            enabled=False,
        )

        result = registry.collect("broadcast")

        self.assertEqual(called, [])
        self.assertEqual(result.records, [])
        self.assertEqual(result.diagnostics[0]["status"], "disabled")

    def test_duplicate_provider_ids_are_rejected(self):
        registry = EventSourceRegistry()
        registry.register("same", "fixture", lambda **kwargs: [])
        with self.assertRaises(ValueError):
            registry.register("same", "broadcast", lambda **kwargs: [])

    def test_unknown_record_type_is_rejected(self):
        registry = EventSourceRegistry()
        with self.assertRaises(ValueError):
            registry.register("unknown", "stream", lambda **kwargs: [])


if __name__ == "__main__":
    unittest.main()
