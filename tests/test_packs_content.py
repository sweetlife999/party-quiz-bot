"""Content checks for the real question packs shipped in packs/."""

from pathlib import Path

from core.packs import load_pack, list_packs

PACKS_DIR = Path(__file__).resolve().parents[1] / "packs"


def test_every_pack_file_loads_individually():
    for path in sorted(PACKS_DIR.iterdir()):
        if path.suffix.lower() not in (".yaml", ".yml"):
            continue
        pack = load_pack(path)
        assert pack.title


def test_pack_ids_are_the_expected_three():
    packs = list_packs(PACKS_DIR)
    assert [pack.id for pack in packs] == ["erudit", "novy_god", "ofis"]


def test_each_pack_has_15_questions_with_4_options_and_explanations():
    packs = list_packs(PACKS_DIR)
    assert len(packs) == 3
    for pack in packs:
        assert len(pack.questions) == 15, pack.id
        for question in pack.questions:
            assert len(question.options) == 4, f"{pack.id}: {question.text}"
            assert question.explanation, f"{pack.id}: {question.text}"
