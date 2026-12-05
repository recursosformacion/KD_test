# -*- coding: utf-8 -*-
import unittest

from resources.lib.channel_browse_ui import browse_category


class FakeRepository:
    def __init__(self, facets=None):
        self.facets = facets or {}
        self.calls = []

    def list_facets(self, field, **filters):
        self.calls.append((field, filters))
        return self.facets.get(field, [])


class ChannelBrowseUiTests(unittest.TestCase):
    def setUp(self):
        self.items = []
        self.ended = 0
        self.rendered = []

    def add_item(self, label, target, is_folder=False):
        self.items.append((label, target, is_folder))

    def action_url(self, action, **params):
        return action + ":" + str(params)

    def end_directory(self):
        self.ended += 1

    def render_channel_page(self, repo, **kwargs):
        self.rendered.append((repo, kwargs))

    def test_tdt_country_level_lists_countries_and_world_explorer(self):
        repo = FakeRepository({"country": [{"value": "España", "count": 12}]})
        browse_category(
            repo, "TDT", add_item=self.add_item, action_url=self.action_url,
            end_directory=self.end_directory, render_channel_page=self.render_channel_page,
        )
        self.assertIn(("España (12)", "browse:{'category': 'TDT', 'country': 'España'}", True), self.items)
        self.assertEqual(self.items[-1][0], "+ Explorar cualquier país del mundo")
        self.assertEqual(self.ended, 1)
        self.assertEqual(self.rendered, [])

    def test_country_with_multiple_regions_lists_all_and_each_region(self):
        repo = FakeRepository({"region": [
            {"value": "Cataluña", "count": 4}, {"value": "Madrid", "count": 3},
        ]})
        browse_category(
            repo, "TDT", country="España", add_item=self.add_item,
            action_url=self.action_url, end_directory=self.end_directory,
            render_channel_page=self.render_channel_page,
        )
        labels = [row[0] for row in self.items]
        self.assertIn("Todos en España", labels)
        self.assertIn("Cataluña (4)", labels)
        self.assertIn("Madrid (3)", labels)
        self.assertEqual(self.ended, 1)

    def test_other_category_without_topics_falls_through_to_channel_page(self):
        repo = FakeRepository({"topic": []})
        browse_category(
            repo, "OTRAS", page=2, add_item=self.add_item, action_url=self.action_url,
            end_directory=self.end_directory, render_channel_page=self.render_channel_page,
        )
        self.assertEqual(self.rendered[0][1], {"category": "OTRAS", "page": 2})
        self.assertEqual(self.ended, 0)

    def test_other_category_with_topics_renders_topic_folders(self):
        repo = FakeRepository({"topic": [{"value": "Noticias", "count": 8}]})
        browse_category(
            repo, "OTRAS", add_item=self.add_item, action_url=self.action_url,
            end_directory=self.end_directory, render_channel_page=self.render_channel_page,
        )
        self.assertIn("Temática: Noticias (8)", [row[0] for row in self.items])
        self.assertEqual(self.ended, 1)
        self.assertEqual(self.rendered, [])

    def test_all_regions_sentinel_is_normalized_before_channel_render(self):
        repo = FakeRepository()
        browse_category(
            repo, "TDT", country="España", region="__ALL__", add_item=self.add_item,
            action_url=self.action_url, end_directory=self.end_directory,
            render_channel_page=self.render_channel_page,
        )
        self.assertEqual(self.rendered[0][1]["region"], "")


if __name__ == "__main__":
    unittest.main()
