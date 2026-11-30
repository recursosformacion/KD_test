import unittest
from resources.lib.link_extractor import extract_links


class LinkExtractorTests(unittest.TestCase):
    def test_extracts_and_deduplicates_urls(self):
        messages = [{
            "text": "Fuente https://example.org/live.m3u8 y https://example.org/live.m3u8",
            "buttons": ["https://example.net/watch"],
            "source": "canal"
        }]
        result = extract_links(messages)
        self.assertEqual(
            [x["url"] for x in result],
            ["https://example.org/live.m3u8", "https://example.net/watch"]
        )

    def test_ignores_non_http_schemes(self):
        result = extract_links([{
            "text": "acestream://abc123 https://example.org/a",
            "buttons": [],
            "source": "canal"
        }])
        self.assertEqual([x["url"] for x in result], ["https://example.org/a"])


if __name__ == "__main__":
    unittest.main()
