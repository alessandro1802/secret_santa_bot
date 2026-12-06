from __future__ import annotations

from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from .. import i18n
from ..callbacks import SET_WISH, decode, encode, reply_filter, set_wish_filter, talk_filter
from ..db import Database
from ..keyboards import reply_button_kb, talk_button_kb

router = Router(name="private")


async def _group_id(callback: CallbackQuery) -> int | None:
    decoded = decode(callback.data)
    if decoded is None:
        await callback.answer()
        return None
    return decoded[1]


class TalkRecipient(StatesGroup):
    write = State()


class ReplySanta(StatesGroup):
    write = State()


class WishInput(StatesGroup):
    write = State()


PRIVATE = F.chat.type == ChatType.PRIVATE


def _wish_picker_kb(options: list[tuple[str, int]]) -> InlineKeyboardMarkup:
    """Choose-a-group keyboard for the wish flow. options: (group name, group id)."""
    builder = InlineKeyboardBuilder()
    for name, group_id in options:
        builder.button(text=name, callback_data=encode(SET_WISH, group_id))
    builder.adjust(1)
    return builder.as_markup()


async def _pending_wish_prompt(pendings: list, answer) -> bool:
    """Ask for the owed wish. Returns True when the user was prompted.

    With several pending groups the wish is never saved to a guessed group:
    the user must pick one explicitly.
    """
    if not pendings:
        return False
    if len(pendings) >= 2:
        await answer(i18n.t("wish_choose_pending"), reply_markup=_wish_picker_kb(
            [(r["group_name"], r["group_id"]) for r in pendings]
        ))
    else:
        pending = pendings[0]
        await answer(i18n.t("wish_first_ask", group=pending["group_name"], budget=pending["budget"]))
    return True


@router.message(PRIVATE, CommandStart())
async def cmd_start(message: Message, db: Database) -> None:
    # A user may arrive via /start after the group warning about the closed DM.
    # If they already owe a wish, ask for it right away.
    if await _pending_wish_prompt(await db.get_pending_wishes(message.from_user.id), message.answer):
        return
    await message.answer(i18n.t("start"))


@router.message(PRIVATE, Command("wish"))
async def cmd_wish(message: Message, db: Database) -> None:
    rows = await db.get_user_games_full(message.from_user.id)
    active = [r for r in rows if r["status"] != "drawn"]
    if not rows:
        await message.answer(i18n.t("wish_empty"))
        return
    if not active:
        await message.answer(i18n.t("wish_after_draw"))
        return
    lines = []
    for row in active:
        wish = (row["wish"] or "").strip() or i18n.t("wish_none")
        lines.append(i18n.t("wish_line", name=row["name"], wish=wish))
    options = [(r["name"], r["chat_id"]) for r in active]
    await message.answer(i18n.t("wish_show", list="\n".join(lines)), reply_markup=_wish_picker_kb(options))


@router.message(PRIVATE, Command("mygames"))
async def cmd_mygames(message: Message, db: Database) -> None:
    rows = await db.get_user_games_full(message.from_user.id)
    if not rows:
        await message.answer(i18n.t("mygames_empty"))
        return
    lines = []
    for row in rows:
        role = i18n.t("role_org") if row["organizer_id"] == message.from_user.id else i18n.t("role_part")
        wish = i18n.t("wish_set") if (row["wish"] or "").strip() else i18n.t("wish_missing")
        status = i18n.t("state_drawn" if row["status"] == "drawn" else "state_active")
        lines.append(i18n.t("mg_line", name=row["name"], status=status, role=role, wish=wish))
    await message.answer(i18n.t("mygames_list", list="\n".join(lines)))


@router.callback_query(set_wish_filter)
async def cb_set_wish(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    group_id = await _group_id(callback)
    if group_id is None:
        return
    group = await db.get_group(group_id)
    if group is None or group["status"] == "drawn":
        await callback.answer(i18n.t("wish_after_draw"), show_alert=True)
        return
    # Remember the explicit choice: the next DM text goes to this group even
    # if wishes for other groups are still pending.
    await state.set_state(WishInput.write)
    await state.update_data(group_id=group_id)
    await db.set_wish_pending(group["chat_id"], callback.from_user.id, group["chat_id"])
    await callback.message.edit_text(i18n.t("wish_new_ask", group=group["name"]))
    await callback.answer()


@router.callback_query(talk_filter)
async def cb_talk(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    group_id = await _group_id(callback)
    if group_id is None:
        return
    user_id = callback.from_user.id
    if await db.get_participant(group_id, user_id) is None:
        await callback.answer(i18n.t("pair_ended"), show_alert=True)
        return
    assignment = await db.get_assignment(group_id, user_id)
    if assignment is None:
        await callback.answer(i18n.t("not_drawn_private"), show_alert=True)
        return
    await state.set_state(TalkRecipient.write)
    await state.update_data(group_id=group_id)
    await callback.message.answer(i18n.t("recipient_type_ask"))
    await callback.answer()


@router.callback_query(reply_filter)
async def cb_reply(callback: CallbackQuery, db: Database, state: FSMContext) -> None:
    group_id = await _group_id(callback)
    if group_id is None:
        return
    user_id = callback.from_user.id
    if await db.get_participant(group_id, user_id) is None:
        await callback.answer(i18n.t("pair_ended"), show_alert=True)
        return
    santa_row = await db.get_assignment_as_recipient(group_id, user_id)
    if santa_row is None:
        await callback.answer(i18n.t("not_drawn_private"), show_alert=True)
        return
    await state.set_state(ReplySanta.write)
    await state.update_data(group_id=group_id)
    await callback.message.answer(i18n.t("reply_type_ask"))
    await callback.answer()


@router.message(TalkRecipient.write, PRIVATE, F.text)
async def talk_text(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    await state.clear()
    group_id = data["group_id"]
    user_id = message.from_user.id
    assignment = await db.get_assignment(group_id, user_id)
    if assignment is None:
        await message.answer(i18n.t("not_drawn_private"))
        return
    recipient_id = assignment["recipient_id"]
    if await db.get_participant(group_id, recipient_id) is None:
        await message.answer(i18n.t("pair_ended"))
        return
    text = message.text[:4096]
    await db.add_message(group_id, user_id, recipient_id, text)
    await message.bot.send_message(
        recipient_id, i18n.t("msg_from_santa", text=text), reply_markup=reply_button_kb(group_id)
    )
    await message.answer(i18n.t("msg_sent"))


@router.message(ReplySanta.write, PRIVATE, F.text)
async def reply_text(message: Message, state: FSMContext, db: Database) -> None:
    data = await state.get_data()
    await state.clear()
    group_id = data["group_id"]
    user_id = message.from_user.id
    santa_row = await db.get_assignment_as_recipient(group_id, user_id)
    if santa_row is None:
        await message.answer(i18n.t("not_drawn_private"))
        return
    santa_id = santa_row["santa_id"]
    if await db.get_participant(group_id, santa_id) is None:
        await message.answer(i18n.t("pair_ended"))
        return
    text = message.text[:4096]
    await db.add_message(group_id, user_id, santa_id, text)
    await message.bot.send_message(
        santa_id, i18n.t("msg_from_recipient", text=text), reply_markup=talk_button_kb(group_id)
    )
    await message.answer(i18n.t("msg_sent"))


@router.message(PRIVATE, Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if await state.get_state() in (TalkRecipient.write.state, ReplySanta.write.state, WishInput.write.state):
        await state.clear()
        await message.answer(i18n.t("cancel"))


@router.message(PRIVATE, F.text)
async def dm_text(message: Message, state: FSMContext, db: Database) -> None:
    # An explicit picker choice (WishInput) takes priority over the pending list.
    if await state.get_state() == WishInput.write.state:
        data = await state.get_data()
        await state.clear()
        group_id = data["group_id"]
        await db.set_wish(group_id, message.from_user.id, message.text.strip()[:500])
        group = await db.get_group(group_id)
        name = group["name"] if group is not None else "?"
        await message.answer(i18n.t("wish_saved", group=name))
        return
    pendings = await db.get_pending_wishes(message.from_user.id)
    if len(pendings) >= 2:
        # Never save a wish into a guessed group.
        await _pending_wish_prompt(pendings, message.answer)
        return
    if pendings:
        pending = pendings[0]
        await db.set_wish(pending["group_id"], message.from_user.id, message.text.strip()[:500])
        await message.answer(i18n.t("wish_saved", group=pending["group_name"]))
        return
    await message.answer(i18n.t("dm_help"))


@router.message(PRIVATE)
async def dm_other(message: Message, state: FSMContext, db: Database) -> None:
    if await state.get_state() == WishInput.write.state:
        await message.answer(i18n.t("wish_text_only"))
        return
    pendings = await db.get_pending_wishes(message.from_user.id)
    if len(pendings) >= 2:
        await _pending_wish_prompt(pendings, message.answer)
        return
    if pendings:
        await message.answer(i18n.t("wish_text_only"))
        return
    await message.answer(i18n.t("dm_help"))
