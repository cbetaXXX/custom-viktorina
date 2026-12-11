from __future__ import annotations

import asyncio

from app.game.states import GameState
from app.input.base import InputSource


async def test_only_one_buzz_wins(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()

    results = await asyncio.gather(
        *[
            engine.submit_buzz((index % 3) + 1, InputSource.PLAYER_PHONE)
            for index in range(200)
        ]
    )

    assert sum(1 for result in results if result.ok) == 1
    assert engine.state == GameState.PLAYER_ANSWERING
    assert engine.session.winner_slot in (1, 2, 3)
    assert engine.session.blocked == set()

    first_verdict = await engine.verdict_correct()
    assert first_verdict.ok is True
    score = engine.players[engine.session.winner_slot - 1].score

    second_verdict = await engine.verdict_correct()
    assert second_verdict.ok is False
    assert engine.players[engine.session.winner_slot - 1].score == score
