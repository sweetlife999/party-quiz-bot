"""SQLite persistence for quiz games (aiosqlite)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import aiosqlite

from .quiz import Game


class Storage:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.db: aiosqlite.Connection | None = None

    async def init(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = await aiosqlite.connect(self.path)
        await self.db.execute(
            "CREATE TABLE IF NOT EXISTS games ("
            "chat_id INTEGER PRIMARY KEY, data TEXT NOT NULL, updated_at REAL NOT NULL)"
        )
        await self.db.commit()

    async def close(self) -> None:
        if self.db is not None:
            await self.db.close()
            self.db = None

    # ------------------------------------------------------------------ #
    # Games
    # ------------------------------------------------------------------ #
    async def save_game(self, game: Game) -> None:
        await self.db.execute(
            "INSERT OR REPLACE INTO games (chat_id, data, updated_at) VALUES (?, ?, ?)",
            (game.chat_id, json.dumps(game.to_dict()), time.time()),
        )
        await self.db.commit()

    async def load_game(self, chat_id: int) -> Game | None:
        async with self.db.execute(
            "SELECT data FROM games WHERE chat_id = ?", (int(chat_id),)
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return None
        return Game.from_dict(json.loads(row[0]))

    async def delete_game(self, chat_id: int) -> None:
        await self.db.execute("DELETE FROM games WHERE chat_id = ?", (int(chat_id),))
        await self.db.commit()

    async def all_games(self) -> list[Game]:
        games: list[Game] = []
        async with self.db.execute("SELECT data FROM games ORDER BY chat_id") as cursor:
            rows = await cursor.fetchall()
        for row in rows:
            games.append(Game.from_dict(json.loads(row[0])))
        return games
