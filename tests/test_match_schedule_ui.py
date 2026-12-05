# -*- coding: utf-8 -*-
import unittest

from resources.lib.match_schedule_ui import (
    add_fixture_items,
    add_unmatched_source_items,
    add_unverified_source_items,
    add_verified_source_items,
)


class FakeListItem:
    def __init__(self, label="", label2=""):
        self.label = label
        self.label2 = label2
        self.info = {}
        self.properties = {}
        self.context = []

    def setInfo(self, kind, info):
        self.info.update(info)

    def setProperty(self, key, value):
        self.properties[key] = value

    def addContextMenuItems(self, items):
        self.context.extend(items)


class FakeGui:
    ListItem = FakeListItem


class FakePlugin:
    def __init__(self):
        self.items = []

    def addDirectoryItem(self, handle, target, item, isFolder=False):
        self.items.append((handle, target, item, isFolder))


def fake_action_url(action, **params):
    return action + ":" + str(params.get("url") or "")


class MatchScheduleUiTests(unittest.TestCase):
    def setUp(self):
        self.match = {
            "id": "123",
            "name": "Barcelona vs Celta",
            "home_team": "FC Barcelona",
            "away_team": "Celta Vigo",
            "league": "LaLiga",
            "kickoff_local": "20:00",
        }
        self.source = {
            "title": "Barcelona vs Celta",
            "source_channel": "Test provider",
            "url": "https://example.invalid/test.m3u8",
            "legal_status": "unknown",
        }
        self.plugin = FakePlugin()


    def test_fixture_agenda_renders_folder_with_match_identity(self):
        count = add_fixture_items(
            [self.match],
            xbmcgui=FakeGui,
            xbmcplugin=self.plugin,
            handle=7,
            action_url=fake_action_url,
            team_only=True,
            today_only=True,
            add_item=lambda label, target, is_folder=False: self.plugin.items.append(
                (7, target, FakeListItem(label=label), is_folder)
            ),
        )

        self.assertEqual(count, 1)
        handle, target, item, is_folder = self.plugin.items[0]
        self.assertEqual(handle, 7)
        self.assertIn("match_detail", target)
        self.assertIn("Barcelona", item.label)
        self.assertTrue(is_folder)

    def test_fixture_agenda_shows_empty_message(self):
        count = add_fixture_items(
            [],
            xbmcgui=FakeGui,
            xbmcplugin=self.plugin,
            handle=7,
            action_url=fake_action_url,
            today_only=True,
            add_item=lambda label, target, is_folder=False: self.plugin.items.append(
                (7, target, FakeListItem(label=label), is_folder)
            ),
        )

        self.assertEqual(count, 0)
        self.assertIn("No hay partidos de hoy", self.plugin.items[0][2].label)
        self.assertFalse(self.plugin.items[0][3])

    def test_source_url_hidden_by_default(self):
        add_verified_source_items(
            [(self.match, [self.source])],
            xbmcgui=FakeGui, xbmcplugin=self.plugin, handle=7,
            action_url=fake_action_url,
        )
        item = self.plugin.items[0][2]
        self.assertEqual(item.label2, "")
        self.assertNotIn(self.source["url"], item.info["plot"])
        self.assertEqual(item.context, [])

    def test_url_shown_only_when_enabled_and_explicitly_authorized(self):
        authorized = dict(self.source, legal_status="authorized")
        add_verified_source_items(
            [(self.match, [authorized])],
            xbmcgui=FakeGui, xbmcplugin=self.plugin, handle=7,
            action_url=fake_action_url, show_source_urls=True,
        )
        item = self.plugin.items[0][2]
        self.assertEqual(item.label2, authorized["url"])
        self.assertIn(authorized["url"], item.info["plot"])
        self.assertEqual(len(item.context), 1)

    def test_unmatched_source_list_renders_without_name_error(self):
        add_unmatched_source_items(
            [self.source],
            xbmcgui=FakeGui, xbmcplugin=self.plugin, handle=7,
            action_url=fake_action_url,
        )
        handle, target, item, is_folder = self.plugin.items[0]
        self.assertEqual(handle, 7)
        self.assertFalse(is_folder)
        self.assertNotIn(self.source["url"], item.info["plot"])

    def test_pending_event_never_displays_candidate_url(self):
        add_unverified_source_items(
            [(self.match, [self.source])],
            xbmcgui=FakeGui, xbmcplugin=self.plugin, handle=7,
            action_url=fake_action_url,
        )
        item = self.plugin.items[0][2]
        self.assertNotIn(self.source["url"], item.info["plot"])
        self.assertNotIn(self.source["url"], item.label)


    def test_scheduled_broadcast_renders_official_page_as_platform_not_media(self):
        from resources.lib.match_schedule_ui import add_scheduled_broadcast_items

        row = {
            "home_team": "FC Barcelona",
            "away_team": "Girona",
            "kickoff_local": "20:00",
            "schedule_state": "scheduled",
            "channels": ["TV3 (ESP)", "Canal extranjero", "TV3 (ESP)"],
        }
        count = add_scheduled_broadcast_items(
            [row],
            xbmcgui=FakeGui,
            xbmcplugin=self.plugin,
            handle=7,
            action_url=lambda action, **params: action + ":" + str(params.get("url") or ""),
            official_broadcaster_page=lambda name: (
                {"url": "https://official.example/player", "label": "TV3"}
                if name == "TV3 (ESP)" else None
            ),
            is_spanish_channel=lambda name: name.endswith("(ESP)"),
        )

        self.assertEqual(count, 1)
        handle, target, item, is_folder = self.plugin.items[0]
        self.assertEqual(handle, 7)
        self.assertIn("open_external_candidate", target)
        self.assertIn("web oficial", item.label)
        self.assertIn("no equivale a una URL directa", item.info["plot"])
        self.assertFalse(is_folder)

    def test_scheduled_broadcast_without_spanish_emitter_shows_information_row(self):
        from resources.lib.match_schedule_ui import add_scheduled_broadcast_items

        row = {
            "home_team": "FC Barcelona",
            "away_team": "Girona",
            "kickoff_local": "20:00",
            "schedule_state": "scheduled",
            "channels": ["Foreign Sports"],
        }
        count = add_scheduled_broadcast_items(
            [row],
            xbmcgui=FakeGui,
            xbmcplugin=self.plugin,
            handle=7,
            action_url=fake_action_url,
            official_broadcaster_page=lambda _name: None,
            is_spanish_channel=lambda _name: False,
        )

        self.assertEqual(count, 1)
        self.assertIn("Sin emisor en España anunciado", self.plugin.items[0][2].label)
        self.assertFalse(self.plugin.items[0][3])


    def test_scheduled_refresh_prompt_explains_that_channel_names_are_not_video_links(self):
        from resources.lib.match_schedule_ui import confirm_scheduled_refresh

        class FakeDialog:
            def __init__(self):
                self.args = None

            def yesno(self, title, message):
                self.args = (title, message)
                return True

        dialog = FakeDialog()
        result = confirm_scheduled_refresh(
            dialog, "Home", "Away", "21:00", "PROGRAMADO",
        )

        self.assertTrue(result)
        self.assertEqual(dialog.args[0], "MatchFinder · PROGRAMADO")
        self.assertIn("Los nombres de canales anunciados no son enlaces de reproducción", dialog.args[1])
        self.assertIn("Home - Away", dialog.args[1])

    def test_scheduled_refresh_prompt_uses_safe_defaults(self):
        from resources.lib.match_schedule_ui import confirm_scheduled_refresh

        class FakeDialog:
            def yesno(self, title, message):
                self.args = (title, message)
                return False

        dialog = FakeDialog()
        result = confirm_scheduled_refresh(dialog, "", "", "", "")

        self.assertFalse(result)
        self.assertIn("Local - Visitante", dialog.args[1])
        self.assertIn("Hora por confirmar", dialog.args[1])


if __name__ == "__main__":
    unittest.main()
