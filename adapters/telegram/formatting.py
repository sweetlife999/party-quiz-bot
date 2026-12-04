"""Small formatting helpers for the Telegram adapter."""

from __future__ import annotations

import asyncio
import html

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramNotFound, TelegramRetryAfter
from aiogram.types import User


def esc(text: str) -> str:
    """Escape text for Telegram's HTML parse mode."""
    return html.escape(text, quote=False)


def full_name(user: User) -> str:
    """Return the user's first name + last name if present."""
    parts = [user.first_name, user.last_name]
    return " ".join(part for part in parts if part)


def is_group(message) -> bool:
    """True for group and supergroup chats."""
    return message.chat.type in ("group", "supergroup")


async def safe_edit_text(
    bot: Bot,
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup=None,
) -> None:
    """Edit a message, ignoring "message is not modified" and honouring retry-after.

    ``reply_markup=None`` keeps the current markup. Pass an explicit
    ``InlineKeyboardMarkup(inline_keyboard=[])`` to remove the keyboard.
    """
    try:
        await bot.edit_message_text(
            text,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
        )
    except TelegramRetryAfter as exc:
        await asyncio.sleep(exc.retry_after)
        await bot.edit_message_text(
            text,
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
        )
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc):
            raise
    except TelegramNotFound:
        pass
