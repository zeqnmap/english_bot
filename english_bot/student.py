from .content import BOOKS, cards, get_unit, index, questions, unit_label

from .phrase_game import PhraseGame


class Student:
    def __init__(self, screen, storage):
        self.screen = screen
        self.storage = storage
        self.phrase_game = PhraseGame(screen, storage)

    def home(self, chat, *, after=None):
        student = self.storage.student(chat)
        book_id = student["book"] if student else None
        if book_id not in BOOKS:
            self.screen.show(
                chat, "👋 Привет! Ты в клубе английского.\n\n"
                      "Учитель назначит учебник и откроет материалы. "
                      "После этого нажми «🔄 Проверить доступ».",
                [[("🔄 Проверить доступ", "s")]], after=after,
            )
            return
        book = BOOKS[book_id]
        opened = self.storage.opened(chat, book_id)
        units = [unit for unit in book["units"] if unit["id"] in opened]
        rows = [[(f"📖 {unit_label(unit)}", f"u:{book_id}:{unit['id']}")] for unit in units]
        lines = [f"📚 {book['title']}", ""]
        if units:
            total = sum(len(cards(unit, kind)) for unit in units for kind in ("w", "g"))
            known = sum(len(self.storage.marked(chat, book_id, unit["id"], kind))
                        for unit in units for kind in ("w", "g"))
            tests = [unit for unit in units if questions(book_id, unit)]
            finished = sum(self.storage.result(chat, book_id, unit["id"]) is not None for unit in tests)
            lines.extend(["Твой прогресс",
                          f"✅ Карточки: {known} из {total}"])
            if tests:
                lines.append(f"🎮 Тесты: {finished} из {len(tests)}")
            assembled, phrase_total = self.phrase_game.progress(chat, book_id, units)
            if phrase_total:
                lines.append(f"🧩 Фразы: {assembled} из {phrase_total}")
            lines.extend(["", "Выбери урок."])
        else:
            lines.append("Учитель пока не открыл уроки.")
            rows.append([("🔄 Проверить доступ", "s")])
        self.screen.show(chat, "\n".join(lines), rows, after=after)

    def help(self, chat, *, after=None):
        self.screen.show(
            chat,
            "❓ Как пользоваться ботом\n\n"
            "1. Отправь /start. Когда учитель откроет урок, он появится в твоём списке.\n"
            "2. Открой урок и нажми «📚 Повторить». «Знаю» сохраняет отметку, "
            "а «Дальше» оставляет карточку на потом.\n"
            "3. Нажми «🎮 Пройти тест» и выбирай ответы. После каждого ответа будет объяснение.\n\n"
            "4. В игре «🧩 Собери фразу» нажимай на английские слова по порядку.\n\n"
            "Чтобы вернуться в начало и посмотреть прогресс, выбери /start в меню Telegram.",
            [[("↩ К урокам", "s")]], after=after,
        )

    def unit_menu(self, chat, book, unit):
        uid = unit["id"]
        total = sum(len(cards(unit, kind)) for kind in ("w", "g"))
        known = sum(len(self.storage.marked(chat, book, uid, kind)) for kind in ("w", "g"))
        lines = [f"📖 {unit_label(unit)}"]
        rows = []
        if total:
            lines.append(f"Карточки: {known} из {total} отмечено")
            rows.append([("📚 Повторить", f"v:{book}:{uid}")])
        test_size = len(questions(book, unit))
        if test_size:
            quiz = self.storage.quiz(chat, book, uid)
            rows.append([("🎮 Продолжить тест" if quiz else "🎮 Пройти тест", f"q:{book}:{uid}")])
            result = self.storage.result(chat, book, uid)
            if result:
                lines.append(f"Лучший тест: {result['best']} из {test_size}")
        game_button = self.phrase_game.button(chat, book, uid)
        if game_button:
            rows.append([game_button])
        rows.append([("↩ К урокам", "s")])
        lines.extend(["", "Повтори карточки, пройди тест или собери фразу."])
        self.screen.show(chat, "\n".join(lines), rows)

    def review(self, chat, book, unit, args):
        uid = unit["id"]
        words, rules = cards(unit, "w"), cards(unit, "g")
        # Spread the rules through the deck while keeping both source orders.
        deck = [(2 * i, "w", i, item) for i, item in enumerate(words)]
        deck += [(2 * (i * len(words) // len(rules)) + 1, "g", i, item)
                 for i, item in enumerate(rules)]
        deck.sort()
        known = {kind: self.storage.marked(chat, book, uid, kind) for kind in ("w", "g")}
        complete = all(item_id in known[kind] for _, kind, item_id, _ in deck)
        back = [("↩ К уроку", f"u:{book}:{uid}")]
        if not args:
            start = 0
        elif len(args) == 2 and args[1] in {"skip", "known"}:
            position = index(args[0])
            if not 0 <= position < len(deck):
                return
            _, kind, item_id, _ = deck[position]
            if args[1] == "known":
                self.storage.set_mark(chat, book, uid, kind, item_id, True)
                known[kind].add(item_id)
            start = position + 1
        else:
            return
        for position in range(start, len(deck)):
            _, kind, item_id, item = deck[position]
            if not complete and item_id in known[kind]:
                continue
            title = "🔤 Слово" if kind == "w" else "🧩 Правило"
            text = "\n\n".join([title, *item])
            prefix = f"v:{book}:{uid}:{position}"
            choices = []
            if not complete:
                text += "\n\n«Знаю» — отметить. «Дальше» — оставить на потом."
                choices.append(("✓ Знаю", f"{prefix}:known"))
            choices.append(("Дальше →", f"{prefix}:skip"))
            self.screen.show(chat, text, [choices, back], self.storage.image(book, uid, kind, item_id))
            return
        remaining = sum(item_id not in known[kind] for _, kind, item_id, _ in deck)
        text = (f"На сегодня всё. Карточек без отметки: {remaining}. Их можно повторить позже."
                if remaining else "🎉 Все карточки отмечены. Можно проверить себя в тесте.")
        self.screen.show(chat, text, [back])

    def show_question(self, chat, book, unit, quiz, feedback=""):
        items = questions(book, unit)
        step = quiz["step"]
        if not 0 <= step < len(items):
            return
        question = items[step]
        rows = [[(option, f"r:{book}:{unit['id']}:{quiz['token']}:{step}:{i}")]
                for i, option in enumerate(question["options"])]
        rows.append([("↩️ К уроку", f"u:{book}:{unit['id']}")])
        text = (f"🎮 Вопрос {step + 1} из {len(items)} · Баллы: {quiz['score']}\n\n"
                f"{question['prompt']}\n\nВыбери ответ.")
        if feedback:
            text = f"{feedback}\n\n{text}"
        self.screen.show(chat, text, rows, self.storage.image(book, unit["id"], "q", step))

    def quiz_action(self, chat, book, unit, action, args):
        items = questions(book, unit)
        uid = unit["id"]
        quiz = self.storage.quiz(chat, book, uid)
        if action == "q":
            if items:
                self.show_question(chat, book, unit, quiz or self.storage.start_quiz(chat, book, uid))
            return
        if not quiz:
            if action == "r" and self.storage.result(chat, book, uid):
                self.unit_menu(chat, book, unit)
            return
        if len(args) < 2 or args[0] != quiz["token"]:
            return
        step = quiz["step"]
        submitted_step = index(args[1])
        if not 0 <= submitted_step <= step < len(items):
            return
        if action == "n" or submitted_step < step:
            self.show_question(chat, book, unit, quiz)
            return
        question = items[step]
        choice = index(args[2]) if len(args) == 3 else -1
        if not 0 <= choice < len(question["options"]):
            return
        correct = choice == question["correct"]
        outcome = self.storage.answer(quiz, correct, len(items))
        if outcome is None:
            return
        next_step, score = outcome
        feedback = "🎉 Верно! +1 балл" if correct else f"💡 Верный ответ: {question['options'][question['correct']]}."
        text = f"{feedback}\n{question['why']}"
        if next_step < len(items):
            self.show_question(chat, book, unit, self.storage.quiz(chat, book, uid), feedback=text)
            return
        text += (f"\n\n🏁 Игра завершена! Результат: {score} из {len(items)}."
                 "\n🔁 Можешь сыграть ещё раз или вернуться к карточкам урока.")
        rows = [[("🔁 Сыграть ещё", f"q:{book}:{uid}"), ("↩️ К уроку", f"u:{book}:{uid}")]]
        self.screen.show(chat, text, rows)

    def action(self, chat, payload):
        if payload == ["s"]:
            self.home(chat)
            return
        if len(payload) < 3:
            return
        action, book, uid, *args = payload
        unit = get_unit(book, uid)
        if not unit or not self.storage.allowed(chat, book, uid):
            self.screen.show(chat, "🔒 Этот материал сейчас недоступен. Вернись к списку открытых уроков.", [[("📚 К урокам", "s")]])
            return
        if action == "u":
            self.unit_menu(chat, book, unit)
        elif action in {"q", "r", "n"}:
            self.quiz_action(chat, book, unit, action, args)
        elif action == "p":
            self.phrase_game.play(chat, book, uid, args)
        elif action == "v":
            self.review(chat, book, unit, args)
        elif len(args) >= 2 and args[0] in {"w", "g"}:
            # Buttons in messages sent before the simplified menu still work.
            kind, value, *tail = args
            value = index(value)
            if action == "m" and tail in (["0"], ["1"]) and 0 <= value < len(cards(unit, kind)):
                self.storage.set_mark(chat, book, uid, kind, value, tail == ["1"])
            if action in {"l", "c", "m"}:
                self.review(chat, book, unit, [])
