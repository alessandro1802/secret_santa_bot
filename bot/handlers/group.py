from __future__ import annotations

import re

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from .. import i18n
from ..db import Database
from ..service import run_draw
from ..utils import parse_date

router = Router(name="group")

# Budget is display-only: "amount + currency" (e.g. "100 UAH", "25 $", "100 zł").
# Currency: 1-4 chars, must not start with a digit (covers $ € £ ₴, zł, UAH, USD).
BUDGET_RE = re.compile(r"^(\d+(?:[.,]\d{1,2})?)\s+([^\s\d]\S{0,3})$")


class NewGame(StatesGroup):
    budget = State()
    date = State()


class Reset(StatesGroup):
    confirm = State()


class Draw(StatesGroup):
    confirm = State()


def _is_group(message: Message) -> bool:
    return message.chat.type in (ChatType.SUPERGROUP, ChatType.GROUP)


def _organizer_ok(message: Message, group) -> bool:
    return message.from_user is not None and message.from_user.id == group["organizer_id"]


@router.message(_is_group, CommandStart())
async def cmd_start_group(message: Message) -> None:
    # /start is a private-chat command; in a group users usually mean /join.
    await message.answer(i18n.t("start_in_group"))


@router.message(Command("new"))
async def cmd_new(message: Message, db: Database, state: FSMContext) -> None:
    if not _is_group(message):
        await message.answer(i18n.t("need_supergroup"))
        return
    existing = await db.get_group(message.chat.id)
    if existing is not None:
        org = await db.get_participant(message.chat.id, existing["organizer_id"])
        name = org["name"] if org is not None else "?"
        await message.answer(i18n.t("group_exists", organizer=name))
        return
    await state.set_state(NewGame.budget)
    await message.answer(i18n.t("new_budget_ask"))


@router.message(NewGame.budget, F.text)
async def new_budget(message: Message, state: FSMContext) -> None:
    match = BUDGET_RE.match(message.text.strip())
    if match is None:
        await message.answer(i18n.t("budget_invalid"))
        return
    budget = f"{match.group(1)} {match.group(2)}"
    await state.update_data(budget=budget)
    await state.set_state(NewGame.date)
    await message.answer(i18n.t("new_date_ask"))


@router.message(NewGame.date, F.text)
async def new_date(message: Message, state: FSMContext, db: Database) -> None:
    start = parse_date(message.text)
    if start is None:
        await message.answer(i18n.t("date_invalid"))
        return
    data = await state.get_data()
    user = message.from_user
    chat_id = message.chat.id
    await db.create_group(chat_id, message.chat.title, data["budget"], start.isoformat(), user.id)
    await db.add_participant(chat_id, user.id, user.full_name, user.username, wish_pending=chat_id)
    await state.clear()
    await message.answer(i18n.t("group_ready", budget=data["budget"], date=start.isoformat()))
    try:
        await message.bot.send_message(user.id, i18n.t("join_ok_private", group=message.chat.title, budget=data["budget"]))
    except TelegramForbiddenError:
        # me() is cached after the first call (done in on_startup): no extra API request.
        bot_username = (await message.bot.me()).username
        await message.answer(i18n.t("bot_dm_locked", bot_link=f"https://t.me/{bot_username}"))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if await state.get_state() in (NewGame.budget.state, NewGame.date.state, Reset.confirm.state, Draw.confirm.state):
        await state.clear()
        await message.answer(i18n.t("cancel"))


@router.message(Reset.confirm, Command("reset"))
async def cmd_reset_confirm(message: Message, db: Database, state: FSMContext) -> None:
    await state.clear()
    await db.drop_group(message.chat.id)
    await message.answer(i18n.t("reset_done"))


@router.message(Command("reset"))
async def cmd_reset(message: Message, db: Database, state: FSMContext) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    if not _organizer_ok(message, group):
        await message.answer(i18n.t("organizer_only"))
        return
    await state.set_state(Reset.confirm)
    await message.answer(i18n.t("reset_ask"))


@router.message(Command("status"))
async def cmd_status(message: Message, db: Database) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    participants = await db.get_participants(message.chat.id)
    wishes = sum(1 for p in participants if (p["wish"] or "").strip())
    pairs = await db.get_blocked_pairs(message.chat.id)
    await message.answer(i18n.t(
        "status",
        name=group["name"],
        budget=group["budget"],
        date=group["start_date"],
        state=i18n.t("state_drawn" if group["status"] == "drawn" else "state_active"),
        count=len(participants),
        wishes=wishes,
        pairs=len(pairs),
    ))


@router.message(Command("games"))
async def cmd_games(message: Message, db: Database) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    parts = await db.get_participants(message.chat.id)
    if not parts:
        await message.answer(i18n.t("games_empty"))
        return
    lines = []
    for p in parts:
        mark = " 👑" if p["tg_user_id"] == group["organizer_id"] else ""
        wish = i18n.t("wish_set") if (p["wish"] or "").strip() else i18n.t("wish_missing")
        lines.append(f"{p['name']}{mark} — {wish}")
    await message.answer(i18n.t("games_list", name=group["name"], count=len(parts), list="\n".join(lines)))


@router.message(Command("date"))
async def cmd_date(message: Message, db: Database) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    if not _organizer_ok(message, group):
        await message.answer(i18n.t("organizer_only"))
        return
    if group["status"] == "drawn":
        await message.answer(i18n.t("drawn_no_change"))
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2:
        await message.answer(i18n.t("date_usage"))
        return
    start = parse_date(parts[1])
    if start is None:
        await message.answer(i18n.t("date_invalid"))
        return
    await db.update_group_date(message.chat.id, start.isoformat())
    await message.answer(i18n.t("date_updated", date=start.isoformat()))


async def _resolve_participant(db: Database, group_id: int, token: str):
    token = token.strip()
    if not token:
        return None
    if token.startswith("@"):
        return await db.find_participant_by_username(group_id, token[1:])
    return await db.find_participant_by_name(group_id, token)


@router.message(Command("block"))
async def cmd_block(message: Message, db: Database) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    if not _organizer_ok(message, group):
        await message.answer(i18n.t("organizer_only"))
        return
    if group["status"] == "drawn":
        await message.answer(i18n.t("drawn_no_change"))
        return
    parts = message.text.split()
    if len(parts) != 3:
        await message.answer(i18n.t("block_usage"))
        return
    first = await _resolve_participant(db, message.chat.id, parts[1])
    second = await _resolve_participant(db, message.chat.id, parts[2])
    missing = [t for t, r in ((parts[1], first), (parts[2], second)) if r is None]
    if missing:
        await message.answer(i18n.t("block_unknown", who=", ".join(missing)))
        return
    if first["tg_user_id"] == second["tg_user_id"]:
        await message.answer(i18n.t("block_same"))
        return
    added = await db.block_pair(message.chat.id, first["tg_user_id"], second["tg_user_id"])
    if not added:
        await message.answer(i18n.t("already_blocked"))
        return
    await message.answer(i18n.t("block_ok", a=first["name"], b=second["name"]))


@router.message(Command("unblock"))
async def cmd_unblock(message: Message, db: Database) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    if not _organizer_ok(message, group):
        await message.answer(i18n.t("organizer_only"))
        return
    if group["status"] == "drawn":
        await message.answer(i18n.t("drawn_no_change"))
        return
    parts = message.text.split()
    if len(parts) != 3:
        await message.answer(i18n.t("block_usage"))
        return
    first = await _resolve_participant(db, message.chat.id, parts[1])
    second = await _resolve_participant(db, message.chat.id, parts[2])
    missing = [t for t, r in ((parts[1], first), (parts[2], second)) if r is None]
    if missing:
        await message.answer(i18n.t("block_unknown", who=", ".join(missing)))
        return
    if first["tg_user_id"] == second["tg_user_id"]:
        await message.answer(i18n.t("block_same"))
        return
    if not await db.has_blocked_pair(message.chat.id, first["tg_user_id"], second["tg_user_id"]):
        await message.answer(i18n.t("not_blocked"))
        return
    await db.unblock_pair(message.chat.id, first["tg_user_id"], second["tg_user_id"])
    await message.answer(i18n.t("unblock_ok", a=first["name"], b=second["name"]))


@router.message(Command("pairs"))
async def cmd_pairs(message: Message, db: Database) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    rows = await db.get_blocked_pairs(message.chat.id)
    if not rows:
        await message.answer(i18n.t("pairs_none"))
        return
    lines = []
    for row in rows:
        a = await db.get_participant(message.chat.id, row["user_a"])
        b = await db.get_participant(message.chat.id, row["user_b"])
        name_a = a["name"] if a is not None else f"#{row['user_a']}"
        name_b = b["name"] if b is not None else f"#{row['user_b']}"
        lines.append(f"{name_a} ↔ {name_b}")
    await message.answer(i18n.t("pairs_list", list="\n".join(lines)))


@router.message(Draw.confirm, Command("draw"))
async def cmd_draw_confirm(message: Message, db: Database, state: FSMContext) -> None:
    await state.clear()
    await run_draw(db, message.bot, message.chat.id)


@router.message(Command("draw"))
async def cmd_draw(message: Message, db: Database, state: FSMContext) -> None:
    group = await db.get_group(message.chat.id)
    if group is None:
        await message.answer(i18n.t("group_not_ready"))
        return
    if not _organizer_ok(message, group):
        await message.answer(i18n.t("organizer_only"))
        return
    if group["status"] == "drawn":
        await message.answer(i18n.t("draw_already"))
        return
    participants = await db.get_participants(message.chat.id)
    missing = [p for p in participants if not (p["wish"] or "").strip()]
    ready = len(participants) - len(missing)
    if missing and ready >= 3:
        # Draw would exclude people; ask the organizer to confirm on purpose.
        await state.set_state(Draw.confirm)
        await message.answer(i18n.t("draw_confirm_ask", names=", ".join(p["name"] for p in missing)))
        return
    await run_draw(db, message.bot, message.chat.id)
