import json
from pathlib import Path


DATA = Path(__file__).parent / "data"
BOOKS = {book["id"]: book for book in json.loads((DATA / "books.json").read_text())}
GRAMMAR = json.loads((DATA / "questions.json").read_text())
PAGE_SIZE = 8


def unit_label(unit):
    if "label" in unit:
        return unit["label"]
    prefix = "" if unit["id"] == "i" else f"Unit {unit['id']} · "
    return prefix + unit["title"]


def cards(unit, kind):
    if kind == "w":
        return [item for group in unit["words"] for item in group["items"]]
    return unit["rules"]


def questions(book_id, unit):
    key = f"{book_id}/{unit['id']}"
    items = [
        {"prompt": prompt, "options": options, "correct": correct, "why": why}
        for prompt, options, correct, why in GRAMMAR.get(key, [])
    ]
    words = cards(unit, "w")
    for index in dict.fromkeys([0, len(words) // 3, 2 * len(words) // 3]):
        if len(words) < 3:
            break
        word, answer = words[index]
        alternatives = list(dict.fromkeys(value for _, value in words if value != answer))
        if len(alternatives) < 2:
            continue
        options = alternatives[index % len(alternatives):] + alternatives[:index % len(alternatives)]
        options = options[:2]
        correct = len(items) % 3
        options.insert(correct, answer)
        items.append({
            "prompt": f"Как перевести «{word}»?",
            "options": options, "correct": correct, "why": f"{word} — {answer}.",
        })
    return items


def asset_label(item, kind):
    return item["prompt"] if kind == "q" else item[0]


def assets(book_id, unit, kind):
    return questions(book_id, unit) if kind == "q" else cards(unit, kind)


def get_unit(book_id, unit_id):
    book = BOOKS.get(book_id)
    return next((unit for unit in book["units"] if unit["id"] == unit_id), None) if book else None


def index(value):
    return int(value) if value.isascii() and value.isdecimal() and len(value) < 8 else -1


def page_buttons(page, total, prefix):
    row = []
    if page > 0:
        row.append(("‹ Назад", f"{prefix}:{page - 1}"))
    if (page + 1) * PAGE_SIZE < total:
        row.append(("Дальше ›", f"{prefix}:{page + 1}"))
    return [row] if row else []
