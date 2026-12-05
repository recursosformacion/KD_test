# -*- coding: utf-8 -*-
import unittest

from resources.lib.catalog_export_service import build_catalog_entries


class CatalogExportServiceTests(unittest.TestCase):
    def test_splits_active_tv_and_radio_channels(self):
        channels = [
            {
                "identifier": "tv1", "display_name": "TV Nacional",
                "status": "active", "stream_url": "https://example.invalid/tv.m3u8",
                "category": "TDT", "region": "Cataluña", "tvg_id": "tv.nacional",
            },
            {
                "identifier": "radio1", "display_name": "Radio Uno",
                "status": "active", "stream_url": "https://example.invalid/radio.m3u8",
                "category": "RADIOS",
            },
            {
                "identifier": "radio2", "display_name": "Radio marcada",
                "status": "active", "stream_url": "https://example.invalid/radio2.m3u8",
                "category": "OTRAS", "is_radio": True,
            },
        ]

        tv, radio = build_catalog_entries(channels)

        self.assertEqual(len(tv), 1)
        self.assertEqual(tv[0]["group"], "TDT - Cataluña")
        self.assertEqual(tv[0]["tvg_id"], "tv.nacional")
        self.assertEqual([row["title"] for row in radio], ["Radio Uno", "Radio marcada"])

    def test_ignores_inactive_and_missing_stream_channels(self):
        channels = [
            {"identifier": "inactive", "status": "pending", "stream_url": "https://example.invalid/a"},
            {"identifier": "nostream", "status": "active"},
        ]
        self.assertEqual(build_catalog_entries(channels), ([], []))

    def test_excludes_football_category_from_tv_and_radio_exports(self):
        channels = [{
            "identifier": "football", "status": "active",
            "stream_url": "https://example.invalid/football.m3u8",
            "category": "FUTBOL",
        }]
        self.assertEqual(build_catalog_entries(channels), ([], []))

    def test_defaults_missing_category_to_other_channels(self):
        channels = [{
            "identifier": "misc", "status": "active",
            "stream_url": "https://example.invalid/misc.m3u8",
        }]
        tv, radio = build_catalog_entries(channels)
        self.assertEqual(tv[0]["group"], "OTRAS")
        self.assertEqual(radio, [])


if __name__ == "__main__":
    unittest.main()
