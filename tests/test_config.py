from __future__ import annotations

from app.config import AppConfig


def test_config_defaults() -> None:
    config = AppConfig.load({})
    assert config.watermark == "created by cbetaXXX"
    assert config.timer_seconds == 30
    assert config.score_step == 10
    assert config.default_price == 100
    assert config.penalty == 0
    assert config.sound_enabled is True
    assert config.min_remaining_ms == 250


def test_config_env_overrides() -> None:
    config = AppConfig.load(
        {
            "WATERMARK_TEXT": "  ",
            "QUIZ_TIMER_SECONDS": "45",
            "SCORE_STEP": "25",
            "DEFAULT_PRICE": "200",
            "PENALTY": "50",
            "SOUND_ENABLED": "false",
            "MIN_REMAINING_MS": "100",
            "DATA_DIR": "custom/quizzes",
            "HOST": "127.0.0.1",
            "PORT": "9000",
        }
    )
    assert config.watermark == "created by cbetaXXX"
    assert config.timer_seconds == 45
    assert config.score_step == 25
    assert config.default_price == 200
    assert config.penalty == 50
    assert config.sound_enabled is False
    assert config.min_remaining_ms == 100
    assert str(config.data_dir).replace("\\", "/") == "custom/quizzes"
    assert config.host == "127.0.0.1"
    assert config.port == 9000


def test_config_invalid_values_fall_back() -> None:
    config = AppConfig.load(
        {
            "QUIZ_TIMER_SECONDS": "0",
            "SCORE_STEP": "nope",
            "PORT": "-1",
            "SOUND_ENABLED": "maybe",
        }
    )
    assert config.timer_seconds == 30
    assert config.score_step == 10
    assert config.port == 8000
    assert config.sound_enabled is False
