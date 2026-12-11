from __future__ import annotations


def receive_until(ws, predicate, limit: int = 40) -> dict:
    for _ in range(limit):
        message = ws.receive_json()
        if predicate(message):
            return message
    raise AssertionError("Не дождались нужного сообщения")


def command(ws, request_id: str, name: str, args: dict | None = None) -> None:
    ws.send_json(
        {
            "type": "command",
            "id": request_id,
            "name": name,
            "args": args or {},
        }
    )
    receive_until(
        ws,
        lambda message: message.get("type") == "ack"
        and message.get("id") == request_id,
    )


def test_pages_open(client) -> None:
    assert client.get("/projector").status_code == 200
    assert client.get("/host").status_code == 200
    assert client.get("/editor").status_code == 200
    assert client.get("/player/1").status_code == 200
    assert client.get("/player/4").status_code == 404


def test_ws_snapshot_and_start_game(client) -> None:
    with client.websocket_connect("/ws?role=projector") as projector:
        snapshot = projector.receive_json()
        assert snapshot["type"] == "snapshot"
        assert snapshot["state"] == "IDLE"

        with client.websocket_connect("/ws?role=host") as host:
            host.receive_json()
            host.send_json(
                {
                    "type": "command",
                    "id": "start-1",
                    "name": "start_game",
                    "args": {"pack_id": "demo"},
                }
            )
            messages = [host.receive_json(), host.receive_json()]
            assert any(message["type"] == "ack" for message in messages)
            projector_message = projector.receive_json()
            assert projector_message["type"] == "snapshot"
            assert projector_message["state"] == "IDLE"
            assert projector_message["pack"]["id"] == "demo"


def test_player_cannot_run_host_command(client) -> None:
    with client.websocket_connect("/ws?role=player&slot=1") as player:
        player.receive_json()
        player.send_json(
            {
                "type": "command",
                "id": "bad-1",
                "name": "set_player_name",
                "args": {"slot": 1, "name": "Взлом"},
            }
        )
        message = player.receive_json()
        assert message["type"] == "error"
        assert message["code"] == "FORBIDDEN"


def test_latest_player_connection_owns_slot(client) -> None:
    engine = client.app.state.engine
    with client.websocket_connect("/ws?role=host") as host:
        receive_until(host, lambda message: message.get("type") == "snapshot")
        command(host, "start", "start_game", {"pack_id": "demo"})
        command(host, "show", "show_question")
        command(host, "open", "open_buzzer")

        with client.websocket_connect("/ws?role=player&slot=1") as first:
            first_snapshot = receive_until(
                first, lambda message: message.get("type") == "snapshot"
            )
            assert first_snapshot["you"]["active"] is True

            with client.websocket_connect("/ws?role=player&slot=1") as second:
                second_snapshot = receive_until(
                    second, lambda message: message.get("type") == "snapshot"
                )
                assert second_snapshot["you"]["active"] is True

                displaced = receive_until(
                    first,
                    lambda message: message.get("type") == "snapshot"
                    and message.get("you", {}).get("active") is False,
                )
                assert displaced["you"]["can_buzz"] is False

                first.send_json(
                    {
                        "type": "command",
                        "id": "old-buzz",
                        "name": "buzz",
                        "args": {},
                    }
                )
                old_error = receive_until(
                    first, lambda message: message.get("type") == "error"
                )
                assert old_error["code"] == "SLOT_NOT_ACTIVE"

                second.send_json(
                    {
                        "type": "command",
                        "id": "new-buzz",
                        "name": "buzz",
                        "args": {},
                    }
                )
                receive_until(
                    second,
                    lambda message: message.get("type") == "ack"
                    and message.get("id") == "new-buzz",
                )
                assert engine.state.value == "PLAYER_ANSWERING"
                assert engine.session.winner_slot == 1
