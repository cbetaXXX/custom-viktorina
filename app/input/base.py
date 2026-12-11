from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class InputSource(str, Enum):
    HOST_UI = "HOST_UI"
    PLAYER_PHONE = "PLAYER_PHONE"
    SERIAL = "SERIAL"
    HTTP = "HTTP"


@dataclass(frozen=True, slots=True)
class GameBuzzerInput:
    player_slot: int
    source: InputSource
    server_ts: float
    seq: int = 0


class BuzzerInputHandler(Protocol):
    source: InputSource

    def bind(self, sink: Callable[[GameBuzzerInput], Awaitable[None]]) -> None: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...
