import unittest
from urllib.parse import parse_qs, urlsplit

from resources.lib.easyproxy import EasyProxyError, build_extractor_url


class EasyProxyUrlTests(unittest.TestCase):
    def test_builds_documented_extractor_request(self):
        value = build_extractor_url(
            "http://192.168.1.100:7860/",
            "https://example.org/watch?id=123",
            "secret",
        )
        parsed = urlsplit(value)
        self.assertEqual(parsed.netloc, "192.168.1.100:7860")
        self.assertEqual(parsed.path, "/extractor/video")
        query = parse_qs(parsed.query)
        self.assertEqual(query["url"], ["https://example.org/watch?id=123"])
        self.assertEqual(query["redirect_stream"], ["true"])
        self.assertEqual(query["api_password"], ["secret"])

    def test_rejects_non_http_source(self):
        with self.assertRaises(EasyProxyError):
            build_extractor_url("http://127.0.0.1:7860", "file:///etc/passwd")

    def test_rejects_private_source_target(self):
        with self.assertRaises(EasyProxyError):
            build_extractor_url("http://127.0.0.1:7860", "http://127.0.0.1/private.m3u8")

    def test_rejects_credentials_in_proxy_url(self):
        with self.assertRaises(EasyProxyError):
            build_extractor_url("http://user:pass@127.0.0.1:7860", "https://example.org/watch")


if __name__ == "__main__":
    unittest.main()
