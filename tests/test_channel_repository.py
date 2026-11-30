import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from resources.lib.storage.channel_repository import ChannelRepository, normalize_channel

class ChannelRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = ChannelRepository(os.path.join(self.temp.name, "channels.sqlite"))

    def tearDown(self):
        self.temp.cleanup()

    def test_normalizes_usernames_and_tme_urls(self):
        self.assertEqual(normalize_channel("@MiCanal"), "micanal")
        self.assertEqual(normalize_channel("https://t.me/MiCanal/123"), "micanal")
        self.assertEqual(normalize_channel("-10012345"), "-10012345")

    def test_manual_channel_is_active_and_duplicate_is_idempotent(self):
        first = self.repo.add_channel("@MiCanal", "Mi canal")
        second = self.repo.add_channel("https://t.me/micanal", "")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(second["status"], "active")
        self.assertEqual(len(self.repo.list_channels()), 1)

    def test_candidate_remains_pending_until_explicitly_added(self):
        candidate = self.repo.add_candidate("@Nuevo")
        self.assertEqual(candidate["status"], "pending")
        self.repo.record_evaluation("nuevo", 10, 6)
        self.assertEqual(self.repo.list_channels("pending")[0]["validity_rate"], 0.6)
        self.assertEqual(self.repo.list_channels("active"), [])

    def test_evaluation_history_and_validation(self):
        self.repo.add_channel("canal")
        self.repo.record_evaluation("canal", 4, 3)
        self.assertEqual(len(self.repo.evaluation_history("@CANAL")), 1)
        with self.assertRaises(ValueError):
            self.repo.record_evaluation("canal", 2, 3)

    def test_lifecycle_marks_suspect_then_archives_without_deleting(self):
        created = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.repo.add_channel("canal")
        with self.repo._connect() as db:
            db.execute("UPDATE channels SET created_at = ? WHERE identifier = ?", (created.isoformat(), "canal"))
        suspect = self.repo.apply_lifecycle(created + timedelta(days=14))
        self.assertEqual(suspect[0]["to"], "suspect")
        archived = self.repo.apply_lifecycle(created + timedelta(days=30))
        self.assertEqual(archived[0]["to"], "archived")
        self.assertEqual(len(self.repo.list_channels("archived")), 1)

    def test_lifecycle_does_not_age_channels_with_read_errors(self):
        created = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.repo.add_channel("canal")
        with self.repo._connect() as db:
            db.execute("UPDATE channels SET created_at = ? WHERE identifier = ?", (created.isoformat(), "canal"))
        changes = self.repo.apply_lifecycle(
            created + timedelta(days=35), exclude_identifiers=["@CANAL"]
        )
        self.assertEqual(changes, [])
        self.assertEqual(self.repo.list_channels("active")[0]["identifier"], "canal")

    def test_explicit_status_change_and_removal(self):
        channel = self.repo.add_candidate("pendiente")
        self.repo.set_status("pendiente", "active")
        self.assertEqual(self.repo.list_channels("active")[0]["identifier"], "pendiente")
        self.repo.set_status("pendiente", "archived")
        self.assertEqual(len(self.repo.list_channels("archived")), 1)
        self.assertTrue(self.repo.remove_channel("pendiente"))
        self.assertEqual(self.repo.list_channels(), [])

    def test_valid_link_reactivates_suspect_channel(self):
        created = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.repo.add_channel("canal")
        with self.repo._connect() as db:
            db.execute("UPDATE channels SET created_at = ? WHERE identifier = ?", (created.isoformat(), "canal"))
        self.repo.apply_lifecycle(created + timedelta(days=15))
        self.repo.record_evaluation("canal", 2, 1, created + timedelta(days=16))
        changes = self.repo.apply_lifecycle(created + timedelta(days=17))
        self.assertEqual(changes[0]["to"], "active")

if __name__ == "__main__":
    unittest.main()
