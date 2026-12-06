# -*- coding: utf-8 -*-
import unittest

from resources.lib.channel_discovery_service import (
    build_discovery_result_labels,
    deduplicate_keywords,
    save_selected_discovery_channels,
)


class FakeRepository:
    def __init__(self):
        self.saved = []

    def add_channel(self, *args, **kwargs):
        self.saved.append((args, kwargs))


class ChannelDiscoveryServiceTests(unittest.TestCase):
    def test_keywords_are_deduplicated_case_insensitively_and_keep_order(self):
        self.assertEqual(
            deduplicate_keywords(["Deportes", "deportes", "  Noticias ", "", "NOTICIAS"]),
            ["Deportes", "Noticias"],
        )

    def test_empty_keywords(self):
        self.assertEqual(deduplicate_keywords(None), [])

    def test_labels_mark_existing_channels(self):
        results = [
            {"display_name": "Canal Uno", "identifier": "@uno", "subscribers": 1234},
            {"display_name": "Canal Dos", "identifier": "@dos", "subscribers": 55},
        ]
        self.assertEqual(
            build_discovery_result_labels(results, {"@uno"}),
            [
                "Canal Uno (@uno) — 1234 suscr. [ya guardado]",
                "Canal Dos (@dos) — 55 suscr.",
            ],
        )

    def test_labels_normalize_identifiers_with_or_without_at_prefix(self):
        results = [
            {"display_name": "Canal Uno", "identifier": "@uno", "subscribers": 1},
            {"display_name": "Canal Dos", "identifier": "dos", "subscribers": 2},
        ]
        self.assertEqual(
            build_discovery_result_labels(results),
            ["Canal Uno (@uno) — 1 suscr.", "Canal Dos (@dos) — 2 suscr."],
        )

    def test_saves_only_selected_results(self):
        repo = FakeRepository()
        results = [
            {"display_name": "Uno", "identifier": "@uno", "subscribers": 10},
            {"display_name": "Dos", "identifier": "@dos", "subscribers": 20},
            {"display_name": "Tres", "identifier": "@tres", "subscribers": 30},
        ]
        count = save_selected_discovery_channels(repo, results, [0, 2])
        self.assertEqual(count, 2)
        self.assertEqual(
            [row[0] for row in repo.saved],
            [("@uno", "Uno", "search"), ("@tres", "Tres", "search")],
        )
        self.assertEqual(repo.saved[0][1], {"subscribers": 10})


if __name__ == "__main__":
    unittest.main()
