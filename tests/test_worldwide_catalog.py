import os
import sqlite3
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from resources.lib.catalog_sources import CatalogRegistry, CatalogSource, parse_m3u_catalog
from resources.lib.classifier import classify_channel, expand_search_terms
from resources.lib.link_extractor import (
    classify_telegram_link,
    extract_links,
    extract_telegram_references,
)
from resources.lib.m3u_writer import write_m3u
from resources.lib.match_schedule import parse_espn_scoreboard
from resources.lib.national_tv import (
    parse_spanish_national_channels,
    parse_spanish_radio_channels,
)
from resources.lib.quality_checker import check_stream, is_web_platform_url
from resources.lib.scanner import order_m3u_entries, resolve_discovered_references
from resources.lib.storage.channel_repository import ChannelRepository
from resources.lib.telegram_client import TelegramSource



class WorldwideCatalogTests(unittest.TestCase):
    def test_espn_schedule_parser_extracts_matches_and_local_time(self):
        payload = {
            "leagues": [{"name": "Spanish LALIGA"}],
            "events": [
                {
                    "name": "Atlético Madrid at Barcelona",
                    "date": "2026-12-02T20:30Z",
                    "status": {"type": {"state": "pre", "shortDetail": "Scheduled"}},
                },
            ],
        }
        matches = parse_espn_scoreboard(payload, league_label="LaLiga")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["league"], "LaLiga")
        self.assertEqual(matches[0]["name"], "Atlético Madrid at Barcelona")
        self.assertTrue(matches[0]["kickoff_local"])
        self.assertEqual(matches[0]["state"], "pre")

    def test_order_m3u_entries_places_futbol_nacional_cataluna_first(self):
        entries = [
            {"title": "Canal Sur", "group": "TDT - Andalucía", "is_radio": False},
            {"title": "Cadena SER", "group": "RADIOS", "is_radio": True},
            {"title": "BBC News", "group": "OTRAS", "is_radio": False},
            {"title": "TV3", "group": "TDT - Cataluña", "is_radio": False},
            {"title": "La 1", "group": "TDT - Nacional", "is_radio": False},
            {"title": "La 2", "group": "TDT - Nacional", "is_radio": False},
            {"title": "Barça Live", "group": "FUTBOL", "is_radio": False},
            {"title": "TVG", "group": "TDT - Galicia", "is_radio": False},
        ]
        ordered = order_m3u_entries(entries)
        self.assertEqual(
            [e["title"] for e in ordered],
            ["Barça Live", "La 1", "La 2", "TV3", "Canal Sur", "TVG", "BBC News", "Cadena SER"],
        )

    def test_spanish_regional_tdt_and_worldwide_m3u_provider_registry(self):
        tdt_payload = {
            "countries": [{
                "name": "Spain",
                "ambits": [
                    {
                        "name": "Generalistas",
                        "channels": [{
                            "name": "La 1",
                            "options": [{"format": "m3u8", "url": "https://example.org/la1.m3u8"}],
                        }],
                    },
                    {
                        "name": "Cataluña",
                        "channels": [{
                            "name": "TV3",
                            "options": [{"format": "m3u8", "url": "https://example.org/tv3.m3u8"}],
                        }],
                    },
                ],
            }]
        }
        with_regional = parse_spanish_national_channels(tdt_payload, include_regional=True)
        self.assertEqual({c["region"] for c in with_regional}, {"Nacional", "Cataluña"})
        self.assertEqual({c["group"] for c in with_regional}, {"TDT - Nacional", "TDT - Cataluña"})

        m3u_sample = (
            '#EXTM3U\n'
            '#EXTINF:-1 tvg-id="BBCNews.uk" tvg-logo="https://example.org/bbc.png" group-title="News",BBC News\n'
            'https://example.org/bbc.m3u8\n'
            '#EXTINF:-1 group-title="Sports",Premier League Live\n'
            'https://example.org/pl.m3u8\n'
        )
        parsed = parse_m3u_catalog(m3u_sample, country="United Kingdom", language="en")
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0]["category"], "OTRAS")
        self.assertEqual(parsed[0]["topic"], "Noticias")
        self.assertEqual(parsed[1]["category"], "FUTBOL")

        # Extensible provider registration
        class CustomProvider(CatalogSource):
            name = "custom-test"
            def search(self, **kwargs):
                return [{"identifier": "c1", "display_name": "Custom TV", "url": "https://example.org/c.m3u8", "category": "OTRAS"}]

        registry = CatalogRegistry(providers=[])
        registry.register(CustomProvider())
        found = registry.search_worldwide(query="custom")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["display_name"], "Custom TV")

    def test_m3u_writer_sets_radio_true_for_radios_and_not_for_tv(self):
        radio_payload = {
            "countries": [{
                "name": "Spain",
                "ambits": [{
                    "name": "Populares",
                    "channels": [{
                        "name": "Cadena SER",
                        "options": [{"format": "aac", "url": "https://example.org/ser.aac"}],
                    }],
                }],
            }]
        }
        radios = parse_spanish_radio_channels(radio_payload)
        self.assertTrue(radios[0]["is_radio"])

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "mix.m3u")
            write_m3u(path, [
                {"title": "La 1", "group": "TDT", "is_radio": False, "url": "https://example.org/la1.m3u8"},
                radios[0],
            ])
            with open(path, encoding="utf-8") as stream:
                content = stream.read()
            self.assertIn('radio="true" group-title="RADIOS",Cadena SER', content)
            self.assertNotIn('radio="true" group-title="TDT"', content)

    def test_stream_verification_distinguishes_invalid_and_web_platform(self):
        self.assertTrue(is_web_platform_url("https://www.youtube.com/watch?v=123"))
        self.assertTrue(is_web_platform_url("https://www.atresplayer.com/directos/antena3/"))
        self.assertFalse(is_web_platform_url("https://cdn.example.org/live.m3u8"))

        # Localhost/unsafe URLs and betting/spam domains are rejected as invalid_html
        res = check_stream("http://127.0.0.1/live.m3u8", timeout=2)
        self.assertFalse(res["ok"])
        self.assertEqual(res["availability"], "invalid_html")

        spam_res = check_stream("https://roobet.com/?ref=Test0002", timeout=2)
        self.assertFalse(spam_res["ok"])
        self.assertEqual(spam_res["availability"], "invalid_html")

    def test_kodi_omega_compatibility_and_legacy_db_migration(self):
        # 1. Pure-Python asyncio protection active
        self.assertIsNone(sys.modules.get("_asyncio"))
        # 2. Valid XML manifests with reuselanguageinvoker enabled
        addon = ET.parse("addon.xml").getroot()
        self.assertEqual(addon.attrib["id"], "plugin.video.matchfinder")
        self.assertEqual(addon.findtext(".//reuselanguageinvoker"), "true")

        # 2b. Windows drive paths fall back safely to Android/Linux profile directory
        fake_vfs = types.ModuleType("xbmcvfs")
        fake_vfs.translatePath = lambda p: p
        with patch.dict(sys.modules, {"xbmcvfs": fake_vfs}):
            from resources.lib import config as cfg_mod
            android_profile = "/storage/emulated/0/Android/data/org.xbmc.kodi/files/.kodi/userdata/addon_data/plugin.video.matchfinder"
            resolved = cfg_mod._resolve_m3u_directory(
                r"D:\Proyectos\Kodi_test\KD_test\pruebas",
                android_profile,
                platform_os="posix",
            )
            self.assertEqual(resolved, android_profile)
        settings = ET.parse("resources/settings.xml").getroot()
        setting_ids = {el.attrib["id"] for el in settings.findall(".//setting")}
        for expected in ("api_id", "api_hash", "phone", "min_subscribers", "include_national_tv", "include_national_radios", "include_regional_tv", "max_channels_per_scan", "max_discovery_depth"):
            self.assertIn(expected, setting_ids)
        # 3. Migrating an older v0.3 SQLite database preserves existing manual channels
        with tempfile.TemporaryDirectory() as directory:
            db_path = os.path.join(directory, "legacy.sqlite")
            conn = sqlite3.connect(db_path)
            conn.execute("""
                CREATE TABLE channels (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    identifier TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'manual',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_checked_at TEXT,
                    last_valid_link_at TEXT,
                    last_total_links INTEGER NOT NULL DEFAULT 0,
                    last_valid_links INTEGER NOT NULL DEFAULT 0,
                    validity_rate REAL,
                    archived_at TEXT
                )
            """)
            conn.execute(
                "INSERT INTO channels(identifier, display_name, created_at, updated_at) VALUES (?, ?, ?, ?)",
                ("micanal_antiguo", "Mi Canal Antiguo", "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"),
            )
            conn.commit()
            conn.close()

            repo = ChannelRepository(db_path)
            preserved = repo.get_channel("micanal_antiguo")
            self.assertIsNotNone(preserved)
            self.assertEqual(preserved["display_name"], "Mi Canal Antiguo")
            self.assertEqual(preserved["category"], "OTRAS")


if __name__ == "__main__":
    unittest.main()

