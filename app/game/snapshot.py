from __future__ import annotations

import time
from typing import Any

from ..config import AppConfig
from ..game.states import GameState
from ..themes import resolve_theme


def _media_url(pack_id: str, filename: str | None) -> str | None:
    if not filename:
        return None
    return f"/media/{pack_id}/{filename}"


def build_snapshot(
    session: Any,
    role: str,
    slot: int | None,
    config: AppConfig,
    timer: Any | None = None,
    connections: dict[str, Any] | None = None,
    active: bool = True,
) -> dict[str, Any]:
    pack = session.pack
    state: GameState = session.state
    question = None
    index = session.question_index
    if pack is not None and 0 <= index < len(pack.questions):
        source = pack.questions[index]
        answer_visible = role == "host" or (
            role == "projector"
            and state in {GameState.ANSWER_REVEALED, GameState.FINISHED}
        )
        question = {
            "index": index,
            "number": index + 1,
            "total": len(pack.questions),
            "text": source.text,
            "price": source.price,
            "category": source.category,
            "image_url": _media_url(pack.id, source.image),
            "background_url": _media_url(pack.id, source.background_image),
            "text_align": source.text_align,
            "has_answer": source.answer is not None,
            "correct_answer": source.answer if answer_visible else None,
            "answer_visible": answer_visible,
        }

    players = []
    for player in session.players:
        buzzed = session.winner_slot == player.slot
        locked = player.slot in session.blocked
        if (
            state == GameState.PLAYER_ANSWERING
            and session.winner_slot is not None
            and player.slot != session.winner_slot
        ):
            locked = True
        status = "BUZZED" if buzzed else "LOCKED" if locked else "WAITING"
        players.append(
            {
                "slot": player.slot,
                "name": player.name,
                "score": player.score,
                "status": status,
                "buzzed": buzzed,
                "locked": locked,
                "online": player.connected,
            }
        )

    theme = None
    if role == "projector" and pack is not None:
        question_obj = pack.questions[index] if question is not None else None
        resolved = resolve_theme(pack.theme, question_obj)
        theme = resolved.model_dump(mode="json")
        theme["background"]["image_url"] = (
            _media_url(pack.id, resolved.background.image)
            if resolved.background.type == "image" and resolved.background.image
            else None
        )
        theme["question_override"] = {
            "background_url": (
                _media_url(pack.id, question_obj.background_image)
                if question_obj is not None
                else None
            ),
            "text_align": question_obj.text_align if question_obj is not None else None,
        }

    can_buzz = (
        active
        and role == "player"
        and state == GameState.BUZZER_OPEN
        and slot is not None
        and slot not in session.blocked
    )
    reason = None
    if role == "player" and not can_buzz:
        if not active:
            reason = "Слот занят другим устройством"
        elif state != GameState.BUZZER_OPEN:
            reason = "Приём ответов закрыт"
        elif slot in session.blocked:
            reason = "Вы заблокированы на этот вопрос"

    total_ms = pack.timer_seconds * 1000 if pack is not None else 0
    remaining_ms = timer.remaining_ms if timer is not None else 0
    running = timer.is_running if timer is not None else False

    return {
        "type": "snapshot",
        "version": session.version,
        "state": state.value,
        "pack": (
            {
                "id": pack.id,
                "title": pack.title,
                "question_count": pack.question_count,
            }
            if pack is not None
            else None
        ),
        "question": question,
        "timer": {
            "total_ms": total_ms,
            "remaining_ms": remaining_ms,
            "running": running,
            "server_ts": time.time(),
        },
        "players": players,
        "winner": session.winner_slot,
        "reveal": session.reveal,
        "theme": theme,
        "connections": connections
        or {"host": 0, "projector": 0, "players": {"1": False, "2": False, "3": False}},
        "config": {
            "watermark": config.watermark,
            "sound_enabled": config.sound_enabled,
            "score_step": config.score_step,
        },
        "you": (
            {
                "slot": slot,
                "active": active,
                "can_buzz": can_buzz,
                "reason": reason,
            }
            if role == "player"
            else None
        ),
    }
