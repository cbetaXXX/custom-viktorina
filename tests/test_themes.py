from __future__ import annotations

from app import themes
from app.models import Question, Theme, ThemeBackground, ThemeColors


def test_at_least_five_presets_and_all_valid() -> None:
    assert len(themes.PRESETS) >= 5
    for preset in themes.PRESETS.values():
        assert themes.validate_theme(preset["theme"]) == []


def test_contrast_ratio_black_white() -> None:
    assert themes.contrast_ratio("#000000", "#FFFFFF") > 20


def test_invalid_contrast_is_reported() -> None:
    theme = Theme(
        colors=ThemeColors(
            text="#777777",
            accent="#777777",
            card_bg="#888888",
            card_text="#999999",
            timer="#777777",
        )
    )
    errors = themes.validate_theme(theme)
    assert errors
    assert any("WCAG" in error or "Контраст" in error for error in errors)


def test_question_background_override() -> None:
    theme = themes.get_preset("classic-dark")
    question = Question(
        text="Вопрос",
        answer="Ответ",
        background_image="bg.png",
        text_align="left",
    )
    resolved = themes.resolve_theme(theme, question)
    assert resolved.background.type == "image"
    assert resolved.background.image == "bg.png"
    assert resolved.background.overlay >= 0.55
    assert resolved.question.align == "left"


def test_image_background_requires_overlay() -> None:
    theme = Theme(
        background=ThemeBackground(type="image", image="bg.png", overlay=0.1)
    )
    assert any("0.55" in error for error in themes.validate_theme(theme))


async def test_snapshot_has_theme_only_for_projector(engine, pack) -> None:
    await engine.start_game(pack)
    projector = engine.snapshot("projector")
    host = engine.snapshot("host")
    player = engine.snapshot("player", 1)
    assert projector["theme"]["preset"] == "classic-dark"
    assert projector["theme"]["background"]["value"] == "#0B1020"
    assert host["theme"] is None
    assert player["theme"] is None
