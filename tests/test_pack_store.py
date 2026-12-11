from __future__ import annotations

import json
import os

import pytest

from app.pack_store import PackStore


def test_save_and_load(pack, store: PackStore) -> None:
    saved = store.save(pack)
    assert saved.id == "demo"
    loaded = store.load("demo")
    assert loaded.title == "Демо-пак"
    assert loaded.question_count == 3


def test_list_packs_skips_broken_json(pack, store: PackStore) -> None:
    store.save(pack)
    (store.root / "broken.json").write_text("{not json", encoding="utf-8")
    items = store.list_packs()
    assert [item["id"] for item in items] == ["demo"]
    assert items[0]["question_count"] == 3


def test_atomic_save_preserves_old_file(pack, store: PackStore, monkeypatch) -> None:
    store.save(pack)
    old_title = store.load("demo").title
    pack.title = "Новое название"

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        store.save(pack)
    assert store.load("demo").title == old_title


def test_media_path_rejects_traversal(store: PackStore) -> None:
    for bad in ("../secret", "sub/file.png", "C:\\secret.png", ".."):
        with pytest.raises(ValueError):
            store.media_path("demo", bad)


def test_media_url(store: PackStore) -> None:
    assert store.media_url("demo", "q1.png") == "/media/demo/q1.png"


def test_duplicate_copies_media(pack, store: PackStore) -> None:
    store.save(pack)
    store.save_image("demo", "q1.png", b"image")
    copy = store.duplicate("demo")
    assert copy.id != "demo"
    assert store.media_path(copy.id, "q1.png").is_file()


def test_import_collision_creates_copy(pack, store: PackStore) -> None:
    store.save(pack)
    imported = store.import_json(pack.model_dump(mode="json"))
    assert imported.id != "demo"
    assert store.load("demo").title == "Демо-пак"
    assert store.load(imported.id).title == "Демо-пак"


def test_export_returns_dict(pack, store: PackStore) -> None:
    store.save(pack)
    payload = store.export_json("demo")
    assert payload["id"] == "demo"
    assert len(payload["questions"]) == 3
    json.dumps(payload)
