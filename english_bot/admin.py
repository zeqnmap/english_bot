from .content import BOOKS, PAGE_SIZE, asset_label, assets, cards, get_unit, index, page_buttons, questions, unit_label


KINDS = {"w": "Слова", "g": "Грамматика", "q": "Вопросы теста"}


class Admin:
    def __init__(self, telegram, storage, admin_id):
        self.telegram = telegram
        self.storage = storage
        self.admin_id = admin_id

    def home(self, chat):
        self.telegram.send(chat, "Панель преподавателя",
                           [[("Ученики", "as:0")], [("Иллюстрации", "ab")]])

    def message(self, chat, message, command):
        if command in {"/start", "/menu", "/cancel"}:
            self.storage.cancel_target(chat)
            self.home(chat)
        elif message.get("photo"):
            if self.storage.save_image(chat, message["photo"][-1]["file_id"]):
                self.telegram.send(chat, "Картинка сохранена.",
                                   [[("К иллюстрациям", "ab"), ("Меню", "a")]])
            else:
                self.telegram.send(chat, "Сначала выберите карточку или вопрос.",
                                   [[("Иллюстрации", "ab")]])

    def students(self, chat, page):
        if page < 0:
            return
        students = self.storage.students(page, PAGE_SIZE)
        rows = []
        for student in students[:PAGE_SIZE]:
            name = student["name"] or str(student["id"])
            rows.append([(name, f"ap:{student['id']}")])
        total = page * PAGE_SIZE + len(students)
        rows += page_buttons(page, total, "as")
        rows.append([("‹ Меню", "a")])
        text = "Ученики" if students else "Ученик появится здесь после команды /start."
        self.telegram.send(chat, text, rows)

    def profile(self, chat, student):
        sid = student["id"]
        book = student["book"]
        username = "@" + student["username"] if student["username"] else "Без username"
        title = BOOKS[book]["title"] if book in BOOKS else "Учебник не назначен"
        rows = [[("Назначить учебник", f"aa:{sid}")]]
        if book in BOOKS:
            rows.append([("Доступ к юнитам", f"au:{sid}")])
        rows.append([("‹ Ученики", "as:0")])
        self.telegram.send(chat, f"{student['name']} · {username}\nID {sid}\n{title}", rows)

    def student_units(self, chat, student):
        sid, book = student["id"], student["book"]
        if book not in BOOKS:
            self.profile(chat, student)
            return
        opened = self.storage.opened(sid, book)
        rows = []
        for unit in BOOKS[book]["units"]:
            uid = unit["id"]
            state = "🔓" if uid in opened else "🔒"
            rows.append([(f"{state} {unit_label(unit)}", f"ad:{sid}:{book}:{uid}")])
        rows.append([("‹ Ученик", f"ap:{sid}")])
        self.telegram.send(chat, student["name"] + " · " + BOOKS[book]["title"], rows)

    def access(self, chat, student, unit, args):
        sid, book = student["id"], student["book"]
        uid = unit["id"]
        if args in (["0"], ["1"]):
            self.storage.set_access(sid, book, uid, args == ["1"])
        opened = self.storage.allowed(sid, book, uid)
        lines = [student["name"], unit_label(unit), "Доступ открыт" if opened else "Доступ закрыт"]
        for kind in ("w", "g"):
            lines.append(f"{KINDS[kind]}: {len(self.storage.marked(sid, book, uid, kind))}/{len(cards(unit, kind))}")
        result = self.storage.result(sid, book, uid)
        if result:
            lines.append(f"Рекорд теста: {result['best']}/{len(questions(book, unit))} · попыток: {result['attempts']}")
        label = "Закрыть юнит" if opened else "Открыть юнит"
        rows = [[(label, f"ad:{sid}:{book}:{uid}:{int(not opened)}")],
                [("‹ К юнитам", f"au:{sid}")]]
        self.telegram.send(chat, "\n".join(lines), rows)

    def media(self, chat, action, args):
        book = args[0] if args else ""
        if action == "ab" and not args:
            rows = [[(entry["title"], f"ab:{key}")] for key, entry in BOOKS.items()]
            self.telegram.send(chat, "Выберите учебник.", rows + [[("‹ Меню", "a")]])
        elif action == "ab" and book in BOOKS:
            rows = [[(unit_label(unit), f"am:{book}:{unit['id']}")] for unit in BOOKS[book]["units"]]
            self.telegram.send(chat, BOOKS[book]["title"], rows + [[("‹ Учебники", "ab")]])
        elif len(args) >= 2 and (unit := get_unit(book, args[1])):
            self.unit_media(chat, book, unit, action, args[2:])

    def unit_media(self, chat, book, unit, action, args):
        uid = unit["id"]
        if action == "am":
            rows = [[(name, f"al:{book}:{uid}:{kind}:0")] for kind, name in KINDS.items()
                    if assets(book, unit, kind)]
            self.telegram.send(chat, unit_label(unit), rows + [[("‹ Юниты", f"ab:{book}")]])
            return
        if len(args) != 2 or args[0] not in KINDS:
            return
        kind, raw = args
        value = index(raw)
        items = assets(book, unit, kind)
        if action == "al" and 0 <= value * PAGE_SIZE < len(items):
            start = value * PAGE_SIZE
            rows = [[(asset_label(item, kind)[:90], f"ai:{book}:{uid}:{kind}:{i}")]
                    for i, item in enumerate(items[start:start + PAGE_SIZE], start)]
            rows += page_buttons(value, len(items), f"al:{book}:{uid}:{kind}")
            rows.append([("‹ Юнит", f"am:{book}:{uid}")])
            self.telegram.send(chat, KINDS[kind], rows)
        if action not in {"ai", "at", "ax"} or not 0 <= value < len(items):
            return
        label = asset_label(items[value], kind)
        back = [("‹ Список", f"al:{book}:{uid}:{kind}:{value // PAGE_SIZE}")]
        if action == "at":
            self.storage.set_target(chat, book, uid, kind, value)
            self.telegram.send(chat, f"Отправьте фото для «{label}». Команда /cancel отменит выбор.")
            return
        if action == "ax":
            self.storage.remove_image(book, uid, kind, value)
        photo = self.storage.image(book, uid, kind, value)
        rows = [[("Заменить фото" if photo else "Добавить фото", f"at:{book}:{uid}:{kind}:{value}")]]
        if photo:
            rows.append([("Удалить фото", f"ax:{book}:{uid}:{kind}:{value}")])
        self.telegram.send(chat, label, rows + [back], photo)

    def action(self, chat, payload):
        if chat != self.admin_id:
            return
        action, *args = payload
        if action == "a":
            self.home(chat)
        elif action == "as" and len(args) == 1:
            self.students(chat, index(args[0]))
        elif action in {"ab", "am", "al", "ai", "at", "ax"}:
            self.media(chat, action, args)
        elif args and args[0].isascii() and args[0].isdecimal() and len(args[0]) <= 16:
            student = self.storage.student(int(args[0]))
            if student:
                self.student_action(chat, student, action, args[1:])

    def student_action(self, chat, student, action, args):
        sid = student["id"]
        if action == "ap":
            self.profile(chat, student)
        elif action == "aa":
            if len(args) == 1 and args[0] in BOOKS:
                self.storage.assign(sid, args[0])
                self.student_units(chat, self.storage.student(sid))
                return
            rows = [[(book["title"], f"aa:{sid}:{key}")] for key, book in BOOKS.items()]
            self.telegram.send(chat, "Выберите учебник для " + student["name"],
                               rows + [[("‹ Ученик", f"ap:{sid}")]])
        elif action == "au":
            self.student_units(chat, student)
        elif action == "ad" and len(args) >= 2 and args[0] == student["book"]:
            unit = get_unit(args[0], args[1])
            if unit:
                self.access(chat, student, unit, args[2:])
