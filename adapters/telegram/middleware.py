"""Per-chat serialisation of updates (see Runtime.locks)."""

from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from adapters.telegram.runtime import Runtime


class ChatLockMiddleware(BaseMiddleware):
    """Run handlers for the same group chat one at a time.

    The quiz only runs in groups, so private chats are not locked.
    """

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        chat = None
        if isinstance(event, Message):
            chat = event.chat
        elif isinstance(event, CallbackQuery) and event.message is not None:
            chat = event.message.chat
        if chat is None or chat.type == "private":
            return await handler(event, data)
        async with self.runtime.lock(chat.id):
            return await handler(event, data)
