from __future__ import annotations

from app.game.states import ALLOWED, Command, GameState


async def test_invalid_verdict_is_rejected(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    version = engine.session.version
    result = await engine.verdict_correct()
    assert result.ok is False
    assert result.code == "INVALID_STATE"
    assert engine.session.version == version
    assert engine.state == GameState.QUESTION_SHOWN


def test_allowed_table_covers_all_states() -> None:
    assert Command.OPEN_BUZZER in ALLOWED
    assert GameState.BUZZER_OPEN in ALLOWED[Command.BUZZ]
    assert GameState.QUESTION_SHOWN not in ALLOWED[Command.BUZZ]
