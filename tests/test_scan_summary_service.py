# -*- coding: utf-8 -*-
import unittest

from resources.lib.scan_summary_service import build_scan_summary


class ScanSummaryServiceTests(unittest.TestCase):
    def test_separates_catalogued_football_from_current_scan_checks(self):
        message, level = build_scan_summary({
            "national": ["a", "b"],
            "radios": ["r"],
            "futbol": ["f", "g", "h"],
            "futbol_checked_this_scan": 0,
            "futbol_unplayable_count": 154,
            "otras": [],
            "removed_dead": ["x"],
            "removed_stale": ["y"],
            "sources_scanned": 12,
            "links_found": 8,
            "rejection_counts": {"html": 3, "page": 2},
            "failures": [],
        })
        self.assertEqual(level, "info")
        self.assertIn("2 canales TV", message)
        self.assertIn("1 emisoras de radio", message)
        self.assertIn("3 emisiones reproducibles guardadas en el catálogo", message)
        self.assertIn("154 candidatas de Fútbol no reproducibles", message)
        self.assertNotIn("comprobadas en esta pasada", message)
        self.assertIn("Telegram: 12 canales y 8 enlaces examinados", message)
        self.assertIn("5 enlaces descartados", message)

    def test_reports_current_football_checks_separately(self):
        message, level = build_scan_summary({
            "futbol": ["f"],
            "futbol_checked_this_scan": 2,
            "futbol_unplayable_count": 0,
        })
        self.assertEqual(level, "info")
        self.assertIn("1 emisiones reproducibles guardadas en el catálogo", message)
        self.assertIn("2 enlaces de Fútbol comprobados en esta pasada", message)

    def test_empty_result_reports_failed_channels_without_deactivating_them(self):
        message, level = build_scan_summary({
            "failures": ["one", "two"],
            "national": [],
            "radios": [],
            "futbol": [],
            "otras": [],
        })
        self.assertEqual(level, "warning")
        self.assertEqual(
            message,
            "No se pudo leer 2 canal(es); no se han marcado como inactivos.",
        )

    def test_empty_result_without_failures_reports_no_streams(self):
        self.assertEqual(
            build_scan_summary({"failures": []}),
            ("No se ha encontrado ningún enlace HTTP/HLS accesible.", "info"),
        )

    def test_zero_scan_count_does_not_show_empty_source_counters(self):
        message, level = build_scan_summary({
            "national": ["a"],
            "sources_scanned": 0,
            "links_found": 0,
        })
        self.assertEqual(message, "1 canales TV.")
        self.assertEqual(level, "info")


if __name__ == "__main__":
    unittest.main()
