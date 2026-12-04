import unittest

from resources.lib.research.findings import FINDINGS


class ResearchFindingsTests(unittest.TestCase):
    def test_analysis_has_cited_findings_and_a_conclusion(self):
        self.assertGreaterEqual(len(FINDINGS), 7)
        for title, body, source in FINDINGS:
            with self.subTest(title=title):
                self.assertTrue(title)
                self.assertTrue(body)
                self.assertTrue(source)
        self.assertIn("Conclusión probatoria", FINDINGS[-1][0])
        self.assertIn("No acreditan", FINDINGS[-1][1])


if __name__ == "__main__":
    unittest.main()
