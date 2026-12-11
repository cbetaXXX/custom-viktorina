from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

router = APIRouter()


@router.get("/media/{pack_id}/{filename}")
def get_media(pack_id: str, filename: str, request: Request) -> FileResponse:
    try:
        path = request.app.state.store.media_path(pack_id, filename)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Файл не найден") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Файл не найден")
    return FileResponse(path)
