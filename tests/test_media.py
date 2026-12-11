from __future__ import annotations


def test_media_file_is_served(client, store) -> None:
    store.save_image("demo", "q1.png", b"image-bytes")
    response = client.get("/media/demo/q1.png")
    assert response.status_code == 200
    assert response.content == b"image-bytes"


def test_missing_media_and_traversal_are_rejected(client) -> None:
    assert client.get("/media/demo/missing.png").status_code == 404
    assert client.get("/media/demo/..%2Fsecret.png").status_code == 404
