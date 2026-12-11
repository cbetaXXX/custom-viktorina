from __future__ import annotations

from app.game.states import GameState
from app.input.base import InputSource


async def test_rollback_reverts_award_and_preserves_manual_score(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.set_player_name(1, "Аня")
    await engine.adjust_score(1, "set", 50)
    await engine.show_question()
    await engine.open_buzzer()
    await engine.submit_buzz(1, InputSource.HOST_UI)
    await engine.verdict_correct()
    await engine.adjust_score(1, "delta", 10)
    assert engine.players[0].score == 160

    result = await engine.reopen_question()
    assert result.ok is True
    assert engine.state == GameState.BUZZER_OPEN
    assert engine.players[0].score == 60
    assert engine.players[0].name == "Аня"
    assert engine.session.reveal is None
    assert engine.session.winner_slot is None
    assert engine.session.blocked == set()
    assert engine.timer.is_running is True
    assert engine.timer.remaining_ms > 1500
    engine.timer.cancel()


async def test_rollback_reverts_all_wrong_penalties(engine, pack_factory) -> None:
    pack = pack_factory(penalty=50)
    await engine.start_game(pack)
    await engine.adjust_score(1, "set", 100)
    await engine.show_question()
    await engine.open_buzzer()

    for slot in (1, 2, 3):
        await engine.submit_buzz(slot, InputSource.PLAYER_PHONE)
        await engine.verdict_wrong()

    assert engine.state == GameState.ANSWER_REVEALED
    assert engine.players[0].score == 50

    result = await engine.reopen_question()
    assert result.ok is True
    assert engine.state == GameState.BUZZER_OPEN
    assert engine.players[0].score == 100
    assert engine.session.blocked == set()
    assert engine.session.reveal is None
    engine.timer.cancel()


async def test_rollback_requires_revealed_state(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    result = await engine.reopen_question()
    assert result.ok is False
    assert result.code == "INVALID_STATE"
