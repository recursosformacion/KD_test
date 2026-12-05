# -*- coding: utf-8 -*-
import unittest

from resources.lib.channel_management_ui import change_category_dialog, toggle_favorite


class FakeRepository:
    def __init__(self, channel):
        self.channel = channel
        self.favorite_calls = []
        self.category_calls = []

    def get_channel(self, identifier):
        return self.channel if self.channel and self.channel.get("identifier") == identifier else None

    def set_favorite(self, identifier, value):
        self.favorite_calls.append((identifier, value))
        self.channel["is_favorite"] = value
        return {"is_favorite": value}

    def set_category(self, identifier, category, topic=None, lock=False):
        self.category_calls.append((identifier, category, topic, lock))


class ChannelManagementUiTests(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.refreshes = []

    def notify(self, message):
        self.messages.append(message)

    def refresh(self):
        self.refreshes.append(True)

    def test_toggle_favorite_updates_state_and_refreshes(self):
        repo = FakeRepository({"identifier": "c1", "is_favorite": False})
        toggle_favorite(repo, "c1", self.notify, self.refresh)
        self.assertEqual(repo.favorite_calls, [("c1", True)])
        self.assertEqual(self.messages, ["Añadido a favoritos."])
        self.assertEqual(len(self.refreshes), 1)

    def test_toggle_favorite_missing_channel_is_noop(self):
        repo = FakeRepository(None)
        toggle_favorite(repo, "missing", self.notify, self.refresh)
        self.assertEqual(repo.favorite_calls, [])
        self.assertEqual(self.messages, [])
        self.assertEqual(self.refreshes, [])

    def test_category_dialog_applies_topic_and_locks_manual_choice(self):
        repo = FakeRepository({"identifier": "c1", "display_name": "Canal Uno"})
        selections = iter([1, 0])
        prompts = []

        def select(heading, options):
            prompts.append((heading, options))
            return next(selections)

        change_category_dialog(
            repo, "c1", ["TDT", "OTRAS"], {"TDT": "TDT", "OTRAS": "Otras"},
            ["Noticias", "Deportes"], select, self.notify, self.refresh,
        )
        self.assertEqual(repo.category_calls, [("c1", "OTRAS", "Noticias", True)])
        self.assertEqual(prompts[0][0], "Categoría para Canal Uno")
        self.assertEqual(self.messages, ["Categoría actualizada a Otras."])
        self.assertEqual(len(self.refreshes), 1)

    def test_category_dialog_cancelled_does_not_change_channel(self):
        repo = FakeRepository({"identifier": "c1"})
        change_category_dialog(
            repo, "c1", ["TDT"], {"TDT": "TDT"}, [], lambda *_: -1,
            self.notify, self.refresh,
        )
        self.assertEqual(repo.category_calls, [])
        self.assertEqual(self.refreshes, [])

    def test_category_dialog_without_topic_selection_keeps_none(self):
        repo = FakeRepository({"identifier": "c1"})
        selections = iter([0, -1])
        change_category_dialog(
            repo, "c1", ["OTRAS"], {"OTRAS": "Otras"}, ["Noticias"],
            lambda *_: next(selections), self.notify, self.refresh,
        )
        self.assertEqual(repo.category_calls, [("c1", "OTRAS", None, True)])


if __name__ == "__main__":
    unittest.main()
