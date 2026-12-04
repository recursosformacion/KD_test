# -*- coding: utf-8 -*-
import unittest

from resources.lib.threecat_live import parse_live_media_payload


class ThreeCatLiveTests(unittest.TestCase):
    def test_selects_hls_for_current_geo_only(self):
        payload = {
            "media": [
                {"geo": "ES", "format": "HLS", "url": "https://wrong.example/live.m3u8"},
                {"geo": "INT", "format": "HLS", "url": "https://directes-tv-int.3catdirectes.cat/live-content/esport3-hls/master.m3u8"},
                {"geo": "INT", "format": "DASH", "url": "https://directes-tv-int.3catdirectes.cat/live-content/esport3-hls/manifest.mpd"},
            ]
        }
        self.assertEqual(
            parse_live_media_payload(payload, "INT"),
            "https://directes-tv-int.3catdirectes.cat/live-content/esport3-hls/master.m3u8",
        )

    def test_rejects_non_official_hosts(self):
        payload = {"media": [
            {"geo": "INT", "format": "HLS", "url": "https://unrelated.example/live.m3u8"}
        ]}
        with self.assertRaises(ValueError):
            parse_live_media_payload(payload, "INT")

    def test_rejects_geo_mismatch(self):
        payload = {"media": [
            {"geo": "ES", "format": "HLS", "url": "https://directes-tv-int.3catdirectes.cat/live.m3u8"}
        ]}
        with self.assertRaises(ValueError):
            parse_live_media_payload(payload, "INT")

    def test_rejects_non_hls_or_non_m3u8(self):
        payload = {"media": [
            {"geo": "INT", "format": "DASH", "url": "https://directes-tv-int.3catdirectes.cat/live.mpd"}
        ]}
        with self.assertRaises(ValueError):
            parse_live_media_payload(payload, "INT")


if __name__ == "__main__":
    unittest.main()
