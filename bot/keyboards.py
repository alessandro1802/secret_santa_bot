from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from . import i18n
from .callbacks import REPLY, TALK, encode


def talk_button_kb(group_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=i18n.t("btn_recipient"), callback_data=encode(TALK, group_id)),
        ]]
    )


def reply_button_kb(group_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text=i18n.t("btn_reply"), callback_data=encode(REPLY, group_id)),
        ]]
    )
