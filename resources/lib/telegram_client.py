# -*- coding: utf-8 -*-
"""Telegram reader and channel discovery based on Telethon's user-client API.

The release ZIP vendors Telethon and its pure-Python dependencies. The first
login is interactive and stores a local session in the add-on profile.
"""
from datetime import datetime, timedelta, timezone
import os
import sys

# Kodi 21 on Windows embeds Python 3.8 whose C extension `_asyncio.pyd` crashes
# (0xc0000005) across Kodi's Python sub-interpreters. Blocking `_asyncio` before
# importing `asyncio` forces Python's safe pure-Python Future/Task classes.
sys.modules["_asyncio"] = None
import asyncio

# The release ZIP vendors Telethon and its pure-Python dependencies here.
# This keeps Kodi independent from the machine-wide Python installation.
_VENDOR_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
if os.path.isdir(_VENDOR_DIR) and _VENDOR_DIR not in sys.path:
    sys.path.insert(0, _VENDOR_DIR)

from resources.lib.utils import log


class TelegramError(Exception):
    pass


def _create_event_loop():
    """Create an asyncio loop usable from Kodi's add-on thread.

    Kodi runs add-ons in a secondary thread / sub-interpreter. On Windows the
    default ProactorEventLoop calls signal.set_wakeup_fd(), which raises
    "set_wakeup_fd only works in main thread". SelectorEventLoop does not
    touch signals, so it works both on Windows and on Linux (Raspberry Pi).
    """
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    loop = asyncio.SelectorEventLoop()
    asyncio.set_event_loop(loop)
    return loop


class TelegramSource:
    def __init__(self, config, gui=None, interactive=True):
        self.config = config
        self.gui = gui
        self.interactive = interactive and gui is not None
        self.client = None
        self.loop = None
        self.failures = []

    def _ensure_dependency(self):
        # The loop must exist before telethon.sync is used: its synchronous
        # wrappers run every call on the current thread's event loop.
        if self.loop is None:
            self.loop = _create_event_loop()
        try:
            from telethon.sync import TelegramClient
            from telethon.errors import SessionPasswordNeededError
            return TelegramClient, SessionPasswordNeededError
        except ImportError:
            raise TelegramError(
                "Falta Telethon en el Python de Kodi. Consulta docs/INSTALL.md."
            )

    def _login(self):
        if self.client is not None:
            return
        TelegramClient, PasswordNeeded = self._ensure_dependency()
        self.client = TelegramClient(
            self.config["session_path"],
            self.config["api_id"],
            self.config["api_hash"],
            loop=self.loop,
        )

        if not self.interactive:
            try:
                self.client.connect()
                if not self.client.is_user_authorized():
                    raise TelegramError(
                        "Sesión de Telegram no iniciada. Abre el addon una vez para iniciar sesión."
                    )
                return
            except TelegramError:
                raise
            except Exception as exc:
                raise TelegramError("No se pudo conectar con Telegram: {}".format(exc))

        def request_code():
            value = self.gui.Dialog().input("Código de Telegram")
            if not value:
                raise TelegramError("Inicio de sesión cancelado.")
            return value.strip()

        def request_password():
            value = self.gui.Dialog().input(
                "Contraseña de verificación en dos pasos",
                type=self.gui.INPUT_ALPHANUM,
                option=self.gui.ALPHANUM_HIDE_INPUT,
            )
            if not value:
                raise TelegramError("Se necesita la contraseña de Telegram.")
            return value

        try:
            self.client.start(
                phone=self.config["phone"],
                code_callback=request_code,
                password=request_password,
            )
        except PasswordNeeded:
            raise TelegramError("Telegram requiere completar la verificación en dos pasos.")
        except TelegramError:
            raise
        except Exception as exc:
            raise TelegramError("No se pudo iniciar sesión en Telegram: {}".format(exc))

    def search_channels(self, keywords, limit_per_keyword=20, min_subscribers=0):
        """Search public Telegram broadcast channels matching keywords.

        Filters out channels below min_subscribers, deduplicates by username,
        and sorts by subscriber count descending.
        """
        self._login()
        from telethon.tl.functions.contacts import SearchRequest
        from telethon.tl.types import Channel

        min_subs = max(0, int(min_subscribers or 0))
        found = {}
        for raw_keyword in (keywords or []):
            keyword = str(raw_keyword or "").strip()
            if not keyword:
                continue
            try:
                response = self.client(SearchRequest(q=keyword, limit=limit_per_keyword))
                for chat in getattr(response, "chats", []) or []:
                    if not isinstance(chat, Channel):
                        continue
                    if not getattr(chat, "broadcast", False):
                        continue
                    username = (getattr(chat, "username", None) or "").strip()
                    if not username:
                        continue
                    subscribers = int(getattr(chat, "participants_count", 0) or 0)
                    if subscribers < min_subs:
                        continue
                    key = username.casefold()
                    existing = found.get(key)
                    if existing is None or subscribers > existing["subscribers"]:
                        found[key] = {
                            "identifier": key,
                            "display_name": (getattr(chat, "title", None) or username).strip(),
                            "subscribers": subscribers,
                        }
            except Exception as exc:
                log("Error buscando canales para '{}': {}".format(keyword, exc))

        return sorted(
            found.values(),
            key=lambda item: (-item["subscribers"], item["identifier"]),
        )

    @staticmethod
    def _button_and_entity_urls(message):
        urls = []
        try:
            for row in (message.buttons or []):
                for button in row:
                    url = getattr(button, "url", None)
                    if url:
                        urls.append(url)
        except Exception:
            pass
        try:
            for entity in (message.entities or []):
                url = getattr(entity, "url", None)
                if url:
                    urls.append(url)
        except Exception:
            pass
        return urls

    def read_recent_messages(self, channels=None):
        self._login()
        cutoff = datetime.now(timezone.utc) - timedelta(
            hours=self.config["lookback_hours"]
        )
        target_channels = channels if channels is not None else self.config["channels"]
        found = []
        self.failures = []
        for channel in target_channels:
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
                        "buttons": self._button_and_entity_urls(message),
                        "source": str(channel),
                        "date": message_date.isoformat(),
                    })
            except Exception as exc:
                self.failures.append({"channel": str(channel), "error": str(exc)})
                log("No se pudo leer {}: {}".format(channel, exc))
        return found

    def close(self):
        if self.client:
            try:
                self.client.disconnect()
            except Exception:
                pass
            self.client = None
        if self.loop is not None:
            try:
                pending = [t for t in asyncio.all_tasks(self.loop) if not t.done()]
                for task in pending:
                    task.cancel()
                if pending:
                    self.loop.run_until_complete(
                        asyncio.gather(*pending, return_exceptions=True))
                self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            except Exception:
                pass
            finally:
                self.loop.close()
                asyncio.set_event_loop(None)
                self.loop = None
