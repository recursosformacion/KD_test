# -*- coding: utf-8 -*-
import unittest

from resources.lib.official_broadcasters import official_broadcaster_page


class OfficialBroadcasterTests(unittest.TestCase):
    def test_esport3_maps_to_3cat_official_player(self):
        result = official_broadcaster_page("Esport3")
        self.assertEqual(result["label"], "3Cat Esport3")
        self.assertEqual(result["url"], "https://www.3cat.cat/3cat/directes/esport3/")
        self.assertEqual(result["kind"], "official_channel_page")

    def test_teledeporte_maps_to_rtve_official_player(self):
        result = official_broadcaster_page("Teledeporte")
        self.assertEqual(result["url"], "https://www.rtve.es/play/videos/directo/canales-lineales/tdp/")

    def test_rtve_en_directo_maps_to_official_live_schedule(self):
        result = official_broadcaster_page("RTVE en directo")
        self.assertEqual(result["label"], "RTVE Directos")
        self.assertEqual(result["url"], "https://www.rtve.es/play/videos/directo/")

    def test_tv3_aliases_are_normalised(self):
        result = official_broadcaster_page("  TV3 ")
        self.assertEqual(result["label"], "3Cat TV3")

    def test_spanish_country_suffixes_are_ignored(self):
        self.assertEqual(
            official_broadcaster_page("Teledeporte (Esp)")["label"],
            "RTVE Teledeporte",
        )
        self.assertEqual(
            official_broadcaster_page("Esport3 (Spain)")["label"],
            "3Cat Esport3",
        )

    def test_telemadrid_maps_to_official_live_page(self):
        self.assertEqual(
            official_broadcaster_page("Telemadrid (Esp)")["url"],
            "https://www.telemadrid.es/emision-en-directo/",
        )

    def test_etb2_maps_to_official_etbon_player(self):
        self.assertEqual(
            official_broadcaster_page("ETB2")["url"],
            "https://www.eitb.eus/es/television/etb2/",
        )

    def test_spanish_subscription_platforms_map_to_their_official_pages(self):
        self.assertEqual(
            official_broadcaster_page("M+ LaLiga (Esp)")["url"],
            "https://www.movistarplus.es/directo",
        )
        self.assertEqual(
            official_broadcaster_page("Movistar Plus+ (Esp)")["url"],
            "https://www.movistarplus.es/directo",
        )
        self.assertEqual(
            official_broadcaster_page("DAZN 1 Espana")["url"],
            "https://www.dazn.com/es-ES/home",
        )

    def test_unknown_channel_is_not_guessed(self):
        self.assertIsNone(official_broadcaster_page("Sky Sports Premier League (Gbr)"))
        self.assertIsNone(official_broadcaster_page(""))

if __name__ == "__main__":
    unittest.main()
