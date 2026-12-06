# -*- coding: utf-8 -*-
import unittest

from resources.lib.channel_management_ui import (
    change_category_dialog,
    manage_channel_dialog,
    manage_channels_menu,
    pick_channel_for_management,
    toggle_favorite,
)


class FakeRepository:
    def __init__(self, channel=None, channels=None):
        self.channel = channel
        self.channels = list(channels or [])
        self.favorite_calls = []
        self.category_calls = []
        self.status_calls = []
        self.removed = []

    def list_channels(self):
        return self.channels

    def get_channel(self, identifier):
        return self.channel if self.channel and self.channel.get("identifier") == identifier else None

    def set_favorite(self, identifier, value):
        self.favorite_calls.append((identifier, value))
        if self.channel:
            self.channel["is_favorite"] = value
        return {"is_favorite": value}

    def set_category(self, identifier, category, topic=None, lock=False):
        self.category_calls.append((identifier, category, topic, lock))

    def set_status(self, identifier, status):
        self.status_calls.append((identifier, status))

    def remove_channel(self, identifier):
        self.removed.append(identifier)


class FakeDialog:
    def __init__(self, selected=0, confirmed=True, selections=None):
        self.selected = selected
        self.confirmed = confirmed
        self.selections = []
        self.confirmations = []
        self.queued_selections = list(selections or [])

    def select(self, heading, options):
        self.selections.append((heading, options))
        if self.queued_selections:
            return self.queued_selections.pop(0)
        return self.selected

    def yesno(self, heading, message):
        self.confirmations.append((heading, message))
        return self.confirmed


class ChannelManagementUiTests(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.errors = []
        self.refreshes = []

    def notify(self, message):
        self.messages.append(message)

    def notify_error(self, message):
        self.errors.append(message)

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

    def test_manage_dialog_verifies_pending_channel(self):
        repo = FakeRepository()
        dialog = FakeDialog(selected=0)
        verified = []
        manage_channel_dialog(
            {"identifier": "@canal", "status": "pending", "category": "FUTBOL"},
            repo, dialog, {"FUTBOL": "Fútbol"}, self.notify, self.notify_error,
            verified.append, lambda *_: None,
        )
        self.assertEqual(verified, [["@canal"]])
        self.assertEqual(self.messages, [])

    def test_manage_dialog_archives_channel(self):
        repo = FakeRepository()
        dialog = FakeDialog(selected=4)
        manage_channel_dialog(
            {"identifier": "c1", "status": "active", "category": "TDT"},
            repo, dialog, {"TDT": "TDT"}, self.notify, self.notify_error,
            lambda *_: None, lambda *_: None,
        )
        self.assertEqual(repo.status_calls, [("c1", "archived")])
        self.assertEqual(self.messages, ["Catálogo actualizado."])

    def test_manage_dialog_cancelled_delete_keeps_channel(self):
        repo = FakeRepository()
        dialog = FakeDialog(selected=5, confirmed=False)
        manage_channel_dialog(
            {"identifier": "c1", "status": "active", "category": "TDT"},
            repo, dialog, {"TDT": "TDT"}, self.notify, self.notify_error,
            lambda *_: None, lambda *_: None,
        )
        self.assertEqual(repo.removed, [])
        self.assertEqual(self.messages, [])

    def test_manage_dialog_confirmed_delete_removes_channel(self):
        repo = FakeRepository()
        dialog = FakeDialog(selected=5, confirmed=True)
        manage_channel_dialog(
            {"identifier": "c1", "status": "active", "category": "TDT"},
            repo, dialog, {"TDT": "TDT"}, self.notify, self.notify_error,
            lambda *_: None, lambda *_: None,
        )
        self.assertEqual(repo.removed, ["c1"])
        self.assertEqual(self.messages, ["Catálogo actualizado."])

    def test_manage_dialog_handles_repository_errors(self):
        class BrokenRepository(FakeRepository):
            def set_status(self, identifier, status):
                raise RuntimeError("db unavailable")

        dialog = FakeDialog(selected=4)
        manage_channel_dialog(
            {"identifier": "c1", "status": "active", "category": "TDT"},
            BrokenRepository(), dialog, {"TDT": "TDT"}, self.notify, self.notify_error,
            lambda *_: None, lambda *_: None,
        )
        self.assertEqual(self.errors, ["No se pudo actualizar: db unavailable"])

    def test_picker_dispatches_selected_channel(self):
        channels = [{"identifier": "one"}, {"identifier": "two"}]
        dialog = FakeDialog(selected=1)
        managed = []
        pick_channel_for_management("TDT", channels, dialog, self.notify, managed.append)
        self.assertEqual(managed, [channels[1]])

    def test_picker_empty_group_notifies(self):
        pick_channel_for_management("TDT", [], FakeDialog(), self.notify, lambda *_: None)
        self.assertEqual(self.messages, ["No hay canales en este grupo."])

    def test_picker_ignores_out_of_range_selection(self):
        managed = []
        pick_channel_for_management(
            "TDT", [{"identifier": "one"}], FakeDialog(selected=2),
            self.notify, managed.append,
        )
        self.assertEqual(managed, [])

    def test_management_menu_routes_add_and_discovery_actions(self):
        repo = FakeRepository()
        dialog = FakeDialog(selected=4)
        added = []
        discovered = []
        manage_channels_menu(
            repo, dialog, self.notify, lambda *_: None,
            added.append, lambda: discovered.append(True),
        )
        self.assertEqual(added, [False])

        dialog = FakeDialog(selected=5)
        manage_channels_menu(
            repo, dialog, self.notify, lambda *_: None,
            added.append, lambda: discovered.append(True),
        )
        self.assertEqual(added, [False, True])

        dialog = FakeDialog(selected=6)
        manage_channels_menu(
            repo, dialog, self.notify, lambda *_: None,
            added.append, lambda: discovered.append(True),
        )
        self.assertEqual(discovered, [True])

    def test_management_menu_routes_group_to_picker(self):
        channel = {"identifier": "tdt1", "category": "TDT", "source_type": "iptv"}
        repo = FakeRepository(channels=[channel])
        dialog = FakeDialog(selections=[1, 0])
        managed = []
        manage_channels_menu(
            repo, dialog, self.notify, managed.append,
            lambda *_: None, lambda: None,
        )
        self.assertEqual(managed, [channel])

    def test_management_menu_cancel_does_nothing(self):
        repo = FakeRepository()
        manage_channels_menu(
            repo, FakeDialog(selected=-1), self.notify,
            lambda *_: None, lambda *_: None, lambda: None,
        )
        self.assertEqual(self.messages, [])


if __name__ == "__main__":
    unittest.main()
