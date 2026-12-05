import json
import os
import tempfile
import unittest
from unittest.mock import patch

from resources.lib.watchfooty_api import fetch_watchfooty_candidates, parse_watchfooty_matches


class WatchFootyApiTests(unittest.TestCase):
    def test_imports_event_streams_as_unverified_player_pages(self):
        rows = parse_watchfooty_matches([{
            'matchId': 'm1',
            'sport': 'football',
            'title': 'Arsenal vs Manchester United',
            'teams': {'home': {'name': 'Arsenal'}, 'away': {'name': 'Manchester United'}},
            'streams': [{'id': 's1', 'url': 'https://player.example/embed/abc', 'quality': '1080p', 'language': 'en'}],
        }])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['status'], 'pending')
        self.assertEqual(rows[0]['legal_status'], 'unknown')
        self.assertEqual(rows[0]['url_kind'], 'player_page')
        self.assertEqual(rows[0]['provider'], 'watchfooty_api')
        self.assertEqual(rows[0]['audio_language'], 'en')
        self.assertEqual(rows[0]['quality'], '1080p')
        self.assertEqual(rows[0]['source_channel'], 'WatchFooty API · 1080p · Idioma: en')

    def test_watchfooty_urls_are_always_embeds_even_with_media_suffix(self):
        rows = parse_watchfooty_matches([{
            'sport': 'football',
            'teams': {'home': {'name': 'A'}, 'away': {'name': 'B'}},
            'streams': [{'url': 'https://player.example/live.m3u8'}],
        }])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['url_kind'], 'player_page')

    def test_rejects_missing_or_relative_stream_urls(self):
        rows = parse_watchfooty_matches([{
            'sport': 'football',
            'teams': {'home': {'name': 'A'}, 'away': {'name': 'B'}},
            'streams': [
                {'url': ''},
                {'url': '/embed/not-an-absolute-url'},
                {'url': 'https://player.example/embed/valid'},
            ],
        }])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['url'], 'https://player.example/embed/valid')

    def test_excludes_nsfw_and_non_football(self):
        rows = parse_watchfooty_matches([{
            'sport': 'basketball', 'teams': {'home': {'name': 'A'}, 'away': {'name': 'B'}},
            'streams': [{'url': 'https://player.example/a'}],
        }, {
            'sport': 'football', 'teams': {'home': {'name': 'A'}, 'away': {'name': 'B'}},
            'streams': [{'url': 'https://player.example/nsfw', 'nsfw': True}],
        }])
        self.assertEqual(rows, [])

    def test_fetch_requests_each_fixture_date_and_deduplicates_results(self):
        payloads = {
            '2026-12-05': [{
                'matchId': 'm1', 'sport': 'football',
                'teams': {'home': {'name': 'A'}, 'away': {'name': 'B'}},
                'streams': [{'url': 'https://player.example/m1'}],
            }],
            '2026-12-07': [{
                'matchId': 'm2', 'sport': 'football',
                'teams': {'home': {'name': 'C'}, 'away': {'name': 'D'}},
                'streams': [{'url': 'https://player.example/m2'}],
            }],
        }

        class FakeResponse:
            def __init__(self, body):
                self.body = body
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, _limit):
                return json.dumps(self.body).encode('utf-8')

        requested = []
        def fake_urlopen(request, timeout=10):
            requested.append(request.full_url)
            date_value = request.full_url.split('date=')[-1]
            return FakeResponse(payloads[date_value])

        with tempfile.TemporaryDirectory() as folder:
            cache = os.path.join(folder, 'watchfooty.json')
            with patch('resources.lib.watchfooty_api.urlopen', side_effect=fake_urlopen):
                rows = fetch_watchfooty_candidates(
                    cache, dates=['2026-12-05', '2026-12-07', '2026-12-05']
                )

        self.assertEqual(len(rows), 2)
        self.assertEqual(len(requested), 2)
        self.assertTrue(any('date=2026-12-05' in url for url in requested))
        self.assertTrue(any('date=2026-12-07' in url for url in requested))

    def test_fetch_falls_back_to_watchfooty_st_mirror(self):
        payload = [{
            'matchId': 'mirror-match',
            'sport': 'football',
            'teams': {'home': {'name': 'Home'}, 'away': {'name': 'Away'}},
            'streams': [{'url': 'https://player.example/mirror'}],
        }]

        class FakeResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self, _limit):
                return json.dumps(payload).encode('utf-8')

        requested = []
        def fake_urlopen(request, timeout=10):
            requested.append(request.full_url)
            if len(requested) == 1:
                raise OSError("primary API DNS failure")
            return FakeResponse()

        with tempfile.TemporaryDirectory() as folder:
            cache = os.path.join(folder, 'mirror.json')
            with patch('resources.lib.watchfooty_api.urlopen', side_effect=fake_urlopen):
                rows = fetch_watchfooty_candidates(cache, force=True, dates=['2026-12-05'])

        self.assertEqual(len(rows), 1)
        self.assertIn("api.watchfooty.st", requested[0])
        self.assertIn("www.watchfooty.st", requested[1])

    def test_marks_url_shared_between_matches(self):
        common = {'url': 'https://player.example/shared'}
        rows = parse_watchfooty_matches([
            {'sport': 'football', 'teams': {'home': {'name': 'A'}, 'away': {'name': 'B'}}, 'streams': [common]},
            {'sport': 'football', 'teams': {'home': {'name': 'C'}, 'away': {'name': 'D'}}, 'streams': [common]},
        ])
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row['source_scope'] == 'shared' for row in rows))


if __name__ == '__main__':
    unittest.main()