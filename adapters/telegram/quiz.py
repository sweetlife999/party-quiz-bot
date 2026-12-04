"""Quiz handlers and the per-chat timer for the Telegram adapter."""

from __future__ import annotations

import asyncio
import math
import time

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from core.packs import Pack
from core.quiz import Game, QuizError, State
from core.storage import Storage

from adapters.telegram import texts
from adapters.telegram.formatting import esc, full_name, is_group, safe_edit_text
from adapters.telegram.runtime import PendingQuiz, Runtime

quiz_router = Router(name="quiz")

CLEAR_KEYBOARD = InlineKeyboardMarkup(inline_keyboard=[])


def _now() -> float:
    return time.time()


def pack_picker_keyboard(packs: list[Pack]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=pack.title, callback_data=f"q:p:{index}")]
        for index, pack in enumerate(packs)
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def lobby_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=texts.BTN_TEAM[0], callback_data="q:t:0"),
                InlineKeyboardButton(text=texts.BTN_TEAM[1], callback_data="q:t:1"),
            ],
            [
                InlineKeyboardButton(text=texts.BTN_TEAM[2], callback_data="q:t:2"),
                InlineKeyboardButton(text=texts.BTN_TEAM[3], callback_data="q:t:3"),
            ],
            [InlineKeyboardButton(text=texts.BTN_SOLO, callback_data="q:solo")],
            [InlineKeyboardButton(text=texts.BTN_START, callback_data="q:start")],
        ]
    )


def question_keyboard(game: Game) -> InlineKeyboardMarkup:
    assert game.current_question is not None
    rows = [
        [InlineKeyboardButton(text=option, callback_data=f"q:a:{index}")]
        for index, option in enumerate(game.current_question.options)
    ]
    controls = [
        InlineKeyboardButton(
            text=texts.BTN_PAUSE if not game.paused else texts.BTN_RESUME,
            callback_data="q:pause" if not game.paused else "q:resume",
        ),
        InlineKeyboardButton(text=texts.BTN_SKIP, callback_data="q:skip"),
        InlineKeyboardButton(text=texts.BTN_STOP, callback_data="q:stop"),
    ]
    rows.append(controls)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def grouped_players(game: Game) -> tuple[list[list[str]], list[str]]:
    teams: list[list[str]] = [[] for _ in texts.TEAM_NAMES]
    solo: list[str] = []
    for info in game.players.values():
        name = esc(info["name"])
        if info["team"] in texts.TEAM_NAMES:
            teams[texts.TEAM_NAMES.index(info["team"])].append(name)
        else:
            solo.append(name)
    for members in teams:
        members.sort()
    solo.sort()
    return teams, solo


def lobby_text_for(game: Game) -> str:
    teams, solo = grouped_players(game)
    return texts.lobby_text(esc(game.pack.title), teams, solo)


def question_text_for(game: Game) -> str:
    assert game.current_question is not None
    remaining = max(0, math.ceil(game.remaining(_now())))
    return texts.question_text(
        game.question_number,
        game.total_questions,
        esc(game.current_question.text),
        remaining,
        game.answered_count(),
    )


def escaped_player_leaderboard(game: Game) -> list[tuple[str, int]]:
    return [(esc(name), score) for _, name, score in game.player_leaderboard()]


def escaped_team_leaderboard(game: Game) -> list[tuple[str, int, int]]:
    return [(esc(name), score, members) for name, score, members in game.team_leaderboard()]


async def edit_lobby_message(
    bot: Bot, chat_id: int, message_id: int, game: Game
) -> None:
    await safe_edit_text(
        bot, chat_id, message_id, lobby_text_for(game), reply_markup=lobby_keyboard()
    )


async def edit_question_message(
    bot: Bot, chat_id: int, message_id: int, game: Game
) -> None:
    await safe_edit_text(
        bot, chat_id, message_id, question_text_for(game), reply_markup=question_keyboard(game)
    )


def top_gained(game: Game, gained: dict[int, int]) -> list[tuple[str, int]]:
    entries = [
        (esc(game.players[user_id]["name"]), points)
        for user_id, points in gained.items()
        if user_id in game.players
    ]
    entries.sort(key=lambda item: (-item[1], item[0]))
    return entries[:5]


async def reveal_and_post(
    bot: Bot,
    chat_id: int,
    message_id: int,
    game: Game,
    gained: dict[int, int],
) -> None:
    question = game.current_question
    if question is None:
        return
    await safe_edit_text(
        bot,
        chat_id,
        message_id,
        texts.reveal_text(
            game.question_number,
            game.total_questions,
            esc(question.text),
            [esc(option) for option in question.options],
            question.correct,
            esc(question.explanation) if question.explanation else None,
        )
        + "\n\n"
        + texts.round_results_text(top_gained(game, gained), escaped_team_leaderboard(game)),
        reply_markup=CLEAR_KEYBOARD,
    )


async def finish_game(
    bot: Bot, chat_id: int, message_id: int, storage: Storage, game: Game
) -> None:
    await safe_edit_text(
        bot,
        chat_id,
        message_id,
        texts.podium_text(escaped_player_leaderboard(game), escaped_team_leaderboard(game)),
        reply_markup=CLEAR_KEYBOARD,
    )
    await storage.delete_game(chat_id)


async def run_countdown(
    bot: Bot, chat_id: int, message_id: int, storage: Storage, runtime: Runtime
) -> dict[int, int] | None:
    last_edit = _now()
    while True:
        # Load, edit and close under the chat lock so button handlers can't
        # interleave (lost answers, a stale keyboard undoing a pause).
        async with runtime.lock(chat_id):
            game = await storage.load_game(chat_id)
            if game is None or game.state != State.QUESTION:
                return None
            now = _now()
            if not game.paused:
                if game.remaining(now) <= 0:
                    try:
                        result = game.close_question(now)
                    except QuizError:
                        return None
                    await storage.save_game(game)
                    return result.gained
                if now - last_edit >= 5.0:
                    await edit_question_message(bot, chat_id, message_id, game)
                    last_edit = _now()
        await asyncio.sleep(0.5)


async def advance_after_reveal(
    bot: Bot,
    chat_id: int,
    message_id: int,
    storage: Storage,
    runtime: Runtime,
    game: Game,
    gained: dict[int, int],
) -> bool:
    """Show the answer and results in the quiz message, wait 5 s, then move on.

    Returns False when the game ends.
    """
    await reveal_and_post(bot, chat_id, message_id, game, gained)
    await asyncio.sleep(5)
    async with runtime.lock(chat_id):
        game = await storage.load_game(chat_id)
        if game is None or game.state != State.REVEAL:
            return False
        if game.is_last_question():
            await finish_game(bot, chat_id, message_id, storage, game)
            return False
        game.next_question(_now())
        await storage.save_game(game)
        await edit_question_message(bot, chat_id, message_id, game)
        return True


async def run_game(
    bot: Bot, chat_id: int, message_id: int, storage: Storage, runtime: Runtime
) -> None:
    """Single per-chat task driving the question timer and reveal delay."""
    try:
        while True:
            game = await storage.load_game(chat_id)
            if game is None:
                return
            if game.state == State.QUESTION:
                gained = await run_countdown(bot, chat_id, message_id, storage, runtime)
                game = await storage.load_game(chat_id)
                if game is None or game.state != State.REVEAL:
                    return
                if not await advance_after_reveal(
                    bot, chat_id, message_id, storage, runtime, game, gained or {}
                ):
                    return
            elif game.state == State.REVEAL:
                if not await advance_after_reveal(
                    bot, chat_id, message_id, storage, runtime, game, {}
                ):
                    return
            else:
                return
    finally:
        if runtime.timers.get(chat_id) is asyncio.current_task():
            runtime.timers.pop(chat_id, None)


def start_game_driver(
    bot: Bot, chat_id: int, message_id: int, storage: Storage, runtime: Runtime
) -> None:
    old = runtime.timers.get(chat_id)
    if old is not None and not old.done():
        old.cancel()
    runtime.timers[chat_id] = asyncio.create_task(
        run_game(bot, chat_id, message_id, storage, runtime)
    )


# --------------------------------------------------------------------------- #
# Handlers
# --------------------------------------------------------------------------- #
@quiz_router.message(Command("quiz"))
async def cmd_quiz(
    message: Message, storage: Storage, packs: list[Pack], runtime: Runtime
) -> None:
    if not is_group(message):
        await message.answer(texts.GROUP_ONLY)
        return
    if await storage.load_game(message.chat.id) is not None:
        await message.answer(texts.GAME_ALREADY_RUNNING)
        return
    if not packs:
        await message.answer(texts.NO_PACKS)
        return
    sent = await message.answer(texts.PICK_PACK, reply_markup=pack_picker_keyboard(packs))
    runtime.pending_quiz[message.chat.id] = PendingQuiz(
        host_id=message.from_user.id, message_id=sent.message_id
    )


@quiz_router.callback_query(F.data.startswith("q:p:"))
async def on_pick_pack(
    callback_query: CallbackQuery,
    storage: Storage,
    packs: list[Pack],
    runtime: Runtime,
) -> None:
    chat_id = callback_query.message.chat.id
    pending = runtime.pending_quiz.get(chat_id)
    if (
        pending is None
        or callback_query.from_user.id != pending.host_id
        or callback_query.message.message_id != pending.message_id
    ):
        await callback_query.answer(texts.HOST_ONLY)
        return
    if await storage.load_game(chat_id) is not None:
        await callback_query.answer(texts.GAME_ALREADY_RUNNING)
        return
    try:
        index = int(callback_query.data.split(":", 2)[2])
        pack = packs[index]
    except (ValueError, IndexError):
        await callback_query.answer(texts.NO_PACKS)
        return
    game = Game(
        chat_id=chat_id,
        host_id=callback_query.from_user.id,
        pack=pack,
    )
    await storage.save_game(game)
    del runtime.pending_quiz[chat_id]
    await edit_lobby_message(
        callback_query.bot, chat_id, callback_query.message.message_id, game
    )
    await callback_query.answer()


@quiz_router.callback_query(F.data.startswith("q:t:"))
async def on_join_team(callback_query: CallbackQuery, storage: Storage) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state != State.LOBBY:
        await callback_query.answer(texts.GAME_ALREADY_RUNNING)
        return
    try:
        team_index = int(callback_query.data.split(":", 2)[2])
        team = texts.TEAM_NAMES[team_index]
    except (ValueError, IndexError):
        await callback_query.answer()
        return
    game.join(callback_query.from_user.id, full_name(callback_query.from_user), team)
    await storage.save_game(game)
    await edit_lobby_message(
        callback_query.bot, chat_id, callback_query.message.message_id, game
    )
    await callback_query.answer()


@quiz_router.callback_query(F.data == "q:solo")
async def on_join_solo(callback_query: CallbackQuery, storage: Storage) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state != State.LOBBY:
        await callback_query.answer(texts.GAME_ALREADY_RUNNING)
        return
    game.join(callback_query.from_user.id, full_name(callback_query.from_user), None)
    await storage.save_game(game)
    await edit_lobby_message(
        callback_query.bot, chat_id, callback_query.message.message_id, game
    )
    await callback_query.answer()


@quiz_router.callback_query(F.data == "q:start")
async def on_start(callback_query: CallbackQuery, storage: Storage, runtime: Runtime) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state != State.LOBBY:
        await callback_query.answer(texts.GAME_ALREADY_RUNNING)
        return
    if callback_query.from_user.id != game.host_id:
        await callback_query.answer(texts.HOST_ONLY)
        return
    try:
        game.start(_now())
    except QuizError:
        await callback_query.answer(texts.NEED_PLAYER)
        return
    await storage.save_game(game)
    await edit_question_message(
        callback_query.bot, chat_id, callback_query.message.message_id, game
    )
    start_game_driver(
        callback_query.bot, chat_id, callback_query.message.message_id, storage, runtime
    )
    await callback_query.answer()


@quiz_router.callback_query(F.data.startswith("q:a:"))
async def on_answer(callback_query: CallbackQuery, storage: Storage) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state != State.QUESTION:
        await callback_query.answer(texts.ANSWER_TIME_UP)
        return
    user_id = callback_query.from_user.id
    if user_id not in game.players:
        await callback_query.answer(texts.ANSWER_NOT_IN_GAME)
        return
    if user_id in game.answers:
        await callback_query.answer(texts.ANSWER_ALREADY)
        return
    if game.paused:
        await callback_query.answer(texts.ANSWER_PAUSED)
        return
    try:
        option = int(callback_query.data.split(":", 2)[2])
    except ValueError:
        await callback_query.answer(texts.ANSWER_TIME_UP)
        return
    if not game.answer(user_id, option, _now()):
        await callback_query.answer(texts.ANSWER_TIME_UP)
        return
    await storage.save_game(game)
    await callback_query.answer(texts.ANSWER_ACCEPTED)


@quiz_router.callback_query(F.data == "q:pause")
async def on_pause(callback_query: CallbackQuery, storage: Storage) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state != State.QUESTION:
        await callback_query.answer()
        return
    if callback_query.from_user.id != game.host_id:
        await callback_query.answer(texts.HOST_ONLY)
        return
    try:
        game.pause(_now())
    except QuizError:
        await callback_query.answer()
        return
    await storage.save_game(game)
    await edit_question_message(
        callback_query.bot, chat_id, callback_query.message.message_id, game
    )
    await callback_query.answer()


@quiz_router.callback_query(F.data == "q:resume")
async def on_resume(callback_query: CallbackQuery, storage: Storage) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state != State.QUESTION:
        await callback_query.answer()
        return
    if callback_query.from_user.id != game.host_id:
        await callback_query.answer(texts.HOST_ONLY)
        return
    try:
        game.resume(_now())
    except QuizError:
        await callback_query.answer()
        return
    await storage.save_game(game)
    await edit_question_message(
        callback_query.bot, chat_id, callback_query.message.message_id, game
    )
    await callback_query.answer()


@quiz_router.callback_query(F.data == "q:skip")
async def on_skip(callback_query: CallbackQuery, storage: Storage) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state != State.QUESTION:
        await callback_query.answer(texts.ANSWER_TIME_UP)
        return
    if callback_query.from_user.id != game.host_id:
        await callback_query.answer(texts.HOST_ONLY)
        return
    game.skip(_now())
    await storage.save_game(game)
    await callback_query.answer()


@quiz_router.callback_query(F.data == "q:stop")
async def on_stop(callback_query: CallbackQuery, storage: Storage, runtime: Runtime) -> None:
    chat_id = callback_query.message.chat.id
    game = await storage.load_game(chat_id)
    if game is None or game.state not in (State.QUESTION, State.REVEAL):
        await callback_query.answer()
        return
    if callback_query.from_user.id != game.host_id:
        await callback_query.answer(texts.HOST_ONLY)
        return
    task = runtime.timers.get(chat_id)
    if task is not None and not task.done():
        task.cancel()
    runtime.timers.pop(chat_id, None)
    game.stop()
    await storage.delete_game(chat_id)
    await safe_edit_text(
        callback_query.bot,
        chat_id,
        callback_query.message.message_id,
        texts.stopped_text(escaped_player_leaderboard(game), escaped_team_leaderboard(game)),
        reply_markup=CLEAR_KEYBOARD,
    )
    await callback_query.answer(texts.STOPPED)
