# План реализации: Конструктор викторин с локальной системой проведения (v1)

**Feature**: `001-local-quiz-system`
**Спецификация**: `specs/001-local-quiz-system/spec.md`
**Конституция**: `memory/constitution.md` v1.1.0
**Статус**: черновик, архитектура согласована (реализация не начата)
**Дата**: 2026-12-12

---

## 1. Цель и границы v1

Один локальный процесс FastAPI + Uvicorn в сети колледжа, состояние игры в памяти, паки в
`data/quizzes/`, фронтенд без сборки. Четыре типа экранов: `/projector`, `/host`,
`/player/1..3`, `/editor`.

**В scope**: полный игровой цикл, WebSocket-синхронизация, редактор паков с медиа, конструктор
оформления (пресеты, фон, цвета, типографика, живое превью), импорт/экспорт, водяной знак,
изоляция ввода через `BuzzerInputHandler`, тесты движка/контракта/таймера.

**Вне scope v1**: аутентификация, БД, HTTP/Serial-эндпоинты для ESP32/Arduino (только интерфейс и
контрактный тест с фейковым адаптером), аудио/видео, тай-брейк, сохранение активной сессии на диск,
произвольный CSS/JS и внешние шрифты, анимации слайдов.

---

## 2. Согласованная архитектура

### 2.1 Принципы

1. **Сервер - единственный источник истины.** `GameEngine` держит `GameSession` в памяти;
   клиенты только рендерят снапшот. Клиентское состояние не влияет на игру.
2. **Один вход мутаций.** Все команды (ведущий, игрок, таймер) проходят через `GameEngine._command()`,
   который берёт единый `asyncio.Lock`, проверяет допустимость команды в текущем состоянии и только
   потом мутирует.
3. **Ввод изолирован.** Игровая логика не знает про WebSocket/Serial: адаптеры нормализуют событие
   в `GameBuzzerInput` и вызывают `engine.submit_buzz()`.
4. **Снапшоты версионированы.** Монотонный `version` растёт на каждую успешную мутацию; клиент
   отбрасывает снапшот с `version < last_seen_version`. Равные версии применяются, потому что
   смена владельца слота не меняет игровую версию.
5. **Правильный ответ - по роли.** `build_snapshot(session, role, viewer_slot)` вырезает
   `correct_answer` для `projector`/`player` до `ANSWER_REVEALED`.
6. **Медиа - относительные имена.** В JSON только имя файла; путь и URL строит `PackStore`.
7. **Один процесс.** `--workers 1`, состояние в памяти; никаких multi-worker/reload в проде.
8. **Оформление не ломает читаемость и не трогает watermark.** Тема - данные пака; пресеты и
   кастомные значения валидируются по контрасту WCAG AA, а водяной знак рендерится отдельно из
   глобальной конфигурации и не имеет переключателя в редакторе или теме.

### 2.2 Структура репозитория

```
custom-viktorina/
├─ app/
│  ├─ __init__.py
│  ├─ main.py                  # create_app(), lifespan, монтирование роутов и статики
│  ├─ config.py                # AppConfig (dataclass) из os.environ
│  ├─ models.py                # Pydantic-схемы: QuizPack, Question, Theme, Player, Snapshot, enums
│  ├─ pack_store.py            # атомарный JSON-IO, медиа, import/export/duplicate
│  ├─ themes.py                # встроенные пресеты, resolve theme, проверка контраста WCAG AA
│  ├─ realtime.py              # SnapshotHub: подключения, publish(), версии
│  ├─ game/
│  │  ├─ __init__.py
│  │  ├─ states.py             # GameState, Command, ALLOWED (таблица переходов)
│  │  ├─ timer.py              # RoundTimer: start/pause/resume/cancel/remaining_ms
│  │  ├─ snapshot.py           # build_snapshot() + redaction по роли
│  │  └─ engine.py             # GameEngine: lock, команды, счёт, версии
│  ├─ input/
│  │  ├─ __init__.py
│  │  ├─ base.py               # BuzzerInputHandler (Protocol), GameBuzzerInput, InputSource
│  │  └─ ws_ui.py              # WebSocketUiBuzzerInput (реализация v1)
│  └─ routers/
│     ├─ __init__.py
│     ├─ pages.py              # GET /projector /host /player/{slot} /editor
│     ├─ ws.py                 # WS /ws?role=..&slot=..
│     ├─ packs.py              # REST CRUD паков, upload медиа, import/export
│     └─ media.py              # GET /media/{pack_id}/{filename}
├─ static/
│  ├─ css/ base.css theme.css projector.css host.css player.css editor.css
│  └─ js/  core.js theme.js projector.js host.js player.js editor.js
├─ templates/                  # простые HTML без Jinja (слот читается из URL)
│  ├─ projector.html host.html player.html editor.html
├─ data/quizzes/               # паки *.json + media/<pack-id>/
├─ tests/                      # см. раздел 5
├─ scripts/measure_latency.py  # замер задержки buzzer (конституция III, SC-001)
├─ requirements.txt
├─ requirements-dev.txt
├─ run.cmd                     # py -3.13 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
└─ README.md                   # обновить: установка, запуск, структура пака
```

### 2.3 Поток данных

```
[player/1..3]  ──WS "buzz"──┐
[host кнопки]  ──WS "buzz"──┤
[Serial/ESP32] ──(v2)───────┴─→ BuzzerInputHandler ─→ GameBuzzerInput ─┐
                                                                       ├→ GameEngine._command()
[host команды: open_buzzer, verdict, next, reset, score...] ──WS───────┘        │ asyncio.Lock
[RoundTimer expiry] ──callback (тот же lock)───────────────────────────────────┘
                                                                               │ version++
                                                                               ▼
                                        SnapshotHub.publish() → 3 payload-варианта
                                    (host | projector | player) → put_nowait в очередь
                                                                               │
                          [/host]  ◄─────┴────► [/projector]  ◄──► [/player/N]
```

Ключевое: `publish()` вызывается сразу после выхода из `async with self._lock` и **без `await`
между ними**, поэтому в однопоточном event loop порядок публикаций совпадает с порядком мутаций,
а сам broadcast не держит lock и не тормозит обработку нажатия.

### 2.4 Компоненты и ответственность

| Модуль | Ответственность | Зависит от |
|---|---|---|
| `config.py` | чтение env, дефолты, валидация значений | stdlib |
| `models.py` | схемы пака/вопроса/темы/игрока/снапшота, enum'ы | pydantic |
| `pack_store.py` | список/чтение/запись паков атомарно, медиа-пути, import/export/duplicate, валидация схемы | models, stdlib |
| `themes.py` | встроенные пресеты, resolve theme, проверка контраста WCAG AA, безопасные диапазоны | models |
| `game/states.py` | `GameState`, `Command`, `ALLOWED` - единственная таблица допустимых переходов | - |
| `game/engine.py` | сессия, lock, счёт, победитель, блокировки, версия, вызовы таймера | states, timer, snapshot, pack_store |
| `game/timer.py` | остаток времени, пауза/возобновление, событие истечения | asyncio |
| `game/snapshot.py` | сериализация + redaction по роли | models |
| `realtime.py` | реестр WS-подключений, неблокирующая публикация | - |
| `input/base.py` | контракт `BuzzerInputHandler` + `GameBuzzerInput` | - |
| `input/ws_ui.py` | v1-адаптер: WS/UI → событие | base |
| `routers/ws.py` | приём команд, маппинг в engine, ack/error | engine, realtime |
| `routers/packs.py` | CRUD паков, загрузка картинок, импорт/экспорт, сохранение темы | pack_store, themes |
| `main.py` | сборка app, lifespan, статика, монтирование | всё |

### 2.5 Контракты данных

**Пак** - `data/quizzes/<pack-id>.json`:

```json
{
  "schema_version": 1,
  "id": "demo-1",
  "title": "Демо-пак",
  "description": null,
  "default_price": 100,
  "penalty": 0,
  "timer_seconds": 30,
  "theme": {
    "preset": "classic-dark",
    "background": { "type": "color", "value": "#0B1020", "image": null, "overlay": 0.0 },
    "colors": { "text": "#FFFFFF", "accent": "#FFD400", "card_bg": "#151B2E", "card_text": "#FFFFFF", "timer": "#FFD400" },
    "typography": { "font": "sans", "scale": 1.0 },
    "question": { "align": "center", "image_position": "right" }
  },
  "created_at": "2026-12-12T10:00:00Z",
  "updated_at": "2026-12-12T10:00:00Z",
  "questions": [
    {
      "id": "q1",
      "order": 1,
      "text": "Столица Франции?",
      "price": 100,
      "answer": "Париж",
      "category": "География",
      "image": "q1.png",
      "background_image": null,
      "text_align": null
    }
  ]
}
```

`theme` хранит только идентификатор пресета и переопределения; водяной знак в пак не входит.
`answer: null` означает открытый вопрос без готового ответа; ведущий судит его вручную.
`image`, `theme.background.image` и `question.background_image` - **только имена файлов** внутри
`data/quizzes/media/<pack-id>/`. `PackStore.media_path()` собирает полный путь,
`PackStore.media_url()` - `/media/<pack-id>/<file>`; оба отклоняют `..`, абсолютные пути и
разделители каталогов.

**Снапшот** (одна форма для всех ролей, отличается только redaction):

```json
{
  "type": "snapshot",
  "version": 42,
  "state": "BUZZER_OPEN",
  "pack": { "id": "demo-1", "title": "Демо-пак" },
  "question": {
    "index": 3, "total": 10, "number": 3,
    "text": "...", "price": 100, "category": "География",
    "image_url": "/media/demo-1/q1.png",
    "has_answer": true,
    "correct_answer": null
  },
  "timer": { "total_ms": 30000, "remaining_ms": 18422, "running": true, "server_ts": 1765000000.123 },
  "players": [
    { "slot": 1, "name": "Аня", "score": 200, "status": "WAITING", "buzzed": false, "locked": false, "online": true }
  ],
  "winner": null,
  "reveal": null,
  "theme": {
    "preset": "classic-dark",
    "background": { "type": "color", "value": "#0B1020", "image_url": null, "overlay": 0.0 },
    "colors": { "text": "#FFFFFF", "accent": "#FFD400", "card_bg": "#151B2E", "card_text": "#FFFFFF", "timer": "#FFD400" },
    "typography": { "font": "sans", "scale": 1.0 },
    "question": { "align": "center", "image_position": "right" },
    "question_override": { "background_url": null, "text_align": null }
  },
  "connections": { "projector": 1, "host": 2, "players": { "1": true, "2": false, "3": true } },
  "config": { "watermark": "created by cbetaXXX", "sound_enabled": true, "score_step": 10 },
  "you": { "slot": 1, "active": true, "can_buzz": true, "reason": null }
}
```

- `projector`: `correct_answer` = `null` во всех состояниях, кроме `ANSWER_REVEALED`/`FINISHED`.
- `player`: `correct_answer` = `null` всегда; телефон показывает только слот, статус и мини-табло
  со счетами, текст вопроса и ответ на него не передаются (FR-007/FR-070); блок `you` только для
  своей роли, `active=false` у вкладки, вытесненной новым подключением.
- `host`: `correct_answer` заполнен всегда, если ответ задан; при `has_answer=false` — `null` и
  явная пометка «без готового ответа».
- `theme`: проектор получает разрешённую тему (пресет, переопределения и фон текущего вопроса);
  `/host` и `/player/*` получают `theme: null` и используют нейтральные стили. Водяной знак
  передаётся отдельно в `config.watermark`, не входит в тему и не может быть изменён ею.
- `reveal` = `{"outcome": "CORRECT|WRONG_ALL_LOCKED|TIMEOUT|NO_WINNER", "slot": 1, "awarded": 100}`.

**WebSocket-протокол** (`/ws?role=projector|host|player&slot=1`):

| Направление | Сообщение |
|---|---|
| S→C (сразу после connect) | `{"type":"snapshot", ...}` |
| S→C (каждая мутация) | `{"type":"snapshot", ...}` |
| C→S | `{"type":"command","id":"<uuid>","name":"open_buzzer","args":{}}` |
| S→C | `{"type":"ack","id":"<uuid>","ok":true,"version":43}` |
| S→C | `{"type":"error","id":"<uuid>","code":"INVALID_STATE","message":"Приём ответов ещё не открыт"}` |
| C→S / S→C | `{"type":"ping"}` / `{"type":"pong"}` каждые 15 с |

Допустимые `name`: `buzz`, `start_game`, `show_question`, `open_buzzer`, `verdict`,
`reset_buzzers`, `reopen_question`, `next_question`, `finish_game`, `new_game`,
`set_player_name`, `adjust_score`.
`buzz` для игрока берёт слот **из соединения**, а не из payload; для `/host` - из `args.slot`.
Источник определяется соединением (`HOST_UI` / `PLAYER_PHONE`), а не клиентом.
`new_game` принимает `args.keep_names` (bool): `true` - имена сохраняются, `false` - сбрасываются
к «Игрок 1/2/3»; счёт и блокировки обнуляются в обоих случаях. `buzz` от вкладки с
`you.active=false` отклоняется с `code=SLOT_NOT_ACTIVE`.

### 2.6 Машина состояний и таблица команд

`GameState`: `IDLE → QUESTION_SHOWN → BUZZER_OPEN → PLAYER_ANSWERING → ANSWER_REVEALED → FINISHED`.

```python
ALLOWED: dict[Command, frozenset[GameState]] = {
    Command.START_GAME:      {IDLE},
    Command.SHOW_QUESTION:   {IDLE, ANSWER_REVEALED},
    Command.OPEN_BUZZER:     {QUESTION_SHOWN},
    Command.BUZZ:            {BUZZER_OPEN},
    Command.VERDICT_CORRECT: {PLAYER_ANSWERING},
    Command.VERDICT_WRONG:   {PLAYER_ANSWERING},
    Command.RESET_BUZZERS:   {BUZZER_OPEN, PLAYER_ANSWERING},
    Command.REOPEN_QUESTION: {ANSWER_REVEALED},
    Command.NEXT_QUESTION:   {ANSWER_REVEALED},
    Command.FINISH_GAME:     {IDLE, QUESTION_SHOWN, BUZZER_OPEN, PLAYER_ANSWERING, ANSWER_REVEALED},
    Command.NEW_GAME:        {FINISHED},
    Command.SET_PLAYER_NAME: {IDLE, QUESTION_SHOWN, BUZZER_OPEN, PLAYER_ANSWERING, ANSWER_REVEALED},
    Command.ADJUST_SCORE:    {IDLE, QUESTION_SHOWN, BUZZER_OPEN, PLAYER_ANSWERING, ANSWER_REVEALED},
    Command.TIMEOUT:         {BUZZER_OPEN},
}
```

Любая команда вне таблицы → `CommandResult(ok=False, code="INVALID_STATE", message=...)`,
состояние и `version` **не меняются**, ответ уходит только инициатору.

### 2.7 Таймер раунда

```python
class RoundTimer:
    def start(self, seconds: float) -> None        # deadline = now + seconds, task = create_task
    def pause(self) -> int                         # remaining = max(0, deadline - now); отмена task
    def resume(self, remaining_ms: int) -> bool    # False, если remaining_ms < MIN_REMAINING_MS
    def cancel(self) -> int                        # стоп без истечения, вернуть remaining
    @property
    def remaining_ms(self) -> int
```

Правила (решения 1 и 7):

| Событие | Таймер |
|---|---|
| `open_buzzer` | `start(pack.timer_seconds)` |
| первое нажатие (`BUZZ`) → `PLAYER_ANSWERING` | `pause()` - остаток замораживается |
| `verdict(correct=True)` | `cancel()` - раунд закрыт |
| `reopen_question` | `start(pack.timer_seconds)` - полный перезапуск таймера с начала |
| `verdict(correct=False)`, остались незаблокированные | `resume(remaining)`; если остаток `< MIN_REMAINING_MS` → сразу `ANSWER_REVEALED`/`TIMEOUT` |
| `verdict(correct=False)`, все заблокированы | `cancel()` + `ANSWER_REVEALED`/`WRONG_ALL_LOCKED`, без баллов |
| `reset_buzzers` | победитель и блокировки снимаются, таймер не перезапускается: `resume(remaining)`, при остатке `< MIN_REMAINING_MS` → `ANSWER_REVEALED`/`TIMEOUT` |
| истечение в `BUZZER_OPEN` | `_on_timeout()` → под тем же lock: если состояние всё ещё `BUZZER_OPEN` → `ANSWER_REVEALED`/`TIMEOUT`, иначе no-op |

`MIN_REMAINING_MS` - конфигурируемый порог (по умолчанию **250 мс**), чтобы не запускать
«нулевой» таймер, который мгновенно выстрелит и создаст ложный таймаут после «Неверно».

Состояние таймера в снапшоте: `remaining_ms` + `running` + `server_ts`; клиент интерполирует
остаток локально между снапшотами, поэтому tick-сообщения не нужны (меньше трафика, < 50 мс).

### 2.8 Идемпотентность и версионирование

```python
async def _command(self, cmd: Command, mutate: Callable[[], None]) -> CommandResult:
    async with self._lock:                       # единый lock на всю сессию
        if self.state not in ALLOWED[cmd]:
            return CommandResult(ok=False, code="INVALID_STATE", version=self.version)
        mutate()                                 # ТОЛЬКО синхронный код, без await
        self.version += 1
        result = CommandResult(ok=True, version=self.version)
    self.hub.publish(self.session)               # вне lock, put_nowait, без await
    return result
```

Гарантии:
- повторный клик «Верно» с двух вкладок: первая мутация переводит в `ANSWER_REVEALED`, вторая
  отклоняется по таблице → баллы начисляются один раз;
- повторный `next_question` → второй вызов отклоняется (состояние уже `QUESTION_SHOWN`);
- повторный `reopen_question` → второй вызов отклоняется (состояние уже `BUZZER_OPEN`);
- 200 одновременных `BUZZ` → победитель ровно один (проверка `winner is None` и инкремент `seq`
  в одной критической секции);
- `publish()` без `await` сразу после lock → порядок доставки монотонен.

`SnapshotHub` не фильтрует снапшоты по `version`: смена владельца слота не увеличивает игровую
версию. Клиент применяет снапшоты с `version >= lastVersion` и отбрасывает только устаревшие
`version < lastVersion`; порядок доставки сохраняет очередь.

### 2.9 Медиа и хранилище

- `data/quizzes/media/<pack-id>/<file>` - картинки пака.
- JSON хранит только имя файла; `PackStore` собирает путь/URL → копирование или перенос папки
  `data/quizzes/` не ломает ссылки, `pack-id` в JSON стабилен.
- Запись пака атомарна: `tmp` в том же каталоге → `os.replace()`; ошибка не портит старый файл.
- Загрузка: PNG/JPEG/WebP ≤ 5 МБ, проверка magic-bytes, санитизация имени (`uuid4` + расширение
  из фактического типа), запись в `media/<pack-id>/`, в JSON - итоговое имя.
- Импорт: валидация схемы → при коллизии `id` выдаётся новый `id` (`<id>-copy-N`) и новая папка
  медиа; существующий пак не перезаписывается никогда.
- Экспорт: JSON-файл пака; изображения лежат в `data/quizzes/media/<pack-id>/` и переносятся
  копированием этой папки вместе с JSON. ZIP-бандл не используется. Импорт принимает JSON,
  подхватывает медиа из папки при наличии; отсутствующие файлы дают плейсхолдер.
- Отсутствующий/битый файл картинки: `image_url: null` + флаг `image_missing: true`, проектор
  рисует плейсхолдер; вопрос остаётся играбельным (FR-015, edge case).
- Чтение/запись - через `asyncio.to_thread()`: диск вне критического пути обработки нажатия
  (конституция III).

### 2.10 Ввод: `BuzzerInputHandler`

```python
class InputSource(str, Enum):
    HOST_UI = "HOST_UI"
    PLAYER_PHONE = "PLAYER_PHONE"
    SERIAL = "SERIAL"          # задел v2
    HTTP = "HTTP"              # задел v2

@dataclass(frozen=True, slots=True)
class GameBuzzerInput:
    player_slot: int
    source: InputSource
    server_ts: float           # time.perf_counter() в момент приёма на сервере
    seq: int = 0               # присваивает GameEngine под lock (порядок поступления)

class BuzzerInputHandler(Protocol):
    source: InputSource
    def bind(self, sink: Callable[[GameBuzzerInput], Awaitable[None]]) -> None: ...
    async def start(self) -> None: ...
    async def stop(self) -> None: ...
```

`GameEngine.wire_inputs(handlers)` делает `handler.bind(self.submit_buzz)`. В v1 подключается
только `WebSocketUiBuzzerInput`; в v2 Serial/ESP32 добавляют `SerialBuzzerInput` и одну строку
регистрации в `main.py` - `game/engine.py` не меняется (конституция IV).

### 2.11 Конфигурация и запуск

`AppConfig` из переменных окружения (stdlib, без новых зависимостей):

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `WATERMARK_TEXT` | `created by cbetaXXX` | текст водяного знака |
| `QUIZ_TIMER_SECONDS` | `30` | таймер раунда |
| `SCORE_STEP` | `10` | шаг «+/−» |
| `DEFAULT_PRICE` | `100` | цена вопроса по умолчанию |
| `PENALTY` | `0` | штраф за неверный ответ |
| `SOUND_ENABLED` | `true` | сигнал buzzer |
| `MIN_REMAINING_MS` | `250` | порог «остаток исчерпан» |
| `DATA_DIR` | `data/quizzes` | каталог паков |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | bind |

Запуск (строго Python 3.13, один процесс):

```bat
py -3.13 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

`run.cmd` фиксирует именно эту команду; `python` (3.10.7) не используется. `--reload` - только
локально при разработке (рестарт сбрасывает сессию, что допустимо по спецификации). В `main.py` -
проверка `sys.version_info >= (3, 11)` с понятным сообщением при неверном интерпретаторе;
рекомендуемый и проверяемый интерпретатор - 3.13.

---

## 3. Принятые решения (1-12)

1. **Таймер раунда живёт на сервере.** Стартует только при открытии приёма ответов, ставится на
   паузу при переходе в `PLAYER_ANSWERING`, хранит `remaining_ms`; при «Неверно» и «Сбросить
   кнопки» возобновляется с остатком. Клиенты лишь интерполируют остаток. Реализация:
   `game/timer.py`, поле `timer` снапшота.
2. **Медиа адресуются относительно пака.** `data/quizzes/media/<pack-id>/`, в JSON - только имя
   файла, путь/URL строит `PackStore`. Реализация: `pack_store.py`.
3. **Один процесс Uvicorn, Python 3.13.** `py -3.13 ... --workers 1`, состояние в памяти процесса;
   сессия не переживает рестарт, паки - да. Реализация: `run.cmd`, `main.py`, `config.py`.
4. **Несколько открытых `/host` работают с общей сессией.** Любая мутация проверяет допустимость
   команды в текущем состоянии; недопустимая - no-op без роста `version`. Реализация:
   `game/engine.py`, `game/states.py`.
5. **Экспорт - JSON, медиа переносятся папкой.** Экспорт скачивает `pack.json`; изображения лежат
   в `data/quizzes/media/<pack-id>/` и копируются вместе с паком. ZIP-бандл не используем.
   Импорт принимает JSON; отсутствующие изображения дают плейсхолдер. Реализация: `pack_store.py`,
   `routers/packs.py`.
6. **Нет самостоятельной регистрации игроков.** Слоты `/player/1..3` - подписка на слот; имена и
   счета задаёт ведущий. Снапшоты с монотонной `version`; `correct_answer` не уходит в
   `projector`/`player` до `ANSWER_REVEALED`. После раскрытия ответ получают проектор и ведущий;
   `/player/*` не получает его ни в одном состоянии. Реализация: `game/snapshot.py`,
   `static/js/core.js`.
7. **«Сбросить кнопки» не перезапускает таймер.** Действие снимает победителя и блокировки,
   возобновляет таймер с остатком; при остатке меньше `MIN_REMAINING_MS` раунд сразу закрывается
   как таймаут. Реализация: `game/timer.py`, `game/engine.py`.
8. **Вопрос можно вернуть после раскрытия.** В `ANSWER_REVEALED` ведущий после подтверждения
   выполняет полный откат: ответ снова скрывается, начисление/штраф за вопрос отменяются,
   вердикт и блокировки очищаются, все трое разблокируются, таймер стартует заново с полной
   длительностью пака. Ручные правки счёта и имена сохраняются. Реализация: `game/engine.py`,
   `game/snapshot.py`.
9. **«Новая игра» спрашивает состав.** После `FINISHED` ведущий выбирает «те же игроки» (имена
   сохраняются) или «новые игроки» (имена сбрасываются к «Игрок 1/2/3»); счёт и блокировки
   сбрасываются в обоих случаях. Реализация: `game/engine.py`, `host.js`.
10. **Слот игрока принадлежит последнему подключению.** Новое подключение к `/player/N` становится
    активным; предыдущие вкладки получают `you.active=false`, видят «слот занят другим
    устройством» и не могут отправлять `buzz`. Реализация: `realtime.py`, `routers/ws.py`,
    `player.js`.
11. **Оформление - пресеты плюс ограниченная кастомизация, водяной знак вне темы.** Пак хранит
    тему (пресет, фон, цвета, типографику, оформление вопросов); редактор валидирует контраст
    WCAG AA и показывает живое превью; водяной знак рендерится из глобальной конфигурации и не
    имеет переключателя. Реализация: `themes.py`, `theme.js`, `editor.js`, `projector.js`.
12. **Вопросы бывают с готовым ответом и без.** `Question.answer` nullable: `null` — открытый
    вопрос, ведущий судит вручную. В редакторе есть переключатель «есть готовый ответ»; в
    снапшоте `has_answer`, а `correct_answer` остаётся `null`. Вердикты и начисление баллов
    работают одинаково. Реализация: `models.py`, `game/snapshot.py`, `editor.js`, `host.js`,
    `projector.js`.

---

## 4. Дополнительные уточнения (1-10)

| № | Требование | Реализация | Приёмка |
|---|---|---|---|
| 1 | Водяной знак `created by cbetaXXX`, переопределяется через `WATERMARK_TEXT`; запуск строго `py -3.13`, `--workers 1` | `AppConfig.watermark` -> `config.watermark` в снапшоте -> блок `#watermark` в `projector.html`; `run.cmd` | текст меняется без правки кода; `py -3.10` не участвует |
| 2 | В v1 нет HTTP/Serial-эндпоинтов: только интерфейс плюс `GameBuzzerInput` для `host` и `player`; контрактный тест `tests/test_buzz_handler_contract.py` с `FakeSerialInput` | `input/base.py`, `input/ws_ui.py`; тест параметризован по адаптерам | новый адаптер даёт тот же игровой результат без правок `game/engine.py` (поведение + git-хэш файла) |
| 3 | `requirements-dev.txt` (`pytest`, `pytest-asyncio`, `httpx`, `pytest-cov`) и каталог `tests/` | файлы + секция `[tool.pytest.ini_options]` (`asyncio_mode=auto`) | `py -3.13 -m pytest -q` зелёный |
| 4 | Источник истины при F5: снимок в памяти движка; рестарт сервера сбрасывает сессию, паки целы | WS-connect сразу отдаёт снапшот; `GET /api/state` как fallback для отладки | F5 на `/host`, `/projector`, `/player/N` восстанавливает состояние меньше 2 с (SC-007) |
| 5 | Таймер на паузе в `PLAYER_ANSWERING`, возобновление с остатком при «Неверно»; «Сбросить кнопки» без полного рестарта таймера; при остатке меньше либо равно 0 или ниже порога - сразу таймаут | `RoundTimer.pause/resume`, `MIN_REMAINING_MS`, `_resume_or_timeout()` | `test_timer_resume.py` (остатки 0 / 100 / 250 мс) |
| 6 | Все мутации под единым `asyncio.Lock`, без `await` в критической секции, с проверкой допустимого состояния | `_command()` + `ALLOWED` | `test_idempotency.py`: двойной вердикт, двойной `next`, 200 параллельных `buzz` - 1 победитель, 1 начисление |
| 7 | Медиа в `data/quizzes/media/<pack-id>/`; в JSON только имя файла; полный путь строит `PackStore`; экспорт JSON с переносом папки медиа | `PackStore.media_path/media_url/save_image`, `export_json()` | `test_pack_store.py`: копирование папки пака не ломает ссылки |
| 8 | Имена задаёт только ведущий; клиент отбрасывает устаревшие снапшоты по `version`; `correct_answer` не попадает в payload `projector` до `ANSWER_REVEALED`, а в `player` — никогда | `set_player_name` только для `role=host`; `core.js` хранит `lastVersion`; redaction в `build_snapshot()` | `test_snapshots_redaction.py` + тест «player не может менять имя» |
| 9 | Продукт — конструктор викторин: пресеты оформления, кастомизация фона/вопросов, живое превью; водяной знак нельзя убрать | `themes.py`, `editor.html/js`, `projector.js`, `theme.css` | `test_themes.py` + ручное превью |
| 10 | Вопросы могут быть с готовым ответом и без: `answer=null`, переключатель в редакторе, `has_answer` в снапшоте, «Ответ не предусмотрен» на проекторе | `models.py`, `snapshot.py`, `editor.js`, `host.js`, `projector.js` | `test_no_answer.py` + ручная проверка |

---

## 5. Тестовая стратегия

`requirements-dev.txt`: `pytest`, `pytest-asyncio`, `httpx`, `pytest-cov`. Запуск:
`py -3.13 -m pytest -q`.

| Файл | Что проверяет |
|---|---|
| `tests/conftest.py` | фикстуры: `tmp_data_dir`, `pack_factory`, `engine`, ASGI-клиент с WS (starlette `TestClient`) |
| `tests/test_buzz_handler_contract.py` | контракт: `BuzzerInputHandler` параметризован по `[WebSocketUiBuzzerInput, FakeSerialInput]`; одинаковый сценарий (open -> press -> winner) даёт одинаковый результат; второй источник подключается без изменения `game/engine.py` |
| `tests/test_engine_flow.py` | сценарии US1 (лобби, вопрос, приём, победитель, верно, следующий, пьедестал) |
| `tests/test_state_machine.py` | недопустимые команды отклоняются, `version` не растёт, состояние не меняется |
| `tests/test_timer_resume.py` | пауза в `PLAYER_ANSWERING`; «Неверно» возобновляет с остатком; «Сбросить кнопки» сохраняет остаток; остатки 0 и 100 мс дают сразу `ANSWER_REVEALED`/`TIMEOUT`; истечение в `BUZZER_OPEN` даёт таймаут с `winner = None` |
| `tests/test_idempotency.py` | двойной вердикт (две вкладки `/host`), двойной `next_question`, 200 конкурентных `BUZZ` - ровно один победитель и одно начисление (SC-005) |
| `tests/test_rollback.py` | «Вернуть вопрос» отменяет начисление/штраф за вопрос, скрывает ответ, разблокирует всех и перезапускает таймер с полной длительностью; ручные правки счёта и имена сохраняются; повторный откат отклоняется |
| `tests/test_new_game.py` | «Новая игра» с сохранением имён и со сбросом к «Игрок 1/2/3»; счёт и блокировки обнуляются в обоих случаях; команда доступна только из `FINISHED` |
| `tests/test_snapshots_redaction.py` | `correct_answer` отсутствует у `player` всегда, у `projector` — до `ANSWER_REVEALED` и присутствует после; у `host` есть всегда; `version` строго растёт |
| `tests/test_pack_store.py` | атомарная запись (старый файл цел при ошибке), битый JSON не роняет сервис, медиа-пути, `..` отклоняется, импорт с коллизией id, экспорт JSON и перенос папки медиа |
| `tests/test_themes.py` | не менее пяти пресетов валидны; контрастные и неконтрастные пары; resolve переопределений вопроса; тема попадает в снапшот проектора; водяной знак отсутствует в Theme и не отключается; изменение темы не влияет на активную сессию |
| `tests/test_no_answer.py` | вопрос с `answer=null` проходит схему, играется, получает вердикт; `has_answer=false`, `correct_answer=null`; проектор показывает «Ответ не предусмотрен» |
| `tests/test_ws_api.py` | подключение по ролям, снапшот на connect, ack/error, восстановление после reconnect (F5); второе подключение к слоту игрока вытесняет первое, старая вкладка получает `active=false` и не может жать |
| `tests/test_latency.py` (`@pytest.mark.slow`) | p95 задержки от приёма `buzz` до публикации меньше 50 мс (конституция III, SC-001) |
| `scripts/measure_latency.py` | воспроизводимый замер для релиза (200 нажатий, отчёт p50/p95/p99) |

Дополнительно - ручной чек-лист приёмки (US1 independent test) в `README.md`.

---

## 6. Фазы реализации

### Фаза 0. Каркас и окружение (30-45 мин, риск LOW)

1. `.gitignore` (`__pycache__/`, `.pytest_cache/`, локальные данные).
2. `requirements.txt`: `fastapi==0.115.14`, `uvicorn[standard]==0.34.3`, `python-multipart==0.0.34`.
3. `requirements-dev.txt`: `pytest`, `pytest-asyncio`, `httpx==0.28.1`, `pytest-cov`.
4. `pytest.ini` с `asyncio_mode=auto` и маркером `slow`.
5. `run.cmd` с `py -3.13 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1`.
6. `app/__init__.py`, `data/quizzes/.gitkeep`, обновить `.specify/feature.json` при необходимости.
7. Проверка: `py -3.13 -m pip install -r requirements-dev.txt`, `py -3.13 -m pytest -q`.

### Фаза 1. Модели и хранилище паков (3-4 ч, риск MEDIUM)

1. `app/models.py`: `QuizPack`, `Question`, `Theme`, `schema_version`, валидаторы (непустое
   название, хотя бы один вопрос, положительная цена, непустой текст и ответ, безопасные
   диапазоны темы).
2. `app/themes.py`: встроенные пресеты, resolve темы с переопределениями вопроса, расчёт и
   проверка контраста WCAG AA, fallback на пресет «Классика».
3. `app/pack_store.py`: `list_packs()`, `load(pack_id)`, `save(pack)` (tmp + `os.replace`),
   `delete`, `duplicate`, `save_image`, `media_path`, `media_url`, `export_json`, `import_json`.
4. `app/config.py`: `AppConfig.load()` из env с дефолтами и валидацией; пустой `WATERMARK_TEXT`
   заменяется значением по умолчанию.
5. `pack_factory` в `tests/conftest.py`; тесты `test_pack_store.py`, `test_themes.py`.
   - Зависимость: нет. Риск: атомарность на Windows (`os.replace`), обработка битого JSON,
     контраст кастомных цветов.

### Фаза 2. Движок игры (4-5 ч, риск HIGH)

1. `app/game/states.py`: enum'ы `GameState`, `Command` и таблица `ALLOWED`.
2. `app/game/snapshot.py`: `build_snapshot(session, role, slot, config)` + redaction; проектору
   отдаётся разрешённая тема и фон текущего вопроса, host/player получают `theme: null`.
3. `app/game/engine.py`: `GameEngine` со всеми командами через `_command()`; счёт, победитель,
   блокировки, `seq`, `version`, `wire_inputs()`, учёт дельт текущего вопроса для полного отката.
4. Тесты: `test_engine_flow.py`, `test_state_machine.py`, `test_snapshots_redaction.py`,
   `test_idempotency.py` (двойные вердикты и `next`), `test_rollback.py` (полный откат вопроса).
   - Зависимость: фаза 1. Риск: гонки команд, утечка `correct_answer`.

### Фаза 3. Таймер раунда (2-3 ч, риск HIGH)

1. `app/game/timer.py`: `RoundTimer` с `start/pause/resume/cancel/remaining_ms` и callback
   `on_expire`.
2. `_resume_or_timeout()` в движке; `pause()` при `BUZZ`, `cancel()` при верном вердикте,
   `resume()` при «Неверно» и «Сбросить кнопки», `start(pack.timer_seconds)` при
   `reopen_question`.
3. Тесты `test_timer_resume.py`: порог `MIN_REMAINING_MS`, гонка «истечение против ручной команды».
   - Зависимость: фаза 2. Риск: двойной переход при одновременном истечении и вердикте.

### Фаза 4. Слой ввода и контракт (2 ч, риск MEDIUM)

1. `app/input/base.py`: `BuzzerInputHandler`, `GameBuzzerInput`, `InputSource`.
2. `app/input/ws_ui.py`: `WebSocketUiBuzzerInput` (bind sink, нормализация, `start/stop`).
3. `tests/test_buzz_handler_contract.py`: `FakeSerialInput` + параметризация по адаптерам + проверка
   неизменности `game/engine.py`.
4. Сценарий 200 конкурентных нажатий из двух источников в `test_idempotency.py`.
   - Зависимость: фазы 2 и 3. Риск: протаскивание деталей транспорта в движок.

### Фаза 5. FastAPI, WS-хаб, REST паков (4-5 ч, риск MEDIUM)

1. `app/realtime.py`: `SnapshotHub` (реестр подключений, `publish()` с `put_nowait` и drop-oldest,
   `last_version`).
2. `app/routers/ws.py`: `/ws`, первичный снапшот, приём команд, ack/error, ping/pong, контроль роли
   (игрок не может менять имена и счёт), владение слотом: последнее подключение активно, старые
   вкладки получают `SLOT_NOT_ACTIVE`.
3. `app/routers/packs.py`: список, чтение, сохранение, удаление, дублирование, upload контентных
   и фоновых изображений, сохранение темы через `themes.validate`, `GET /api/themes` со списком
   пресетов, import/export.
4. `app/routers/pages.py`: отдача HTML; `app/routers/media.py`: `/media/{pack_id}/{file}` с защитой
   от traversal.
5. `app/main.py`: `create_app()`, lifespan (создание движка, `wire_inputs`, graceful stop таймера),
   монтирование `/static`.
6. Тесты `test_ws_api.py`; ручная проверка `GET /projector` = 200.
   - Зависимость: фазы 1-4. Риск: несколько вкладок `/host`, отключение клиентов.

### Фаза 6. Фронтенд (7-9 ч, риск MEDIUM)

1. `static/js/core.js`: WS-клиент с автопереподключением, `lastVersion`, отбрасывание устаревших
   снапшотов, индикатор соединения, `sendCommand(id, name, args)`.
2. `templates/player.html` + `player.js`: слот из URL, большая кнопка (не меньше 120 px), мини-табло
   со счетами всех трёх игроков, локальный отклик, «Вы не успели», причина неактивности, режим
   только просмотра при `active=false`; текст вопроса и правильный ответ на телефон не передаются.
3. `templates/projector.html` + `projector.js`: 16:9, масштабируемая типографика, карточки игроков,
   таймер, «Время вышло», пьедестал, звук через WebAudio (без ассетов), fullscreen по клику,
   применение темы из снапшота через CSS-переменные и отдельный водяной знак.
4. `templates/host.html` + `host.js`: кнопки по состоянию, ручные «Игрок 1/2/3», вердикты,
   «Сбросить кнопки», «Вернуть вопрос» с подтверждением, «+/-» счёт, переименование, правильный
   ответ, остаток времени, статус экранов, «Новая игра» с выбором «те же/новые игроки».
5. `static/css/*`: контраст WCAG AA, размеры под 10 м, без анимаций, шумных текстур и градиентного
   шума; фон темы с затемнением; водяной знак не перекрывает контент (проверка на 1280x720,
   1920x1080, 2560x1440).
   - Зависимость: фаза 5. Риск: рассинхрон версий, автоплей звука, контраст кастомного фона.

### Фаза 7. Редактор, оформление и медиа-UI (8-10 ч, риск MEDIUM)

1. `templates/editor.html` + `editor.js`: список паков, форма, порядок вопросов, дублирование,
   удаление, предупреждение о несохранённых изменениях.
2. Конструктор оформления: вкладка темы, не менее пяти пресетов, выбор фона (цвет/локальное
   изображение с затемнением), цвета, системный шрифт, масштаб, выравнивание вопроса,
   переопределения для вопроса, живое превью проектора и индикатор контраста WCAG AA.
3. Водяной знак: только отображение в превью и подпись «не отключается»; никаких полей текста,
   прозрачности или видимости в панели темы.
4. Загрузка картинок: контентная и фоновая, file input, POST, превью, плейсхолдер при отсутствии.
5. Переключатель «У вопроса есть готовый ответ»: при выключении `answer=null`, поле ответа
   отключается; сохранение вопроса без ответа разрешено, сервер и проектор показывают
   «Ответ не предусмотрен».
6. Импорт JSON с предпросмотром и обработкой ошибок; экспорт — скачивание JSON и подсказка
   скопировать папку `media/<pack-id>/` вместе с паком.
   - Зависимость: фаза 5. Риск: валидация импорта, контраст темы, большие файлы.

### Фаза 8. Качество, документация, приёмка (3-4 ч, риск LOW)

1. `scripts/measure_latency.py` и прогон; зафиксировать p95 в README и релиз-ноте.
2. Полный `py -3.13 -m pytest -q`; покрытие `game/*`, `pack_store` и `themes` не ниже 80 процентов.
3. `README.md`: установка, `run.cmd`, env-переменные, структура пака и медиа, пресеты оформления,
   ручной чек-лист US1.
4. Сверка с `specs/001-local-quiz-system/checklists/requirements.md` и пятью принципами конституции.

**Итого**: около 34-45 часов чистой реализации; критический путь - фазы 2, 3, 5, 6, 7.

---

## 7. Трассировка требований

| Требования | Модуль | Тест |
|---|---|---|
| FR-001...FR-007 (роли, синхронизация, F5) | `routers/pages.py`, `routers/ws.py`, `realtime.py`, `static/js/core.js` | `test_ws_api.py` |
| FR-010...FR-022 (паки, редактор, атомарность, включая FR-013a) | `pack_store.py`, `routers/packs.py`, `static/js/editor.js` | `test_pack_store.py`, `test_no_answer.py` |
| FR-030...FR-049 (игровой цикл и откат) | `game/engine.py`, `game/states.py` | `test_engine_flow.py`, `test_state_machine.py`, `test_idempotency.py`, `test_rollback.py`, `test_new_game.py` |
| FR-050...FR-057 (проектор, водяной знак) | `templates/projector.html`, `projector.js` | ручной чек-лист, три разрешения |
| FR-060...FR-067 (пульт ведущего) | `templates/host.html`, `host.js` | ручной чек-лист, `test_ws_api.py` |
| FR-070...FR-075 (телефоны игроков) | `templates/player.html`, `player.js` | ручной чек-лист, `test_ws_api.py` |
| FR-080...FR-084 (конфиг, ввод) | `config.py`, `input/*` | `test_buzz_handler_contract.py`, `test_latency.py` |
| FR-090...FR-099 (оформление и пресеты) | `themes.py`, `editor.js`, `projector.js`, `theme.css` | `test_themes.py`, ручное превью |

---

## 8. Риски и митигации

- **HIGH. Гонка «истечение таймера» против ручной команды.** Callback таймера идёт через тот же
  `_command(TIMEOUT)` и проверяет `state == BUZZER_OPEN`; иначе no-op. Обязателен тест на гонку.
- **HIGH. Единый lock и broadcast.** Долгий broadcast под lock убил бы порог 50 мс. Публикация вне
  lock, `put_nowait`; порядок сохраняется, так как между выходом из lock и `publish` нет `await`.
- **HIGH. Порог 50 мс (SC-001).** Никакого дискового ввода-вывода в пути нажатия; `json.dumps`
  один раз на роль; очередь с drop-oldest; замер в `test_latency.py` и `scripts/measure_latency.py`.
- **MEDIUM. Утечка `correct_answer`.** Redaction в одном месте (`build_snapshot`) плюс тест на все
  состояния и роли; host-payload не кэшируется как общий.
- **MEDIUM. Контраст кастомной темы.** Пресеты фиксированы и проверены; кастомные цвета проходят
  WCAG AA, неконтрастная тема не сохраняется; живое превью показывает проблему до сохранения.
- **MEDIUM. Водяной знак скрыт темой.** Watermark не входит в `Theme`, рендерится отдельным блоком
  из `config.watermark`; в редакторе нет полей видимости, прозрачности или текста знака.
- **LOW. Фоновое изображение перегружает проектор.** Локальный файл до 5 МБ, обязательный
  затемняющий оверлей, fallback на цвет пресета при отсутствии файла.
- **MEDIUM. Медиа и Windows-пути.** `pathlib` вместо строковой склейки, отказ от `..` и абсолютных
  путей, `os.replace` для атомарности, `uuid4`-имена для загруженных файлов.
- **MEDIUM. Случайный запуск на `python` 3.10.7.** `run.cmd` с `py -3.13`, проверка версии в
  `main.py`, предупреждение в README.
- **MEDIUM. Несколько вкладок `/host`.** Идемпотентность через `ALLOWED` и `version`; отклонённая
  команда возвращает error только инициатору.
- **MEDIUM. Две вкладки `/player/N`.** Активно только последнее подключение; старая вкладка
  получает `active=false` и не может влиять на игру, пока не переподключится.
- **MEDIUM. Откат после показа ответа.** Аудитория уже могла увидеть ответ; откат не делает показ
  обратимым. Кнопка «Вернуть вопрос» требует подтверждения и доступна только в `ANSWER_REVEALED`.
- **LOW. Звук, автоплей, fullscreen.** WebAudio после первого клика; fullscreen по клику; оба
  пункта в ручном чек-листе.
- **LOW. Водяной знак перекрывает контент.** Фиксированный блок с `pointer-events: none` и отступом
  контента; проверка на трёх разрешениях (SC-010).

---

## 9. Значения по умолчанию (предложение для v1)

1. **Экспорт.** JSON-файл + папка `media/<pack-id>/`, переносимая вместе с ним; ZIP не используем.
2. **`MIN_REMAINING_MS`.** 250 мс: не запускаем «нулевой» таймер, но и не съедаем заметную секунду.
3. **История начислений.** Хранится в памяти для отладки и не отдаётся в снапшот.
4. **Звук buzzer.** WebAudio-синтез: без внешних ассетов и вопросов лицензии.
5. **Демо-пак.** `data/quizzes/demo.json` коммитится, чтобы первый запуск сразу показывал игру.
6. **Оформление.** Не менее пяти встроенных пресетов (плюс «Тёплый вечер»); кастом ограничен
   цветами, системным шрифтом, масштабом и локальным фоном; водяной знак всегда глобальный и не
   отключается.

---

## 10. Definition of Done

- [ ] `py -3.13 -m pytest -q` зелёный; `test_latency.py` даёт p95 меньше 50 мс.
- [ ] `run.cmd` поднимает сервер на одном процессе; `python` и 3.10 не используются.
- [ ] US1 (полный раунд вручную) и US2 (три телефона) проходят по чек-листу; F5 на всех экранах
      восстанавливает состояние.
- [ ] `correct_answer` отсутствует у `player` всегда и у `projector` до `ANSWER_REVEALED`; после
      раскрытия проектор его получает (тест).
- [ ] Экспорт JSON и перенос папки `media/<pack-id>/` работают; импорт находит медиа, а при его
      отсутствии показывает плейсхолдер; копирование пака не ломает ссылки.
- [ ] Полный откат вопроса работает: ответ скрыт, начисление/штраф отменены, все разблокированы,
      таймер перезапущен; ручные правки счёта сохранены (`test_rollback.py`).
- [ ] «Новая игра» предлагает «те же/новые игроки», корректно сохраняет или сбрасывает имена
      (`test_new_game.py`).
- [ ] Второе подключение к `/player/N` вытесняет первое; старая вкладка read-only и не может
      отправить `buzz` (`test_ws_api.py`).
- [ ] Не менее пяти пресетов и кастомная тема применяются на проекторе; неконтрастная тема не
      сохраняется (`test_themes.py`, ручное превью).
- [ ] Водяной знак виден при каждом пресете, не имеет переключателя в редакторе и не меняется темой.
- [ ] Изменение темы во время активной игры не влияет на текущую сессию.
- [ ] Вопрос без готового ответа сохраняется (`answer=null`), играется и показывает на проекторе
      «Ответ не предусмотрен» (`test_no_answer.py`).
- [ ] Водяной знак из `WATERMARK_TEXT` виден в шести состояниях и не перекрывает контент на
      1280x720, 1920x1080, 2560x1440.
- [ ] README содержит инструкцию запуска, таблицу env-переменных и формат пака.
