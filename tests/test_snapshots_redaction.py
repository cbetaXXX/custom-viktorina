from __future__ import annotations

from app.game.states import GameState
from app.input.base import InputSource


async def test_answer_redaction_and_version(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()

    projector_before = engine.snapshot("projector")
    player_before = engine.snapshot("player", 1)
    host_before = engine.snapshot("host")

    assert projector_before["question"]["correct_answer"] is None
    assert player_before["question"]["correct_answer"] is None
    assert host_before["question"]["correct_answer"] == "Один"

    await engine.submit_buzz(1, InputSource.HOST_UI)
    await engine.verdict_correct()

    projector_after = engine.snapshot("projector")
    player_after = engine.snapshot("player", 1)
    host_after = engine.snapshot("host")

    assert projector_after["question"]["correct_answer"] == "Один"
    assert player_after["question"]["correct_answer"] is None
    assert host_after["question"]["correct_answer"] == "Один"
    assert projector_after["version"] > projector_before["version"]
    assert projector_after["state"] == GameState.ANSWER_REVEALED.value
