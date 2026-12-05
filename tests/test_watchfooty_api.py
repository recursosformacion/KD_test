import unittest

from resources.lib.watchfooty_api import parse_watchfooty_matches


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