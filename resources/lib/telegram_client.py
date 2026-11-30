# -*- coding: utf-8 -*-
"""Telegram reader based on Telethon's documented user-client API.

Telethon must be installed in the Python environment used by Kodi. The first
login is interactive and stores a local session in the add-on profile.
"""
from datetime import datetime, timedelta, timezone

from resources.lib.utils import log


class TelegramError(Exception):
    pass


class TelegramSource:
    def __init__(self, config, gui):
        self.config = config
        self.gui = gui
        self.client = None

    def _ensure_dependency(self):
        try:
            from telethon.sync import TelegramClient
            from telethon.errors import SessionPasswordNeededError
            return TelegramClient, SessionPasswordNeededError
        except ImportError:
            raise TelegramError(
                "Falta Telethon en el Python de Kodi. Consulta docs/INSTALL.md."
            )

    def _login(self):
        TelegramClient, PasswordNeeded = self._ensure_dependency()
        self.client = TelegramClient(
            self.config["session_path"],
            self.config["api_id"],
            self.config["api_hash"],
        )
        phone = self.config["phone"]

        def request_code():
            value = self.gui.Dialog().input("Código de Telegram")
            if not value:
                raise TelegramError("Inicio de sesión cancelado.")
            return value.strip()

        def request_password():
            value = self.gui.Dialog().input(
                "Contraseña de verificación en dos pasos",
                option=self.gui.INPUT_ALPHANUM,
            )
            if not value:
                raise TelegramError("Se necesita la contraseña de Telegram.")
            return value

        try:
            self.client.start(phone=phone, code_callback=request_code,
                              password=request_password)
        except PasswordNeeded:
            raise TelegramError("No se pudo completar la autenticación de Telegram.")
        except Exception as exc:
            raise TelegramError("No se pudo iniciar sesión en Telegram: {}".format(exc))

    def read_recent_messages(self):
        self._login()
        cutoff = datetime.now(timezone.utc) - timedelta(
            hours=self.config["lookback_hours"]
        )
        found = []
        for channel in self.config["channels"]:
            try:
                entity = self.client.get_entity(channel)
                for message in self.client.iter_messages(entity, limit=300):
                    if not message.date:
                        continue
                    message_date = message.date
                    if message_date.tzinfo is None:
                        message_date = message_date.replace(tzinfo=timezone.utc)
                    if message_date < cutoff:
                        break
                    found.append({
                        "text": message.message or "",
                        "buttons": self._button_urls(message),
                        "source": str(channel),
                        "date": message_date.isoformat(),
                    })
            except Exception as exc:
                log("No se pudo leer {}: {}".format(channel, exc))
        return found

    @staticmethod
    def _button_urls(message):
        urls = []
        try:
            for row in (message.buttons or []):
                for button in row:
                    url = getattr(button, "url", None)
                    if url:
                        urls.append(url)
        except Exception:
            pass
        return urls

    def close(self):
        if self.client:
            try:
                self.client.disconnect()
            except Exception:
                pass
            self.client = None
