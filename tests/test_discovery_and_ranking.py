import os
import tempfile
import unittest

from resources.lib.link_extractor import extract_channel_references, extract_links
from resources.lib.m3u_writer import write_m3u
from resources.lib.national_tv import (
    parse_spanish_national_channels,
    parse_spanish_radio_channels,
)
from resources.lib.quality_checker import _hls_quality, compute_quality_score, check_stream
from resources.lib.scanner import _register_new_candidates, rank_entries
from resources.lib.storage.channel_repository import BUILTIN_KEYWORD_SETS, ChannelRepository


class DiscoveryAndRankingTests(unittest.TestCase):
    def test_extract_channel_references_finds_backups_and_skips_source_and_reserved(self):
        messages = [{
            "source": "canal_principal",
            "text": (
                "Nuevo canal de respaldo https://t.me/CanalBackup1 y @canal_backup2. "
                "Ignora https://t.me/joinchat/abc y @canal_principal y https://t.me/c/12345"
            ),
            "buttons": ["https://t.me/CanalBoton/42"],
        }]
        refs = extract_channel_references(messages)
        self.assertEqual(refs, ["canalbackup1", "canal_backup2", "canalboton"])

    def test_extract_links_skips_telegram_urls(self):
        messages = [{
            "source": "canal",
            "text": "Mira https://t.me/otro_canal y https://stream.example.org/live.m3u8",
            "buttons": [],
        }]
        links = extract_links(messages)
        self.assertEqual([x["url"] for x in links], ["https://stream.example.org/live.m3u8"])

    def test_hls_quality_parses_resolution_and_bandwidth(self):
        manifest = (
            b"#EXTM3U\n"
            b"#EXT-X-STREAM-INF:BANDWIDTH=1200000,RESOLUTION=854x480\n"
            b"low.m3u8\n"
            b"#EXT-X-STREAM-INF:BANDWIDTH=5200000,RESOLUTION=1920x1080\n"
            b"hd.m3u8\n"
        )
        url, label, height, kbps = _hls_quality(manifest, "https://example.org/master.m3u8")
        self.assertEqual(url, "https://example.org/hd.m3u8")
        self.assertEqual(height, 1080)
        self.assertEqual(kbps, 5200)
        self.assertIn("1080p", label)
        self.assertIn("5200 kbps", label)


    def test_shortener_or_unfamiliar_domain_is_not_rejected_by_name(self):
        class FakeResponse:
            status = 200
            headers = {"Content-Type": "video/mp2t"}
            def geturl(self):
                return "https://cdn.example/live.ts"
            def close(self):
                pass

        from unittest import mock
        with mock.patch("resources.lib.quality_checker._request", return_value=FakeResponse()) as request:
            result = check_stream("https://bit.ly/example", timeout=1)
        self.assertTrue(result["ok"])
        self.assertEqual(result["availability"], "direct_stream")
        request.assert_called_once()

    def test_quality_score_and_ranking_order_best_first(self):
        hd_fast = compute_quality_score(
            {"height": 1080, "bitrate_kbps": 5000, "latency_ms": 200, "is_hls": True},
            channel_reliability=0.9,
        )
        sd_slow = compute_quality_score(
            {"height": 480, "bitrate_kbps": 900, "latency_ms": 2500, "is_hls": True},
            channel_reliability=0.3,
        )
        self.assertGreater(hd_fast, sd_slow)

        ranked = rank_entries([
            {"title": "SD", "score": sd_slow, "bitrate_kbps": 900, "latency_ms": 2500},
            {"title": "HD", "score": hd_fast, "bitrate_kbps": 5000, "latency_ms": 200},
        ])
        self.assertEqual([e["title"] for e in ranked], ["HD", "SD"])
        self.assertEqual([e["rank"] for e in ranked], [1, 2])

    def test_m3u_writer_formats_rank_and_group_title(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "ranked.m3u")
            write_m3u(path, [{
                "rank": 1,
                "title": "Canal HD",
                "quality": "1080p · 5200 kbps · 180 ms",
                "group": "MatchFinder",
                "url": "https://example.org/hd.m3u8",
            }])
            with open(path, encoding="utf-8") as stream:
                content = stream.read()
            self.assertIn(
                '#EXTINF:-1 group-title="MatchFinder",#1 Canal HD [1080p · 5200 kbps · 180 ms]',
                content,
            )

    def test_builtin_and_custom_keyword_sets(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = ChannelRepository(os.path.join(directory, "channels.sqlite"))
            sets = repo.list_keyword_sets()
            names = [s["name"] for s in sets]
            self.assertEqual(names, [name for name, _ in BUILTIN_KEYWORD_SETS])

            barca = next(s for s in sets if s["name"] == "BARÇA")
            self.assertIn("Blaugrana stream", barca["keywords"])
            self.assertIn("Culé live", barca["keywords"])

            # Toggle off a built-in set and verify active_keywords excludes it
            repo.set_keyword_set_enabled("Portugués", False)
            active = repo.active_keywords()
            self.assertNotIn("futebol ao vivo", active)
            self.assertIn("fútbol en vivo", active)

            # Create and reuse a named custom set
            custom = repo.save_keyword_set("Mis partidos", ["liga mx", "copa america", "LIGA MX"])
            self.assertEqual(custom["keywords"], ["liga mx", "copa america"])
            self.assertIn("liga mx", repo.active_keywords())

            # Built-in sets cannot be deleted, custom sets can
            with self.assertRaises(ValueError):
                repo.delete_keyword_set("Español")
            self.assertTrue(repo.delete_keyword_set("Mis partidos"))
            self.assertNotIn("liga mx", repo.active_keywords())

    def test_rediscovered_channel_updates_without_duplicating(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = ChannelRepository(os.path.join(directory, "channels.sqlite"))
            first = repo.add_channel("@MiCanalHD", "Nombre antiguo", "manual", subscribers=5200)
            added = _register_new_candidates(
                repo,
                [{"identifier": "micanalhd", "display_name": "Nombre nuevo", "subscribers": 12000}],
                "auto_search",
            )
            self.assertEqual(added, [])
            channels = repo.list_channels()
            self.assertEqual(len(channels), 1)
            self.assertEqual(channels[0]["id"], first["id"])
            self.assertEqual(channels[0]["display_name"], "Nombre nuevo")
            self.assertEqual(channels[0]["subscribers"], 12000)
            self.assertEqual(channels[0]["status"], "active")

    def test_parses_spanish_national_channels_and_writes_first_in_m3u(self):
        payload = {
            "countries": [{
                "name": "Spain",
                "ambits": [
                    {
                        "name": "Andalucía",
                        "channels": [{
                            "name": "Canal Sur",
                            "options": [{"format": "m3u8", "url": "https://example.org/sur.m3u8"}],
                        }],
                    },
                    {
                        "name": "Generalistas",
                        "channels": [
                            {
                                "name": "La 1",
                                "epg_id": "La1.TV",
                                "logo": "https://example.org/la1.png",
                                "options": [
                                    {"format": "m3u8", "url": "https://example.org/la1_403.m3u8"},
                                    {"format": "m3u8", "url": "https://example.org/la1_ok.m3u8"},
                                ],
                            },
                            {
                                "name": "Solo YouTube",
                                "options": [{"format": "youtube", "url": "https://youtube.com/live"}],
                            },
                        ],
                    },
                    {
                        "name": "Deportivos",
                        "channels": [{
                            "name": "Teledeporte",
                            "epg_id": "TDP.TV",
                            "logo": "https://example.org/tdp.png",
                            "options": [{"format": "m3u8", "url": "https://example.org/tdp.m3u8"}],
                        }],
                    },
                ],
            }]
        }
        national = parse_spanish_national_channels(
            payload,
            probe_fn=lambda url: "403" not in url,
        )
        self.assertEqual([c["title"] for c in national], ["La 1", "Teledeporte"])
        self.assertEqual(national[0]["url"], "https://example.org/la1_ok.m3u8")
        self.assertEqual(national[0]["group"], "TDT - Nacional")

        radio_payload = {
            "countries": [{
                "name": "Spain",
                "ambits": [{
                    "name": "Populares",
                    "channels": [
                        {
                            "name": "Cadena SER",
                            "logo": "https://example.org/ser.png",
                            "options": [
                                {"format": "aac", "url": "https://example.org/ser_403.aac"},
                                {"format": "mp3", "url": "https://example.org/ser_ok.mp3"},
                            ],
                        },
                        {
                            "name": "Radio Caída",
                            "options": [{"format": "aac", "url": "https://example.org/dead_403.aac"}],
                        },
                    ],
                }],
            }]
        }
        radios = parse_spanish_radio_channels(
            radio_payload,
            probe_fn=lambda url: "403" not in url,
        )
        self.assertEqual([r["title"] for r in radios], ["Cadena SER"])
        self.assertEqual(radios[0]["url"], "https://example.org/ser_ok.mp3")
        self.assertEqual(radios[0]["group"], "RADIOS")

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "combined.m3u")
            telegram = [{
                "rank": 1,
                "title": "Partido HD",
                "quality": "1080p",
                "group": "FUTBOL",
                "url": "https://example.org/match.m3u8",
            }]
            write_m3u(path, national + radios + telegram)
            with open(path, encoding="utf-8") as stream:
                content = stream.read()
            self.assertLess(content.index("La 1"), content.index("Cadena SER"))
            self.assertLess(content.index("Cadena SER"), content.index("#1 Partido HD"))
            self.assertIn('tvg-id="La1.TV" tvg-logo="https://example.org/la1.png" group-title="TDT - Nacional",La 1', content)
            self.assertIn('group-title="RADIOS",Cadena SER', content)
            self.assertIn('group-title="FUTBOL",#1 Partido HD [1080p]', content)


if __name__ == "__main__":
    unittest.main()
