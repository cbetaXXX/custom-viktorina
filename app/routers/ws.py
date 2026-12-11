from __future__ import annotations

import asyncio
import contextlib
import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..models import CommandResult

router = APIRouter()

VALID_ROLES = {"host", "projector", "player"}


@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket, role: str = "projector", slot: int | None = None
) -> None:
    if role not in VALID_ROLES:
        await websocket.close(code=1008)
        return
    if role == "player" and slot not in (1, 2, 3):
        await websocket.close(code=1008)
        return
    if role != "player":
        slot = None

    await websocket.accept()
    engine = websocket.app.state.engine
    hub = websocket.app.state.hub
    previous = hub.player_connection(slot) if role == "player" and slot else None
    connection = hub.connect(websocket, role, slot)
    writer = asyncio.create_task(connection.writer())
    if previous is not None and previous is not connection:
        hub.enqueue_snapshot(previous, engine)
    hub.enqueue_snapshot(connection, engine)

    try:
        while True:
            try:
                data = await websocket.receive_json()
            except json.JSONDecodeError:
                hub.enqueue(
                    connection,
                    {
                        "type": "error",
                        "id": None,
                        "ok": False,
                        "code": "INVALID_JSON",
                        "message": "Ожидается JSON-сообщение",
                    },
                )
                continue

            if not isinstance(data, dict):
                continue

            if data.get("type") == "ping":
                hub.enqueue(connection, {"type": "pong"})
                continue

            if data.get("type") != "command":
                continue

            request_id = data.get("id")
            name = str(data.get("name") or "")
            args: dict[str, Any] = data.get("args") or {}
            if role == "player" and not connection.slot_active:
                result = CommandResult(
                    ok=False,
                    code="SLOT_NOT_ACTIVE",
                    message="Слот занят другим устройством",
                    version=engine.session.version,
                )
            else:
                result = await engine.execute(name, role, slot, args)
            if result.ok:
                hub.enqueue(
                    connection,
                    {
                        "type": "ack",
                        "id": request_id,
                        "ok": True,
                        "version": result.version,
                    },
                )
            else:
                hub.enqueue(
                    connection,
                    {
                        "type": "error",
                        "id": request_id,
                        "ok": False,
                        "code": result.code,
                        "message": result.message,
                    },
                )
    except WebSocketDisconnect:
        pass
    finally:
        hub.disconnect(connection)
        writer.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await writer
