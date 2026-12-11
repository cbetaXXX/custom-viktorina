from __future__ import annotations

import pytest

from app.game.engine import GameEngine
from app.game.states import GameState
from app.input.base import GameBuzzerInput, InputSource
from app.input.ws_ui import WebSocketUiBuzzerInput


class FakeSerialInput:
    source = InputSource.SERIAL

    def __init__(self) -> None:
        self._sink = None

    def bind(self, sink) -> None:
        self._sink = sink

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        self._sink = None

    async def emit(self, slot: int) -> None:
        await self._sink(
            GameBuzzerInput(
                player_slot=slot,
                source=self.source,
                server_ts=1.0,
            )
        )


@pytest.mark.parametrize("kind", ["fake", "ws"])
async def test_adapter_normalizes_event(kind: str) -> None:
    received: list[GameBuzzerInput] = []

    async def sink(event: GameBuzzerInput) -> None:
        received.append(event)

    if kind == "fake":
        adapter = FakeSerialInput()
        adapter.bind(sink)
        await adapter.emit(2)
    else:
        adapter = WebSocketUiBuzzerInput()
        adapter.bind(sink)
        await adapter.emit(2, InputSource.PLAYER_PHONE)

    assert len(received) == 1
    assert received[0].player_slot == 2
    assert received[0].source in {InputSource.SERIAL, InputSource.PLAYER_PHONE}


@pytest.mark.parametrize("kind", ["fake", "ws"])
async def test_adapter_drives_engine(kind: str, engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()

    if kind == "fake":
        adapter = FakeSerialInput()
        adapter.bind(engine.handle_event)
        await adapter.emit(1)
    else:
        adapter = WebSocketUiBuzzerInput()
        adapter.bind(engine.handle_event)
        await adapter.emit(1, InputSource.PLAYER_PHONE)

    assert engine.state == GameState.PLAYER_ANSWERING
    assert engine.session.winner_slot == 1
    engine.timer.cancel()
