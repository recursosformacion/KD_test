# -*- coding: utf-8 -*-
import unittest

from resources.lib.sports_channel_catalog import (
    channel_names_match,
    is_direct_media_candidate_url,
    parse_sports_playlist,
    is_official_broadcaster_url,
    is_http_media_candidate_url,
)


class SportsChannelCatalogTests(unittest.TestCase):
    def test_parse_direct_hls_entries(self):
        playlist = """#EXTM3U
#EXTINF:-1 tvg-id="x",M+ LaLiga (1080p)
https://cdn.example/laliga.m3u8
#EXTINF:-1,Canal con cabeceras
#EXTVLCOPT:http-user-agent=Kodi
https://cdn.example/headers.m3u8
#EXTINF:-1 http-user-agent="Kodi",Cabeceras en atributos
https://cdn.example/headers-attribute.m3u8
#EXTINF:-1,Entrada plugin
plugin://plugin.video.example/play
"""
        rows = parse_sports_playlist(playlist)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["name"], "M+ LaLiga (1080p)")
        self.assertEqual(rows[0]["url"], "https://cdn.example/laliga.m3u8")
        self.assertEqual(rows[1]["http_headers"]["User-Agent"], "Kodi")
        self.assertEqual(rows[2]["http_headers"]["User-Agent"], "Kodi")
        self.assertEqual(rows[2]["url"], "https://cdn.example/headers-attribute.m3u8")

    def test_channel_matching_ignores_quality_and_country_suffix(self):
        self.assertTrue(channel_names_match("M+ LaLiga (Esp)", "M+ LaLiga (1080p)"))
        self.assertTrue(channel_names_match("3Cat Esport3", "Esport3 720p"))
        self.assertTrue(channel_names_match("Eurosport 1 (Esp)", "Eurosport 1 Spain (576p)"))
        self.assertTrue(channel_names_match("Spiler 2 (Hun)", "Spiler 2 (576p)"))
        self.assertTrue(channel_names_match("Prima Sport 2 (Rou)", "Prima Sport 2 (576p)"))
        self.assertTrue(channel_names_match("M+ LaLiga (Esp)", "M+ LaLiga TV"))
        self.assertFalse(channel_names_match("DAZN 1 (Ger)", "DAZN 2 Germany"))
        self.assertFalse(channel_names_match("LaLiga TV Bar (Esp)", "LaLiga TV UK"))
        self.assertFalse(channel_names_match("Sky Sports", "Sky Sports News"))
        self.assertFalse(channel_names_match("Sport", "Sport TV"))

    def test_empty_or_generic_names_do_not_match(self):
        self.assertFalse(channel_names_match("", "Esport3"))
        self.assertFalse(channel_names_match("Sport", "Sports Network"))


    def test_candidate_url_validation_does_not_infer_rights_from_domain(self):
        self.assertTrue(is_http_media_candidate_url("https://directes-tv-int.ccma.cat/live.m3u8"))
        self.assertTrue(is_http_media_candidate_url("http://cdn.example/live.m3u8"))
        self.assertTrue(is_http_media_candidate_url("https://unrelated.example/live.m3u8"))
        self.assertFalse(is_http_media_candidate_url("plugin://plugin.video.example/play"))
        self.assertFalse(is_http_media_candidate_url("file:///etc/passwd"))
        self.assertFalse(is_http_media_candidate_url("https://user:pass@example.com/live.m3u8"))

    def test_direct_media_filter_excludes_web_player_pages(self):
        self.assertTrue(is_direct_media_candidate_url("https://cdn.example/live.m3u8"))
        self.assertTrue(is_direct_media_candidate_url("https://cdn.example/live.mpd"))
        self.assertFalse(is_direct_media_candidate_url("https://example.invalid/proxy5.php?src=x"))
        self.assertFalse(is_direct_media_candidate_url("https://example.invalid/watch"))

    def test_legacy_official_name_is_only_a_transport_compatibility_alias(self):
        self.assertTrue(is_official_broadcaster_url("https://unrelated.example/live.m3u8"))

if __name__ == "__main__":
    unittest.main()
