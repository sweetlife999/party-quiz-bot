"""Question pack loading and validation.

Packs are stored as YAML files with the shape::

    title: Some quiz
    questions:
      - q: Question text
        options:
          - First option
          - Second option
        correct: 0        # 0-based index into options
        explanation: Why? # optional
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


class PackError(Exception):
    """Raised when a question pack file is invalid."""


@dataclass(frozen=True)
class Question:
    text: str
    options: list[str]
    correct: int
    explanation: str | None = None


@dataclass(frozen=True)
class Pack:
    id: str
    title: str
    questions: list[Question]


def _validate_question(raw, filename: str, number: int) -> Question:
    if not isinstance(raw, dict):
        raise PackError(f"{filename}: question {number}: must be a mapping")

    text = raw.get("q")
    if not isinstance(text, str) or not text.strip():
        raise PackError(f"{filename}: question {number}: text must be a non-empty string")

    options = raw.get("options")
    if not isinstance(options, list) or not (2 <= len(options) <= 6):
        raise PackError(
            f"{filename}: question {number}: must have between 2 and 6 options"
        )

    for idx, option in enumerate(options):
        if not isinstance(option, str) or not option.strip():
            raise PackError(
                f"{filename}: question {number}: option {idx} must be a non-empty string"
            )

    correct = raw.get("correct")
    if (
        not isinstance(correct, int)
        or isinstance(correct, bool)
        or not (0 <= correct < len(options))
    ):
        raise PackError(
            f"{filename}: question {number}: correct must be an index in range(0, {len(options)})"
        )

    explanation = raw.get("explanation")
    if explanation is not None and not isinstance(explanation, str):
        raise PackError(f"{filename}: question {number}: explanation must be a string or omitted")

    return Question(
        text=text.strip(),
        options=[option.strip() for option in options],
        correct=correct,
        explanation=explanation,
    )


def load_pack(path: str | Path) -> Pack:
    """Load and validate a single pack from a YAML file.

    The pack id is the file stem (name without extension).
    """
    path = Path(path)

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise PackError(f"{path.name}: invalid YAML: {exc}") from exc

    if not isinstance(data, dict):
        raise PackError(f"{path.name}: top-level value must be a mapping")

    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        raise PackError(f"{path.name}: title must be a non-empty string")

    raw_questions = data.get("questions")
    if not isinstance(raw_questions, list) or len(raw_questions) == 0:
        raise PackError(f"{path.name}: at least 1 question is required")

    questions = [
        _validate_question(raw, path.name, number)
        for number, raw in enumerate(raw_questions, start=1)
    ]

    return Pack(id=path.stem, title=title.strip(), questions=questions)


def list_packs(directory: str | Path) -> list[Pack]:
    """Load all *.yaml/*.yml packs in a directory, sorted by pack id."""
    directory = Path(directory)
    packs: list[Pack] = []

    for path in directory.iterdir():
        if path.is_file() and path.suffix.lower() in (".yaml", ".yml"):
            packs.append(load_pack(path))

    packs.sort(key=lambda pack: pack.id)
    return packs
