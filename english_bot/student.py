from .content import BOOKS, PAGE_SIZE, cards, get_unit, index, page_buttons, questions, unit_label


class Student:
    def __init__(self, telegram, storage):
        self.telegram = telegram
        self.storage = storage

    def home(self, chat):
        student = self.storage.student(chat)
        book_id = student["book"] if student else None
        if book_id not in BOOKS:
            self.telegram.send(chat, "Ваш аккаунт готов. Учитель назначит учебник и откроет материал.",
                               [[("Обновить", "s")]])
            return
        book = BOOKS[book_id]
        opened = self.storage.opened(chat, book_id)
        rows = [[(unit_label(unit), f"u:{book_id}:{unit['id']}")]
                for unit in book["units"] if unit["id"] in opened]
        text = book["title"] + ("\n\nВыберите юнит." if rows else "\n\nЖдите, пока учитель откроет материал.")
        self.telegram.send(chat, text, rows + [[("Обновить", "s")]])

    def unit_menu(self, chat, book, unit):
        unit_id = unit["id"]
        totals = []
        rows = []
        for kind, title in (("w", "Слова"), ("g", "Грамматика")):
            items = cards(unit, kind)
            if items:
                count = len(self.storage.marked(chat, book, unit_id, kind))
                totals.append(f"{title}: {count}/{len(items)}")
                rows.append([(title, f"l:{book}:{unit_id}:{kind}:0")])
        total = len(questions(book, unit))
        if total:
            quiz = self.storage.quiz(chat)
            same = quiz and quiz["book"] == book and quiz["unit"] == unit_id
            rows.append([("Продолжить тест" if same else "Начать тест", f"q:{book}:{unit_id}")])
            result = self.storage.result(chat, book, unit_id)
            if result:
                totals.append(f"Рекорд: {result['best']}/{total} · попыток: {result['attempts']}")
        rows.append([("‹ Открытые юниты", "s")])
        self.telegram.send(chat, "\n".join([unit_label(unit), *totals]), rows)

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
        rows.append([("‹ Юнит", f"u:{book}:{uid}")])
        self.telegram.send(chat, "Слова" if kind == "w" else "Грамматика", rows)

    def card(self, chat, book, unit, kind, item_id, mark=None):
        items = cards(unit, kind)
        if not 0 <= item_id < len(items):
            return
        uid = unit["id"]
        if mark is not None:
            self.storage.set_mark(chat, book, uid, kind, item_id, mark)
        marked = item_id in self.storage.marked(chat, book, uid, kind)
        base = f"{book}:{uid}:{kind}:{item_id}"
        rows = [[("✅ Снять отметку" if marked else "Отметить как изученное",
                  f"m:{base}:{int(not marked)}")]]
        nav = []
        if item_id > 0:
            nav.append(("‹ Предыдущая", f"c:{book}:{uid}:{kind}:{item_id - 1}"))
        if item_id + 1 < len(items):
            nav.append(("Следующая ›", f"c:{book}:{uid}:{kind}:{item_id + 1}"))
        if nav:
            rows.append(nav)
        rows.append([("‹ Список", f"l:{book}:{uid}:{kind}:{item_id // PAGE_SIZE}")])
        text = "\n\n".join(items[item_id])
        self.telegram.send(chat, text, rows, self.storage.image(book, uid, kind, item_id))

    def show_question(self, chat, book, unit, quiz):
        items = questions(book, unit)
        step = quiz["step"]
        if not 0 <= step < len(items):
            return
        question = items[step]
        rows = [[(option, f"r:{book}:{unit['id']}:{quiz['token']}:{step}:{i}")]
                for i, option in enumerate(question["options"])]
        rows.append([("‹ К юниту", f"u:{book}:{unit['id']}")])
        text = f"Вопрос {step + 1}/{len(items)}\n\n{question['prompt']}"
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
        feedback = "✅ Верно!" if correct else f"❌ Правильный ответ: {question['options'][question['correct']]}."
        text = f"{feedback}\n{question['why']}"
        if next_step == len(items):
            text += f"\n\n🏁 Результат: {score} из {len(items)}"
            rows = [[("Сыграть ещё", f"q:{book}:{uid}"), ("К юниту", f"u:{book}:{uid}")]]
        else:
            rows = [[("Следующий вопрос ›", f"n:{book}:{uid}:{quiz['token']}:{next_step}")]]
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
            self.telegram.send(chat, "Этот материал сейчас недоступен.", [[("‹ Меню", "s")]])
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
