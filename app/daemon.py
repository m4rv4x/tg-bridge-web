"""Forward daemon : écoute les messages et applique les règles."""

import asyncio
import logging
import re
from datetime import datetime

from telethon import events
from telethon.errors import FloodWaitError

from .database import async_session, get_enabled_rules
from .models import ForwardLog

log = logging.getLogger(__name__)
_TELEGRAM_CAPTION_LIMIT = 1024


def _matches(rule, text: str) -> bool:
    """Applique les filtres d'une règle sur un texte."""
    if not text:
        return False
    lowered = text.lower()

    if rule.all_keywords and not all(kw.lower() in lowered for kw in rule.all_keywords):
        return False
    if rule.any_keywords and not any(kw.lower() in lowered for kw in rule.any_keywords):
        return False
    if any(exc.lower() in lowered for exc in rule.exclude_keywords):
        return False
    if rule.min_length and len(text) < rule.min_length:
        return False
    if rule.max_length and len(text) > rule.max_length:
        return False
    if rule.regex:
        try:
            if not re.search(rule.regex, text, re.IGNORECASE):
                return False
        except re.error:
            return False
    return True


class Daemon:
    """Gère le forwarding en temps réel."""

    def __init__(self, client):
        self.client = client
        self.handlers: list = []
        self._lock = asyncio.Lock()

    async def start(self):
        await self._attach_handlers()
        log.info("Daemon started.")

    async def reload(self):
        async with self._lock:
            await self._detach_handlers()
            await self._attach_handlers()
        log.info("Daemon reloaded.")

    async def stop(self):
        async with self._lock:
            await self._detach_handlers()
        log.info("Daemon stopped.")

    async def _attach_handlers(self):
        async with async_session() as db:
            rules = await get_enabled_rules(db)

        for rule in rules:
            handler = self._make_handler(rule)
            self.client.add_event_handler(handler, events.NewMessage(chats=rule.source_id))
            self.handlers.append(handler)
            log.info("Handler attached: %s (%s → %s)", rule.name, rule.source_id, rule.dest_id)

    async def _detach_handlers(self):
        for handler in self.handlers:
            try:
                self.client.remove_event_handler(handler)
            except Exception:
                pass
        self.handlers.clear()

    def _make_handler(self, rule):
        async def handler(event):
            await self._handle_event(rule, event)
        return handler

    async def _handle_event(self, rule, event):
        message = event.message
        text = message.text or ""
        media = getattr(message, "media", None)

        # Média sans texte : on forward toujours
        # Texte : on filtre
        if text and not _matches(rule, text):
            await self._log(rule, text, "filtered")
            return

        if not text and not media:
            return

        await self._forward(rule, message, text, media)

    async def _forward(self, rule, message, text: str, media):
        body = f"{rule.header}\n\n{text}".strip() if rule.header else text

        try:
            if media is not None:
                caption = body[:_TELEGRAM_CAPTION_LIMIT] if body else None
                await self.client.send_file(rule.dest_id, media, caption=caption)
            elif body:
                await self.client.send_message(rule.dest_id, body)
            else:
                return
        except FloodWaitError as exc:
            wait = min(exc.seconds, 60)
            log.warning("FloodWait %ss for rule '%s'", wait, rule.name)
            await asyncio.sleep(wait)
            try:
                if media is not None:
                    caption = body[:_TELEGRAM_CAPTION_LIMIT] if body else None
                    await self.client.send_file(rule.dest_id, media, caption=caption)
                elif body:
                    await self.client.send_message(rule.dest_id, body)
            except Exception as exc2:
                log.error("Forward retry failed: %s", exc2)
                await self._log(rule, text, "error")
                return
        except Exception as exc:
            log.error("Forward failed: %s", exc)
            await self._log(rule, text, "error")
            return

        await self._log(rule, text, "ok")

    async def _log(self, rule, text: str, status: str):
        try:
            async with async_session() as db:
                db.add(ForwardLog(
                    rule_name=rule.name,
                    source_id=rule.source_id,
                    dest_id=rule.dest_id,
                    preview=(text[:80] + "…") if len(text) > 80 else text,
                    status=status,
                ))
                await db.commit()
        except Exception as exc:
            log.debug("DB log failed: %s", exc)
