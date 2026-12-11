from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable


class RoundTimer:
    def __init__(
        self,
        min_remaining_ms: int = 250,
        on_expire: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.min_remaining_ms = min_remaining_ms
        self.on_expire = on_expire
        self._task: asyncio.Task[None] | None = None
        self._generation = 0
        self._running = False
        self._remaining_ms = 0
        self._deadline = 0.0

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def remaining_ms(self) -> int:
        if not self._running:
            return self._remaining_ms
        loop = asyncio.get_running_loop()
        return max(0, int((self._deadline - loop.time()) * 1000))

    def start(self, seconds: float) -> None:
        self._start_ms(max(1, int(seconds * 1000)))

    def _start_ms(self, remaining_ms: int) -> None:
        self._stop()
        self._generation += 1
        generation = self._generation
        self._running = True
        self._remaining_ms = remaining_ms
        loop = asyncio.get_running_loop()
        self._deadline = loop.time() + remaining_ms / 1000
        self._task = asyncio.create_task(self._run(generation, remaining_ms / 1000))

    async def _run(self, generation: int, seconds: float) -> None:
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            return
        if generation != self._generation or not self._running:
            return
        self._running = False
        self._remaining_ms = 0
        self._task = None
        if self.on_expire is not None:
            await self.on_expire()

    def pause(self) -> int:
        if not self._running:
            return self._remaining_ms
        remaining = self.remaining_ms
        self._stop()
        self._remaining_ms = remaining
        return remaining

    def resume(self, remaining_ms: int) -> bool:
        if remaining_ms < self.min_remaining_ms:
            return False
        self._start_ms(remaining_ms)
        return True

    def cancel(self) -> None:
        self._stop()
        self._remaining_ms = 0

    def reset(self, seconds: float) -> None:
        self._stop()
        self._remaining_ms = max(0, int(seconds * 1000))

    def _stop(self) -> None:
        self._generation += 1
        if self._task is not None:
            self._task.cancel()
            self._task = None
        self._running = False
