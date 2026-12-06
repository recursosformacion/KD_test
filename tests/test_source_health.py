# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

from resources.lib.source_health import record_source_result, source_preference


class SourceHealthTests(unittest.TestCase):
    def test_successful_sources_sort_before_unknown_and_failed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "source_health.json")
            record_source_result(path, "https://example.invalid/good.m3u8", True)
            record_source_result(path, "https://example.invalid/good.m3u8", True)
            record_source_result(path, "https://example.invalid/bad.m3u8", False)

            rows = [
                {"url": "https://example.invalid/unknown.m3u8"},
                {"url": "https://example.invalid/bad.m3u8"},
                {"url": "https://example.invalid/good.m3u8"},
            ]
            rows.sort(key=lambda row: source_preference(path, row["url"]))
            self.assertEqual(
                [row["url"] for row in rows],
                [
                    "https://example.invalid/good.m3u8",
                    "https://example.invalid/unknown.m3u8",
                    "https://example.invalid/bad.m3u8",
                ],
            )

    def test_corrupt_history_is_ignored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "broken.json")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("{broken")
            self.assertEqual(
                source_preference(path, "https://example.invalid/a.m3u8"),
                (1, 0, 0, 0.0),
            )
            record_source_result(path, "https://example.invalid/a.m3u8", True)
            self.assertEqual(
                source_preference(path, "https://example.invalid/a.m3u8")[0], 0
            )


if __name__ == "__main__":
    unittest.main()
