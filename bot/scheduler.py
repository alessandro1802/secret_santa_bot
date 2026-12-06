from __future__ import annotations

import asyncio
import logging

from aiogram import Bot

from .db import Database
from .service import run_draw

log = logging.getLogger(__name__)

POLL_INTERVAL = 30


class AutoDrawScheduler:
    _task: asyncio.Task | None = None

    @classmethod
    async def start(cls, db: Database, bot: Bot) -> None:
        if cls._task is None:
            cls._task = asyncio.create_task(cls._loop(db, bot))

    @classmethod
    async def stop(cls) -> None:
        task, cls._task = cls._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    @classmethod
    async def _loop(cls, db: Database, bot: Bot) -> None:
        while True:
            await asyncio.sleep(POLL_INTERVAL)
            try:
                for group in await db.get_due_groups():
                    log.info("Auto-draw for group %s", group["chat_id"])
                    await run_draw(db, bot, group["chat_id"])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Auto-draw tick failed")
