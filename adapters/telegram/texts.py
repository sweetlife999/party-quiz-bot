"""All user-facing Russian text for the Telegram adapter.

Formatting helpers here receive already-escaped values. HTML escaping of
user/pack supplied content is the caller's responsibility, so this module stays
a plain collection of strings and templates with no aiogram or network imports.
"""

from __future__ import annotations

# --------------------------------------------------------------------------- #
# Quiz
# --------------------------------------------------------------------------- #
GROUP_ONLY = "Эта команда работает только в группах."
GAME_ALREADY_RUNNING = "В этом чате уже идёт игра."
NO_PACKS = "Нет загруженных наборов вопросов. Добавьте YAML-файлы в папку packs/."
PICK_PACK = "Выберите набор вопросов:"
NEED_PLAYER = "Нужен хотя бы один игрок."

HOST_ONLY = "Только ведущий может это сделать."
ANSWER_ACCEPTED = "Ответ принят"
ANSWER_NOT_IN_GAME = "Вы не в игре"
ANSWER_ALREADY = "Вы уже ответили"
ANSWER_TIME_UP = "Время вышло"
ANSWER_PAUSED = "Игра на паузе"

TEAM_NAMES = ["Красные", "Зелёные", "Синие", "Жёлтые"]
TEAM_EMOJI = ["🔴", "🟢", "🔵", "🟡"]

BTN_TEAM = ["🔴 Красные", "🟢 Зелёные", "🔵 Синие", "🟡 Жёлтые"]
BTN_SOLO = "Играть одному"
BTN_START = "Начать"
BTN_PAUSE = "⏸ Пауза"
BTN_RESUME = "▶️ Продолжить"
BTN_SKIP = "⏭ Пропустить"
BTN_STOP = "⏹ Стоп"

STOPPED = "⏹ Игра остановлена."
RESTART_NOTE = "Бот перезапустился, игра остановлена."


def lobby_text(pack_title: str, teams: list[list[str]], solo: list[str]) -> str:
    lines = [f"🎮 {pack_title}", "", "Участники:", ""]
    for index, team in enumerate(TEAM_NAMES):
        lines.append(f"{TEAM_EMOJI[index]} {team}:")
        members = teams[index]
        if members:
            lines.extend(f"  {number}. {name}" for number, name in enumerate(members, 1))
        else:
            lines.append("  —")
        lines.append("")
    lines.append("🎯 Играют одни:")
    if solo:
        lines.extend(f"  {number}. {name}" for number, name in enumerate(solo, 1))
    else:
        lines.append("  —")
    return "\n".join(lines)


def question_text(
    number: int, total: int, question: str, remaining: int, answered: int
) -> str:
    return f"Вопрос {number}/{total}\n\n{question}\n\n⏱ {remaining} с · Ответили: {answered}"


def reveal_text(
    number: int, total: int, question: str, options: list[str], correct_index: int,
    explanation: str | None,
) -> str:
    lines = [f"Вопрос {number}/{total}", "", question, ""]
    for index, option in enumerate(options):
        mark = "✅" if index == correct_index else "⬜"
        lines.append(f"{mark} {option}")
    if explanation:
        lines.extend(["", f"💡 {explanation}"])
    return "\n".join(lines)


TEAM_TABLE_LIMIT = 10


def team_table(teams: list[tuple[str, int, int]]) -> str:
    # Results share the single quiz message (Telegram caps it at 4096 chars) and
    # every solo player counts as a team, so show only the top rows.
    lines = ["📊 Команды:", ""]
    for number, (name, score, _members) in enumerate(teams[:TEAM_TABLE_LIMIT], 1):
        lines.append(f"{number}. {name} — {score}")
    if len(teams) > TEAM_TABLE_LIMIT:
        lines.append(f"…и ещё {len(teams) - TEAM_TABLE_LIMIT}")
    return "\n".join(lines)


def round_results_text(gained: list[tuple[str, int]], teams: list[tuple[str, int, int]]) -> str:
    lines = ["🏆 Очки за вопрос:", ""]
    if gained:
        lines.extend(
            f"{number}. {name} — +{points}" for number, (name, points) in enumerate(gained, 1)
        )
    else:
        lines.append("Никто не ответил верно.")
    lines.extend(["", team_table(teams)])
    return "\n".join(lines)


def podium_text(players: list[tuple[str, int]], teams: list[tuple[str, int, int]]) -> str:
    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 Итоги игры:", ""]
    for number, (name, score) in enumerate(players[:3], 1):
        lines.append(f"{medals[number - 1]} {name} — {score}")
    if not players:
        lines.append("Нет игроков.")
    lines.extend(["", team_table(teams)])
    return "\n".join(lines)


def stopped_text(players: list[tuple[str, int]], teams: list[tuple[str, int, int]]) -> str:
    return STOPPED + "\n\n" + podium_text(players, teams)


def restart_note_text(
    players: list[tuple[str, int]], teams: list[tuple[str, int, int]]
) -> str:
    return RESTART_NOTE + "\n\n" + podium_text(players, teams)


# --------------------------------------------------------------------------- #
# /start, /help
# --------------------------------------------------------------------------- #
START_GREETING = (
    "Привет! Я провожу викторины для корпоративов. "
    "Добавьте меня в группу и отправьте /quiz. Подробнее — /help."
)

HELP = (
    "🎮 /quiz — начать викторину в группе\n"
    "❓ /help — эта справка\n"
    "\n"
    "—\n"
    "🛠 Разработчик: @directorofsweetlife\n"
    '💻 GitHub: <a href="https://github.com/sweetlife999">github.com/sweetlife999</a>\n'
    "Нужен похожий бот для вашего бизнеса? Пишите в Telegram."
)

COMMANDS = [
    ("quiz", "Начать викторину"),
    ("help", "Справка"),
]
