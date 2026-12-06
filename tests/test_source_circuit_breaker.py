import json
import os
import socket
import tempfile
import unittest
from urllib.error import HTTPError

from resources.lib.source_circuit_breaker import (
    SourceCircuitBreaker,
    classify_source_error,
)


class SourceCircuitBreakerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, "source_circuit_breaker.json")
        self.now = [1000.0]
        self.breaker = SourceCircuitBreaker(
            state_path=self.path,
            clock=lambda: self.now[0],
            cooldowns={"dns_error": 120, "conn_reset": 90, "timeout": 30,
                       "http_error": 30, "parse_error": 60},
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_classifies_transport_and_http_errors(self):
        self.assertEqual(classify_source_error(socket.gaierror(11001, "DNS")), "dns_error")
        self.assertEqual(classify_source_error(ConnectionResetError(10054, "reset")), "conn_reset")
        self.assertEqual(classify_source_error(TimeoutError("late")), "timeout")
        self.assertEqual(classify_source_error(HTTPError(
            "https://example.invalid", 503, "unavailable", {}, None
        )), "http_error")
        self.assertEqual(classify_source_error(ValueError("invalid JSON")), "parse_error")

    def test_rate_limit_opens_cooldown_and_respects_retry_after(self):
        error = HTTPError(
            "https://example.invalid/api", 429, "Too Many Requests",
            {"Retry-After": "120"}, None,
        )
        self.assertEqual(classify_source_error(error), "rate_limited")

        def limited(**kwargs):
            raise error

        value, diagnostic = self.breaker.run(
            "limited_feed", limited,
            source_url="https://example.invalid/api",
        )
        self.assertIsNone(value)
        self.assertEqual(diagnostic["status"], "rate_limited")
        self.assertEqual(diagnostic["cooldown_remaining"], 120)
        self.assertEqual(diagnostic["cooldown_scope"], "host")

        value, second = self.breaker.run(
            "limited_feed", lambda **kwargs: [{"id": "unexpected"}],
            source_url="https://example.invalid/api",
        )
        self.assertIsNone(value)
        self.assertEqual(second["status"], "cooldown")

    def test_dns_failure_persists_and_suppresses_repeated_fetches(self):
        calls = []

        def broken(**kwargs):
            calls.append(True)
            raise socket.gaierror(11001, "getaddrinfo failed")

        value, first = self.breaker.run("watchfooty", broken)
        self.assertIsNone(value)
        self.assertEqual(first["status"], "dns_error")
        self.assertEqual(first["cooldown_remaining"], 120)

        restored = SourceCircuitBreaker(
            state_path=self.path, clock=lambda: self.now[0],
            cooldowns={"dns_error": 120},
        )
        value, second = restored.run("watchfooty", broken)
        self.assertIsNone(value)
        self.assertEqual(second["status"], "cooldown")
        self.assertEqual(second["cooldown_remaining"], 120)
        self.assertEqual(len(calls), 1)

    def test_retries_after_cooldown_and_recovers(self):
        calls = []

        def broken(**kwargs):
            calls.append(True)
            raise ConnectionResetError(10054, "reset")

        self.breaker.run("daddylive_schedule", broken)
        self.now[0] += 91
        value, diagnostic = self.breaker.run(
            "daddylive_schedule", lambda **kwargs: [{"id": "match"}]
        )
        self.assertEqual(value, [{"id": "match"}])
        self.assertEqual(diagnostic["status"], "ok")
        self.assertEqual(diagnostic["consecutive_failures"], 0)
        self.assertEqual(len(calls), 1)

    def test_empty_is_valid_and_does_not_open_circuit(self):
        calls = []
        fetcher = lambda **kwargs: calls.append(True) or []
        _, first = self.breaker.run("empty_feed", fetcher)
        _, second = self.breaker.run("empty_feed", fetcher)
        self.assertEqual(first["status"], "empty")
        self.assertEqual(second["status"], "empty")
        self.assertEqual(len(calls), 2)

    def test_corrupt_state_file_recovers_safely(self):
        with open(self.path, "w", encoding="utf-8") as stream:
            stream.write("{broken")
        restored = SourceCircuitBreaker(state_path=self.path)
        self.assertEqual(restored.snapshot(), [])

    def test_snapshot_reports_remaining_cooldown(self):
        self.breaker.run(
            "slow_feed",
            lambda **kwargs: (_ for _ in ()).throw(TimeoutError("timeout")),
        )
        self.now[0] += 10
        row = next(item for item in self.breaker.snapshot()
                   if item["provider_id"] == "slow_feed")
        self.assertEqual(row["status"], "cooldown")
        self.assertEqual(row["cooldown_remaining"], 20)
        self.assertEqual(row["consecutive_failures"], 1)

    def test_transport_failure_opens_shared_host_circuit(self):
        calls = []

        def broken(**kwargs):
            raise socket.gaierror(11001, "DNS unavailable")

        self.breaker.run(
            "provider_one", broken, source_url="https://shared.example/api/one"
        )
        value, diagnostic = self.breaker.run(
            "provider_two",
            lambda **kwargs: calls.append(True) or [{"id": "unexpected"}],
            source_url="https://shared.example/api/two",
        )
        self.assertIsNone(value)
        self.assertEqual(diagnostic["status"], "cooldown")
        self.assertEqual(diagnostic["cooldown_scope"], "host")
        self.assertEqual(diagnostic["source_host"], "shared.example")
        self.assertEqual(calls, [])

    def test_parse_error_is_provider_specific_not_host_outage(self):
        self.breaker.run(
            "bad_parser",
            lambda **kwargs: (_ for _ in ()).throw(ValueError("invalid payload")),
            source_url="https://shared.example/api/one",
        )
        value, diagnostic = self.breaker.run(
            "healthy_parser",
            lambda **kwargs: [{"id": "ok"}],
            source_url="https://shared.example/api/two",
        )
        self.assertEqual(value, [{"id": "ok"}])
        self.assertEqual(diagnostic["status"], "ok")


if __name__ == "__main__":
    unittest.main()
