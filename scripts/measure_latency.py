from __future__ import annotations

import asyncio
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import AppConfig
from app.game.engine import GameEngine
from app.input.base import InputSource
from app.models import Question, QuizPack


class BenchHub:
    """Имитирует три role-снапшота и их JSON-сериализацию."""

    def __init__(self) -> None:
        self.publishes = 0

    def publish(self, engine: GameEngine) -> None:
        payloads = [
            engine.snapshot("host"),
            engine.snapshot("projector"),
            engine.snapshot("player", 1),
        ]
        for payload in payloads:
            json.dumps(payload, ensure_ascii=False)
        self.publishes += 1

    def counts(self) -> dict:
        return {
            "host": 1,
            "projector": 1,
            "players": {"1": True, "2": False, "3": False},
        }


def percentile(values: list[float], ratio: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(ratio * len(ordered)) - 1))
    return ordered[index]


async def main() -> int:
    config = AppConfig(timer_seconds=60, min_remaining_ms=50)
    engine = GameEngine(config, store=None)
    engine.hub = BenchHub()
    pack = QuizPack(
        id="bench",
        title="Benchmark",
        timer_seconds=60,
        questions=[
            Question(
                id="q1",
                text="Проверка задержки нажатия?",
                answer="Да",
            )
        ],
    )

    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()

    async def one_buzz() -> tuple[bool, float]:
        started = time.perf_counter()
        result = await engine.submit_buzz(1, InputSource.HOST_UI)
        elapsed_ms = (time.perf_counter() - started) * 1000
        await engine.reset_buzzers()
        return result.ok, elapsed_ms

    for _ in range(10):
        await one_buzz()

    latencies: list[float] = []
    for _ in range(200):
        accepted, elapsed_ms = await one_buzz()
        if not accepted:
            print("Не удалось измерить: buzz отклонён")
            engine.timer.cancel()
            return 1
        latencies.append(elapsed_ms)

    engine.timer.cancel()

    p50 = percentile(latencies, 0.50)
    p95 = percentile(latencies, 0.95)
    p99 = percentile(latencies, 0.99)
    maximum = max(latencies)

    print(f"samples={len(latencies)}")
    print(f"p50={p50:.3f} ms")
    print(f"p95={p95:.3f} ms")
    print(f"p99={p99:.3f} ms")
    print(f"max={maximum:.3f} ms")

    if p95 >= 50 or maximum >= 100:
        print("FAIL: задержка превышает бюджет 50/100 мс")
        return 1
    print("OK: задержка в пределах бюджета")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
