from __future__ import annotations

from enum import Enum


class GameState(str, Enum):
    IDLE = "IDLE"
    QUESTION_SHOWN = "QUESTION_SHOWN"
    BUZZER_OPEN = "BUZZER_OPEN"
    PLAYER_ANSWERING = "PLAYER_ANSWERING"
    ANSWER_REVEALED = "ANSWER_REVEALED"
    FINISHED = "FINISHED"


class Command(str, Enum):
    START_GAME = "START_GAME"
    SHOW_QUESTION = "SHOW_QUESTION"
    OPEN_BUZZER = "OPEN_BUZZER"
    BUZZ = "BUZZ"
    VERDICT_CORRECT = "VERDICT_CORRECT"
    VERDICT_WRONG = "VERDICT_WRONG"
    RESET_BUZZERS = "RESET_BUZZERS"
    REOPEN_QUESTION = "REOPEN_QUESTION"
    NEXT_QUESTION = "NEXT_QUESTION"
    FINISH_GAME = "FINISH_GAME"
    NEW_GAME = "NEW_GAME"
    SET_PLAYER_NAME = "SET_PLAYER_NAME"
    ADJUST_SCORE = "ADJUST_SCORE"
    TIMEOUT = "TIMEOUT"


ALLOWED: dict[Command, frozenset[GameState]] = {
    Command.START_GAME: frozenset({GameState.IDLE}),
    Command.SHOW_QUESTION: frozenset({GameState.IDLE, GameState.ANSWER_REVEALED}),
    Command.OPEN_BUZZER: frozenset({GameState.QUESTION_SHOWN}),
    Command.BUZZ: frozenset({GameState.BUZZER_OPEN}),
    Command.VERDICT_CORRECT: frozenset({GameState.PLAYER_ANSWERING}),
    Command.VERDICT_WRONG: frozenset({GameState.PLAYER_ANSWERING}),
    Command.RESET_BUZZERS: frozenset(
        {GameState.BUZZER_OPEN, GameState.PLAYER_ANSWERING}
    ),
    Command.REOPEN_QUESTION: frozenset({GameState.ANSWER_REVEALED}),
    Command.NEXT_QUESTION: frozenset({GameState.ANSWER_REVEALED}),
    Command.FINISH_GAME: frozenset(
        {
            GameState.IDLE,
            GameState.QUESTION_SHOWN,
            GameState.BUZZER_OPEN,
            GameState.PLAYER_ANSWERING,
            GameState.ANSWER_REVEALED,
        }
    ),
    Command.NEW_GAME: frozenset({GameState.FINISHED}),
    Command.SET_PLAYER_NAME: frozenset(
        {
            GameState.IDLE,
            GameState.QUESTION_SHOWN,
            GameState.BUZZER_OPEN,
            GameState.PLAYER_ANSWERING,
            GameState.ANSWER_REVEALED,
        }
    ),
    Command.ADJUST_SCORE: frozenset(
        {
            GameState.IDLE,
            GameState.QUESTION_SHOWN,
            GameState.BUZZER_OPEN,
            GameState.PLAYER_ANSWERING,
            GameState.ANSWER_REVEALED,
        }
    ),
    Command.TIMEOUT: frozenset({GameState.BUZZER_OPEN}),
}
