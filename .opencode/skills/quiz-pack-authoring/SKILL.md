---
name: Quiz Pack Authoring
description: Создание и проверка паков вопросов Custom Viktorina в data/quizzes/*.json, включая тему, медиа и валидацию. Use when adding or editing a quiz pack, questions, theme, or demo pack.
---

# Создание пака вопросов

## Когда использовать

Используй этот скилл, когда нужно:

- создать новый пак в `data/quizzes/<pack-id>.json`;
- добавить, удалить или переписать вопросы;
- изменить тему оформления пака;
- добавить изображение вопроса или фоновое изображение;
- проверить пак перед запуском игры или коммитом.

## Жёсткие правила проекта

- Пак — один локальный JSON-файл в `data/quizzes/`; внешние БД и URL запрещены.
- `id` пака: `^[A-Za-z0-9_-]{1,64}$`; идентификаторы вопросов — `^[A-Za-z0-9_-]+$`.
- `schema_version` всегда `1`.
- Вопросы: непустой `text`, `price > 0`, уникальные `id`, `order` по порядку.
  `answer` необязателен: `null` — открытый вопрос, ведущий судит вручную.
- Изображения — только имена файлов, без пути и `..`. Файлы лежат в
  `data/quizzes/media/<pack-id>/`. Допустимы PNG, JPEG, WebP до 5 МБ.
- Тема должна проходить контраст WCAG AA. Неконтрастный пак не сохраняется сервером.
- Водяной знак **не входит в пак** и не может быть отключён темой. Не добавляй поля
  `watermark`, `watermark_enabled`, `hide_watermark` и аналогичные: тема их игнорирует.
- Не используй внешние ссылки, CDN, аналитику и чужие изображения без локального файла.

## Что собрать перед записью

1. `id` пака и название.
2. Описание (необязательно), цена по умолчанию, штраф, таймер.
3. Пресет темы: `classic-dark`, `college-light`, `stage-deep`, `minimal`,
   `max-contrast`, `warm-evening`; либо кастомные цвета.
4. Список вопросов: текст, цена, ответ, категория, изображение (необязательно).
5. Нужны ли переопределения фона/выравнивания для отдельных вопросов.

## Порядок работы

1. Прочитай `data/quizzes/demo.json`, `app/models.py`, `app/themes.py` и
   `memory/constitution.md` (принцип V про водяной знак).
2. Скопируй `templates/pack-template.json` в `data/quizzes/<pack-id>.json` или
   открой существующий пак.
3. Замени `id`, название и вопросы. Не оставляй шаблонные `q1/q2`, если они конфликтуют.
4. Если добавляешь изображения, положи их в `data/quizzes/media/<pack-id>/` и укажи
   в JSON только имя файла.
5. Проверь пак скриптом из скилла:
   ```bat
   py -3.13 .opencode/skills/quiz-pack-authoring/scripts/validate_pack.py data/quizzes/<pack-id>.json
   ```
6. Исправь ошибки контраста/схемы. Предупреждения о missing media тоже желательно закрыть.
7. Сохрани пак атомарно через `PackStore.save` или REST API:
   ```bat
   py -3.13 -c "from pathlib import Path; from app.models import QuizPack; from app.pack_store import PackStore; p=QuizPack.model_validate_json(Path('data/quizzes/my-pack.json').read_text(encoding='utf-8')); PackStore('data/quizzes').save(p)"
   ```
   Либо `POST /api/quizzes` (новый) / `PUT /api/quizzes/<id>` (существующий).
8. Проверь `GET /api/quizzes`, открой `/host`, выбери пак и запусти игру. Убедись,
   что проектор показывает вопрос, тему и водяной знак.

## Шаблон

Готовый валидный пример: `templates/pack-template.json`.
Подробная схема полей: `references/pack-schema.md`.

## Критерии готовности

- `validate_pack.py` завершается с кодом `0`.
- Все `id` уникальны, `order` идёт `1..N`.
- Контраст текста и фона проходит WCAG AA.
- Изображения существуют локально или осознанно оставлены пустыми.
- Пак открывается в `/editor`, запускается в `/host` и отображается на `/projector`.
- Водяной знак `created by cbetaXXX` остаётся видимым.
