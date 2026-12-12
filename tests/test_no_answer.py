from __future__ import annotations

from app.game.states import GameState
from app.input.base import InputSource
from app.models import Question


async def test_no_answer_question_is_playable(engine, pack_factory) -> None:
    pack = pack_factory(
        questions=[
            Question(
                id="open-1",
                order=1,
                text="Назовите любой язык программирования.",
                price=100,
                answer=None,
                category="Открытый вопрос",
            )
        ]
    )

    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()
    await engine.submit_buzz(1, InputSource.PLAYER_PHONE)
    verdict = await engine.verdict_correct()

    assert verdict.ok is True
    assert engine.state == GameState.ANSWER_REVEALED
    assert engine.players[0].score == 100

    projector = engine.snapshot("projector")
    player = engine.snapshot("player", 1)
    host = engine.snapshot("host")

    assert projector["question"]["has_answer"] is False
    assert projector["question"]["correct_answer"] is None
    assert player["question"]["correct_answer"] is None
    assert host["question"]["has_answer"] is False
    assert host["question"]["correct_answer"] is None
