import pytest

from core.packs import PackError, load_pack, list_packs


def write_pack(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


VALID = """\
title: Demo
questions:
  - q: "First?"
    options: [one, two, three]
    correct: 0
    explanation: because
  - q: "Second?"
    options: [a, b]
    correct: 1
"""


def test_load_valid_pack(tmp_path):
    path = write_pack(tmp_path, "demo.yaml", VALID)
    pack = load_pack(path)
    assert pack.id == "demo"
    assert pack.title == "Demo"
    assert len(pack.questions) == 2
    assert pack.questions[0].correct == 0
    assert pack.questions[0].explanation == "because"
    assert pack.questions[1].options == ["a", "b"]


def test_id_is_file_stem(tmp_path):
    path = write_pack(tmp_path, "my-quiz.yml", VALID)
    assert load_pack(path).id == "my-quiz"


@pytest.mark.parametrize(
    "body, expected_substring",
    [
        # fewer than 2 options
        (
            "title: T\nquestions:\n  - q: Q\n    options: [only]\n    correct: 0\n",
            "between 2 and 6 options",
        ),
        # more than 6 options
        (
            "title: T\nquestions:\n  - q: Q\n    options: [a, b, c, d, e, f, g]\n    correct: 0\n",
            "between 2 and 6 options",
        ),
        # empty option
        (
            "title: T\nquestions:\n  - q: Q\n    options: [a, '']\n    correct: 0\n",
            "option 1",
        ),
        # correct index out of range
        (
            "title: T\nquestions:\n  - q: Q\n    options: [a, b]\n    correct: 5\n",
            "correct must be an index",
        ),
        # empty question text
        (
            "title: T\nquestions:\n  - q: ' '\n    options: [a, b]\n    correct: 0\n",
            "text must be a non-empty string",
        ),
    ],
)
def test_pack_validation_errors(tmp_path, body, expected_substring):
    path = write_pack(tmp_path, "bad.yaml", body)
    with pytest.raises(PackError) as excinfo:
        load_pack(path)
    message = str(excinfo.value)
    assert "bad.yaml" in message
    assert "question 1" in message
    assert expected_substring in message


def test_no_questions_error_has_no_question_number(tmp_path):
    path = write_pack(tmp_path, "bad.yaml", "title: T\nquestions: []\n")
    with pytest.raises(PackError) as excinfo:
        load_pack(path)
    assert "bad.yaml" in str(excinfo.value)


def test_question_number_reported_for_later_question(tmp_path):
    path = write_pack(
        tmp_path,
        "bad.yaml",
        "title: T\nquestions:\n  - q: Q1\n    options: [a, b]\n    correct: 0\n"
        "  - q: Q2\n    options: [a]\n    correct: 0\n",
    )
    with pytest.raises(PackError) as excinfo:
        load_pack(path)
    assert "question 2" in str(excinfo.value)


def test_list_packs_sorted_and_filtered(tmp_path):
    (tmp_path / "b.yaml").write_text(VALID, encoding="utf-8")
    (tmp_path / "a.yml").write_text(VALID, encoding="utf-8")
    (tmp_path / "c.yaml").write_text(VALID, encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not a pack", encoding="utf-8")
    (tmp_path / "sub").mkdir()

    packs = list_packs(tmp_path)
    assert [pack.id for pack in packs] == ["a", "b", "c"]
