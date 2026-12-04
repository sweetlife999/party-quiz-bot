"""Pure quiz game logic.

No I/O and no asyncio here. Time is passed in explicitly as ``now: float`` so
the caller (a bot adapter) controls the clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .packs import Pack, Question


class QuizError(Exception):
    """Raised on an illegal state transition."""


class State(Enum):
    LOBBY = "lobby"
    QUESTION = "question"
    REVEAL = "reveal"
    FINISHED = "finished"


@dataclass(frozen=True)
class RevealResult:
    correct_index: int
    gained: dict[int, int]


class Game:
    def __init__(self, chat_id: int, host_id: int, pack: Pack, question_seconds: float = 20):
        self.chat_id = int(chat_id)
        self.host_id = int(host_id)
        self.pack = pack
        self.question_seconds = float(question_seconds)

        self.state = State.LOBBY
        self.paused = False

        # user_id -> {"name": str, "team": str | None}
        self.players: dict[int, dict] = {}
        # user_id -> total score
        self.scores: dict[int, int] = {}

        # -1 means "no question has started yet"
        self.question_index: int = -1
        self.deadline: float | None = None
        self.paused_at: float | None = None
        # user_id -> {"option": int, "remaining": float} for the current question
        self.answers: dict[int, dict] = {}

    # ------------------------------------------------------------------ #
    # Lobby
    # ------------------------------------------------------------------ #
    def join(self, user_id: int, name: str, team: str | None = None) -> None:
        if self.state != State.LOBBY:
            raise QuizError("cannot join: the game has already started")
        self.players[int(user_id)] = {"name": name, "team": team}
        if int(user_id) not in self.scores:
            self.scores[int(user_id)] = 0

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #
    def start(self, now: float) -> None:
        if self.state != State.LOBBY:
            raise QuizError("cannot start: game is not in lobby")
        if not self.players:
            raise QuizError("cannot start: at least 1 player is required")
        self.state = State.QUESTION
        self.question_index = 0
        self._begin_question(now)

    def next_question(self, now: float) -> None:
        if self.state != State.REVEAL:
            raise QuizError("next_question: game is not in reveal state")
        if self.is_last_question():
            raise QuizError("next_question: the last question is already over")
        self.question_index += 1
        self.state = State.QUESTION
        self._begin_question(now)

    def close_question(self, now: float) -> RevealResult:
        if self.state != State.QUESTION:
            raise QuizError("close_question: game is not in question state")
        question = self.current_question
        assert question is not None

        gained: dict[int, int] = {}
        for user_id, answer in self.answers.items():
            if answer["option"] == question.correct:
                points = self._score(answer["remaining"])
                gained[user_id] = points
                self.scores[user_id] = self.scores.get(user_id, 0) + points

        self.state = State.REVEAL
        return RevealResult(correct_index=question.correct, gained=gained)

    def skip(self, now: float) -> RevealResult:
        if self.state != State.QUESTION:
            raise QuizError("skip: game is not in question state")
        question = self.current_question
        assert question is not None
        self.state = State.REVEAL
        return RevealResult(correct_index=question.correct, gained={})

    def stop(self) -> None:
        self.state = State.FINISHED
        self.paused = False

    def pause(self, now: float) -> None:
        if self.state != State.QUESTION:
            raise QuizError("pause: game is not in question state")
        if self.paused:
            raise QuizError("pause: game is already paused")
        self.paused = True
        self.paused_at = now

    def resume(self, now: float) -> None:
        if self.state != State.QUESTION:
            raise QuizError("resume: game is not in question state")
        if not self.paused:
            raise QuizError("resume: game is not paused")
        assert self.paused_at is not None
        self.deadline = (self.deadline or 0.0) + (now - self.paused_at)
        self.paused = False
        self.paused_at = None

    # ------------------------------------------------------------------ #
    # Answers
    # ------------------------------------------------------------------ #
    def answer(self, user_id: int, option: int, now: float) -> bool:
        if self.state != State.QUESTION:
            return False
        if self.paused:
            return False
        if int(user_id) not in self.players:
            return False
        if int(user_id) in self.answers:
            return False

        question = self.current_question
        if question is None:
            return False
        if (
            not isinstance(option, int)
            or isinstance(option, bool)
            or not (0 <= option < len(question.options))
        ):
            return False
        if self.deadline is None or now >= self.deadline:
            return False

        self.answers[int(user_id)] = {"option": option, "remaining": self.remaining(now)}
        return True

    def answered_count(self) -> int:
        return len(self.answers)

    # ------------------------------------------------------------------ #
    # Time / question info
    # ------------------------------------------------------------------ #
    def remaining(self, now: float) -> float:
        if self.state != State.QUESTION or self.deadline is None:
            return 0.0
        if self.paused:
            reference = self.paused_at if self.paused_at is not None else now
            return max(0.0, self.deadline - reference)
        return max(0.0, self.deadline - now)

    @property
    def current_question(self) -> Question | None:
        if 0 <= self.question_index < len(self.pack.questions):
            return self.pack.questions[self.question_index]
        return None

    @property
    def question_number(self) -> int:
        return self.question_index + 1 if self.question_index >= 0 else 0

    @property
    def total_questions(self) -> int:
        return len(self.pack.questions)

    def is_last_question(self) -> bool:
        return self.question_index == len(self.pack.questions) - 1

    # ------------------------------------------------------------------ #
    # Leaderboards
    # ------------------------------------------------------------------ #
    def player_leaderboard(self) -> list[tuple[int, str, int]]:
        entries = [
            (user_id, info["name"], self.scores.get(user_id, 0))
            for user_id, info in self.players.items()
        ]
        entries.sort(key=lambda item: (-item[2], item[1]))
        return entries

    def team_leaderboard(self) -> list[tuple[str, int, int]]:
        # Solo players are keyed by user id, so two solo players with the same
        # name (or a solo player named like a real team) never merge.
        teams: dict[tuple, dict] = {}
        for user_id, info in self.players.items():
            if info["team"] is not None:
                key, display = ("team", info["team"]), info["team"]
            else:
                key, display = ("solo", user_id), info["name"]
            bucket = teams.setdefault(key, {"name": display, "score": 0, "members": 0})
            bucket["score"] += self.scores.get(user_id, 0)
            bucket["members"] += 1

        entries = [
            (bucket["name"], bucket["score"], bucket["members"]) for bucket in teams.values()
        ]
        entries.sort(key=lambda item: (-item[1], item[0]))
        return entries

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def to_dict(self) -> dict:
        return {
            "chat_id": self.chat_id,
            "host_id": self.host_id,
            "pack": {
                "id": self.pack.id,
                "title": self.pack.title,
                "questions": [
                    {
                        "text": question.text,
                        "options": list(question.options),
                        "correct": question.correct,
                        "explanation": question.explanation,
                    }
                    for question in self.pack.questions
                ],
            },
            "question_seconds": self.question_seconds,
            "state": self.state.name,
            "paused": self.paused,
            "players": {
                str(user_id): {"name": info["name"], "team": info["team"]}
                for user_id, info in self.players.items()
            },
            "scores": {str(user_id): score for user_id, score in self.scores.items()},
            "question_index": self.question_index,
            "deadline": self.deadline,
            "paused_at": self.paused_at,
            "answers": {
                str(user_id): {"option": answer["option"], "remaining": answer["remaining"]}
                for user_id, answer in self.answers.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Game":
        pack_data = data["pack"]
        pack = Pack(
            id=pack_data["id"],
            title=pack_data["title"],
            questions=[
                Question(
                    text=question["text"],
                    options=list(question["options"]),
                    correct=question["correct"],
                    explanation=question.get("explanation"),
                )
                for question in pack_data["questions"]
            ],
        )

        game = cls(
            chat_id=int(data["chat_id"]),
            host_id=int(data["host_id"]),
            pack=pack,
            question_seconds=float(data["question_seconds"]),
        )
        game.state = State[data["state"]]
        game.paused = bool(data.get("paused", False))
        game.players = {
            int(user_id): {"name": info["name"], "team": info["team"]}
            for user_id, info in data.get("players", {}).items()
        }
        game.scores = {
            int(user_id): score for user_id, score in data.get("scores", {}).items()
        }
        game.question_index = int(data.get("question_index", -1))
        game.deadline = data.get("deadline")
        game.paused_at = data.get("paused_at")
        game.answers = {
            int(user_id): {"option": answer["option"], "remaining": answer["remaining"]}
            for user_id, answer in data.get("answers", {}).items()
        }
        return game

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _begin_question(self, now: float) -> None:
        self.answers = {}
        self.deadline = now + self.question_seconds
        self.paused = False
        self.paused_at = None

    def _score(self, remaining_at_answer: float) -> int:
        ratio = remaining_at_answer / self.question_seconds
        return round(1000 * (0.5 + 0.5 * ratio))
