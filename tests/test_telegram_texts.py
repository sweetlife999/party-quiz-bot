"""Smoke tests for the Telegram adapter (no network access)."""

from __future__ import annotations


def test_telegram_adapter_imports():
    import adapters.telegram
    from adapters.telegram.bot import build_dispatcher
    from adapters.telegram.runtime import Runtime

    assert callable(build_dispatcher)
    assert Runtime is not None


def test_texts_render():
    from adapters.telegram import texts

    assert "Красные" in texts.TEAM_NAMES
    assert texts.BTN_TEAM == ["🔴 Красные", "🟢 Зелёные", "🔵 Синие", "🟡 Жёлтые"]

    question = texts.question_text(1, 3, "Сколько будет 2+2?", 20, 2)
    assert "Вопрос 1/3" in question
    assert "⏱ 20 с · Ответили: 2" in question

    reveal = texts.reveal_text(1, 3, "Сколько будет 2+2?", ["3", "4"], 1, "Потому что.")
    assert "✅ 4" in reveal
    assert "💡 Потому что." in reveal

    lobby = texts.lobby_text("Демо", [["Аня"], [], [], []], ["Боря"])
    assert "Демо" in lobby
    assert "Аня" in lobby
    assert "Боря" in lobby


def test_quiz_texts_smoke():
    from adapters.telegram import texts

    podium = texts.podium_text([("Аня", 100), ("Боря", 50)], [("Аня", 100, 1)])
    assert "🥇" in podium
    assert "🥈" in podium


def test_reveal_with_results_fits_one_telegram_message():
    from adapters.telegram import texts

    # Worst realistic case: longest Telegram names (64 + space + 64), long
    # question/options/explanation, top-5 round results and 30 solo "teams".
    name = "Я" * 129
    reveal = texts.reveal_text(
        15, 15, "В" * 300, ["О" * 100] * 6, 0, "П" * 300
    )
    results = texts.round_results_text(
        [(name, 1000)] * 5, [(name, 99999, 1)] * 30
    )
    message = reveal + "\n\n" + results
    assert len(message) < 4096
    assert "…и ещё 20" in results

    podium = texts.podium_text([(name, 99999)] * 30, [(name, 99999, 1)] * 30)
    assert len(texts.stopped_text([(name, 99999)] * 30, [(name, 99999, 1)] * 30)) < 4096
    assert len(podium) < 4096


def test_static_texts_are_valid_telegram_html():
    """The bot sends HTML, so a stray '<' (like "<текст>") makes Telegram reject the message."""
    import re

    from adapters.telegram import texts

    allowed = {"b", "strong", "i", "em", "u", "ins", "s", "strike", "del",
               "code", "pre", "a", "tg-spoiler", "blockquote", "span"}
    strings = []
    for value in vars(texts).values():
        if isinstance(value, str):
            strings.append(value)
        elif isinstance(value, (list, tuple)):
            strings.extend(v for v in value if isinstance(v, str))
    for text in strings:
        for match in re.finditer(r"<", text):
            tag = re.match(r"</?([a-zA-Z-]+)[\s>]", text[match.start():])
            assert tag and tag.group(1) in allowed, f"raw '<' in text: {text!r}"
