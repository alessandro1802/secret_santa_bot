"""Bot command menu (setMyCommands).

Single source of truth for the /commands list shown by Telegram clients.
Descriptions come from the locale file like every other user-facing string.
"""
from __future__ import annotations

from aiogram import Bot
from aiogram.types import BotCommand

from . import i18n

# (command, i18n description key)
COMMANDS: list[tuple[str, str]] = [
    ("new", "cmd_new"),
    ("status", "cmd_status"),
    ("games", "cmd_games"),
    ("join", "cmd_join"),
    ("leave", "cmd_leave"),
    ("date", "cmd_date"),
    ("block", "cmd_block"),
    ("unblock", "cmd_unblock"),
    ("pairs", "cmd_pairs"),
    ("draw", "cmd_draw"),
    ("reset", "cmd_reset"),
    ("wish", "cmd_wish"),
    ("mygames", "cmd_mygames"),
    ("cancel", "cmd_cancel"),
    ("help", "cmd_help"),
]


def build_commands() -> list[BotCommand]:
    return [BotCommand(command=cmd, description=i18n.t(key)) for cmd, key in COMMANDS]


async def apply_commands(bot: Bot) -> None:
    await bot.set_my_commands(build_commands())
