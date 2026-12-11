from __future__ import annotations

from typing import Any
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from .. import themes
from ..models import QuizPack, Theme

router = APIRouter()

MAX_IMAGE_BYTES = 5 * 1024 * 1024


def _store(request: Request):
    return request.app.state.store


def _check_theme(pack: QuizPack) -> None:
    errors = themes.validate_theme(pack.theme)
    if errors:
        raise HTTPException(status_code=400, detail="; ".join(errors))


def _image_extension(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


@router.get("/themes")
def list_themes() -> list[dict[str, Any]]:
    return themes.presets_payload()


@router.post("/themes/validate")
def validate_theme(theme: Theme) -> dict[str, list[str]]:
    return {"errors": themes.validate_theme(theme)}


@router.get("/quizzes")
def list_quizzes(request: Request) -> list[dict[str, Any]]:
    return _store(request).list_packs()


@router.post("/quizzes", status_code=201)
def create_quiz(pack: QuizPack, request: Request) -> dict[str, Any]:
    _check_theme(pack)
    try:
        saved = _store(request).save(pack)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return saved.model_dump(mode="json")


@router.get("/quizzes/{pack_id}")
def get_quiz(pack_id: str, request: Request) -> dict[str, Any]:
    try:
        return _store(request).load(pack_id).model_dump(mode="json")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Пак не найден") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/quizzes/{pack_id}")
def update_quiz(pack_id: str, pack: QuizPack, request: Request) -> dict[str, Any]:
    updated = pack.model_copy(update={"id": pack_id})
    _check_theme(updated)
    try:
        saved = _store(request).save(updated)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return saved.model_dump(mode="json")


@router.delete("/quizzes/{pack_id}")
def delete_quiz(pack_id: str, request: Request) -> dict[str, bool]:
    try:
        _store(request).delete(pack_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Пак не найден") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/quizzes/{pack_id}/duplicate")
def duplicate_quiz(pack_id: str, request: Request) -> dict[str, Any]:
    try:
        saved = _store(request).duplicate(pack_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Пак не найден") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return saved.model_dump(mode="json")


@router.get("/quizzes/{pack_id}/export")
def export_quiz(pack_id: str, request: Request) -> JSONResponse:
    try:
        payload = _store(request).export_json(pack_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Пак не найден") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(payload)


@router.post("/quizzes/import", status_code=201)
def import_quiz(payload: dict[str, Any], request: Request) -> dict[str, Any]:
    try:
        pack = QuizPack.model_validate(payload)
        _check_theme(pack)
        saved = _store(request).import_json(pack)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Импорт отклонён: {exc}") from exc
    return saved.model_dump(mode="json")


@router.post("/quizzes/{pack_id}/images")
async def upload_image(
    pack_id: str,
    request: Request,
    file: UploadFile = File(...),
) -> dict[str, str]:
    store = _store(request)
    try:
        store.load(pack_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Пак не найден") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Файл больше 5 МБ")
    extension = _image_extension(data)
    if extension is None:
        raise HTTPException(
            status_code=400, detail="Поддерживаются только PNG, JPEG и WebP"
        )
    filename = f"{uuid4().hex}.{extension}"
    saved_name = store.save_image(pack_id, filename, data)
    return {"filename": saved_name, "url": store.media_url(pack_id, saved_name)}
