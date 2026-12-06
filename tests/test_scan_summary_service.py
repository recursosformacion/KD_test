# -*- coding: utf-8 -*-
import unittest

from resources.lib.scan_summary_service import build_scan_summary


class ScanSummaryServiceTests(unittest.TestCase):
    def test_builds_category_counts_and_optional_details(self):
        message, level = build_scan_summary({
            "national": ["a", "b"],
            "radios": ["r"],
            "futbol": ["f", "g", "h"],
            "futbol_checked_this_scan": 0,
            "otras": [],
            "removed_dead": ["x"],
            "removed_stale": ["y"],
            "sources_scanned": 12,
            "links_found": 8,
            "rejection_counts": {"html": 3, "page": 2},
            "failures": [],
        })
        self.assertEqual(level, "info")
        self.assertEqual(
            message,
            "M3U lista: 2 en TDT + 1 en RADIOS + 3 emisiones reproducibles en FÚTBOL (0 comprobadas en esta pasada). "
            "(2 eliminados, 12 fuentes / 8 enlaces examinados, "
            "5 enlaces descartados por ser páginas web/HTML, no emisiones)",
        )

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
        self.assertEqual(message, "M3U lista: 1 en TDT.")
        self.assertEqual(level, "info")


if __name__ == "__main__":
    unittest.main()
