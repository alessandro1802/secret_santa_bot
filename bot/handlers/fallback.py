"""Fallback for messages that matched no handler.

Registered last so it only sees unmatched updates. Logs where the message
landed (chat, thread, user, FSM state) to make silent drops visible.
"""
from __future__ import annotations

import logging

from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

log = logging.getLogger(__name__)

router = Router(name="fallback")


@router.message()
async def unmatched(message: Message, state: FSMContext) -> None:
    text = message.text or message.caption or ""
    log.info(
        "Unmatched message: chat=%s thread=%s user=%s state=%s text=%r",
        message.chat.id,
        message.message_thread_id,
        message.from_user.id if message.from_user else None,
        await state.get_state(),
        text[:60],
    )
