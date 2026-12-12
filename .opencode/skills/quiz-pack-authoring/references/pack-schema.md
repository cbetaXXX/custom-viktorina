# Схема пака вопросов

Пак — один JSON-файл `data/quizzes/<pack-id>.json`. Изображения — в
`data/quizzes/media/<pack-id>/`.

## Пак

| Поле | Тип | Правило |
|---|---|---|
| `schema_version` | int | всегда `1` |
| `id` | string | `^[A-Za-z0-9_-]{1,64}$`, уникален среди паков |
| `title` | string | непустой |
| `description` | string/null | необязательно |
| `default_price` | int | `> 0`, по умолчанию `100` |
| `penalty` | int | `>= 0`, по умолчанию `0` |
| `timer_seconds` | int | `> 0`, по умолчанию `30` |
| `theme` | object | см. ниже |
| `questions` | array | минимум один вопрос |
| `created_at` / `updated_at` | ISO datetime | можно не указывать |

## Вопрос

| Поле | Тип | Правило |
|---|---|---|
| `id` | string | `^[A-Za-z0-9_-]+$`, уникален внутри пака |
| `order` | int | `1..N`, без пропусков |
| `text` | string | непустой |
| `price` | int | `> 0` |
| `answer` | string/null | необязательно; `null` — без готового ответа |
| `category` | string/null | необязательно |
| `image` | string/null | только имя файла в `media/<pack-id>/` |
| `background_image` | string/null | только имя файла; фон вопроса |
| `text_align` | `"center"`/`"left"`/null | переопределение выравнивания |

## Тема

| Поле | Значение |
|---|---|
| `preset` | `classic-dark`, `college-light`, `stage-deep`, `minimal`, `max-contrast`, `warm-evening` |
| `background.type` | `color` или `image` |
| `background.value` | `#RRGGBB` для цвета |
| `background.image` | имя файла для картинки; `overlay >= 0.55` |
| `colors.text` | цвет текста |
| `colors.accent` | акцент |
| `colors.card_bg` | фон карточек |
| `colors.card_text` | текст карточек |
| `colors.timer` | таймер |
| `typography.font` | `sans`, `serif`, `mono` |
| `typography.scale` | `0.8..1.5` |
| `question.align` | `center` или `left` |
| `question.image_position` | `right` или `below` |

Контраст проверяется по WCAG AA: текст/фон и текст карточек/фон карточек — не ниже
`4.5:1`, акцент и таймер — не ниже `3:1`. Водяной знак в тему не входит.

## Сохранение и проверка

```bat
py -3.13 .opencode/skills/quiz-pack-authoring/scripts/validate_pack.py data/quizzes/my-pack.json
```

Атомарное сохранение:

```bat
py -3.13 -c "from pathlib import Path; from app.models import QuizPack; from app.pack_store import PackStore; p=QuizPack.model_validate_json(Path('data/quizzes/my-pack.json').read_text(encoding='utf-8')); PackStore('data/quizzes').save(p)"
```

REST: `POST /api/quizzes` для нового пака, `PUT /api/quizzes/<id>` для существующего.
Сервер отклонит неконтрастную тему и невалидную схему.
