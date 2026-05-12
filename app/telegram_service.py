"""Gestion du client Telethon : auth, QR code, dialogs."""

import asyncio
import base64
import contextlib
import io
import logging
from pathlib import Path

import qrcode
from telethon import TelegramClient

from .config import settings

log = logging.getLogger(__name__)


class TelegramService:
    """Singleton gérant le client Telethon."""

    def __init__(self):
        self.client: TelegramClient | None = None
        self._qr_login = None
        self._qr_at = 0.0
        self._lock = asyncio.Lock()
        self._qr_task = None
        self.on_authorized = None  # callback async appelé quand le QR est scanné

    def _session_file(self) -> str:
        Path(settings.session_path).mkdir(parents=True, exist_ok=True)
        return str(Path(settings.session_path) / settings.session_name)

    async def ensure_client(self) -> TelegramClient:
        async with self._lock:
            if self.client is None:
                self.client = TelegramClient(
                    self._session_file(),
                    settings.telegram_api_id,
                    settings.telegram_api_hash,
                )
                await self.client.connect()
                log.info("Telegram client created.")
            return self.client

    async def is_authorized(self) -> bool:
        client = await self.ensure_client()
        return await client.is_user_authorized()

    async def get_qr(self) -> str | None:
        """Retourne une data URL PNG base64 du QR code, ou None si déjà auth."""
        client = await self.ensure_client()
        if await client.is_user_authorized():
            if self._qr_task and not self._qr_task.done():
                self._qr_task.cancel()
            return None

        now = asyncio.get_event_loop().time()

        # Régénère le QR si premier appel ou si > 45 s écoulées (expire à ~60 s)
        if self._qr_login is None or (now - self._qr_at) > 45:
            # Annule l'ancienne attente
            if self._qr_task and not self._qr_task.done():
                self._qr_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await self._qr_task

            try:
                self._qr_login = await client.qr_login()
            except Exception as exc:
                log.error("qr_login failed: %s", exc)
                await self.disconnect()
                self.client = None
                return None

            self._qr_at = now
            self._qr_task = asyncio.create_task(self._wait_for_qr())

        url = self._qr_login.url
        img = qrcode.make(url)
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        b64 = base64.b64encode(buffer.getvalue()).decode()
        return f"data:image/png;base64,{b64}"

    async def _wait_for_qr(self):
        """Attend que le QR soit scanné (tâche de fond)."""
        try:
            await self._qr_login.wait()
            log.info("QR login successful!")
        except asyncio.TimeoutError:
            log.info("QR code expired, will regenerate on next poll")
            self._qr_login = None
        except asyncio.CancelledError:
            log.debug("QR wait cancelled (new QR generated)")
            raise
        except Exception as exc:
            log.error("QR wait error: %s", exc)
            self._qr_login = None
        else:
            # Succès → notifier le monde
            if self.on_authorized:
                try:
                    await self.on_authorized()
                except Exception as exc:
                    log.error("on_authorized callback failed: %s", exc)

    async def get_dialogs(self) -> list[dict]:
        client = await self.ensure_client()
        if not await client.is_user_authorized():
            return []
        dialogs = []
        async for dialog in client.iter_dialogs():
            kind = "channel" if dialog.is_channel else "group" if dialog.is_group else "user"
            dialogs.append({
                "id": dialog.id,
                "name": dialog.name or "Sans nom",
                "type": kind,
            })
        dialogs.sort(key=lambda x: x["name"].lower())
        return dialogs

    async def send_message(self, chat_id: int, text: str) -> bool:
        client = await self.ensure_client()
        if not await client.is_user_authorized():
            return False
        try:
            await client.send_message(chat_id, text)
            return True
        except Exception as exc:
            log.error("Send failed: %s", exc)
            return False

    async def disconnect(self):
        if self.client:
            await self.client.disconnect()
            self.client = None


tg_service = TelegramService()
