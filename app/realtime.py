from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any


@dataclass(eq=False)
class ClientConnection:
    ws: Any
    role: str
    slot: int | None = None
    queue: asyncio.Queue[dict[str, Any] | None] = field(
        default_factory=lambda: asyncio.Queue(maxsize=64)
    )
    active: bool = True
    slot_active: bool = True

    async def writer(self) -> None:
        while True:
            message = await self.queue.get()
            if message is None:
                return
            await self.ws.send_json(message)

    def enqueue(self, message: dict[str, Any] | None) -> None:
        if self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        self.queue.put_nowait(message)


class SnapshotHub:
    def __init__(self) -> None:
        self.connections: set[ClientConnection] = set()
        self.player_slots: dict[int, ClientConnection] = {}

    def connect(self, ws: Any, role: str, slot: int | None = None) -> ClientConnection:
        connection = ClientConnection(ws=ws, role=role, slot=slot)
        if role == "player" and slot in (1, 2, 3):
            previous = self.player_slots.get(slot)
            if previous is not None:
                previous.slot_active = False
            self.player_slots[slot] = connection
        self.connections.add(connection)
        return connection

    def disconnect(self, connection: ClientConnection) -> None:
        connection.active = False
        self.connections.discard(connection)
        if connection.role == "player" and connection.slot is not None:
            if self.player_slots.get(connection.slot) is connection:
                self.player_slots.pop(connection.slot, None)
        connection.enqueue(None)

    def player_connection(self, slot: int) -> ClientConnection | None:
        return self.player_slots.get(slot)

    def enqueue(self, connection: ClientConnection, message: dict[str, Any]) -> None:
        connection.enqueue(message)

    def enqueue_snapshot(self, connection: ClientConnection, engine: Any) -> None:
        connection.enqueue(
            engine.snapshot(
                connection.role,
                connection.slot,
                active=connection.slot_active,
            )
        )

    def publish(self, engine: Any) -> None:
        for connection in list(self.connections):
            if not connection.active:
                continue
            connection.enqueue(
                engine.snapshot(
                    connection.role,
                    connection.slot,
                    active=connection.slot_active,
                )
            )

    def counts(self) -> dict[str, Any]:
        host = sum(1 for c in self.connections if c.role == "host")
        projector = sum(1 for c in self.connections if c.role == "projector")
        players = {
            str(slot): any(
                c.role == "player" and c.slot == slot for c in self.connections
            )
            for slot in (1, 2, 3)
        }
        return {"host": host, "projector": projector, "players": players}
