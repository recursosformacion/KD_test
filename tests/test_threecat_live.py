# -*- coding: utf-8 -*-
import json
import unittest
from unittest import mock

from resources.lib import threecat_live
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


    def test_fetch_uses_ccma_geo_and_media_apis(self):
        geo_response = mock.MagicMock()
        geo_response.__enter__.return_value.read.return_value = json.dumps({"geo": "INT"}).encode("utf-8")
        media_response = mock.MagicMock()
        media_response.__enter__.return_value.read.return_value = json.dumps({
            "media": [{
                "geo": "INT",
                "format": "HLS",
                "url": "https://directes-tv-int.3catdirectes.cat/live-content/esport3-hls/master.m3u8",
            }]
        }).encode("utf-8")
        with mock.patch.object(
            threecat_live, "urlopen", side_effect=[geo_response, media_response]
        ) as request:
            result = threecat_live.fetch_esport3_stream()
        self.assertTrue(result.endswith("/master.m3u8"))
        self.assertEqual(request.call_count, 2)
        media_request = request.call_args_list[1].args[0]
        self.assertIn("idint=esport3", media_request.full_url)
        self.assertIn("desplacament=0", media_request.full_url)

    def test_accepts_https_hls_url_returned_by_official_media_api(self):
        payload = {"media": [
            {"geo": "INT", "format": "HLS", "url": "https://cdn.example/live.m3u8"}
        ]}
        self.assertEqual(
            parse_live_media_payload(payload, "INT"),
            "https://cdn.example/live.m3u8",
        )

    def test_rejects_http_or_non_hls_urls_even_when_returned_by_api(self):
        for url in (
            "http://cdn.example/live.m3u8",
            "https://cdn.example/live.mpd",
            "https://user:pass@cdn.example/live.m3u8",
        ):
            with self.subTest(url=url):
                payload = {"media": [{"geo": "INT", "format": "HLS", "url": url}]}
                with self.assertRaises(ValueError):
                    parse_live_media_payload(payload, "INT")

    def test_tots_geo_prefers_catalonia_variant_when_both_are_published(self):
        payload = {"media": [
            {"geo": "CATALUNYA", "format": "HLS", "url": "https://cdn.example/cat.m3u8"},
            {"geo": "ESPANYA", "format": "HLS", "url": "https://cdn.example/es.m3u8"},
        ]}
        self.assertEqual(
            parse_live_media_payload(payload, "TOTS"),
            "https://cdn.example/cat.m3u8",
        )

    def test_tots_geo_falls_back_to_catalonia_when_spain_variant_absent(self):
        payload = {"media": [
            {"geo": "CATALUNYA", "format": "HLS", "url": "https://cdn.example/cat.m3u8"},
        ]}
        self.assertEqual(
            parse_live_media_payload(payload, "TOTS"),
            "https://cdn.example/cat.m3u8",
        )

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
