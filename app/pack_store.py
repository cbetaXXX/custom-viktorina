from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import QuizPack

PACK_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class PackStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.media_root = self.root / "media"
        self.media_root.mkdir(parents=True, exist_ok=True)

    def _validate_pack_id(self, pack_id: str) -> str:
        if not isinstance(pack_id, str) or not PACK_ID_RE.match(pack_id):
            raise ValueError("Некорректный идентификатор пака")
        return pack_id

    def _pack_path(self, pack_id: str) -> Path:
        return self.root / f"{self._validate_pack_id(pack_id)}.json"

    def _media_dir(self, pack_id: str) -> Path:
        return self.media_root / self._validate_pack_id(pack_id)

    def _safe_filename(self, filename: str) -> str:
        name = str(filename or "")
        if not name or name in {".", ".."}:
            raise ValueError("Некорректное имя файла")
        if Path(name).name != name or "/" in name or "\\" in name:
            raise ValueError("Имя файла не должно содержать путь")
        if Path(name).is_absolute():
            raise ValueError("Абсолютный путь запрещён")
        return name

    def list_packs(self) -> list[dict[str, Any]]:
        packs: list[dict[str, Any]] = []
        for path in sorted(self.root.glob("*.json")):
            try:
                pack = QuizPack.model_validate_json(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            packs.append(
                {
                    "id": pack.id,
                    "title": pack.title,
                    "question_count": pack.question_count,
                    "updated_at": pack.updated_at.isoformat(),
                }
            )
        return packs

    def load(self, pack_id: str) -> QuizPack:
        path = self._pack_path(pack_id)
        if not path.is_file():
            raise FileNotFoundError(f"Пак {pack_id} не найден")
        return QuizPack.model_validate_json(path.read_text(encoding="utf-8"))

    def save(self, pack: QuizPack) -> QuizPack:
        path = self._pack_path(pack.id)
        self._validate_pack_id(pack.id)
        pack.updated_at = datetime.now(timezone.utc)
        payload = pack.model_dump(mode="json")

        fd, tmp_name = tempfile.mkstemp(
            dir=self.root, prefix=f".{pack.id}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        return pack

    def delete(self, pack_id: str) -> None:
        path = self._pack_path(pack_id)
        if not path.is_file():
            raise FileNotFoundError(f"Пак {pack_id} не найден")
        path.unlink()
        shutil.rmtree(self._media_dir(pack_id), ignore_errors=True)

    def _unique_id(self, base: str) -> str:
        candidate = f"{base}-copy"
        index = 2
        while self._pack_path(candidate).exists():
            candidate = f"{base}-copy-{index}"
            index += 1
        return candidate

    def duplicate(self, pack_id: str) -> QuizPack:
        pack = self.load(pack_id)
        new_id = self._unique_id(pack.id)
        source_media = self._media_dir(pack.id)
        target_media = self._media_dir(new_id)
        if source_media.is_dir():
            shutil.copytree(source_media, target_media)
        pack.id = new_id
        pack.created_at = datetime.now(timezone.utc)
        return self.save(pack)

    def export_json(self, pack_id: str) -> dict[str, Any]:
        return self.load(pack_id).model_dump(mode="json")

    def import_json(self, payload: dict[str, Any] | QuizPack) -> QuizPack:
        pack = payload if isinstance(payload, QuizPack) else QuizPack.model_validate(payload)
        if self._pack_path(pack.id).exists():
            old_id = pack.id
            pack.id = self._unique_id(old_id)
            source_media = self._media_dir(old_id)
            if source_media.is_dir():
                shutil.copytree(source_media, self._media_dir(pack.id))
            pack.created_at = datetime.now(timezone.utc)
        return self.save(pack)

    def media_path(self, pack_id: str, filename: str) -> Path:
        return self._media_dir(pack_id) / self._safe_filename(filename)

    def media_url(self, pack_id: str, filename: str) -> str:
        self._validate_pack_id(pack_id)
        name = self._safe_filename(filename)
        return f"/media/{pack_id}/{name}"

    def save_image(self, pack_id: str, filename: str, data: bytes) -> str:
        name = self._safe_filename(filename)
        path = self._media_dir(pack_id) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return name
