import json
import random

from .content import DATA, index


PHRASES = json.loads((DATA / "phrases.json").read_text())


class PhraseGame:
    def __init__(self, screen, storage):
        self.screen = screen
        self.storage = storage

    def progress(self, chat, book, units):
        assembled = self.storage.phrases_assembled(chat, book)
        totals = {unit["id"]: len(PHRASES.get(f"{book}/{unit['id']}", ())) for unit in units}
        return sum(min(assembled.get(uid, 0), total) for uid, total in totals.items()), sum(totals.values())

    def button(self, chat, book, unit):
        if not PHRASES.get(f"{book}/{unit}"):
            return None
        round_ = self.storage.phrase_round(chat, book, unit)
        active = round_ and round_["step"] < len(PHRASES[f"{book}/{unit}"])
        label = "🧩 Продолжить игру" if active else "🧩 Собери фразу"
        return label, f"p:{book}:{unit}"

    def play(self, chat, book, unit, args):
        phrases = PHRASES.get(f"{book}/{unit}")
        if not phrases:
            return
        round_ = self.storage.phrase_round(chat, book, unit)
        if not args:
            if not round_ or round_["step"] >= len(phrases):
                round_ = self.storage.start_phrase_round(chat, book, unit)
            self.show(chat, book, unit, phrases, round_)
            return

        if not round_ or len(args) != 3 or args[0] != round_["token"]:
            return
        revision = index(args[1])
        if revision != round_["revision"] or round_["step"] >= len(phrases):
            self.show(chat, book, unit, phrases, round_)
            return

        words, choices = self.words(phrases, round_)
        expected = self.tile(words[round_["placed"]])
        choice = index(args[2])
        hint = args[2] == "h"
        if not hint and not 0 <= choice < len(choices):
            return
        if not hint and choices[choice] != expected:
            self.show(chat, book, unit, phrases, round_, "Попробуй другое слово 🙂")
            return
        updated = self.storage.advance_phrase(round_, len(words), hint)
        if updated is None:
            return
        feedback = ""
        if updated["step"] != round_["step"]:
            feedback = f"✅ {phrases[round_['step']][1]}"
        elif hint:
            feedback = f"💡 Подставлено: {expected}"
        self.show(chat, book, unit, phrases, updated, feedback)

    @staticmethod
    def tile(word):
        return word.strip(".,!?;:()").lower()

    @classmethod
    def words(cls, phrases, round_):
        words = phrases[round_["step"]][1].split()
        tiles = [cls.tile(word) for word in words]
        original = list(dict.fromkeys(tiles))
        shuffled = original[:]
        random.Random(f"{round_['token']}:{round_['step']}").shuffle(shuffled)
        if shuffled == original:
            shuffled = shuffled[1:] + shuffled[:1]
        remaining = set(tiles[round_["placed"]:])
        return words, [tile for tile in shuffled if tile in remaining]

    def show(self, chat, book, unit, phrases, round_, feedback=""):
        step, score = round_["step"], round_["score"]
        back = [("↩ К уроку", f"u:{book}:{unit}")]
        if step >= len(phrases):
            text = f"🎉 Раунд закончен!\nБез подсказок: {score} из {len(phrases)}."
            if feedback:
                text = f"{feedback}\n\n{text}"
            self.screen.show(chat, text, [[("🔁 Сыграть ещё", f"p:{book}:{unit}"), *back]])
            return

        words, choices = self.words(phrases, round_)
        built = " ".join(words[:round_["placed"]])
        prefix = f"p:{book}:{unit}:{round_['token']}:{round_['revision']}"
        tiles = [(word, f"{prefix}:{i}") for i, word in enumerate(choices)]
        rows = [tiles[start:start + 3] for start in range(0, len(tiles), 3)]
        rows.append([("💡 Подсказка", f"{prefix}:h"), *back])
        lines = [f"🧩 Фраза {step + 1} из {len(phrases)}", "", phrases[step][0], ""]
        if built:
            lines.append(built)
        if feedback:
            lines.extend(["", feedback])
        elif not built:
            lines.append("Нажимай на слова по порядку. Подсказка подставит следующее слово.")
        self.screen.show(chat, "\n".join(lines), rows)
