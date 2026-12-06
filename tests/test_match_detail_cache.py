# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

from resources.lib.match_schedule_controller import (
    _detail_cache_path,
    _read_detail_cache,
    _write_detail_cache,
)


class MatchDetailCacheTests(unittest.TestCase):
    def test_round_trip_and_expiry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = _detail_cache_path(directory, "404", False, True)
            data = {
                "grouped": [["match", [{"url": "https://example.invalid/a.m3u8"}]]],
                "linear_candidates": [],
                "scheduled_broadcasts": [],
                "unverified_grouped": [],
                "external_candidates": [],
            }
            selected = {"id": "404", "home_team": "Getafe", "away_team": "Valencia"}
            _write_detail_cache(path, [selected], selected, data)

            cached = _read_detail_cache(path)
            self.assertEqual(cached["selected_match"]["id"], "404")
            self.assertEqual(cached["data"]["grouped"][0][1][0]["url"],
                             "https://example.invalid/a.m3u8")

            os.utime(path, (0, 0))
            self.assertIsNone(_read_detail_cache(path))

    def test_corrupt_or_missing_cache_is_ignored(self):
        self.assertIsNone(_read_detail_cache(""))
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "broken.json")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("{broken")
            self.assertIsNone(_read_detail_cache(path))


if __name__ == "__main__":
    unittest.main()
