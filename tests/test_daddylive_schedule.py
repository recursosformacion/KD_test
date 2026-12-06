import json
import os
import tempfile
import unittest
from unittest import mock

from resources.lib import daddylive_schedule
from resources.lib.daddylive_schedule import (
    parse_daddylive_mirror_playlist,
    parse_daddylive_schedule,
)

MIRROR = """#EXTM3U
#EXTINF:-1 tvg-id="abc" group-title="ALL SOCCER EVENTS",Spain - LaLiga : FC Barcelona vs Celta Vigo (#VAMOS ES)
https://example.invalid/secret-provider-url.m3u8
#EXTINF:-1 group-title="BASKETBALL",NBA : Lakers vs Celtics
https://example.invalid/not-football.m3u8
#EXTINF:-1 group-title="ENGLAND - CHAMPIONSHIP",England - Championship : Leeds United vs Ipswich Town
https://example.invalid/secret-two.m3u8
"""


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.body[:size] if size is not None and size >= 0 else self.body


class DaddyLiveScheduleTests(unittest.TestCase):
    def test_extracts_event_and_channel_labels_without_link_destinations(self):
        html = """
        <h2>Saturday 05th Dec 2026 - Schedule Time UK GMT</h2>
        <div>12:30 ⚽ England Championship : Middlesbrough 🏴 vs Derby County 🏴</div>
        <div><a href="https://example.invalid/player">Sky Sport+</a></div>
        <div><a href="https://example.invalid/embed">Event SD Stream</a></div>
        <div>15:00 ⚽ England Championship : Cardiff City vs Lincoln City</div>
        <div><a href="https://example.invalid/player2">Sky Sport+</a></div>
        """
        rows = parse_daddylive_schedule(
            html, observed_at="2026-12-05T08:00:00+00:00"
        )

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["home_team"], "Middlesbrough 🏴")
        self.assertEqual(rows[0]["away_team"], "Derby County 🏴")
        self.assertEqual(rows[0]["channels"], ["Sky Sport+"])
        self.assertEqual(rows[0]["provider_status"], "independent")
        self.assertEqual(rows[0]["rights_status"], "unknown")
        self.assertEqual(rows[0]["observed_at"], "2026-12-05T08:00:00+00:00")
        self.assertNotIn("url", rows[0])
        self.assertNotIn("match_url", rows[0])


    def test_uses_each_day_header_for_its_own_fixtures(self):
        html = """
        <h2>Saturday 05th Dec 2026 - Schedule Time UK GMT</h2>
        <div>12:30 ⚽ League : Home A vs Away A</div>
        <a href="/channel">Channel A</a>
        <h2>Sunday 06th Dec 2026 - Schedule Time UK GMT</h2>
        <div>14:00 ⚽ League : Home B vs Away B</div>
        <a href="/channel2">Channel B</a>
        """
        rows = parse_daddylive_schedule(html)
        self.assertEqual(
            [row["kickoff_utc"] for row in rows],
            ["2026-12-05T12:30:00Z", "2026-12-06T14:00:00Z"],
        )

    def test_ignores_page_without_recognizable_schedule_date(self):
        rows = parse_daddylive_schedule(
            "<div>12:30 ⚽ League : Home vs Away</div>"
        )
        self.assertEqual(rows, [])

    def test_empty_channel_lists_are_not_reported(self):
        html = """
        <h2>Saturday 05th Dec 2026 - Schedule Time UK GMT</h2>
        <div>12:30 ⚽ League : Home vs Away</div>
        """
        self.assertEqual(parse_daddylive_schedule(html), [])

    def test_mirror_parser_keeps_metadata_and_published_urls(self):
        rows = parse_daddylive_mirror_playlist(
            MIRROR, observed_at="2026-12-06T08:00:00+00:00"
        )
        self.assertEqual([row["home_team"] for row in rows],
                         ["FC Barcelona", "Leeds United"])
        self.assertEqual(rows[0]["league"], "Spain - LaLiga")
        self.assertEqual(rows[0]["away_team"], "Celta Vigo")
        self.assertEqual(rows[0]["channels"], ["VAMOS ES"])
        self.assertTrue(rows[0]["time_unknown"])
        self.assertEqual(rows[0]["kickoff_utc"], "")
        self.assertEqual(rows[0]["observed_at"], "2026-12-06T08:00:00+00:00")
        self.assertEqual(
            rows[0]["url"], "https://example.invalid/secret-provider-url.m3u8"
        )
        self.assertEqual(
            rows[1]["url"], "https://example.invalid/secret-two.m3u8"
        )
        self.assertEqual(rows[0]["url_kind"], "direct_candidate")
        self.assertEqual(rows[0]["http_headers"], {})
        self.assertNotIn("not-football", json.dumps(rows))

    def test_mirror_fallback_retains_published_urls_when_direct_site_resets(self):
        def fake_urlopen(request, timeout=None):
            url = getattr(request, "full_url", str(request))
            if "thedaddy.li" in url:
                raise ConnectionResetError(10054, "connection reset")
            return FakeResponse(MIRROR.encode("utf-8"))

        with tempfile.TemporaryDirectory() as directory:
            cache_path = os.path.join(directory, "broadcasts.json")
            with mock.patch.object(daddylive_schedule, "urlopen", fake_urlopen):
                rows = daddylive_schedule.fetch_daddylive_broadcasts(
                    cache_path=cache_path, timeout=3
                )
            with open(cache_path + ".daddylive-mirror.m3u8", encoding="utf-8") as handle:
                cached_mirror = handle.read()

        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["home_team"], "FC Barcelona")
        self.assertIn("secret-provider-url", json.dumps(rows))
        self.assertIn("secret-two", json.dumps(rows))
        self.assertIn("secret-provider-url", cached_mirror)
        self.assertIn("secret-two", cached_mirror)
        self.assertNotIn("not-football", cached_mirror)


if __name__ == "__main__":
    unittest.main()
