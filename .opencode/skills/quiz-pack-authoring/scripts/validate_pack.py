from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import themes
from app.models import QuizPack


def main() -> int:
    if len(sys.argv) != 2:
        print("Использование: validate_pack.py data/quizzes/<pack-id>.json")
        return 2

    path = Path(sys.argv[1])
    if not path.is_file():
        print(f"FAIL: файл не найден: {path}")
        return 1

    try:
        pack = QuizPack.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"FAIL: схема пака невалидна:\n{exc}")
        return 1

    errors: list[str] = []
    warnings: list[str] = []

    if pack.schema_version != 1:
        errors.append("schema_version должен быть 1")

    ids = [question.id for question in pack.questions]
    if len(ids) != len(set(ids)):
        errors.append("id вопросов должны быть уникальны")

    orders = sorted(question.order for question in pack.questions)
    if orders != list(range(1, len(pack.questions) + 1)):
        warnings.append("order вопросов лучше выставить 1..N без пропусков")

    media_dir = ROOT / "data" / "quizzes" / "media" / pack.id
    for question in pack.questions:
        for field_name in ("image", "background_image"):
            filename = getattr(question, field_name)
            if not filename:
                continue
            if "://" in filename or "/" in filename or "\\" in filename or ".." in filename:
                errors.append(f"question {question.id}.{field_name}: путь запрещён, нужно имя файла")
            elif not (media_dir / filename).is_file():
                warnings.append(
                    f"question {question.id}.{field_name}: файл media/{pack.id}/{filename} не найден"
                )

    background_image = pack.theme.background.image
    if pack.theme.background.type == "image" and background_image:
        if "://" in background_image or "/" in background_image or "\\" in background_image:
            errors.append("theme.background.image: путь запрещён, нужно имя файла")
        elif not (media_dir / background_image).is_file():
            warnings.append(
                f"theme.background.image: файл media/{pack.id}/{background_image} не найден"
            )

    errors.extend(themes.validate_theme(pack.theme))

    for warning in warnings:
        print(f"WARN: {warning}")
    for error in errors:
        print(f"ERROR: {error}")

    if errors:
        print(f"FAIL: {pack.id}, ошибок {len(errors)}")
        return 1

    print(
        f"OK: {pack.id} — «{pack.title}», вопросов {pack.question_count}, "
        f"тема {pack.theme.preset}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
