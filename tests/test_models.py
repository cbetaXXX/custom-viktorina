from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models import CommandResult, Player, Question, QuizPack, Theme


def test_valid_pack_defaults(pack: QuizPack) -> None:
    assert pack.question_count == 3
    assert pack.theme.preset == "classic-dark"
    assert pack.questions[0].price == 100


def test_pack_requires_title(pack_factory) -> None:
    with pytest.raises(ValidationError):
        pack_factory(title="   ")


def test_pack_requires_questions(pack_factory) -> None:
    with pytest.raises(ValidationError):
        pack_factory(questions=[])


def test_question_requires_text_and_answer() -> None:
    with pytest.raises(ValidationError):
        Question(text="   ", answer="Ответ")
    with pytest.raises(ValidationError):
        Question(text="Вопрос", answer="   ")


def test_question_without_answer_is_allowed() -> None:
    question = Question(text="Открытый вопрос", answer=None)
    assert question.answer is None
    assert question.text == "Открытый вопрос"


def test_question_price_positive() -> None:
    with pytest.raises(ValidationError):
        Question(text="Вопрос", answer="Ответ", price=0)


def test_duplicate_question_ids_rejected(pack_factory) -> None:
    with pytest.raises(ValidationError):
        pack_factory(
            questions=[
                Question(id="same", text="Один", answer="1"),
                Question(id="same", text="Два", answer="2"),
            ]
        )


def test_theme_defaults() -> None:
    theme = Theme()
    assert theme.background.type == "color"
    assert theme.typography.font == "sans"


def test_player_slot_range() -> None:
    with pytest.raises(ValidationError):
        Player(slot=4, name="Лишний")
    assert Player(slot=1, name="Аня").score == 0


def test_command_result_defaults() -> None:
    result = CommandResult(ok=True)
    assert result.version == 0
    assert result.code is None
