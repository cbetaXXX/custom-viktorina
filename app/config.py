from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_WATERMARK = "created by cbetaXXX"


@dataclass(frozen=True, slots=True)
class AppConfig:
    watermark: str = DEFAULT_WATERMARK
    timer_seconds: int = 30
    score_step: int = 10
    default_price: int = 100
    penalty: int = 0
    sound_enabled: bool = True
    min_remaining_ms: int = 250
    data_dir: Path = Path("data/quizzes")
    host: str = "0.0.0.0"
    port: int = 8000

    @classmethod
    def load(cls, env: Mapping[str, str] | None = None) -> "AppConfig":
        source = os.environ if env is None else env

        def as_int(name: str, default: int, minimum: int = 0) -> int:
            try:
                value = int(source.get(name, default))
            except (TypeError, ValueError):
                return default
            return value if value >= minimum else default

        watermark = (source.get("WATERMARK_TEXT") or "").strip() or DEFAULT_WATERMARK
        sound = str(source.get("SOUND_ENABLED", "true")).strip().lower()
        data_dir = Path((source.get("DATA_DIR") or "data/quizzes").strip() or "data/quizzes")

        return cls(
            watermark=watermark,
            timer_seconds=as_int("QUIZ_TIMER_SECONDS", 30, 1),
            score_step=as_int("SCORE_STEP", 10, 1),
            default_price=as_int("DEFAULT_PRICE", 100, 1),
            penalty=as_int("PENALTY", 0, 0),
            sound_enabled=sound in {"1", "true", "yes", "on"},
            min_remaining_ms=as_int("MIN_REMAINING_MS", 250, 0),
            data_dir=data_dir,
            host=(source.get("HOST") or "0.0.0.0").strip() or "0.0.0.0",
            port=as_int("PORT", 8000, 1),
        )
