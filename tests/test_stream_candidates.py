import os
import tempfile
import unittest

from resources.lib.storage.channel_repository import ChannelRepository


class StreamCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = ChannelRepository(os.path.join(self.temp.name, "channels.sqlite"))

    def tearDown(self):
        self.temp.cleanup()

    def test_each_url_is_independent_and_pending_by_default(self):
        first = self.repo.upsert_stream_candidate(
            "https://cdn.example/live1.m3u8", "Directo 1", "telegram_a",
            availability="hls"
        )
        second = self.repo.upsert_stream_candidate(
            "https://cdn.example/live2.m3u8", "Directo 2", "telegram_a",
            availability="hls"
        )
        self.assertEqual(first["status"], "pending")
        self.assertEqual(second["status"], "pending")
        self.assertEqual(len(self.repo.list_stream_candidates(category="FUTBOL")), 2)

    def test_rediscovery_preserves_user_activation(self):
        url = "https://cdn.example/live.m3u8"
        self.repo.upsert_stream_candidate(url, "Directo", "telegram_a", availability="hls")
        self.repo.set_stream_candidate_status(url, "active")
        updated = self.repo.upsert_stream_candidate(
            url, "Directo actualizado", "telegram_b", availability="hls"
        )
        self.assertEqual(updated["status"], "active")
        self.assertEqual(updated["source_channel"], "telegram_b")
        self.assertEqual(len(self.repo.list_stream_candidates(status="active")), 1)

    def test_disabled_candidate_is_not_activated_by_rediscovery(self):
        url = "https://cdn.example/live.m3u8"
        self.repo.upsert_stream_candidate(url, "Directo", "telegram_a")
        self.repo.set_stream_candidate_status(url, "disabled")
        updated = self.repo.upsert_stream_candidate(url, "Directo", "telegram_a")
        self.assertEqual(updated["status"], "disabled")

    def test_verified_futbol_candidate_is_auto_activated(self):
        url = "https://cdn.example/live.m3u8"
        saved = self.repo.upsert_stream_candidate(
            url, "Directo", "telegram_a", category="FUTBOL",
            availability="hls", auto_activate=True
        )
        self.assertEqual(saved["status"], "active")

    def test_auto_activation_does_not_activate_web_pages(self):
        url = "https://example.com/watch"
        saved = self.repo.upsert_stream_candidate(
            url, "Página", "telegram_a", category="FUTBOL",
            availability="web_platform", auto_activate=True
        )
        self.assertEqual(saved["status"], "pending")

    def test_auto_activation_preserves_disabled_and_rejected_choices(self):
        for status in ("disabled", "rejected"):
            url = "https://cdn.example/{}.m3u8".format(status)
            self.repo.upsert_stream_candidate(url, "Directo", "telegram_a")
            self.repo.set_stream_candidate_status(url, status)
            updated = self.repo.upsert_stream_candidate(
                url, "Directo", "telegram_a", availability="hls",
                auto_activate=True
            )
            self.assertEqual(updated["status"], status)

    def test_auto_activation_only_applies_to_futbol(self):
        url = "https://cdn.example/radio.m3u8"
        saved = self.repo.upsert_stream_candidate(
            url, "Radio", "telegram_a", category="RADIOS",
            availability="hls", auto_activate=True
        )
        self.assertEqual(saved["status"], "pending")

    def test_backfill_activates_only_verified_pending_futbol_streams(self):
        valid_url = "https://cdn.example/old.m3u8"
        web_url = "https://example.com/watch"
        disabled_url = "https://cdn.example/off.m3u8"
        self.repo.upsert_stream_candidate(valid_url, "Antigua", "telegram_a",
                                          availability="hls")
        self.repo.upsert_stream_candidate(web_url, "Página", "telegram_a",
                                          availability="web_platform")
        self.repo.upsert_stream_candidate(disabled_url, "Desactivada", "telegram_a",
                                          availability="hls")
        self.repo.set_stream_candidate_status(disabled_url, "disabled")
        promoted = self.repo.activate_verified_pending_stream_candidates("FUTBOL")
        self.assertEqual(promoted, 1)
        self.assertEqual(self.repo.list_stream_candidates(status="active")[0]["url"], valid_url)
        states = {x["url"]: x["status"] for x in self.repo.list_stream_candidates()}
        self.assertEqual(states[web_url], "pending")
        self.assertEqual(states[disabled_url], "disabled")

    def test_invalid_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            self.repo.upsert_stream_candidate("file:///etc/passwd")


if __name__ == "__main__":
    unittest.main()
