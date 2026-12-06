# -*- coding: utf-8 -*-
import unittest

from resources.lib.scan_controller import execute_scan_dialog


class FakeProgress:
    def __init__(self, canceled=False):
        self.canceled = canceled
        self.created = []
        self.updates = []
        self.closed = False

    def create(self, heading, message):
        self.created.append((heading, message))

    def update(self, percent, message):
        self.updates.append((percent, message))

    def iscanceled(self):
        return self.canceled

    def close(self):
        self.closed = True


class FakeTelegramError(Exception):
    pass


class ScanControllerTests(unittest.TestCase):
    def setUp(self):
        self.config = {"api_id": "1", "api_hash": "hash", "phone": "+341234"}
        self.repo = object()
        self.progress = FakeProgress()
        self.messages = []
        self.logs = []
        self.settings_opened = []
        self.calls = []

    def notify(self, message, **kwargs):
        self.messages.append((message, kwargs))

    def logger(self, message, level):
        self.logs.append((message, level))

    def open_settings(self):
        self.settings_opened.append(True)

    def run_scan(self, summary=None, error=None, refresh=False):
        def scan_runner(config, repo, **kwargs):
            self.calls.append((config, repo, kwargs))
            kwargs["on_progress"](37, "Leyendo fuentes")
            if error:
                raise error
            return summary or {}

        return execute_scan_dialog(
            self.config,
            self.repo,
            scan_runner,
            lambda: self.progress,
            self.notify,
            self.open_settings,
            gui="fake-kodi-gui",
            warning_icon="warning",
            error_icon="error",
            logger=self.logger,
            error_level="ERROR",
            refresh_tdt_radios=refresh,
            telegram_error_type=FakeTelegramError,
        )

    def test_missing_telegram_configuration_opens_settings_without_progress(self):
        self.config["phone"] = ""
        result = execute_scan_dialog(
            self.config, self.repo, lambda *_args, **_kwargs: self.fail("must not scan"),
            lambda: self.progress, self.notify, self.open_settings,
            gui=None, warning_icon="warning", error_icon="error",
            logger=self.logger, error_level="ERROR",
            telegram_error_type=FakeTelegramError,
        )
        self.assertIsNone(result)
        self.assertEqual(self.settings_opened, [True])
        self.assertFalse(self.progress.created)
        self.assertEqual(self.messages[0][1], {"icon": "warning"})

    def test_repository_factory_is_not_called_when_configuration_is_missing(self):
        self.config["api_hash"] = ""
        created = []

        execute_scan_dialog(
            self.config, lambda: created.append(True),
            lambda *_args, **_kwargs: self.fail("must not scan"),
            lambda: self.progress, self.notify, self.open_settings,
            gui=None, warning_icon="warning", error_icon="error",
            logger=self.logger, error_level="ERROR",
            telegram_error_type=FakeTelegramError,
        )
        self.assertEqual(created, [])
        self.assertFalse(self.progress.created)

    def test_repository_factory_is_called_after_configuration_validation(self):
        created = []
        repository = object()

        def factory():
            created.append(True)
            return repository

        execute_scan_dialog(
            self.config, factory,
            lambda config, repo, **kwargs: {"national": ["one"]},
            lambda: self.progress, self.notify, self.open_settings,
            gui=None, warning_icon="warning", error_icon="error",
            logger=self.logger, error_level="ERROR",
            telegram_error_type=FakeTelegramError,
        )
        self.assertEqual(created, [True])
        self.assertEqual(self.messages[0][0], "M3U lista: 1 en TDT.")

    def test_scan_receives_progress_and_cancellation_callbacks(self):
        result = self.run_scan({"national": ["one"]})
        _, _, kwargs = self.calls[0]
        self.assertEqual(kwargs["gui"], "fake-kodi-gui")
        self.assertTrue(kwargs["interactive"])
        self.assertEqual(self.progress.updates, [(37, "Leyendo fuentes")])
        self.assertEqual(self.progress.created, [
            ("MatchFinder", "Revisando canales de Telegram y comprobando enlaces…")
        ])
        self.assertFalse(kwargs["is_canceled"]())
        self.assertEqual(result, {"national": ["one"]})
        self.assertTrue(self.progress.closed)
        self.assertEqual(self.messages[0][0], "M3U lista: 1 en TDT.")

    def test_refresh_uses_tdt_heading_and_flag(self):
        self.run_scan({"national": ["one"]}, refresh=True)
        self.assertEqual(
            self.progress.created,
            [("MatchFinder", "Actualizando TDT y Radios…")],
        )
        self.assertTrue(self.calls[0][2]["refresh_tdt_radios"])

    def test_canceled_scan_does_not_show_summary(self):
        result = self.run_scan({"canceled": True})
        self.assertEqual(result, {"canceled": True})
        self.assertEqual(self.messages, [])
        self.assertTrue(self.progress.closed)

    def test_no_channels_shows_existing_warning(self):
        result = self.run_scan({"no_channels": True})
        self.assertTrue(result["no_channels"])
        self.assertIn("Sin canales ni palabras clave activas.", self.messages[0][0])
        self.assertEqual(self.messages[0][1], {"icon": "warning"})
        self.assertTrue(self.progress.closed)

    def test_telegram_error_is_reported_and_dialog_closed(self):
        result = self.run_scan(error=FakeTelegramError("sesión caducada"))
        self.assertIsNone(result)
        self.assertEqual(self.logs, [("Telegram: sesión caducada", "ERROR")])
        self.assertEqual(self.messages, [("sesión caducada", {"icon": "error"})])
        self.assertTrue(self.progress.closed)

    def test_unexpected_error_is_reported_and_dialog_closed(self):
        result = self.run_scan(error=RuntimeError("db unavailable"))
        self.assertIsNone(result)
        self.assertEqual(self.logs, [
            ("Error durante la búsqueda: db unavailable", "ERROR")
        ])
        self.assertEqual(self.messages, [
            ("Error: db unavailable", {"icon": "error"})
        ])
        self.assertTrue(self.progress.closed)


if __name__ == "__main__":
    unittest.main()
