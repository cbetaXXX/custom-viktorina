from __future__ import annotations

import re
from typing import Any

from .models import Question, Theme, ThemeBackground, ThemeColors

DEFAULT_PRESET_ID = "classic-dark"
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _preset(
    preset_id: str,
    label: str,
    background: str,
    text: str,
    accent: str,
    card_bg: str,
    card_text: str,
    timer: str,
) -> dict[str, Any]:
    theme = Theme(
        preset=preset_id,
        background=ThemeBackground(type="color", value=background),
        colors=ThemeColors(
            text=text,
            accent=accent,
            card_bg=card_bg,
            card_text=card_text,
            timer=timer,
        ),
    )
    return {"id": preset_id, "label": label, "theme": theme}


PRESETS: dict[str, dict[str, Any]] = {
    "classic-dark": _preset(
        "classic-dark",
        "Классика",
        "#0B1020",
        "#FFFFFF",
        "#FFD400",
        "#151B2E",
        "#FFFFFF",
        "#FFD400",
    ),
    "college-light": _preset(
        "college-light",
        "Колледж",
        "#F4F1E8",
        "#14213D",
        "#B00020",
        "#FFFFFF",
        "#14213D",
        "#B00020",
    ),
    "stage-deep": _preset(
        "stage-deep",
        "Сцена",
        "#071A33",
        "#F8FBFF",
        "#00E5FF",
        "#0E2A4A",
        "#F8FBFF",
        "#00E5FF",
    ),
    "minimal": _preset(
        "minimal",
        "Минимализм",
        "#111111",
        "#F5F5F5",
        "#FFFFFF",
        "#1C1C1C",
        "#F5F5F5",
        "#FFFFFF",
    ),
    "max-contrast": _preset(
        "max-contrast",
        "Максимальный контраст",
        "#000000",
        "#FFFFFF",
        "#FFEB3B",
        "#0A0A0A",
        "#FFFFFF",
        "#FFEB3B",
    ),
    "warm-evening": _preset(
        "warm-evening",
        "Тёплый вечер",
        "#1A1010",
        "#FFF4E6",
        "#FFB74D",
        "#2A1A16",
        "#FFF4E6",
        "#FFB74D",
    ),
}


def presets_payload() -> list[dict[str, Any]]:
    return [
        {
            "id": item["id"],
            "label": item["label"],
            "theme": item["theme"].model_dump(mode="json"),
        }
        for item in PRESETS.values()
    ]


def get_preset(preset_id: str) -> Theme:
    item = PRESETS.get(preset_id, PRESETS[DEFAULT_PRESET_ID])
    return item["theme"].model_copy(deep=True)


def default_theme() -> Theme:
    return get_preset(DEFAULT_PRESET_ID)


def resolve_theme(theme: Theme, question: Question | None = None) -> Theme:
    resolved = theme.model_copy(deep=True)
    if question is None:
        return resolved
    if question.background_image:
        resolved.background = ThemeBackground(
            type="image",
            image=question.background_image,
            overlay=max(0.55, theme.background.overlay or 0.55),
        )
    if question.text_align:
        resolved.question.align = question.text_align
    return resolved


def _rgb(color: str) -> tuple[int, int, int] | None:
    if not isinstance(color, str) or not HEX_RE.match(color):
        return None
    value = color.lstrip("#")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def _luminance(color: str) -> float | None:
    rgb = _rgb(color)
    if rgb is None:
        return None
    channels = []
    for channel in rgb:
        value = channel / 255
        channels.append(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast_ratio(first: str, second: str) -> float:
    first_lum = _luminance(first)
    second_lum = _luminance(second)
    if first_lum is None or second_lum is None:
        return 0.0
    lighter = max(first_lum, second_lum)
    darker = min(first_lum, second_lum)
    return (lighter + 0.05) / (darker + 0.05)


def validate_theme(theme: Theme) -> list[str]:
    errors: list[str] = []
    background = theme.background
    colors = theme.colors

    for name, value in (
        ("цвет текста", colors.text),
        ("цвет акцента", colors.accent),
        ("цвет карточек", colors.card_bg),
        ("цвет текста карточек", colors.card_text),
        ("цвет таймера", colors.timer),
    ):
        if not HEX_RE.match(value):
            errors.append(f"{name} должен быть в формате #RRGGBB")

    if background.type == "color":
        if not background.value or not HEX_RE.match(background.value):
            errors.append("Цвет фона должен быть в формате #RRGGBB")
            bg_color = "#000000"
        else:
            bg_color = background.value
    else:
        if not background.image:
            errors.append("Для фона-изображения выберите файл")
        if background.overlay < 0.55:
            errors.append("Затемнение фонового изображения должно быть не меньше 0.55")
        bg_color = "#000000"

    if not errors:
        if contrast_ratio(colors.text, bg_color) < 4.5:
            errors.append("Контраст текста и фона ниже WCAG AA (4.5:1)")
        if contrast_ratio(colors.card_text, colors.card_bg) < 4.5:
            errors.append("Контраст текста карточек и их фона ниже WCAG AA (4.5:1)")
        if contrast_ratio(colors.accent, bg_color) < 3.0:
            errors.append("Контраст акцента и фона ниже 3:1")
        if contrast_ratio(colors.timer, bg_color) < 3.0:
            errors.append("Контраст таймера и фона ниже 3:1")

    return errors


def validate_theme_or_raise(theme: Theme) -> None:
    errors = validate_theme(theme)
    if errors:
        raise ValueError("; ".join(errors))
