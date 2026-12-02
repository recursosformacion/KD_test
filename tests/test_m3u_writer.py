import os
import tempfile
import unittest
from resources.lib.m3u_writer import write_m3u


class M3UWriterTests(unittest.TestCase):
    def test_writes_futbol_group_title(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "out.m3u")
            write_m3u(path, [{
                "title": "Emisión verificada",
                "url": "https://example.org/live.m3u8",
                "group": "FUTBOL",
            }])
            with open(path, encoding="utf-8") as stream:
                content = stream.read()
            self.assertIn('group-title="FUTBOL"', content)

    def test_writes_valid_basic_m3u(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "out.m3u")
            write_m3u(path, [{
                "title": "Canal de prueba",
                "quality": "HLS",
                "url": "https://example.org/master.m3u8"
            }])
            with open(path, encoding="utf-8") as stream:
                content = stream.read()
            self.assertTrue(content.startswith("#EXTM3U\n"))
            self.assertIn("#EXTINF:-1,Canal de prueba [HLS]", content)
            self.assertIn("https://example.org/master.m3u8", content)


if __name__ == "__main__":
    unittest.main()
