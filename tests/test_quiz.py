import json

import pytest

from core.packs import Pack, Question
from core.quiz import Game, QuizError, State


def make_pack(question_count: int = 2) -> Pack:
    questions = [
        Question(
            text=f"Question {index + 1}?",
            options=["A", "B", "C"],
            correct=0,
            explanation=f"Explanation {index + 1}",
        )
        for index in range(question_count)
    ]
    return Pack(id="demo", title="Demo pack", questions=questions)


def test_full_quiz_flow():
    game = Game(chat_id=1, host_id=10, pack=make_pack(2), question_seconds=20)
    assert game.state == State.LOBBY
    assert game.total_questions == 2
    assert game.question_number == 0
    assert game.current_question is None
    assert game.is_last_question() is False

    game.join(1, "Alice")
    game.join(2, "Bob")

    game.start(0.0)
    assert game.state == State.QUESTION
    assert game.question_number == 1
    assert game.current_question.text == "Question 1?"
    assert game.is_last_question() is False

    assert game.answer(1, 0, 5.0) is True
    assert game.answered_count() == 1

    result = game.close_question(20.0)
    assert result.correct_index == 0
    assert result.gained == {1: 875}
    assert game.state == State.REVEAL
    assert game.scores[1] == 875

    game.next_question(20.0)
    assert game.state == State.QUESTION
    assert game.question_number == 2
    assert game.is_last_question() is True

    game.answer(2, 0, 25.0)
    game.close_question(40.0)
    assert game.state == State.REVEAL

    game.stop()
    assert game.state == State.FINISHED


def test_start_requires_at_least_one_player():
    game = Game(1, 10, make_pack(1))
    with pytest.raises(QuizError):
        game.start(0.0)


def test_next_question_after_last_raises():
    game = Game(1, 10, make_pack(1))
    game.join(1, "Alice")
    game.start(0.0)
    game.close_question(20.0)
    with pytest.raises(QuizError):
        game.next_question(20.0)


def test_scoring_at_start_half_and_after_deadline():
    # Answer at t=0: full points.
    game = Game(1, 10, make_pack(1), question_seconds=20)
    game.join(1, "Alice")
    game.start(0.0)
    assert game.answer(1, 0, 0.0) is True
    assert game.close_question(20.0).gained[1] == 1000

    # Answer at half time: 750 points.
    game = Game(1, 10, make_pack(1), question_seconds=20)
    game.join(1, "Alice")
    game.start(0.0)
    assert game.answer(1, 0, 10.0) is True
    assert game.close_question(20.0).gained[1] == 750

    # Answer after the deadline is rejected: 0 points.
    game = Game(1, 10, make_pack(1), question_seconds=20)
    game.join(1, "Alice")
    game.start(0.0)
    assert game.answer(1, 0, 20.0) is False
    result = game.close_question(20.0)
    assert result.gained == {}
    assert game.scores[1] == 0


def test_duplicate_late_non_player_and_paused_answers_rejected():
    game = Game(1, 10, make_pack(1), question_seconds=20)
    game.join(1, "Alice")
    game.start(0.0)

    # Non-player.
    assert game.answer(99, 0, 1.0) is False
    # First answer counts.
    assert game.answer(1, 0, 1.0) is True
    # Duplicate answer is rejected.
    assert game.answer(1, 0, 2.0) is False
    # Out-of-range option is rejected.
    assert game.answer(1, 7, 2.0) is False

    # Late answer (at the deadline) is rejected.
    game2 = Game(1, 10, make_pack(1), question_seconds=20)
    game2.join(1, "Alice")
    game2.start(0.0)
    assert game2.answer(1, 0, 20.0) is False

    # Paused answer is rejected.
    game3 = Game(1, 10, make_pack(1), question_seconds=20)
    game3.join(1, "Alice")
    game3.start(0.0)
    game3.pause(5.0)
    assert game3.answer(1, 0, 6.0) is False


def test_pause_shifts_deadline_and_freezes_remaining():
    game = Game(1, 10, make_pack(1), question_seconds=20)
    game.join(1, "Alice")
    game.start(0.0)
    assert game.remaining(5.0) == 15.0

    game.pause(5.0)
    assert game.paused is True
    # Frozen while paused.
    assert game.remaining(8.0) == 15.0
    assert game.answer(1, 0, 8.0) is False

    game.resume(10.0)
    assert game.paused is False
    # Deadline moved from 20 -> 25.
    assert game.deadline == 25.0
    assert game.remaining(10.0) == 15.0

    assert game.answer(1, 0, 10.0) is True
    result = game.close_question(25.0)
    assert result.gained[1] == round(1000 * (0.5 + 0.5 * 15 / 20))  # 875


def test_skip_ends_question_without_awarding_points():
    game = Game(1, 10, make_pack(1), question_seconds=20)
    game.join(1, "Alice")
    game.start(0.0)
    assert game.answer(1, 0, 1.0) is True
    result = game.skip(5.0)
    assert result.correct_index == 0
    assert result.gained == {}
    assert game.state == State.REVEAL
    assert game.scores[1] == 0


def test_team_sums_and_leaderboard_ordering():
    game = Game(1, 10, make_pack(1))
    game.join(1, "Alice")  # solo team "Alice"
    game.join(2, "Bob", "Team X")
    game.join(3, "Carol", "Team X")
    game.join(4, "Dave")  # solo team "Dave"
    game.scores = {1: 2000, 2: 1500, 3: 500, 4: 1500}

    teams = game.team_leaderboard()
    # Alice and Team X tie on 2000 -> sorted by name.
    assert teams[0] == ("Alice", 2000, 1)
    assert teams[1] == ("Team X", 2000, 2)
    assert teams[2] == ("Dave", 1500, 1)

    players = game.player_leaderboard()
    assert players[0] == (1, "Alice", 2000)
    assert players[1] == (2, "Bob", 1500)  # Bob < Dave on name
    assert players[2] == (4, "Dave", 1500)
    assert players[3] == (3, "Carol", 500)


def test_rejoin_changes_name_and_team():
    game = Game(1, 10, make_pack(1))
    game.join(1, "Alice")
    assert game.players[1] == {"name": "Alice", "team": None}
    game.join(1, "Alice2", "Team X")
    assert game.players[1] == {"name": "Alice2", "team": "Team X"}


def test_join_after_start_raises():
    game = Game(1, 10, make_pack(1))
    game.join(1, "Alice")
    game.start(0.0)
    with pytest.raises(QuizError):
        game.join(2, "Bob")


def test_to_dict_from_dict_round_trip_mid_game():
    game = Game(1, 10, make_pack(2), question_seconds=20)
    game.join(1, "Alice", "Team A")
    game.join(2, "Bob")
    game.start(0.0)
    game.answer(1, 0, 3.0)
    game.pause(4.0)

    data = json.loads(json.dumps(game.to_dict()))
    restored = Game.from_dict(data)

    assert restored.chat_id == 1
    assert restored.host_id == 10
    assert restored.state == game.state
    assert restored.paused is True
    assert restored.question_number == game.question_number
    assert restored.total_questions == game.total_questions
    assert restored.players == game.players
    assert restored.scores == game.scores
    assert restored.answers == game.answers
    assert restored.deadline == game.deadline
    assert restored.paused_at == game.paused_at
    assert restored.pack.id == "demo"
    assert restored.pack.questions[0].text == "Question 1?"

    # JSON round trip turned user ids into strings in the dict; from_dict
    # must convert them back to ints.
    assert all(isinstance(user_id, int) for user_id in restored.players)

    # The restored game remains usable.
    restored.resume(10.0)
    game.resume(10.0)
    assert restored.remaining(10.0) == game.remaining(10.0)
    assert restored.answer(2, 0, 11.0) is True
    assert game.answer(2, 0, 11.0) is True
    assert restored.close_question(25.0).gained == game.close_question(25.0).gained


def test_illegal_transitions_raise_quiz_error():
    game = Game(1, 10, make_pack(2))
    with pytest.raises(QuizError):
        game.close_question(0.0)
    with pytest.raises(QuizError):
        game.skip(0.0)
    with pytest.raises(QuizError):
        game.pause(0.0)
    with pytest.raises(QuizError):
        game.resume(0.0)

    game.join(1, "Alice")
    game.start(0.0)
    with pytest.raises(QuizError):
        game.start(0.0)  # already started
    with pytest.raises(QuizError):
        game.next_question(0.0)  # not in reveal
    with pytest.raises(QuizError):
        game.resume(0.0)  # not paused
    game.pause(5.0)
    with pytest.raises(QuizError):
        game.pause(6.0)  # already paused


def test_solo_players_with_same_name_do_not_merge():
    from core.packs import Pack, Question
    from core.quiz import Game

    pack = Pack(id="p", title="P", questions=[Question("q", ["a", "b"], 0, None)])
    game = Game(1, 10, pack)
    game.join(1, "Иван", None)
    game.join(2, "Иван", None)
    game.join(3, "Красные", None)
    game.join(4, "Оля", "Красные")
    board = game.team_leaderboard()
    assert len(board) == 4
    assert all(members == 1 for _, _, members in board)
