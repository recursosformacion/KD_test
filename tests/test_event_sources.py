import unittest

from resources.lib.event_sources import (
    EventSourceRegistry,
    create_event_source_registry,
    log_source_diagnostics,
)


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
            "url": "https://example.invalid/stream",
            "url_kind": "direct_candidate",
            "http_headers": {"Referer": "https://example.invalid/"},
            "match_url": "https://example.invalid/event",
            "rights_status": "blocked",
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
        self.assertEqual(
            broadcasts.records[0]["url"], "https://example.invalid/stream"
        )
        self.assertEqual(broadcasts.records[0]["url_kind"], "direct_candidate")
        self.assertEqual(
            broadcasts.records[0]["http_headers"],
            {"Referer": "https://example.invalid/"},
        )
        self.assertNotIn("match_url", broadcasts.records[0])
        self.assertNotIn("rights_status", broadcasts.records[0])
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
            ["parse_error", "ok"],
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


    def test_default_registry_factory_registers_injected_providers(self):
        calls = []
        registry = create_event_source_registry(
            fixture_fetcher=lambda **kwargs: calls.append(("fixture", kwargs)) or [{
                "id": "fixture-1",
                "home_team": "Home",
                "away_team": "Away",
            }],
            broadcast_fetcher=lambda **kwargs: calls.append(("broadcast", kwargs)) or [{
                "id": "broadcast-1",
                "channels": ["Channel"],
            }],
            independent_broadcast_fetcher=lambda **kwargs: calls.append(("independent", kwargs)) or [{
                "id": "independent-1",
                "channels": ["Independent Channel"],
            }],
        )

        fixtures = registry.collect("fixture", timeout=7)
        broadcasts = registry.collect("broadcast", timeout=9)

        self.assertEqual([row["provider_id"] for row in fixtures.records], ["espn_fixtures"])
        self.assertEqual(
            {row["provider_id"] for row in broadcasts.records},
            {"tvevents_broadcasts", "daddylive_schedule"},
        )
        self.assertEqual(calls, [
            ("fixture", {"timeout": 7}),
            ("broadcast", {"timeout": 9}),
            ("independent", {"timeout": 9}),
        ])

    def test_diagnostics_logger_formats_each_provider(self):
        messages = []
        collection = EventSourceRegistry()
        collection.register("offline", "fixture", lambda **kwargs: (
            (_ for _ in ()).throw(RuntimeError("network down"))
        ))
        result = collection.collect("fixture")

        log_source_diagnostics(
            result,
            lambda message, level: messages.append((message, level)),
            info_level="INFO",
            warning_level="WARNING",
        )

        self.assertEqual(len(messages), 1)
        self.assertIn("Fuente offline: estado=parse_error", messages[0][0])
        self.assertIn("network down", messages[0][0])
        self.assertEqual(messages[0][1], "WARNING")

    def test_unknown_record_type_is_rejected(self):
        registry = EventSourceRegistry()
        with self.assertRaises(ValueError):
            registry.register("unknown", "stream", lambda **kwargs: [])


    def test_identical_provider_request_uses_ttl_cache_and_returns_copy(self):
        calls = []
        registry = EventSourceRegistry()
        registry.register("cached", "fixture", lambda **kwargs: calls.append(kwargs) or [{
            "id": "one", "home_team": "A", "away_team": "B",
        }])

        first = registry.collect("fixture", league="laliga")
        first.records[0]["home_team"] = "MUTATED"
        second = registry.collect("fixture", league="laliga")

        self.assertEqual(len(calls), 1)
        self.assertEqual(second.records[0]["home_team"], "A")
        self.assertEqual(second.diagnostics[0]["status"], "cached")

    def test_different_request_contexts_do_not_share_cache(self):
        calls = []
        registry = EventSourceRegistry()
        registry.register("contextual", "fixture", lambda **kwargs: (
            calls.append(kwargs["league"]) or [{
                "id": kwargs["league"], "home_team": "A", "away_team": "B",
            }]
        ))

        registry.collect("fixture", league="laliga")
        registry.collect("fixture", league="premier")

        self.assertEqual(calls, ["laliga", "premier"])

    def test_providers_are_collected_concurrently(self):
        from threading import Barrier
        barrier = Barrier(2)
        registry = EventSourceRegistry()

        def provider(event_id, **kwargs):
            barrier.wait(timeout=1)
            return [{"id": event_id, "home_team": "A", "away_team": "B"}]

        registry.register("one", "fixture", lambda **kw: provider("one", **kw))
        registry.register("two", "fixture", lambda **kw: provider("two", **kw))

        result = registry.collect("fixture")

        self.assertEqual({row["provider_id"] for row in result.records}, {"one", "two"})
        self.assertEqual([row["status"] for row in result.diagnostics], ["ok", "ok"])


if __name__ == "__main__":
    unittest.main()
