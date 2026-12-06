from __future__ import annotations

import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

from . import i18n
from .commands import apply_commands
from .config import load_settings
from .db import Database
from .handlers import common, fallback, group, member, private
from .scheduler import AutoDrawScheduler

log = logging.getLogger(__name__)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("aiogram").setLevel(logging.WARNING)
    settings = load_settings()

    db = Database(settings.db_path)
    await db.connect()

    bot = Bot(token=settings.bot_token)
    dp = Dispatcher(storage=MemoryStorage())
    dp["db"] = db
    dp.include_router(common.router)
    dp.include_router(group.router)
    dp.include_router(member.router)
    dp.include_router(private.router)
    dp.include_router(fallback.router)

    @dp.errors()
    async def on_error(event: ErrorEvent) -> None:
        log.exception("Error while processing update %s", event.update.update_id)
        message = event.update.message
        if message is not None:
            try:
                await message.answer(i18n.t("error_generic"))
            except TelegramAPIError:
                pass

    @dp.startup()
    async def on_startup() -> None:
        await AutoDrawScheduler.start(db, bot)
        me = await bot.me()
        await apply_commands(bot)
        log.info("Bot @%s started", me.username)

    @dp.shutdown()
    async def on_shutdown() -> None:
        await AutoDrawScheduler.stop()
        await db.close()

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
