# -*- coding: utf-8 -*-
import unittest

from resources.lib.channel_list_ui import render_channel_page


class FakeRepository:
    def __init__(self, rows):
        self.rows = rows
        self.query = None

    def query_channels(self, **kwargs):
        self.query = kwargs
        return self.rows


class ChannelListUiTests(unittest.TestCase):
    def setUp(self):
        self.items = []
        self.ended = 0

    def add_item(self, label, target, **kwargs):
        self.items.append((label, target, kwargs))

    def action_url(self, action, **params):
        return action + ":" + str(params)

    def end_directory(self):
        self.ended += 1

    def label(self, channel):
        return channel["display_name"]

    def render(self, repo, **kwargs):
        return render_channel_page(
            repo, add_item=self.add_item, action_url=self.action_url,
            end_directory=self.end_directory, channel_label=self.label,
            page_size=2, **kwargs
        )

    def test_queries_repository_with_pagination_and_filters(self):
        repo = FakeRepository([])
        self.render(repo, category="TDT", country="España", page=2)
        self.assertEqual(repo.query["offset"], 4)
        self.assertEqual(repo.query["limit"], 3)
        self.assertEqual(repo.query["category"], "TDT")
        self.assertEqual(repo.query["country"], "España")

    def test_renders_playable_and_nonplayable_channel_actions(self):
        repo = FakeRepository([
            {"identifier": "one", "display_name": "Canal Uno", "stream_url": "https://example.invalid/a"},
            {"identifier": "two", "display_name": "Canal Dos", "stream_url": ""},
        ])
        self.render(repo)
        self.assertEqual(len(self.items), 2)
        self.assertEqual(self.items[0][1], "play:{'identifier': 'one'}")
        self.assertTrue(self.items[0][2]["is_playable"])
        self.assertEqual(self.items[1][1], "channel_menu:{'identifier': 'two'}")
        self.assertNotIn("is_playable", self.items[1][2])
        self.assertEqual(self.ended, 1)

    def test_adds_previous_and_next_page_navigation(self):
        repo = FakeRepository([
            {"identifier": "one", "display_name": "Uno", "stream_url": "x"},
            {"identifier": "two", "display_name": "Dos", "stream_url": "y"},
            {"identifier": "three", "display_name": "Tres", "stream_url": "z"},
        ])
        self.render(repo, page=1, category="TDT")
        labels = [row[0] for row in self.items]
        self.assertEqual(labels[0], "← Página anterior")
        self.assertEqual(labels[-1], "Página siguiente →")
        self.assertIn("page': 0", self.items[0][1])
        self.assertIn("page': 2", self.items[-1][1])

    def test_empty_football_category_shows_refresh_action(self):
        repo = FakeRepository([])
        self.render(repo, category="FUTBOL")
        self.assertEqual(self.items[0][0], "No hay partidos verificados ahora — Actualizar ahora")
        self.assertEqual(self.items[0][1], "scan:{}")
        self.assertEqual(self.ended, 1)

    def test_favorites_query_does_not_require_playable_stream(self):
        repo = FakeRepository([])
        self.render(repo, favorites_only=True)
        self.assertTrue(repo.query["favorites_only"])
        self.assertFalse(repo.query["playable_only"])


if __name__ == "__main__":
    unittest.main()
