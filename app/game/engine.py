from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from ..config import AppConfig
from ..input.base import GameBuzzerInput, InputSource
from ..models import CommandResult, Player, QuizPack
from ..pack_store import PackStore
from ..realtime import SnapshotHub
from .snapshot import build_snapshot
from .states import ALLOWED, Command, GameState
from .timer import RoundTimer


class CommandRejected(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class GameSession:
    state: GameState = GameState.IDLE
    pack: QuizPack | None = None
    question_index: int = 0
    players: list[Player] = field(
        default_factory=lambda: [
            Player(slot=1, name="Игрок 1"),
            Player(slot=2, name="Игрок 2"),
            Player(slot=3, name="Игрок 3"),
        ]
    )
    winner_slot: int | None = None
    blocked: set[int] = field(default_factory=set)
    reveal: dict[str, Any] | None = None
    version: int = 0
    order: int = 0
    question_deltas: dict[int, int] = field(default_factory=dict)

    def player(self, slot: int) -> Player:
        for player in self.players:
            if player.slot == slot:
                return player
        raise KeyError(slot)


class GameEngine:
    def __init__(
        self,
        config: AppConfig,
        store: PackStore | None = None,
        timer: RoundTimer | None = None,
    ) -> None:
        self.config = config
        self.store = store
        self.session = GameSession()
        self.lock = asyncio.Lock()
        self.hub: SnapshotHub | None = None
        self.timer = timer or RoundTimer(config.min_remaining_ms, self._on_timeout)

    @property
    def state(self) -> GameState:
        return self.session.state

    @property
    def pack(self) -> QuizPack | None:
        return self.session.pack

    @property
    def players(self) -> list[Player]:
        return self.session.players

    @property
    def current_question(self):
        pack = self.session.pack
        if pack is None:
            return None
        index = self.session.question_index
        if 0 <= index < len(pack.questions):
            return pack.questions[index]
        return None

    def snapshot(
        self, role: str, slot: int | None = None, active: bool = True
    ) -> dict[str, Any]:
        connections = self.hub.counts() if self.hub is not None else None
        return build_snapshot(
            self.session,
            role,
            slot,
            self.config,
            timer=self.timer,
            connections=connections,
            active=active,
        )

    async def start_game(self, pack: QuizPack) -> CommandResult:
        def mutate() -> dict[str, Any]:
            if not pack.questions:
                raise CommandRejected("EMPTY_PACK", "В паке нет вопросов")
            self.session.pack = pack
            self.session.question_index = 0
            self.session.state = GameState.IDLE
            self.session.winner_slot = None
            self.session.blocked.clear()
            self.session.reveal = None
            self.session.question_deltas = {}
            self.session.order = 0
            for player in self.session.players:
                player.score = 0
                player.status = "WAITING"
            self.timer.cancel()
            return {"pack_id": pack.id}

        return await self._command(Command.START_GAME, mutate)

    async def show_question(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            pack = self._require_pack()
            next_index = (
                self.session.question_index + 1
                if self.session.state == GameState.ANSWER_REVEALED
                else 0
            )
            if next_index >= len(pack.questions):
                raise CommandRejected(
                    "NO_MORE_QUESTIONS", "Вопросы закончились — покажите итоги"
                )
            self.session.question_index = next_index
            self._reset_round()
            self.session.state = GameState.QUESTION_SHOWN
            self.timer.reset(pack.timer_seconds)
            return {"question_index": next_index}

        return await self._command(Command.SHOW_QUESTION, mutate)

    async def open_buzzer(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            pack = self._require_pack()
            self.session.state = GameState.BUZZER_OPEN
            self.session.winner_slot = None
            self.session.blocked.clear()
            for player in self.session.players:
                player.status = "WAITING"
            self.timer.start(pack.timer_seconds)
            return {"timer_seconds": pack.timer_seconds}

        return await self._command(Command.OPEN_BUZZER, mutate)

    async def submit_buzz(
        self, slot: int, source: InputSource, client_ts: float | None = None
    ) -> CommandResult:
        del client_ts

        def mutate() -> dict[str, Any]:
            if slot not in (1, 2, 3):
                raise CommandRejected("INVALID_SLOT", "Некорректный номер игрока")
            if slot in self.session.blocked:
                raise CommandRejected(
                    "PLAYER_BLOCKED", "Игрок заблокирован на этот вопрос"
                )
            if self.session.winner_slot is not None:
                raise CommandRejected("ALREADY_BUZZED", "Нажатие уже зафиксировано")
            if self.timer.is_running and self.timer.remaining_ms <= 0:
                raise CommandRejected("TIMEOUT", "Время на ответ истекло")

            self.session.winner_slot = slot
            for player in self.session.players:
                player.status = "BUZZED" if player.slot == slot else "WAITING"
            self.session.state = GameState.PLAYER_ANSWERING
            self.session.order += 1
            self.timer.pause()
            return {
                "slot": slot,
                "order": self.session.order,
                "source": source.value,
            }

        return await self._command(Command.BUZZ, mutate)

    async def verdict_correct(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            question = self._require_question()
            slot = self.session.winner_slot
            if slot is None:
                raise CommandRejected("NO_WINNER", "Нет игрока, который нажал первым")
            player = self.session.player(slot)
            player.score += question.price
            self.session.question_deltas[slot] = (
                self.session.question_deltas.get(slot, 0) + question.price
            )
            self.session.reveal = {
                "outcome": "CORRECT",
                "slot": slot,
                "awarded": question.price,
            }
            self.session.state = GameState.ANSWER_REVEALED
            self.timer.cancel()
            return {"slot": slot, "awarded": question.price}

        return await self._command(Command.VERDICT_CORRECT, mutate)

    async def verdict_wrong(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            pack = self._require_pack()
            slot = self.session.winner_slot
            if slot is None:
                raise CommandRejected("NO_WINNER", "Нет игрока, который нажал первым")
            player = self.session.player(slot)
            penalty = min(player.score, pack.penalty)
            player.score -= penalty
            if penalty:
                self.session.question_deltas[slot] = (
                    self.session.question_deltas.get(slot, 0) - penalty
                )
            self.session.blocked.add(slot)
            player.status = "LOCKED"
            self.session.winner_slot = None
            for other in self.session.players:
                other.status = "LOCKED" if other.slot in self.session.blocked else "WAITING"

            if len(self.session.blocked) >= 3:
                self.session.reveal = {
                    "outcome": "WRONG_ALL_LOCKED",
                    "slot": slot,
                    "awarded": 0,
                }
                self.session.state = GameState.ANSWER_REVEALED
                self.timer.cancel()
                return {"slot": slot, "outcome": "WRONG_ALL_LOCKED"}

            remaining = self.timer.remaining_ms
            if remaining < self.config.min_remaining_ms:
                self.session.reveal = {
                    "outcome": "TIMEOUT",
                    "slot": None,
                    "awarded": 0,
                }
                self.session.state = GameState.ANSWER_REVEALED
                self.timer.cancel()
                return {"slot": slot, "outcome": "TIMEOUT"}

            self.session.reveal = None
            self.session.state = GameState.BUZZER_OPEN
            self.timer.resume(remaining)
            return {"slot": slot, "outcome": "REOPENED", "remaining_ms": remaining}

        return await self._command(Command.VERDICT_WRONG, mutate)

    async def reset_buzzers(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            self.session.winner_slot = None
            self.session.blocked.clear()
            self.session.reveal = None
            for player in self.session.players:
                player.status = "WAITING"
            remaining = self.timer.remaining_ms
            self.session.state = GameState.BUZZER_OPEN
            if self.timer.is_running:
                return {"remaining_ms": remaining}
            if remaining < self.config.min_remaining_ms:
                self.session.reveal = {
                    "outcome": "TIMEOUT",
                    "slot": None,
                    "awarded": 0,
                }
                self.session.state = GameState.ANSWER_REVEALED
                self.timer.cancel()
                return {"outcome": "TIMEOUT"}
            self.timer.resume(remaining)
            return {"remaining_ms": remaining}

        return await self._command(Command.RESET_BUZZERS, mutate)

    async def reopen_question(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            pack = self._require_pack()
            for slot, delta in self.session.question_deltas.items():
                player = self.session.player(slot)
                player.score = max(0, player.score - delta)
            self.session.question_deltas = {}
            self.session.reveal = None
            self.session.winner_slot = None
            self.session.blocked.clear()
            for player in self.session.players:
                player.status = "WAITING"
            self.session.state = GameState.BUZZER_OPEN
            self.timer.start(pack.timer_seconds)
            return {
                "state": GameState.BUZZER_OPEN.value,
                "timer_seconds": pack.timer_seconds,
            }

        return await self._command(Command.REOPEN_QUESTION, mutate)

    async def next_question(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            pack = self._require_pack()
            next_index = self.session.question_index + 1
            if next_index >= len(pack.questions):
                raise CommandRejected(
                    "NO_MORE_QUESTIONS", "Вопросы закончились — покажите итоги"
                )
            self.session.question_index = next_index
            self._reset_round()
            self.session.state = GameState.QUESTION_SHOWN
            self.timer.reset(pack.timer_seconds)
            return {"question_index": next_index}

        return await self._command(Command.NEXT_QUESTION, mutate)

    async def finish_game(self) -> CommandResult:
        def mutate() -> dict[str, Any]:
            self.session.state = GameState.FINISHED
            self.timer.cancel()
            return {"state": GameState.FINISHED.value}

        return await self._command(Command.FINISH_GAME, mutate)

    async def new_game(self, keep_names: bool = True) -> CommandResult:
        def mutate() -> dict[str, Any]:
            self.session.state = GameState.IDLE
            self.session.question_index = 0
            self.session.winner_slot = None
            self.session.blocked.clear()
            self.session.reveal = None
            self.session.question_deltas = {}
            self.session.order = 0
            for player in self.session.players:
                player.score = 0
                player.status = "WAITING"
                if not keep_names:
                    player.name = f"Игрок {player.slot}"
            self.timer.cancel()
            return {"keep_names": keep_names}

        return await self._command(Command.NEW_GAME, mutate)

    async def set_player_name(self, slot: int, name: str) -> CommandResult:
        def mutate() -> dict[str, Any]:
            if slot not in (1, 2, 3):
                raise CommandRejected("INVALID_SLOT", "Некорректный номер игрока")
            clean = (name or "").strip()
            if not clean or len(clean) > 40:
                raise CommandRejected(
                    "INVALID_NAME", "Имя должно быть от 1 до 40 символов"
                )
            self.session.player(slot).name = clean
            return {"slot": slot, "name": clean}

        return await self._command(Command.SET_PLAYER_NAME, mutate)

    async def adjust_score(
        self, slot: int, mode: str = "delta", value: int = 0
    ) -> CommandResult:
        def mutate() -> dict[str, Any]:
            if slot not in (1, 2, 3):
                raise CommandRejected("INVALID_SLOT", "Некорректный номер игрока")
            player = self.session.player(slot)
            if mode == "delta":
                player.score = max(0, player.score + int(value))
            elif mode == "set":
                player.score = max(0, int(value))
            else:
                raise CommandRejected("INVALID_MODE", "Режим должен быть delta или set")
            return {"slot": slot, "score": player.score}

        return await self._command(Command.ADJUST_SCORE, mutate)

    async def execute(
        self,
        name: str,
        role: str,
        slot: int | None = None,
        args: dict[str, Any] | None = None,
    ) -> CommandResult:
        arguments = args or {}
        if role not in {"host", "player"}:
            return self._fail("FORBIDDEN", "Неизвестная роль")

        if name == "buzz":
            if role == "player":
                if slot not in (1, 2, 3):
                    return self._fail("INVALID_SLOT", "Некорректный слот игрока")
                return await self.submit_buzz(slot, InputSource.PLAYER_PHONE)
            try:
                buzz_slot = int(arguments.get("slot"))
            except (TypeError, ValueError):
                return self._fail("INVALID_SLOT", "Укажите номер игрока")
            return await self.submit_buzz(buzz_slot, InputSource.HOST_UI)

        if role != "host":
            return self._fail("FORBIDDEN", "Действие доступно только ведущему")

        if name == "start_game":
            pack_id = arguments.get("pack_id")
            if not pack_id:
                return self._fail("NO_PACK", "Выберите пак вопросов")
            if self.store is None:
                return self._fail("NO_STORE", "Хранилище паков недоступно")
            try:
                pack = self.store.load(str(pack_id))
            except FileNotFoundError:
                return self._fail("PACK_NOT_FOUND", "Пак не найден")
            except Exception as exc:
                return self._fail("PACK_INVALID", f"Пак повреждён: {exc}")
            return await self.start_game(pack)

        if name == "show_question":
            return await self.show_question()
        if name == "open_buzzer":
            return await self.open_buzzer()
        if name == "verdict":
            correct = arguments.get("correct")
            if not isinstance(correct, bool):
                return self._fail("INVALID_ARGS", "Укажите correct: true/false")
            return await self.verdict_correct() if correct else await self.verdict_wrong()
        if name == "reset_buzzers":
            return await self.reset_buzzers()
        if name == "next_question":
            return await self.next_question()
        if name == "finish_game":
            return await self.finish_game()
        if name == "new_game":
            return await self.new_game(bool(arguments.get("keep_names", True)))
        if name == "set_player_name":
            try:
                target = int(arguments.get("slot"))
            except (TypeError, ValueError):
                return self._fail("INVALID_SLOT", "Укажите номер игрока")
            return await self.set_player_name(target, str(arguments.get("name", "")))
        if name == "adjust_score":
            try:
                target = int(arguments.get("slot"))
                value = int(arguments.get("value", 0))
            except (TypeError, ValueError):
                return self._fail("INVALID_ARGS", "Некорректный слот или значение")
            return await self.adjust_score(
                target, str(arguments.get("mode", "delta")), value
            )
        if name == "reopen_question":
            return await self.reopen_question()
        return self._fail("INVALID_COMMAND", "Неизвестная команда")

    async def handle_event(self, event: GameBuzzerInput) -> CommandResult:
        return await self.submit_buzz(event.player_slot, event.source)

    async def _on_timeout(self) -> None:
        def mutate() -> dict[str, Any]:
            self.session.reveal = {
                "outcome": "TIMEOUT",
                "slot": None,
                "awarded": 0,
            }
            self.session.state = GameState.ANSWER_REVEALED
            self.session.winner_slot = None
            return {"outcome": "TIMEOUT"}

        await self._command(Command.TIMEOUT, mutate)

    async def shutdown(self) -> None:
        self.timer.cancel()

    async def _command(self, command: Command, mutate) -> CommandResult:
        async with self.lock:
            if self.session.state not in ALLOWED.get(command, frozenset()):
                return self._fail(
                    "INVALID_STATE",
                    f"Действие недоступно в состоянии {self.session.state.value}",
                )
            try:
                data = mutate() or {}
            except CommandRejected as exc:
                return self._fail(exc.code, exc.message)
            self.session.version += 1
            result = CommandResult(ok=True, version=self.session.version, data=data)
        self._publish()
        return result

    def _publish(self) -> None:
        if self.hub is not None:
            self.hub.publish(self)

    def _require_pack(self) -> QuizPack:
        if self.session.pack is None:
            raise CommandRejected("NO_PACK", "Пак не выбран")
        return self.session.pack

    def _require_question(self):
        question = self.current_question
        if question is None:
            raise CommandRejected("NO_QUESTION", "Вопрос не выбран")
        return question

    def _reset_round(self) -> None:
        self.session.winner_slot = None
        self.session.blocked.clear()
        self.session.reveal = None
        self.session.question_deltas = {}
        for player in self.session.players:
            player.status = "WAITING"

    def _fail(self, code: str, message: str) -> CommandResult:
        return CommandResult(
            ok=False,
            code=code,
            message=message,
            version=self.session.version,
        )
