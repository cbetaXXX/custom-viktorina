from __future__ import annotations

import asyncio

import pytest

from app.game.states import GameState
from app.game.timer import RoundTimer
from app.input.base import InputSource


async def test_timer_pause_and_resume() -> None:
    expired = asyncio.Event()

    async def on_expire() -> None:
        expired.set()

    timer = RoundTimer(min_remaining_ms=50, on_expire=on_expire)
    timer.start(0.2)
    await asyncio.sleep(0.05)
    remaining = timer.pause()
    assert 0 < remaining <= 200
    assert timer.is_running is False
    assert timer.resume(remaining) is True
    await asyncio.wait_for(expired.wait(), timeout=1.0)


def test_timer_rejects_too_short_resume() -> None:
    timer = RoundTimer(min_remaining_ms=50)
    assert timer.resume(10) is False


async def test_timer_expiry_reveals_timeout(engine, pack_factory, config) -> None:
    pack = pack_factory(timer_seconds=1)
    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()
    await asyncio.sleep(1.05)
    assert engine.state == GameState.ANSWER_REVEALED
    assert engine.session.reveal["outcome"] == "TIMEOUT"


async def test_wrong_verdict_resumes_timer(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()
    await engine.submit_buzz(2, InputSource.PLAYER_PHONE)
    result = await engine.verdict_wrong()
    assert result.ok is True
    assert engine.state == GameState.BUZZER_OPEN
    assert engine.timer.is_running is True
    engine.timer.cancel()
