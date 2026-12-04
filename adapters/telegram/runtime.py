"""Shared runtime state for the Telegram adapter.

Kept out of the handler modules so it can be injected through aiogram's
dispatcher workflow data instead of living in module-level globals.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field


@dataclass
class PendingQuiz:
    host_id: int
    message_id: int


@dataclass
class Runtime:
    # chat_id -> task that drives the current question timer / reveal delay.
    timers: dict[int, asyncio.Task] = field(default_factory=dict)
    # chat_id -> pending /quiz that is waiting for the host to pick a pack.
    pending_quiz: dict[int, PendingQuiz] = field(default_factory=dict)
    # chat_id -> lock serialising every load-modify-save of that chat's game. Handlers run concurrently, so without it simultaneous button
    # presses overwrite each other's saves and answers/joins get lost.
    locks: dict[int, asyncio.Lock] = field(default_factory=dict)

    def lock(self, chat_id: int) -> asyncio.Lock:
        return self.locks.setdefault(chat_id, asyncio.Lock())
