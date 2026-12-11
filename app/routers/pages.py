from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

BASE_DIR = Path(__file__).resolve().parents[2]
TEMPLATES = BASE_DIR / "templates"

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def index() -> str:
    return """<!doctype html>
<html lang="ru">
<head><meta charset="utf-8"><title>Custom Viktorina</title></head>
<body>
<h1>Custom Viktorina</h1>
<ul>
<li><a href="/projector">Проектор</a></li>
<li><a href="/host">Пульт ведущего</a></li>
<li><a href="/player/1">Игрок 1</a></li>
<li><a href="/editor">Конструктор</a></li>
</ul>
</body></html>"""


def _page(name: str) -> FileResponse:
    path = TEMPLATES / name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Страница не найдена")
    return FileResponse(path)


@router.get("/projector")
def projector_page() -> FileResponse:
    return _page("projector.html")


@router.get("/host")
def host_page() -> FileResponse:
    return _page("host.html")


@router.get("/editor")
def editor_page() -> FileResponse:
    return _page("editor.html")


@router.get("/player/{slot}")
def player_page(slot: int) -> FileResponse:
    if slot not in (1, 2, 3):
        raise HTTPException(status_code=404, detail="Игровой слот не найден")
    return _page("player.html")
