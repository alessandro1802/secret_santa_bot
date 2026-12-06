from aiogram import Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command
from aiogram.types import Message

from .. import i18n
from ..db import Database

router = Router(name="member")


@router.message(Command("join"))
async def cmd_join(message: Message, db: Database) -> None:
    if message.chat.type not in (ChatType.SUPERGROUP, ChatType.GROUP):
        await message.answer(i18n.t("need_supergroup"))
        return
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    if group["status"] == "drawn":
        await message.answer(i18n.t("join_after_draw"))
        return
    user = message.from_user
    existing = await db.get_participant(message.chat.id, user.id)
    if existing is not None:
        await message.answer(i18n.t("already_joined"))
        return
    # A participant must be reachable in private chat (wish, draw card, talk).
    # Send the DM first; only add the user if Telegram accepts it.
    try:
        await message.bot.send_message(
            user.id, i18n.t("join_ok_private", group=message.chat.title, budget=group["budget"])
        )
    except TelegramForbiddenError:
        # me() is cached after the first call (done in on_startup): no extra API request.
        bot_username = (await message.bot.me()).username
        await message.answer(i18n.t("join_dm_locked", bot_link=f"https://t.me/{bot_username}"))
        return
    await db.add_participant(message.chat.id, user.id, user.full_name, user.username, wish_pending=message.chat.id)
    await message.answer(i18n.t("join_ok_group", name=user.first_name))


@router.message(Command("leave"))
async def cmd_leave(message: Message, db: Database) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    user = message.from_user
    participant = await db.get_participant(message.chat.id, user.id)
    if participant is None:
        await message.answer(i18n.t("not_participant"))
        return
    if group["status"] == "drawn":
        await message.answer(i18n.t("cannot_leave_drawn"))
        return
    if user.id == group["organizer_id"]:
        await message.answer(i18n.t("organizer_cannot_leave"))
        return
    await db.remove_participant(message.chat.id, user.id)
    await message.answer(i18n.t("left", group=group["name"]))
