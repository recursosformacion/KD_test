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

    def test_invalid_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            self.repo.upsert_stream_candidate("file:///etc/passwd")


if __name__ == "__main__":
    unittest.main()
