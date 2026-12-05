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


class FakeTelegramResolver:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def resolve_reference(self, username):
        self.calls.append(username)
        return self.responses.get(username, {"ok": False, "kind": "inaccessible", "identifier": username})


class WorldwideAndTelegramTests(unittest.TestCase):
    def test_four_group_classification_does_not_force_futbol_on_telegram(self):
        self.assertEqual(classify_channel(title="La 1", source_group="Generalistas", is_terrestrial=True)[0], "TDT")
        self.assertEqual(classify_channel(title="Cadena SER", source_group="Populares", is_radio=True)[0], "RADIOS")
        self.assertEqual(classify_channel(title="Champions League Live HD", source_type="telegram"), ("FUTBOL", "Fútbol"))
        self.assertEqual(classify_channel(title="Noticias 24h Mundo", source_type="telegram"), ("OTRAS", "Noticias"))
        # Generic Telegram video channel without football signals must NOT be tagged FUTBOL
        cat, topic = classify_channel(title="Canal de vídeos varios", text="emisión en directo", source_type="telegram")
        self.assertEqual(cat, "OTRAS")
        self.assertEqual(topic, "Otros")

    def test_multilingual_search_term_expansion(self):
        terms = expand_search_terms("fútbol")
        lowered = [t.lower() for t in terms]
        self.assertIn("fútbol", lowered)
        self.assertIn("football", lowered)
        self.assertIn("soccer", lowered)
        self.assertIn("futebol", lowered)

    def test_telegram_link_classification_all_cases(self):
        # 4.1 Public channels
        for raw in ("https://t.me/CanalPublico", "http://t.me/CanalPublico", "t.me/CanalPublico", "@CanalPublico", "https://t.me/s/CanalPublico"):
            info = classify_telegram_link(raw)
            self.assertEqual(info["kind"], "public_channel", raw)
            self.assertEqual(info["username"], "canalpublico", raw)

        # 4.2 Message links
        pub_msg = classify_telegram_link("https://t.me/CanalPublico/123")
        self.assertEqual(pub_msg["kind"], "message_link")
        self.assertEqual(pub_msg["username"], "canalpublico")
        self.assertEqual(pub_msg["message_id"], 123)

        priv_msg = classify_telegram_link("https://t.me/c/123456789/456")
        self.assertEqual(priv_msg["kind"], "private_message_link")
        self.assertEqual(priv_msg["channel_id"], "-100123456789")
        self.assertEqual(priv_msg["message_id"], 456)

        # 4.3 Invitations
        inv1 = classify_telegram_link("https://t.me/+AbCdEf12345")
        self.assertEqual(inv1["kind"], "invite")
        self.assertEqual(inv1["invite_hash"], "AbCdEf12345")

        inv2 = classify_telegram_link("https://t.me/joinchat/ZyXwV9876")
        self.assertEqual(inv2["kind"], "invite")
        self.assertEqual(inv2["invite_hash"], "ZyXwV9876")

        # 4.4 Other Telegram links (bots, stickers, share, proxy)
        self.assertEqual(classify_telegram_link("https://t.me/addstickers/pack1")["kind"], "other")
        self.assertEqual(classify_telegram_link("https://t.me/share/url?url=x")["kind"], "other")
        self.assertEqual(classify_telegram_link("@mi_ayuda_bot")["kind"], "other")

    def test_extract_links_excludes_all_telegram_urls_and_extracts_refs(self):
        messages = [{
            "source": "canal_origen",
            "text": (
                "Canal respaldo t.me/RespaldoHD y mensaje https://t.me/OtroCanal/99 "
                "y privado https://t.me/c/999888/12 e invitación https://t.me/+SecretHash1 "
                "y stream https://cdn.example.org/live.m3u8"
            ),
            "buttons": ["https://t.me/joinchat/InviteTwo", "https://t.me/BotonCanal"],
        }]
        media_links = extract_links(messages)
        self.assertEqual([x["url"] for x in media_links], ["https://cdn.example.org/live.m3u8"])

        refs = extract_telegram_references(messages)
        self.assertEqual(
            [c["username"] for c in refs["public_channels"]],
            ["respaldohd", "otrocanal", "botoncanal"],
        )
        self.assertEqual(len(refs["message_links"]), 1)
        self.assertEqual(len(refs["private_message_links"]), 1)
        self.assertEqual(
            [i["invite_hash"] for i in refs["invites"]],
            ["SecretHash1", "InviteTwo"],
        )

    def test_button_entity_and_webpage_url_extraction(self):
        btn1 = types.SimpleNamespace(url="https://example.org/from_buttons.m3u8")
        btn2 = types.SimpleNamespace(url="https://t.me/from_markup")
        markup = types.SimpleNamespace(rows=[types.SimpleNamespace(buttons=[btn2])])
        ent1 = types.SimpleNamespace(url="https://example.org/from_entity.m3u8")
        webpage = types.SimpleNamespace(url="https://example.org/from_webpage.m3u8", display_url=None)
        msg = types.SimpleNamespace(
            message="texto",
            buttons=[[btn1]],
            reply_markup=markup,
            entities=[ent1],
            media=types.SimpleNamespace(webpage=webpage),
        )
        urls = TelegramSource._button_and_entity_urls(msg)
        self.assertIn("https://example.org/from_buttons.m3u8", urls)
        self.assertIn("https://t.me/from_markup", urls)
        self.assertIn("https://example.org/from_entity.m3u8", urls)
        self.assertIn("https://example.org/from_webpage.m3u8", urls)

    def test_resolve_discovered_references_respects_depth_cycles_pending_and_invites(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = ChannelRepository(os.path.join(directory, "channels.sqlite"))
            repo.add_channel("raiz", "Canal Raíz", "manual")
            repo.add_candidate("profundo", "Ya en profundidad 1", "discovered", discovery_depth=1)

            resolver = FakeTelegramResolver({
                "nuevo_futbol": {
                    "ok": True, "kind": "channel", "identifier": "nuevo_futbol",
                    "display_name": "LaLiga Live HD", "subscribers": 8000,
                },
                "usuario_normal": {"ok": False, "kind": "user", "identifier": "usuario_normal"},
                "demasiado_lejos": {
                    "ok": True, "kind": "channel", "identifier": "demasiado_lejos",
                    "display_name": "Lejos", "subscribers": 9000,
                },
            })
            refs = {
                "public_channels": [
                    {"username": "nuevo_futbol", "source": "raiz"},
                    {"username": "nuevo_futbol", "source": "raiz"},  # duplicate cycle
                    {"username": "raiz", "source": "raiz"},          # already in repo
                    {"username": "usuario_normal", "source": "raiz"},
                    {"username": "demasiado_lejos", "source": "profundo"},  # exceeds max_depth=1
                ],
                "invites": [
                    {"invite_hash": "PrivHash99", "url": "https://t.me/+PrivHash99", "source": "raiz"},
                ],
            }
            added, invites = resolve_discovered_references(refs, repo, resolver, max_depth=1, max_resolve=10)
            self.assertEqual(added, ["nuevo_futbol"])
            self.assertEqual(invites, ["https://t.me/+PrivHash99"])
            self.assertNotIn("demasiado_lejos", resolver.calls)

            # Candidate stays pending until explicitly activated
            cand = repo.get_channel("nuevo_futbol")
            self.assertEqual(cand["status"], "pending")
            self.assertEqual(cand["category"], "FUTBOL")
            self.assertEqual(cand["discovery_depth"], 1)

            # Private invite recorded separately, never added as channel
            self.assertIsNone(repo.get_channel("privhash99"))
            self.assertEqual(len(repo.list_invites()), 1)

    def test_country_region_navigation_pagination_and_manual_category_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = ChannelRepository(os.path.join(directory, "channels.sqlite"))
            repo.upsert_catalog_channel({
                "identifier": "es_la1", "display_name": "La 1", "country": "Spain",
                "region": "Nacional", "category": "TDT", "topic": "Generalistas",
                "stream_url": "https://example.org/la1.m3u8", "availability": "hls",
            })
            repo.upsert_catalog_channel({
                "identifier": "es_tv3", "display_name": "TV3", "country": "Spain",
                "region": "Cataluña", "category": "TDT", "topic": "Generalistas",
                "stream_url": "https://example.org/tv3.m3u8", "availability": "hls",
            })
            repo.upsert_catalog_channel({
                "identifier": "fr_tf1", "display_name": "France 24", "country": "France",
                "region": "", "category": "OTRAS", "topic": "Noticias",
                "stream_url": "https://example.org/f24.m3u8", "availability": "hls",
            })

            countries = repo.list_facets("country", category="TDT")
            self.assertEqual(countries, [{"value": "Spain", "count": 2}])
            regions = repo.list_facets("region", category="TDT", country="Spain")
            self.assertEqual({r["value"] for r in regions}, {"Nacional", "Cataluña"})

            # Pagination
            page1 = repo.query_channels(category="TDT", country="Spain", limit=1, offset=0)
            page2 = repo.query_channels(category="TDT", country="Spain", limit=1, offset=1)
            self.assertEqual(len(page1), 1)
            self.assertEqual(len(page2), 1)
            self.assertNotEqual(page1[0]["identifier"], page2[0]["identifier"])

            # Manual category override is locked against automatic overwrites
            repo.set_category("fr_tf1", "TDT", topic="Generalistas", lock=True)
            repo.upsert_catalog_channel({
                "identifier": "fr_tf1", "display_name": "France 24", "country": "France",
                "category": "OTRAS", "topic": "Noticias",
            })
            self.assertEqual(repo.get_channel("fr_tf1")["category"], "TDT")

            # Favorites & availability update do not archive/delete
            repo.set_favorite("es_la1", True)
            repo.update_availability("es_la1", "unavailable")
            self.assertEqual(len(repo.query_channels(favorites_only=True)), 1)
            self.assertEqual(repo.get_channel("es_la1")["status"], "active")

            # Adding words to a built-in keyword set works without error
            updated_set = repo.add_words_to_keyword_set("BARÇA", ["FCB direct"])
            self.assertIn("FCB direct", updated_set["keywords"])

    def test_prune_stale_channels_removes_over_6_months_only(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = ChannelRepository(os.path.join(directory, "channels.sqlite"))
            repo.add_channel("viejo_tg", "Canal Viejo", "manual", source_type="telegram")
            repo.add_channel("reciente_tg", "Canal Reciente", "manual", source_type="telegram")
            with repo._connect() as db:
                db.execute(
                    "UPDATE channels SET created_at = ? WHERE identifier = ?",
                    ("2025-01-01T00:00:00+00:00", "viejo_tg"),
                )
            removed = repo.prune_stale_channels(
                now="2026-01-01T00:00:00+00:00",
                max_inactive_days=180,
            )
            self.assertEqual(removed, ["viejo_tg"])
            self.assertIsNone(repo.get_channel("viejo_tg"))
            self.assertIsNotNone(repo.get_channel("reciente_tg"))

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
