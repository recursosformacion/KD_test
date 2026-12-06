import unittest

from resources.lib.source_inventory import list_candidate_sources


class SourceInventoryTests(unittest.TestCase):
    def test_candidates_are_neutral_and_not_authorization_classified(self):
        rows = list_candidate_sources()
        self.assertEqual(
            {row["name"] for row in rows},
            {"HUPU.US", "Streamed", "reddi.soccerstreams.net", "Sparkle", "Rising Tides"},
        )
        for row in rows:
            self.assertEqual(row["availability_status"], "unverified")
            self.assertEqual(row["priority"], "normal")
            self.assertNotIn("authorization_status", row)
            self.assertNotIn("legal_status", row)

    def test_domains_and_addons_are_not_mixed(self):
        rows = {row["name"]: row for row in list_candidate_sources()}
        self.assertEqual(rows["HUPU.US"]["entity_type"], "domain")
        self.assertEqual(rows["reddi.soccerstreams.net"]["entity_type"], "domain")
        self.assertEqual(rows["Sparkle"]["entity_type"], "addon")
        self.assertEqual(rows["Rising Tides"]["entity_type"], "addon")


if __name__ == "__main__":
    unittest.main()
