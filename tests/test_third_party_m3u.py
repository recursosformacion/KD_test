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

    def test_daddylive_feed_is_not_blacklisted_by_url(self):
        self.assertFalse(third_party_m3u.is_known_stale_source(
            "https://raw.githubusercontent.com/jamie-203/daddylivehd-m3u/main/daddylive-events.m3u8"
        ))

    def test_feed_freshness_is_not_decided_from_url_alone(self):
        self.assertFalse(third_party_m3u.is_known_stale_source(
            "https://example.org/old-or-current-events.m3u8"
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


    def test_imports_zerostreams_soccer_entries_and_keeps_m3u_headers(self):
        playlist = """#EXTM3U
#EXTINF:-1 tvg-id="zerostreams.abc123" tvg-name="Soccer | FC Barcelona vs Paris Saint-Germain — Feed 1" group-title="Soccer" x-stream-status="verified",Soccer | FC Barcelona vs Paris Saint-Germain — Feed 1
#EXTVLCOPT:http-referrer=https://roxiestreams.info/soccer-streams-1
#EXTVLCOPT:http-user-agent=Mozilla/5.0 (compatible; LivePlaylist/1.0)
https://media.example/barca-psg.m3u8
#EXTINF:-1 tvg-id="zerostreams.def456" tvg-name="Soccer | Bundesliga — Feed 1" group-title="Soccer" x-stream-status="unverified",Soccer | Bundesliga — Feed 1
#EXTVLCOPT:http-referrer=https://roxiestreams.info/soccer-streams-2
https://media.example/bundesliga.m3u8
"""
        candidates = parse_daddylive_event_playlist(playlist)
        self.assertEqual(len(candidates), 2)
        event = candidates[0]
        self.assertEqual(event["title"], "FC Barcelona vs Paris Saint-Germain — Feed 1")
        self.assertEqual(event["provider"], "zerostreams_m3u")
        self.assertEqual(event["provider_validation_claim"], "verified")
        self.assertEqual(event["availability"], "unknown")
        self.assertEqual(event["http_headers"]["Referer"], "https://roxiestreams.info/soccer-streams-1")
        self.assertEqual(event["http_headers"]["User-Agent"], "Mozilla/5.0 (compatible; LivePlaylist/1.0)")
        self.assertEqual(
            [row["url"] for row in matching_unverified_candidates(self.match, candidates)],
            ["https://media.example/barca-psg.m3u8"],
        )
        self.assertEqual(candidates[1]["title"], "Bundesliga — Feed 1")
        self.assertEqual(matching_unverified_candidates(self.match, [candidates[1]]), [])

    def test_current_provider_fixture_names_match_current_scoreboard_names(self):
        # Names transcribed from the live public ZeroStreams Soccer catalogue
        # and the 5-Dec-2026 public fixture schedule. URLs are inert test values.
        titles = [
            "Soccer | Aston Villa vs Crystal Palace",
            "Soccer | Bayer Leverkusen vs M'gladbach",
            "Soccer | Bournemouth vs Hull",
            "Soccer | Brentford vs Manchester City",
            "Soccer | Chelsea vs Liverpool",
            "Soccer | Leeds vs Ipswich",
            "Soccer | Lens vs Le Havre",
            "Soccer | Lille vs Auxerre",
            "Soccer | Manchester United vs Coventry City",
            "Soccer | Monza vs Como",
            "Soccer | Nottingham vs Brighton",
        ]
        playlist = "#EXTM3U\n" + "\n".join(
            '#EXTINF:-1 group-title="Soccer",{}\nhttps://example.invalid/feed-{}.m3u8'.format(
                title, index
            )
            for index, title in enumerate(titles)
        )
        candidates = parse_daddylive_event_playlist(playlist)
        fixtures = [
            ("Aston Villa", "Crystal Palace"),
            ("Bayer 04 Leverkusen", "Borussia Mönchengladbach"),
            ("AFC Bournemouth", "Hull City"),
            ("Brentford", "Manchester City"),
            ("Chelsea", "Liverpool"),
            ("Leeds United", "Ipswich Town"),
            ("Lens", "Le Havre AC"),
            ("Lille", "Auxerre"),
            ("Manchester United", "Coventry City"),
            ("Monza", "Como 1907"),
            ("Nottingham Forest", "Brighton and Hove Albion"),
        ]
        associations = []
        for home, away in fixtures:
            match = {
                "home_team": home,
                "away_team": away,
                "teams": [home, away],
            }
            associations.append(matching_unverified_candidates(match, candidates))
        self.assertEqual([len(rows) for rows in associations], [1] * 11)
        self.assertEqual(
            len({rows[0]["url"] for rows in associations}),
            11,
        )

        # The four LaLiga fixtures on that date have no corresponding event
        # title in this provider snapshot and must remain unassociated.
        for home, away in (
            ("Racing Santander", "Deportivo A Coruña"),
            ("Rayo Vallecano", "Levante"),
            ("Villarreal", "Real Sociedad"),
            ("FC Barcelona", "Celta Vigo"),
        ):
            match = {"home_team": home, "away_team": away, "teams": [home, away]}
            self.assertEqual(matching_unverified_candidates(match, candidates), [])

    def test_imports_plain_soccer_group_without_vlc_options(self):
        playlist = """#EXTM3U
#EXTINF:-1 group-title="Soccer",Chelsea vs Liverpool
https://media.example/chelsea-liverpool.m3u8
"""
        candidates = parse_daddylive_event_playlist(playlist)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["http_headers"], {})
        self.assertEqual(candidates[0]["provider_validation_claim"], "not-stated")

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
        # The same URL can serve several fixtures. It belongs in each
        # matching fixture's list, but must not leak into unrelated matches.
        self.assertEqual(
            [row["title"] for row in matching_unverified_candidates(self.match, candidates)],
            ["Barcelona vs PSG"],
        )
        other_match = {
            "home_team": "Real Madrid",
            "away_team": "Sevilla",
            "teams": ["Real Madrid", "Sevilla"],
        }
        self.assertEqual(
            [row["title"] for row in matching_unverified_candidates(other_match, candidates)],
            ["Real Madrid vs Sevilla"],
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
