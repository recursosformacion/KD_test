# -*- coding: utf-8 -*-
"""Telegram message reading and extraction of links attached to messages."""
from datetime import datetime, timedelta, timezone

from resources.lib.utils import log


class TelegramMessageReader:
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

        from resources.lib.telegram_cooldown import record_flood_wait, remaining_seconds

        cooldown = remaining_seconds(self.config["session_path"])
        if cooldown:
            log("Telegram en espera global: quedan {}s; se omite la lectura de mensajes enlazados.".format(cooldown))
            return []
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
                record_flood_wait(self.config["session_path"], exc.seconds)
                log("Límite global de Telegram leyendo mensaje enlazado ({}s); se guarda el cooldown.".format(exc.seconds))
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
        from resources.lib.telegram_cooldown import record_flood_wait, remaining_seconds

        cooldown = remaining_seconds(self.config["session_path"])
        if cooldown:
            channel = str(target_channels[0]) if target_channels else "Telegram"
            self.failures.append({
                "channel": channel,
                "error": "FloodWait activo; reintento en {}s".format(cooldown),
                "permanent": False,
            })
            log("Telegram mantiene un cooldown global de {}s; se omite el escaneo.".format(cooldown))
            return found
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
                record_flood_wait(self.config["session_path"], exc.seconds)
                self.failures.append({"channel": str(channel), "error": "FloodWait {}s".format(exc.seconds), "permanent": False})
                log("Límite global de velocidad de Telegram leyendo {}: {}s; cooldown persistido.".format(channel, exc.seconds))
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
