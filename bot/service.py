"""Shared draw execution: used by /draw and the auto-draw scheduler."""
from __future__ import annotations

import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError

from . import i18n
from .db import Database
from .draw import blocked_key, draw_cycle
from .keyboards import talk_button_kb

log = logging.getLogger(__name__)


async def run_draw(database: Database, bot: Bot, group_id: int) -> bool:
    group = await database.get_group(group_id)
    if group is None or group["status"] != "active":
        return False

    participants = await database.get_participants(group_id)
    ready = [p for p in participants if (p["wish"] or "").strip()]
    excluded = [p for p in participants if not (p["wish"] or "").strip()]
    blocked = {
        blocked_key(row["user_a"], row["user_b"]) for row in await database.get_blocked_pairs(group_id)
    }
    ids = [p["tg_user_id"] for p in ready]

    if len(participants) < 3:
        await bot.send_message(group_id, i18n.t("draw_too_few", count=len(participants)))
        return False
    if len(ids) < 3:
        await bot.send_message(group_id, i18n.t(
            "draw_too_few_wishes", ready=len(ids), total=len(participants)
        ))
        return False

    order = draw_cycle(ids, blocked)
    if order is None:
        await bot.send_message(group_id, i18n.t("draw_infeasible"))
        return False

    assignments = [(order[i], order[(i + 1) % len(order)]) for i in range(len(order))]
    await database.set_assignments(group_id, assignments)
    await database.set_group_status(group_id, "drawn")

    by_id = {p["tg_user_id"]: p for p in ready}
    undelivered = []
    for santa_id, recipient_id in assignments:
        recipient = by_id[recipient_id]
        text = i18n.t(
            "recipient_card",
            name=recipient["name"],
            wish=recipient["wish"],
            budget=group["budget"],
        )
        try:
            await bot.send_message(santa_id, text, reply_markup=talk_button_kb(group_id))
        except TelegramForbiddenError:
            undelivered.append(by_id[santa_id]["name"])
            log.warning(
                "Draw card not delivered: user %s has not opened a DM with the bot "
                "(no /start in private chat), group %s",
                santa_id,
                group_id,
            )
        except TelegramAPIError:
            undelivered.append(by_id[santa_id]["name"])
            log.warning("Could not send draw card to %s (group %s)", santa_id, group_id)

    result = i18n.t("draw_done", count=len(ready))
    if undelivered:
        result += "\n\n" + i18n.t("draw_cards_missing", names=", ".join(undelivered))
    if excluded:
        result += "\n\n" + i18n.t("draw_excluded", names=", ".join(p["name"] for p in excluded))
    await bot.send_message(group_id, result)
    return True
