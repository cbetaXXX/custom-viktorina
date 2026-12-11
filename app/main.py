from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import AppConfig
from .game.engine import GameEngine
from .pack_store import PackStore
from .realtime import SnapshotHub
from .routers import media, packs, pages, ws

BASE_DIR = Path(__file__).resolve().parents[1]


def create_app(
    config: AppConfig | None = None,
    store: PackStore | None = None,
    engine: GameEngine | None = None,
) -> FastAPI:
    app_config = config or AppConfig.load()
    app_store = store or PackStore(app_config.data_dir)
    app_engine = engine or GameEngine(app_config, store=app_store)
    hub = SnapshotHub()
    app_engine.hub = hub

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await app.state.engine.shutdown()

    app = FastAPI(title="Custom Viktorina", lifespan=lifespan)
    app.state.config = app_config
    app.state.store = app_store
    app.state.engine = app_engine
    app.state.hub = hub

    app.include_router(pages.router)
    app.include_router(ws.router)
    app.include_router(media.router)
    app.include_router(packs.router, prefix="/api")
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
