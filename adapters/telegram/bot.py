"""Dispatcher assembly and startup bookkeeping for the Telegram adapter."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.types import BotCommand

from core.quiz import State
from core.storage import Storage

from adapters.telegram import texts
from adapters.telegram.common import common_router
from adapters.telegram.formatting import esc
from adapters.telegram.middleware import ChatLockMiddleware
from adapters.telegram.quiz import quiz_router
from adapters.telegram.runtime import Runtime

logger = logging.getLogger(__name__)


def build_dispatcher(*, storage: Storage, packs, runtime: Runtime) -> Dispatcher:
    """Create the dispatcher with core dependencies injected as workflow data.

    ``storage`` is set on ``workflow_data`` after construction because aiogram's
    ``Dispatcher`` reserves the ``storage`` keyword for its own FSM storage.
    """
    dp = Dispatcher(packs=packs, runtime=runtime)
    dp.workflow_data["storage"] = storage
    lock_middleware = ChatLockMiddleware(runtime)
    dp.message.middleware(lock_middleware)
    dp.callback_query.middleware(lock_middleware)
    dp.include_router(common_router)
    dp.include_router(quiz_router)
    dp.startup.register(on_startup)
    return dp


async def on_startup(bot: Bot, storage: Storage, runtime: Runtime) -> None:
    await bot.set_my_commands(
        [BotCommand(command=command, description=description) for command, description in texts.COMMANDS]
    )

    # A game stuck in QUESTION/REVEAL cannot keep running across a restart: the
    # in-memory timer task is gone, so stop it and report the current results.
    for game in await storage.all_games():
        if game.state in (State.QUESTION, State.REVEAL):
            players = [(esc(name), score) for _, name, score in game.player_leaderboard()]
            teams = [
                (esc(name), score, members)
                for name, score, members in game.team_leaderboard()
            ]
            try:
                await bot.send_message(
                    game.chat_id, texts.restart_note_text(players, teams)
                )
            except Exception:
                logger.exception("Could not send restart note to chat %s", game.chat_id)
            await storage.delete_game(game.chat_id)
