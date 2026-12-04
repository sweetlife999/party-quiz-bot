"""/start and /help handlers for the Telegram adapter."""

from __future__ import annotations

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from adapters.telegram import texts

common_router = Router(name="common")


@common_router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    if message.chat.type != "private":
        return
    await message.answer(texts.START_GREETING)


@common_router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(texts.HELP)
