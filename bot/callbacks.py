"""Callback data helpers.

aiogram 3.34 no longer ships CallbackDataFactory, so callback data is encoded
as a simple "action:group_id" string and decoded by the handlers.
"""
from aiogram import F

TALK = "talk"          # Santa writes to their recipient.
REPLY = "reply"        # Recipient replies to their Santa.
SET_WISH = "setwish"   # Choose which group to edit the wish for.


def encode(action: str, group_id: int) -> str:
    return f"{action}:{group_id}"


def decode(data: str) -> tuple[str, int] | None:
    try:
        action, _, gid = data.partition(":")
        return action, int(gid)
    except (ValueError, AttributeError):
        return None


talk_filter = F.data.startswith(TALK + ":")
reply_filter = F.data.startswith(REPLY + ":")
set_wish_filter = F.data.startswith(SET_WISH + ":")
