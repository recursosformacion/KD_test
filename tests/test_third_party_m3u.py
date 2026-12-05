# -*- coding: utf-8 -*-
import unittest

from resources.lib import third_party_m3u
from resources.lib.third_party_m3u import parse_daddylive_event_playlist
from resources.lib.match_schedule import matching_unverified_candidates


class ThirdPartyM3UTests(unittest.TestCase):
    def setUp(self):
        self.match = {
            "name": "Barcelona vs Paris Saint-Germain",
            "home_team": "FC Barcelona",
            "away_team": "Paris Saint-Germain",
            "teams": ["FC Barcelona", "Paris Saint-Germain"],
        }

    def test_known_stale_daddylive_snapshot_is_identified(self):
        self.assertTrue(third_party_m3u.is_known_stale_source(
            "https://raw.githubusercontent.com/jamie-203/daddylivehd-m3u/main/daddylive-events.m3u8"
        ))

    def test_other_m3u_sources_are_not_marked_stale(self):
        self.assertFalse(third_party_m3u.is_known_stale_source(
            "https://example.org/current-events.m3u8"
        ))

    def test_imports_soccer_event_as_pending_without_probing(self):
        playlist = """#EXTM3U
#EXTINF:-1 tvg-id="abc" group-title="ALL SOCCER EVENTS",Spain : FC Barcelona vs Paris Saint-Germain (#VAMOS ES)
https://media.example/event/one.m3u8
#EXTINF:-1 group-title="BASKETBALL",Barcelona vs PSG basketball
https://media.example/event/basketball.m3u8
#EXTINF:-1 group-title="AM. FOOTBALL",Barcelona vs PSG American football
https://media.example/event/american.m3u8
"""
        candidates = parse_daddylive_event_playlist(playlist)
        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate["url"], "https://media.example/event/one.m3u8")
        self.assertEqual(candidate["title"], "Spain : FC Barcelona vs Paris Saint-Germain")
        self.assertEqual(candidate["source_channel"], "DaddyLive M3U · VAMOS ES")
        self.assertEqual(candidate["status"], "pending")
        self.assertEqual(candidate["availability"], "unknown")

    def test_candidate_is_associated_to_fixture_by_both_teams(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="ALL SOCCER EVENTS",FC Barcelona vs Paris Saint-Germain (Feed A)
https://media.example/event/one.m3u8
#EXTINF:-1 group-title="ALL SOCCER EVENTS",FC Barcelona vs Chelsea (Feed B)
https://media.example/event/two.m3u8
"""
        candidates = parse_daddylive_event_playlist(playlist)
        result = matching_unverified_candidates(self.match, candidates)
        self.assertEqual([row["url"] for row in result], [
            "https://media.example/event/one.m3u8"
        ])

    def test_rejects_non_http_and_plugin_urls(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="ALL SOCCER EVENTS",Barcelona vs PSG (Feed)
plugin://plugin.video.example/play
#EXTINF:-1 group-title="ALL SOCCER EVENTS",Barcelona vs PSG (Feed)
file:///tmp/live.m3u8
"""
        self.assertEqual(parse_daddylive_event_playlist(playlist), [])

    def test_keeps_distinct_events_even_when_provider_reuses_url(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="ALL SOCCER EVENTS",Barcelona vs PSG (Feed A)
https://media.example/shared.m3u8
#EXTINF:-1 group-title="ALL SOCCER EVENTS",Real Madrid vs Sevilla (Feed B)
https://media.example/shared.m3u8
"""
        candidates = parse_daddylive_event_playlist(playlist)
        self.assertEqual(len(candidates), 2)
        self.assertNotEqual(candidates[0]["title"], candidates[1]["title"])
        self.assertEqual(
            [row["source_scope"] for row in candidates],
            ["shared", "shared"],
        )
        self.assertEqual(
            matching_unverified_candidates(self.match, candidates),
            [],
            "A shared URL must not be presented as a stream for a specific fixture",
        )

    def test_unique_event_url_remains_available(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="ALL SOCCER EVENTS",FC Barcelona vs Paris Saint-Germain (Feed A)
https://media.example/barcelona-psg.m3u8
#EXTINF:-1 group-title="ALL SOCCER EVENTS",Real Madrid vs Sevilla (Feed B)
https://media.example/real-sevilla.m3u8
"""
        candidates = parse_daddylive_event_playlist(playlist)
        self.assertEqual([row["source_scope"] for row in candidates], ["event", "event"])
        self.assertEqual(
            [row["url"] for row in matching_unverified_candidates(self.match, candidates)],
            ["https://media.example/barcelona-psg.m3u8"],
        )


if __name__ == "__main__":
    unittest.main()
