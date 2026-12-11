from __future__ import annotations

from app.game.states import GameState


async def test_new_game_keeps_names_and_resets_scores(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.set_player_name(1, "Аня")
    await engine.set_player_name(2, "Борис")
    await engine.adjust_score(1, "set", 200)
    await engine.show_question()
    await engine.finish_game()

    result = await engine.new_game(keep_names=True)
    assert result.ok is True
    assert engine.state == GameState.IDLE
    assert engine.players[0].name == "Аня"
    assert engine.players[1].name == "Борис"
    assert all(player.score == 0 for player in engine.players)


async def test_new_game_can_reset_names(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.set_player_name(1, "Аня")
    await engine.show_question()
    await engine.finish_game()

    result = await engine.new_game(keep_names=False)
    assert result.ok is True
    assert [player.name for player in engine.players] == [
        "Игрок 1",
        "Игрок 2",
        "Игрок 3",
    ]
    assert all(player.score == 0 for player in engine.players)


async def test_new_game_only_from_finished(engine, pack) -> None:
    await engine.start_game(pack)
    await engine.show_question()
    result = await engine.new_game()
    assert result.ok is False
    assert result.code == "INVALID_STATE"
