from .content import BOOKS, PAGE_SIZE, cards, get_unit, index, page_buttons, questions, unit_label


class Student:
    def __init__(self, telegram, storage):
        self.telegram = telegram
        self.storage = storage

    def home(self, chat):
        student = self.storage.student(chat)
        book_id = student["book"] if student else None
        if book_id not in BOOKS:
            self.telegram.send(
                chat, "👋 Привет! Ты в клубе английского.\n\n"
                      "Учитель назначит учебник и откроет материалы. "
                      "После этого нажми «🔄 Проверить доступ».",
                [[("🔄 Проверить доступ", "s")]],
            )
            return
        book = BOOKS[book_id]
        opened = self.storage.opened(chat, book_id)
        rows = [[(f"📖 {unit_label(unit)}", f"u:{book_id}:{unit['id']}")]
                for unit in book["units"] if unit["id"] in opened]
        if rows:
            hint = "👇 Выбери урок, чтобы открыть карточки и сыграть в мини-тест."
        else:
            hint = "⏳ Учитель скоро откроет материалы. Нажми кнопку, чтобы проверить доступ."
        self.telegram.send(chat, f"📚 {book['title']}\n\n{hint}",
                           rows + [[("🔄 Проверить доступ", "s")]])

    def unit_menu(self, chat, book, unit):
        unit_id = unit["id"]
        totals = []
        rows = []
        for kind, title in (("w", "Слова"), ("g", "Грамматика")):
            items = cards(unit, kind)
            if items:
                count = len(self.storage.marked(chat, book, unit_id, kind))
                icon = "🔤" if kind == "w" else "🧩"
                totals.append(f"{icon} {title}: {count}/{len(items)} отмечено")
                rows.append([(f"{icon} {title}", f"l:{book}:{unit_id}:{kind}:0")])
        total = len(questions(book, unit))
        if total:
            quiz = self.storage.quiz(chat)
            same = quiz and quiz["book"] == book and quiz["unit"] == unit_id
            rows.append([("🎮 Продолжить игру" if same else "🎮 Начать мини-тест", f"q:{book}:{unit_id}")])
            result = self.storage.result(chat, book, unit_id)
            if result:
                totals.append(f"🏆 Рекорд: {result['best']}/{total} · попыток: {result['attempts']}")
        rows.append([("↩️ К урокам", "s")])
        hint = "👇 Выбери, что повторить. В мини-тесте за каждый верный ответ начисляется 1 балл."
        self.telegram.send(chat, "\n".join([f"📖 {unit_label(unit)}", *totals, "", hint]), rows)

    def list_cards(self, chat, book, unit, kind, page):
        items = cards(unit, kind)
        start = page * PAGE_SIZE
        if not 0 <= start < len(items):
            return
        uid = unit["id"]
        marked = self.storage.marked(chat, book, uid, kind)
        rows = [[(("✅ " if i in marked else "▫️ ") + item[0], f"c:{book}:{uid}:{kind}:{i}")]
                for i, item in enumerate(items[start:start + PAGE_SIZE], start)]
        rows += page_buttons(page, len(items), f"l:{book}:{uid}:{kind}")
        rows.append([("↩️ К уроку", f"u:{book}:{uid}")])
        title = "🔤 Слова" if kind == "w" else "🧩 Грамматика"
        hint = "👇 Выбери карточку. ✅ означает, что ты уже её отметил."
        self.telegram.send(chat, f"{title} · страница {page + 1}\n\n{hint}", rows)

    def card(self, chat, book, unit, kind, item_id, mark=None):
        items = cards(unit, kind)
        if not 0 <= item_id < len(items):
            return
        uid = unit["id"]
        if mark is not None:
            self.storage.set_mark(chat, book, uid, kind, item_id, mark)
        marked = item_id in self.storage.marked(chat, book, uid, kind)
        base = f"{book}:{uid}:{kind}:{item_id}"
        rows = [[("↩️ Снять отметку" if marked else "✅ Уже знаю",
                  f"m:{base}:{int(not marked)}")]]
        nav = []
        if item_id > 0:
            nav.append(("⬅️ Назад", f"c:{book}:{uid}:{kind}:{item_id - 1}"))
        if item_id + 1 < len(items):
            nav.append(("Дальше ➡️", f"c:{book}:{uid}:{kind}:{item_id + 1}"))
        if nav:
            rows.append(nav)
        rows.append([("📋 К списку", f"l:{book}:{uid}:{kind}:{item_id // PAGE_SIZE}")])
        icon = "🔤" if kind == "w" else "🧩"
        hint = ("✅ Карточка отмечена. Можешь перейти дальше или снять отметку."
                if marked else "👇 Прочитай и нажми «✅ Уже знаю», если всё понятно.")
        text = "\n\n".join([f"{icon} Карточка {item_id + 1}/{len(items)}", *items[item_id], hint])
        self.telegram.send(chat, text, rows, self.storage.image(book, uid, kind, item_id))

    def show_question(self, chat, book, unit, quiz, feedback=""):
        items = questions(book, unit)
        step = quiz["step"]
        if not 0 <= step < len(items):
            return
        question = items[step]
        rows = [[(f"{chr(65 + i)} · {option}", f"r:{book}:{unit['id']}:{quiz['token']}:{step}:{i}")]
                for i, option in enumerate(question["options"])]
        rows.append([("↩️ К уроку", f"u:{book}:{unit['id']}")])
        progress = "🟩" * step + "⬜" * (len(items) - step)
        text = (f"🎮 Вопрос {step + 1}/{len(items)}  {progress}\n"
                f"⭐ Баллы: {quiz['score']}\n\n{question['prompt']}\n\n👇 Выбери один вариант.")
        if feedback:
            text = f"{feedback}\n\n{text}"
        self.telegram.send(chat, text, rows, self.storage.image(book, unit["id"], "q", step))

    def quiz_action(self, chat, book, unit, action, args):
        items = questions(book, unit)
        quiz = self.storage.quiz(chat)
        uid = unit["id"]
        same = quiz and quiz["book"] == book and quiz["unit"] == uid
        if action == "q" and items:
            self.show_question(chat, book, unit, quiz if same else self.storage.start_quiz(chat, book, uid))
            return
        if not same or not args or args[0] != quiz["token"]:
            return
        step = quiz["step"]
        if len(args) < 2 or index(args[1]) != step or not 0 <= step < len(items):
            return
        if action == "n":
            self.show_question(chat, book, unit, quiz)
            return
        question = items[step]
        choice = index(args[2]) if len(args) == 3 else -1
        if not 0 <= choice < len(question["options"]):
            return
        correct = choice == question["correct"]
        next_step, score = self.storage.answer(quiz, correct, len(items))
        feedback = "🎉 Верно! +1 балл" if correct else f"💡 Верный ответ: {question['options'][question['correct']]}."
        text = f"{feedback}\n{question['why']}"
        if next_step < len(items):
            self.show_question(chat, book, unit, self.storage.quiz(chat), feedback=text)
            return
        text += (f"\n\n🏁 Игра завершена! Результат: {score} из {len(items)}."
                 "\n🔁 Можешь сыграть ещё раз или вернуться к карточкам урока.")
        rows = [[("🔁 Сыграть ещё", f"q:{book}:{uid}"), ("↩️ К уроку", f"u:{book}:{uid}")]]
        self.telegram.send(chat, text, rows)

    def action(self, chat, payload):
        if payload == ["s"]:
            self.home(chat)
            return
        if len(payload) < 3:
            return
        action, book, uid, *args = payload
        unit = get_unit(book, uid)
        if not unit or not self.storage.allowed(chat, book, uid):
            self.telegram.send(chat, "🔒 Этот материал сейчас недоступен. Вернись к списку открытых уроков.", [[("📚 К урокам", "s")]])
            return
        if action == "u":
            self.unit_menu(chat, book, unit)
        elif action in {"q", "r", "n"}:
            self.quiz_action(chat, book, unit, action, args)
        elif len(args) >= 2 and args[0] in {"w", "g"}:
            kind, value, *tail = args
            value = index(value)
            if action == "l":
                self.list_cards(chat, book, unit, kind, value)
            elif action == "c":
                self.card(chat, book, unit, kind, value)
            elif action == "m" and tail in (["0"], ["1"]):
                self.card(chat, book, unit, kind, value, tail == ["1"])
