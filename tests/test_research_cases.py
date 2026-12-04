import unittest

from resources.lib.research.cases import CASES


class ResearchCaseFileTests(unittest.TestCase):
    def test_curated_cases_have_public_references_and_evidence_limits(self):
        self.assertGreaterEqual(len(CASES), 5)
        for case in CASES:
            with self.subTest(case=case["name"]):
                self.assertTrue(case["date"])
                self.assertTrue(case["status"])
                self.assertTrue(case["summary"])
                self.assertTrue(case["failure"])
                self.assertTrue(case["evidence"])
                self.assertTrue(case["reference"].startswith("https://"))

    def test_known_historical_services_are_included(self):
        names = {case["name"] for case in CASES}
        self.assertTrue({"DuckVision", "DazcFutbolios", "RBTV77", "IPTVStack", "RapidIPTV"}.issubset(names))


if __name__ == "__main__":
    unittest.main()
