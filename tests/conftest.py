from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import AppConfig
from app.game.engine import GameEngine
from app.main import create_app
from app.models import Question, QuizPack
from app.pack_store import PackStore


@pytest.fixture
def pack_factory():
    def factory(**overrides) -> QuizPack:
        data = {
            "id": "demo",
            "title": "Демо-пак",
            "timer_seconds": 2,
            "questions": [
                Question(id="q1", order=1, text="Первый вопрос?", answer="Один"),
                Question(id="q2", order=2, text="Второй вопрос?", answer="Два"),
                Question(id="q3", order=3, text="Третий вопрос?", answer="Три"),
            ],
        }
        data.update(overrides)
        return QuizPack(**data)

    return factory


@pytest.fixture
def pack(pack_factory) -> QuizPack:
    return pack_factory()


@pytest.fixture
def config(tmp_path) -> AppConfig:
    return AppConfig(
        data_dir=tmp_path / "quizzes",
        timer_seconds=2,
        min_remaining_ms=50,
    )


@pytest.fixture
def store(config: AppConfig) -> PackStore:
    return PackStore(config.data_dir)


@pytest.fixture
def engine(config: AppConfig, store: PackStore) -> GameEngine:
    return GameEngine(config, store=store)


@pytest.fixture
def app(config: AppConfig, store: PackStore, pack: QuizPack):
    store.save(pack)
    return create_app(config=config, store=store)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client
