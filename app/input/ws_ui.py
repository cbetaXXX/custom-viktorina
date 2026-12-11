from __future__ import annotations

from collections.abc import Awaitable, Callable
from time import perf_counter

from .base import BuzzerInputHandler, GameBuzzerInput, InputSource


class WebSocketUiBuzzerInput(BuzzerInputHandler):
    source = InputSource.HOST_UI

    def __init__(self) -> None:
        self._sink: Callable[[GameBuzzerInput], Awaitable[None]] | None = None

    def bind(self, sink: Callable[[GameBuzzerInput], Awaitable[None]]) -> None:
        self._sink = sink

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        self._sink = None

    async def emit(
        self, slot: int, source: InputSource = InputSource.PLAYER_PHONE
    ) -> None:
        if self._sink is None:
            raise RuntimeError("BuzzerInputHandler не привязан к обработчику")
        await self._sink(
            GameBuzzerInput(
                player_slot=slot,
                source=source,
                server_ts=perf_counter(),
            )
        )
