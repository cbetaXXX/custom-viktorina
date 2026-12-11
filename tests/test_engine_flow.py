from __future__ import annotations

from app.game.states import GameState
from app.input.base import InputSource


async def test_full_foundational_round(engine, pack) -> None:
    started = await engine.start_game(pack)
    assert started.ok is True
    assert engine.state == GameState.IDLE
    assert [p.name for p in engine.players] == ["Игрок 1", "Игрок 2", "Игрок 3"]

    shown = await engine.show_question()
    assert shown.ok is True
    assert engine.state == GameState.QUESTION_SHOWN
    assert engine.current_question.text == "Первый вопрос?"
    assert engine.timer.remaining_ms == pack.timer_seconds * 1000

    opened = await engine.open_buzzer()
    assert opened.ok is True
    assert engine.state == GameState.BUZZER_OPEN
    assert engine.timer.is_running is True

    buzzed = await engine.submit_buzz(1, InputSource.HOST_UI)
    assert buzzed.ok is True
    assert engine.state == GameState.PLAYER_ANSWERING
    assert engine.session.winner_slot == 1
    assert engine.session.blocked == set()
    assert engine.snapshot("projector")["players"][1]["locked"] is True
    assert engine.timer.is_running is False

    verdict = await engine.verdict_correct()
    assert verdict.ok is True
    assert engine.state == GameState.ANSWER_REVEALED
    assert engine.players[0].score == 100
    assert engine.session.reveal["outcome"] == "CORRECT"

    next_question = await engine.next_question()
    assert next_question.ok is True
    assert engine.state == GameState.QUESTION_SHOWN
    assert engine.session.question_index == 1

    finished = await engine.finish_game()
    assert finished.ok is True
    assert engine.state == GameState.FINISHED

    new_game = await engine.new_game(keep_names=True)
    assert new_game.ok is True
    assert engine.state == GameState.IDLE
    assert all(player.score == 0 for player in engine.players)
    assert engine.players[0].name == "Игрок 1"


async def test_new_game_can_reset_names(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.set_player_name(1, "Аня")
    await engine.show_question()
    await engine.finish_game()
    result = await engine.new_game(keep_names=False)
    assert result.ok is True
    assert engine.players[0].name == "Игрок 1"


async def test_reset_buzzers_clears_winner_and_locks(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()
    await engine.submit_buzz(1, InputSource.HOST_UI)
    result = await engine.reset_buzzers()
    assert result.ok is True
    assert engine.state == GameState.BUZZER_OPEN
    assert engine.session.winner_slot is None
    assert engine.session.blocked == set()
    assert engine.timer.is_running is True
    engine.timer.cancel()


async def test_all_wrong_answers_close_question(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    await engine.open_buzzer()

    for slot in (1, 2, 3):
        await engine.submit_buzz(slot, InputSource.PLAYER_PHONE)
        result = await engine.verdict_wrong()
        assert result.ok is True

    assert engine.state == GameState.ANSWER_REVEALED
    assert engine.session.reveal["outcome"] == "WRONG_ALL_LOCKED"
    assert engine.session.blocked == {1, 2, 3}
    assert all(player.score == 0 for player in engine.players)


async def test_score_and_name_adjustments(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.set_player_name(2, "Борис")
    await engine.adjust_score(2, "delta", 30)
    assert engine.players[1].name == "Борис"
    assert engine.players[1].score == 30
    await engine.adjust_score(2, "set", 5)
    assert engine.players[1].score == 5
    await engine.adjust_score(2, "delta", -100)
    assert engine.players[1].score == 0
