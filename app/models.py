from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_question_id() -> str:
    return uuid4().hex[:8]


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class ThemeBackground(_Model):
    type: Literal["color", "image"] = "color"
    value: str | None = "#0B1020"
    image: str | None = None
    overlay: float = Field(default=0.0, ge=0.0, le=0.95)

    @model_validator(mode="after")
    def validate_source(self) -> "ThemeBackground":
        if self.type == "color" and not (self.value or "").strip():
            raise ValueError("Для цветного фона нужен value")
        if self.type == "image" and not (self.image or "").strip():
            raise ValueError("Для фона-изображения нужен image")
        return self


class ThemeColors(_Model):
    text: str = "#FFFFFF"
    accent: str = "#FFD400"
    card_bg: str = "#151B2E"
    card_text: str = "#FFFFFF"
    timer: str = "#FFD400"


class ThemeTypography(_Model):
    font: Literal["sans", "serif", "mono"] = "sans"
    scale: float = Field(default=1.0, ge=0.8, le=1.5)


class ThemeQuestionLayout(_Model):
    align: Literal["center", "left"] = "center"
    image_position: Literal["right", "below"] = "right"


class Theme(_Model):
    preset: str = "classic-dark"
    background: ThemeBackground = Field(default_factory=ThemeBackground)
    colors: ThemeColors = Field(default_factory=ThemeColors)
    typography: ThemeTypography = Field(default_factory=ThemeTypography)
    question: ThemeQuestionLayout = Field(default_factory=ThemeQuestionLayout)


class Question(_Model):
    id: str = Field(default_factory=new_question_id, pattern=r"^[A-Za-z0-9_-]+$")
    order: int = Field(default=1, ge=1)
    text: str = Field(min_length=1)
    price: int = Field(default=100, gt=0)
    answer: str | None = None
    category: str | None = None
    image: str | None = None
    background_image: str | None = None
    text_align: Literal["center", "left"] | None = None

    @field_validator("text")
    @classmethod
    def text_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Текст вопроса не может быть пустым")
        return value

    @field_validator("answer")
    @classmethod
    def answer_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Ответ не может быть пустым; оставьте null, если ответа нет")
        return value


class QuizPack(_Model):
    schema_version: int = 1
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    title: str = Field(min_length=1)
    description: str | None = None
    default_price: int = Field(default=100, gt=0)
    penalty: int = Field(default=0, ge=0)
    timer_seconds: int = Field(default=30, gt=0)
    theme: Theme = Field(default_factory=Theme)
    questions: list[Question] = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("title")
    @classmethod
    def title_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Название пака не может быть пустым")
        return value

    @model_validator(mode="after")
    def unique_question_ids(self) -> "QuizPack":
        ids = [question.id for question in self.questions]
        if len(ids) != len(set(ids)):
            raise ValueError("Идентификаторы вопросов должны быть уникальны")
        return self

    @property
    def question_count(self) -> int:
        return len(self.questions)


class Player(_Model):
    slot: int = Field(ge=1, le=3)
    name: str = Field(min_length=1, max_length=40)
    score: int = Field(default=0, ge=0)
    status: Literal["WAITING", "BUZZED", "LOCKED"] = "WAITING"
    connected: bool = False


class CommandResult(_Model):
    ok: bool
    code: str | None = None
    message: str | None = None
    version: int = 0
    data: dict[str, Any] | None = None
