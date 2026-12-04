# -*- coding: utf-8 -*-
"""Telegram reader, channel search and t.me reference resolution via Telethon."""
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
            connection_retries=2,
            request_retries=1,
            timeout=10,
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
        from telethon.errors import FloodWaitError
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
            except FloodWaitError as exc:
                log("Límite de velocidad de Telegram en búsqueda ({}s): deteniendo búsqueda.".format(exc.seconds))
                break
            except Exception as exc:
                log("Error buscando canales para '{}': {}".format(keyword, exc))

        return sorted(
            found.values(),
            key=lambda item: (-item["subscribers"], item["identifier"]),
        )

    def resolve_reference(self, username):
        """Resolve a public Telegram @username and classify the target entity.

        Returns a dict with 'ok', 'kind' ('channel', 'group', 'bot', 'user',
        'inaccessible', 'rate_limited') and metadata when accessible.
        """
        self._login()
        from telethon.errors import FloodWaitError
        from telethon.tl.types import Channel, Chat, User

        clean = str(username or "").lstrip("@").strip().casefold()
        if not clean:
            return {"ok": False, "kind": "inaccessible", "identifier": ""}
        try:
            entity = self.client.get_entity(clean)
        except FloodWaitError as exc:
            log("Límite de velocidad de Telegram al resolver {} ({}s).".format(clean, exc.seconds))
            return {"ok": False, "kind": "rate_limited", "identifier": clean, "wait_seconds": exc.seconds}
        except Exception as exc:
            return {"ok": False, "kind": "inaccessible", "identifier": clean, "error": str(exc)}

        if isinstance(entity, Channel):
            resolved_user = (getattr(entity, "username", None) or clean).strip().casefold()
            subscribers = int(getattr(entity, "participants_count", 0) or 0)
            title = (getattr(entity, "title", None) or resolved_user).strip()
            if getattr(entity, "broadcast", False):
                return {
                    "ok": True,
                    "kind": "channel",
                    "identifier": resolved_user,
                    "display_name": title,
                    "subscribers": subscribers,
                }
            return {
                "ok": True,
                "kind": "group",
                "identifier": resolved_user,
                "display_name": title,
                "subscribers": subscribers,
            }
        if isinstance(entity, Chat):
            return {
                "ok": True,
                "kind": "group",
                "identifier": clean,
                "display_name": (getattr(entity, "title", None) or clean).strip(),
                "subscribers": int(getattr(entity, "participants_count", 0) or 0),
            }
        if isinstance(entity, User):
            kind = "bot" if getattr(entity, "bot", False) else "user"
            return {"ok": False, "kind": kind, "identifier": clean}
        return {"ok": False, "kind": "other", "identifier": clean}

    @staticmethod
    def _button_and_entity_urls(message):
        urls = []
        seen = set()

        def _add(url):
            if url:
                u = str(url).strip()
                if u and u not in seen:
                    seen.add(u)
                    urls.append(u)

        try:
            for row in (getattr(message, "buttons", None) or []):
                for button in row:
                    _add(getattr(button, "url", None))
        except Exception:
            pass
        try:
            markup = getattr(message, "reply_markup", None)
            for row in (getattr(markup, "rows", None) or []):
                for button in (getattr(row, "buttons", None) or []):
                    _add(getattr(button, "url", None))
        except Exception:
            pass
        try:
            text = getattr(message, "message", None) or ""
            for entity in (getattr(message, "entities", None) or []):
                _add(getattr(entity, "url", None))
                # Also extract explicit offset/length for MessageEntityUrl if text exists.
                cls_name = entity.__class__.__name__
                if cls_name == "MessageEntityUrl" and text:
                    offset = getattr(entity, "offset", 0)
                    length = getattr(entity, "length", 0)
                    if length > 0:
                        _add(text[offset:offset + length])
        except Exception:
            pass
        try:
            media = getattr(message, "media", None)
            webpage = getattr(media, "webpage", None)
            _add(getattr(webpage, "url", None))
            _add(getattr(webpage, "display_url", None))
        except Exception:
            pass
        return urls

    def read_linked_messages(self, refs, max_links=30):
        """Read explicitly linked messages only when the logged-in account can access them.

        This never joins a group or accepts an invitation. Private t.me/c links work
        only if the current Telegram account already has access to that channel.
        """
        self._login()
        from telethon.errors import FloodWaitError

        targets = list(refs.get("message_links", []) or [])
        targets.extend(refs.get("private_message_links", []) or [])
        found = []
        seen = set()
        for ref in targets[:max(1, min(int(max_links or 30), 100))]:
            key = (ref.get("username") or ref.get("channel_id"), int(ref.get("message_id") or 0))
            if not key[0] or not key[1] or key in seen:
                continue
            seen.add(key)
            try:
                if ref.get("username"):
                    entity = self.client.get_entity(ref["username"])
                else:
                    # Telegram's private channel ID is already normalized to -100...
                    entity = self.client.get_entity(int(ref["channel_id"]))
                message = self.client.get_messages(entity, ids=key[1])
                if isinstance(message, (list, tuple)):
                    message = message[0] if message else None
                if message is None or not getattr(message, "message", None):
                    continue
                message_date = getattr(message, "date", None)
                if message_date and message_date.tzinfo is None:
                    message_date = message_date.replace(tzinfo=timezone.utc)
                found.append({
                    "text": message.message or "",
                    "buttons": self._button_and_entity_urls(message),
                    "source": str(ref.get("username") or ref.get("channel_id")),
                    "date": message_date.isoformat() if message_date else "",
                })
            except FloodWaitError as exc:
                log("Límite de Telegram leyendo mensaje enlazado ({}s).".format(exc.seconds))
                break
            except Exception as exc:
                log("Mensaje enlazado no accesible {}: {}".format(ref.get("url", ""), exc))
        return found

    def read_recent_messages(self, channels=None, limit_per_channel=300):
        self._login()
        from telethon.errors import FloodWaitError

        cutoff = datetime.now(timezone.utc) - timedelta(
            hours=self.config["lookback_hours"]
        )
        target_channels = channels if channels is not None else self.config["channels"]
        per_channel_limit = max(10, min(int(limit_per_channel or 300), 500))
        found = []
        self.failures = []
        for channel in target_channels:
            try:
                entity = self.client.get_entity(channel)
                for message in self.client.iter_messages(entity, limit=per_channel_limit):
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
            except FloodWaitError as exc:
                self.failures.append({"channel": str(channel), "error": "FloodWait {}s".format(exc.seconds), "permanent": False})
                log("Límite de velocidad de Telegram leyendo {}: {}s".format(channel, exc.seconds))
                break
            except Exception as exc:
                msg = str(exc)
                err_name = exc.__class__.__name__
                is_permanent = (
                    err_name in ("UsernameNotOccupiedError", "UsernameInvalidError")
                    or "No user has" in msg
                    or "Cannot find any entity corresponding to" in msg
                )
                self.failures.append({
                    "channel": str(channel),
                    "error": msg,
                    "permanent": is_permanent,
                })
                log("No se pudo leer {}: {}".format(channel, msg))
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
