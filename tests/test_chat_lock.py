"""Simultaneous button presses in one chat must not overwrite each other's saves."""

import asyncio
import datetime

from aiogram.types import CallbackQuery, Chat, Message, User

from adapters.telegram.middleware import ChatLockMiddleware
from adapters.telegram.runtime import Runtime
from core.packs import Pack, Question
from core.quiz import Game
from core.storage import Storage

CHAT_ID = -100123


def _callback(user_id: int) -> CallbackQuery:
    chat = Chat(id=CHAT_ID, type="supergroup")
    message = Message(message_id=1, date=datetime.datetime.now(), chat=chat)
    return CallbackQuery(
        id=str(user_id),
        from_user=User(id=user_id, is_bot=False, first_name=f"P{user_id}"),
        chat_instance="x",
        message=message,
        data="q:a:0",
    )


async def test_concurrent_answers_are_all_saved(tmp_path):
    storage = Storage(str(tmp_path / "bot.db"))
    await storage.init()
    pack = Pack(id="p", title="P", questions=[Question("q", ["a", "b"], 0, None)])
    game = Game(CHAT_ID, 1, pack, question_seconds=60)
    players = range(10, 30)
    for user_id in players:
        game.join(user_id, f"P{user_id}", None)
    game.start(now=0.0)
    await storage.save_game(game)

    async def handler(event, data):
        # Same load-modify-save shape as the real answer handler, with a
        # yield in the middle where another update could sneak in.
        loaded = await storage.load_game(CHAT_ID)
        await asyncio.sleep(0.01)
        loaded.answer(event.from_user.id, 0, now=1.0)
        await storage.save_game(loaded)

    middleware = ChatLockMiddleware(Runtime())
    await asyncio.gather(*(middleware(handler, _callback(u), {}) for u in players))

    final = await storage.load_game(CHAT_ID)
    assert final.answered_count() == len(players)
    await storage.close()
