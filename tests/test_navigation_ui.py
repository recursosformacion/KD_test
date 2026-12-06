# -*- coding: utf-8 -*-
import unittest

from resources.lib.navigation_ui import (
    render_admin_menu,
    render_football_menu,
    render_main_menu,
    render_radio_menu,
    render_tv_menu,
)


class NavigationUiTests(unittest.TestCase):
    def setUp(self):
        self.items = []
        self.end_count = 0

    def add_item(self, label, target, is_folder=False):
        self.items.append((label, target, is_folder))

    def action_url(self, action, **params):
        suffix = "&".join("{}={}".format(key, value) for key, value in sorted(params.items()))
        return action + ("?" + suffix if suffix else "")

    def end_directory(self):
        self.end_count += 1

    def test_main_menu_contains_three_areas_and_settings(self):
        render_main_menu(self.add_item, self.action_url, self.end_directory)
        self.assertEqual([item[0] for item in self.items], [
            "TV", "RADIO", "FÚTBOL", "Actualizar listas TV y Radio", "Configuración",
        ])
        self.assertTrue(all(item[2] for item in self.items[:3]))
        self.assertEqual(self.end_count, 1)

    def test_tv_menu_keeps_national_and_other_categories(self):
        render_tv_menu(self.add_item, self.action_url, self.end_directory)
        self.assertIn(("TDT nacionales y autonómicos", "browse?category=TDT", True), self.items)
        self.assertIn(("Otras cadenas", "browse?category=OTRAS", True), self.items)
        self.assertEqual(self.end_count, 1)

    def test_radio_menu_opens_country_and_region_browser(self):
        render_radio_menu(self.add_item, self.action_url, self.end_directory)
        self.assertEqual(self.items[0], (
            "Emisoras por país y región", "browse?category=RADIOS", True,
        ))
        self.assertEqual(self.end_count, 1)

    def test_football_menu_uses_configured_club(self):
        render_football_menu(self.add_item, self.action_url, self.end_directory, "Girona FC")
        labels = [item[0] for item in self.items]
        self.assertIn("Partidos de hoy de Girona FC", labels)
        self.assertIn("Próximos partidos de Girona FC", labels)
        self.assertIn("Guía de emisiones oficiales · AllSportDB Live", labels)
        self.assertIn("Guía de TV por país · Live Soccer TV", labels)
        self.assertEqual(self.end_count, 1)

    def test_football_menu_has_default_club(self):
        render_football_menu(self.add_item, self.action_url, self.end_directory, "")
        self.assertIn("Partidos de hoy de FC Barcelona", [item[0] for item in self.items])

    def test_admin_menu_keeps_all_management_entries(self):
        render_admin_menu(self.add_item, self.action_url, self.end_directory)
        labels = [item[0] for item in self.items]
        self.assertEqual(len(labels), 6)
        self.assertIn("Descubrir canales en Telegram", labels)
        self.assertIn("Configuración del addon", labels)
        self.assertEqual(self.end_count, 1)


if __name__ == "__main__":
    unittest.main()
