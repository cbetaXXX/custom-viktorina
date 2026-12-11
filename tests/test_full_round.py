from __future__ import annotations

from app.game.states import GameState


def receive_until(ws, message_type: str, limit: int = 20) -> dict:
    for _ in range(limit):
        message = ws.receive_json()
        if message.get("type") == message_type:
            return message
    raise AssertionError(f"Не дождались сообщения {message_type}")


def command(ws, request_id: str, name: str, args: dict | None = None) -> None:
    ws.send_json(
        {
            "type": "command",
            "id": request_id,
            "name": name,
            "args": args or {},
        }
    )
    receive_until(ws, "ack")


def test_full_manual_round_over_ws(client) -> None:
    engine = client.app.state.engine
    with client.websocket_connect("/ws?role=host") as host:
        receive_until(host, "snapshot")

        command(host, "start", "start_game", {"pack_id": "demo"})
        assert engine.state == GameState.IDLE

        for index, slot in enumerate((1, 2, 3), start=1):
            if index == 1:
                command(host, "show-1", "show_question")
            command(host, f"open-{index}", "open_buzzer")
            command(host, f"buzz-{index}", "buzz", {"slot": slot})
            command(host, f"correct-{index}", "verdict", {"correct": True})
            if index < 3:
                command(host, f"next-{index}", "next_question")

        assert [player.score for player in engine.players] == [100, 100, 100]

        command(host, "finish", "finish_game")
        assert engine.state == GameState.FINISHED

        command(host, "new-game", "new_game", {"keep_names": True})
        assert engine.state == GameState.IDLE
        assert all(player.score == 0 for player in engine.players)
