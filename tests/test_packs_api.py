from __future__ import annotations


def test_health(client) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_list_has_demo(client) -> None:
    response = client.get("/api/quizzes")
    assert response.status_code == 200
    items = response.json()
    assert any(item["id"] == "demo" for item in items)


def test_crud_pack(client, pack) -> None:
    payload = pack.model_dump(mode="json")
    payload["id"] = "new-pack"
    payload["title"] = "Новый пак"

    created = client.post("/api/quizzes", json=payload)
    assert created.status_code == 201
    assert created.json()["id"] == "new-pack"

    fetched = client.get("/api/quizzes/new-pack")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Новый пак"

    payload["title"] = "Изменённый пак"
    updated = client.put("/api/quizzes/new-pack", json=payload)
    assert updated.status_code == 200
    assert updated.json()["title"] == "Изменённый пак"

    deleted = client.delete("/api/quizzes/new-pack")
    assert deleted.status_code == 200
    assert client.get("/api/quizzes/new-pack").status_code == 404


def test_export_and_import_collision(client) -> None:
    exported = client.get("/api/quizzes/demo/export")
    assert exported.status_code == 200
    payload = exported.json()
    assert payload["id"] == "demo"

    imported = client.post("/api/quizzes/import", json=payload)
    assert imported.status_code == 201
    assert imported.json()["id"] != "demo"


def test_invalid_import_is_rejected(client) -> None:
    response = client.post("/api/quizzes/import", json={"id": "broken"})
    assert response.status_code == 400


def test_themes_api(client) -> None:
    presets = client.get("/api/themes")
    assert presets.status_code == 200
    assert len(presets.json()) >= 5

    validated = client.post(
        "/api/themes/validate", json=presets.json()[0]["theme"]
    )
    assert validated.status_code == 200
    assert validated.json()["errors"] == []


def test_invalid_theme_is_not_saved(client, pack) -> None:
    payload = pack.model_dump(mode="json")
    payload["id"] = "bad-theme"
    payload["theme"]["colors"]["text"] = "#777777"
    payload["theme"]["colors"]["accent"] = "#777777"
    payload["theme"]["colors"]["timer"] = "#777777"
    payload["theme"]["colors"]["card_bg"] = "#888888"
    payload["theme"]["colors"]["card_text"] = "#999999"
    response = client.post("/api/quizzes", json=payload)
    assert response.status_code == 400
    assert "Контраст" in response.json()["detail"]


def test_upload_image(client) -> None:
    png = b"\x89PNG\r\n\x1a\n" + b"fake-image"
    response = client.post(
        "/api/quizzes/demo/images",
        files={"file": ("question.png", png, "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["filename"].endswith(".png")
    assert client.get(response.json()["url"]).status_code == 200

    bad = client.post(
        "/api/quizzes/demo/images",
        files={"file": ("bad.txt", b"hello", "text/plain")},
    )
    assert bad.status_code == 400

