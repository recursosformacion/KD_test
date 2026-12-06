# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

from resources.lib.telegram_cooldown import record_flood_wait, remaining_seconds


class TelegramCooldownTests(unittest.TestCase):
    def test_flood_wait_is_persisted_and_survives_new_reader(self):
        with tempfile.TemporaryDirectory() as profile:
            session = os.path.join(profile, "telegram_session")
            record_flood_wait(session, 6889, now=1000)
            self.assertEqual(remaining_seconds(session, now=1000), 6889)
            self.assertEqual(remaining_seconds(session, now=2000), 5889)
            self.assertTrue(os.path.isfile(os.path.join(profile, "telegram_cooldown.json")))

    def test_expired_cooldown_is_ignored(self):
        with tempfile.TemporaryDirectory() as profile:
            session = os.path.join(profile, "telegram_session")
            record_flood_wait(session, 10, now=1000)
            self.assertEqual(remaining_seconds(session, now=1010), 0)

    def test_missing_or_corrupt_state_is_treated_as_no_cooldown(self):
        with tempfile.TemporaryDirectory() as profile:
            session = os.path.join(profile, "telegram_session")
            self.assertEqual(remaining_seconds(session, now=1000), 0)
            with open(os.path.join(profile, "telegram_cooldown.json"), "w", encoding="utf-8") as handle:
                handle.write("{broken")
            self.assertEqual(remaining_seconds(session, now=1000), 0)


if __name__ == "__main__":
    unittest.main()
