import random

import pytest

from core.packs import Pack, Question
from core.quiz import Game
from core.storage import Storage


def make_game(chat_id: int) -> Game:
    pack = Pack(
        id="demo",
        title="Demo",
        questions=[Question(text="Q?", options=["A", "B"], correct=0, explanation=None)],
    )
    game = Game(chat_id=chat_id, host_id=10, pack=pack, question_seconds=20)
    game.join(1, "Alice")
    return game


async def test_game_storage_round_trip(tmp_path):
    storage = Storage(tmp_path / "nested" / "bot.db")
    await storage.init()

    game = make_game(7)
    game.start(0.0)
    game.answer(1, 0, 1.0)
    await storage.save_game(game)

    loaded = await storage.load_game(7)
    assert loaded is not None
    assert loaded.chat_id == 7
    assert loaded.state == game.state
    assert loaded.players == game.players
    assert loaded.scores == game.scores
    assert loaded.answers == game.answers
    assert loaded.pack.id == "demo"

    all_games = await storage.all_games()
    assert [g.chat_id for g in all_games] == [7]

    await storage.delete_game(7)
    assert await storage.load_game(7) is None
    assert await storage.all_games() == []

    await storage.close()
