from .content import BOOKS, PAGE_SIZE, asset_label, assets, cards, get_unit, index, page_buttons, questions, unit_label


KINDS = {"w": "🔤 Слова", "g": "🧩 Грамматика", "q": "🎮 Вопросы теста"}


class Admin:
    def __init__(self, screen, storage, admin_id):
        self.screen = screen
        self.storage = storage
        self.admin_id = admin_id

    def home(self, chat, *, after=None):
        self.screen.show(chat, "🧑‍🏫 Панель преподавателя\n\n"
                           "👥 Ученики — назначить учебник и открыть уроки.\n"
                           "📊 Прогресс — посмотреть карточки и результаты тестов ученика.\n"
                           "🖼 Иллюстрации — добавить фото к карточке или вопросу.",
                           [[("👥 Ученики", "as:0"), ("📊 Прогресс", "ar:0")],
                            [("🖼 Иллюстрации", "ab")]], after=after)

    def help(self, chat, *, after=None):
        self.storage.cancel_target(chat)
        self.screen.show(
            chat,
            "❓ Как пользоваться панелью\n\n"
            "1. Попросите ученика отправить боту /start в личном чате. "
            "После этого он появится в разделе «👥 Ученики».\n"
            "2. Выберите ученика, назначьте учебник и откройте нужный урок "
            "в разделе «🔑 Доступ к урокам».\n"
            "3. Чтобы посмотреть отметки и результаты тестов, откройте «📊 Прогресс» и выберите ученика.\n"
            "4. Чтобы добавить фото, откройте «🖼 Иллюстрации», выберите урок и карточку "
            "или вопрос. Нажмите «Добавить фото» и отправьте изображение в чат.\n\n"
            "Команда /start возвращает в панель.",
            [[("↩ В панель", "a")]], after=after,
        )

    def message(self, chat, message, command):
        after = message.get("message_id")
        if command in {"/start", "/menu", "/cancel"}:
            self.storage.cancel_target(chat)
            self.home(chat, after=after)
        elif message.get("photo"):
            if self.storage.save_image(chat, message["photo"][-1]["file_id"]):
                self.screen.show(chat, "✅ Фото сохранено и появится в выбранной карточке или вопросе.",
                                   [[("🖼 К иллюстрациям", "ab")]], after=after)
            else:
                self.screen.show(chat, "🖼 Сначала откройте «Иллюстрации» и выберите, куда прикрепить фото.",
                                   [[("🖼 Иллюстрации", "ab")]], after=after)

    def students(self, chat, page, *, progress=False):
        if page < 0:
            return
        students = self.storage.students(page, PAGE_SIZE)
        rows = []
        for student in students[:PAGE_SIZE]:
            name = student["name"] or "Ученик"
            tag = f"@{student['username']}" if student["username"] else f"ID {student['id']}"
            action = f"ag:{student['id']}:{page}:0" if progress else f"ap:{student['id']}"
            rows.append([(f"👤 {name[:32]} · {tag}", action)])
        total = page * PAGE_SIZE + len(students)
        rows += page_buttons(page, total, "ar" if progress else "as")
        rows.append([("↩️ В меню", "a")])
        title = "📊 Прогресс" if progress else "👥 Ученики"
        if students:
            hint = ("Выберите ученика, чтобы посмотреть результаты."
                    if progress else "Выберите ученика, чтобы настроить доступ.")
        else:
            hint = "Попросите ученика отправить /start боту в личном чате."
        self.screen.show(chat, f"{title}\n\n{hint}", rows)

    def progress(self, chat, student, roster_page, page):
        if roster_page < 0 or page < 0:
            return
        sid = student["id"]
        book = student["book"]
        back = [("↩ К списку учеников", f"ar:{roster_page}")]
        lines = [f"📊 Прогресс · {student['name'] or sid}"]
        if book not in BOOKS:
            self.screen.show(chat, "\n\n".join([*lines, "Учебник ещё не назначен."]), [back])
            return

        lines.append(BOOKS[book]["title"])
        opened = self.storage.opened(sid, book)
        reports = []
        for unit in BOOKS[book]["units"]:
            uid = unit["id"]
            result = self.storage.result(sid, book, uid)
            attempt = self.storage.quiz(sid, book, uid)
            marks = {kind: self.storage.marked(sid, book, uid, kind) for kind in ("w", "g")}
            if uid not in opened and not (result or attempt or any(marks.values())):
                continue
            title = unit_label(unit) + ("" if uid in opened else " · доступ закрыт")
            details = [title]
            for kind in marks:
                total = len(cards(unit, kind))
                if total:
                    details.append(f"{KINDS[kind]}: {len(marks[kind])}/{total}")
            test_size = len(questions(book, unit))
            if result:
                details.append(f"🎮 Лучший тест: {result['best']}/{test_size} · попыток: {result['attempts']}")
            elif test_size and not attempt:
                details.append("🎮 Тест ещё не пройден")
            if attempt:
                details.append(f"⏳ Текущий тест: {attempt['step']}/{test_size} ответов")
            reports.append("\n".join(details))

        start = page * PAGE_SIZE
        if page and start >= len(reports):
            return
        lines.extend(reports[start:start + PAGE_SIZE] or ["Пока нет открытых уроков или результатов."])
        rows = page_buttons(page, len(reports), f"ag:{sid}:{roster_page}")
        self.screen.show(chat, "\n\n".join(lines), rows + [back])

    def profile(self, chat, student):
        sid = student["id"]
        book = student["book"]
        username = "@" + student["username"] if student["username"] else "Без username"
        title = BOOKS[book]["title"] if book in BOOKS else "Учебник не назначен"
        rows = []
        hints = []
        if book not in BOOKS and len(BOOKS) == 1:
            key, entry = next(iter(BOOKS.items()))
            rows.append([(f"📚 Назначить {entry['title']}", f"aa:{sid}:{key}")])
            hints.append("📚 Назначьте учебник, чтобы открыть ученику уроки.")
        elif len(BOOKS) > 1:
            label = "Сменить учебник" if book in BOOKS else "Назначить учебник"
            rows.append([(f"📚 {label}", f"aa:{sid}")])
            hints.append("📚 Выберите учебник для этого ученика.")
        if book in BOOKS:
            rows.append([("🔑 Доступ к урокам", f"au:{sid}")])
            hints.append("🔑 Здесь можно открыть или закрыть уроки.")
        rows.append([("↩️ К ученикам", "as:0")])
        text = "\n".join([f"👤 {student['name']} · {username}", f"ID {sid}", title, "", *hints])
        self.screen.show(chat, text, rows)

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
        rows.append([("↩️ К ученику", f"ap:{sid}")])
        text = (f"🔑 {student['name']} · {BOOKS[book]['title']}\n\n"
                "👇 Выберите урок, чтобы изменить доступ.\n"
                "🔓 Открыт · 🔒 Закрыт")
        self.screen.show(chat, text, rows)

    def access(self, chat, student, unit, args):
        sid, book = student["id"], student["book"]
        uid = unit["id"]
        if args in (["0"], ["1"]):
            self.storage.set_access(sid, book, uid, args == ["1"])
        opened = self.storage.allowed(sid, book, uid)
        lines = [student["name"], unit_label(unit), "🔓 Доступ открыт" if opened else "🔒 Доступ закрыт"]
        label = "🔒 Закрыть урок" if opened else "🔓 Открыть урок"
        hint = ("После закрытия кнопки урока перестанут работать у ученика."
                if opened else "После открытия ученик увидит урок в своём списке.")
        lines.extend(["", hint])
        rows = [[(label, f"ad:{sid}:{book}:{uid}:{int(not opened)}")],
                [("↩️ К урокам", f"au:{sid}")]]
        self.screen.show(chat, "\n".join(lines), rows)

    def media(self, chat, action, args):
        book = args[0] if args else ""
        if action == "ab" and not args and len(BOOKS) == 1:
            book = next(iter(BOOKS))
        if action == "ab" and not book:
            rows = [[(entry["title"], f"ab:{key}")] for key, entry in BOOKS.items()]
            self.screen.show(chat, "🖼 Иллюстрации\n\n👇 Выберите учебник для добавления фото.", rows + [[("↩️ В меню", "a")]])
        elif action == "ab" and book in BOOKS:
            rows = [[(unit_label(unit), f"am:{book}:{unit['id']}")] for unit in BOOKS[book]["units"]]
            back = ("↩️ В меню", "a") if len(BOOKS) == 1 else ("↩️ К учебникам", "ab")
            title = BOOKS[book]["title"]
            self.screen.show(chat, f"🖼 Иллюстрации · {title}\n\n👇 Выберите урок для добавления фото.",
                               rows + [[back]])
        elif len(args) >= 2 and (unit := get_unit(book, args[1])):
            self.unit_media(chat, book, unit, action, args[2:])

    def unit_media(self, chat, book, unit, action, args):
        uid = unit["id"]
        if action == "am":
            rows = [[(name, f"al:{book}:{uid}:{kind}:0")] for kind, name in KINDS.items()
                    if assets(book, unit, kind)]
            text = f"🖼 {unit_label(unit)}\n\n👇 Выберите, куда добавить фото: к слову, правилу или вопросу."
            self.screen.show(chat, text, rows + [[("↩️ К урокам", f"ab:{book}")]])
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
            rows.append([("↩️ К уроку", f"am:{book}:{uid}")])
            self.screen.show(chat, f"{KINDS[kind]} · страница {value + 1}\n\n"
                               "👇 Выберите карточку или вопрос для фото.", rows)
        if action not in {"ai", "at", "ax"} or not 0 <= value < len(items):
            return
        label = asset_label(items[value], kind)
        back = [("📋 К списку", f"al:{book}:{uid}:{kind}:{value // PAGE_SIZE}")]
        if action == "at":
            self.storage.set_target(chat, book, uid, kind, value)
            self.screen.show(chat, f"📎 Отправьте фото для «{label}» прямо сюда.",
                             [[("↩ Отмена", f"ai:{book}:{uid}:{kind}:{value}")]])
            return
        if action == "ax":
            self.storage.remove_image(book, uid, kind, value)
        photo = self.storage.image(book, uid, kind, value)
        rows = [[("🔄 Заменить фото" if photo else "➕ Добавить фото", f"at:{book}:{uid}:{kind}:{value}")]]
        if photo:
            rows.append([("🗑 Удалить фото", f"ax:{book}:{uid}:{kind}:{value}")])
        hint = ("🔄 Можно заменить или удалить фото." if photo
                else "👇 Нажмите «Добавить фото», затем отправьте изображение в чат.")
        self.screen.show(chat, f"🖼 {label}\n\n{hint}", rows + [back], photo)

    def action(self, chat, payload):
        if chat != self.admin_id:
            return
        action, *args = payload
        if action != "at" and self.storage.target(chat):
            self.storage.cancel_target(chat)
        if action == "a":
            self.home(chat)
        elif action in {"as", "ar"} and len(args) == 1:
            self.students(chat, index(args[0]), progress=action == "ar")
        elif action in {"ab", "am", "al", "ai", "at", "ax"}:
            self.media(chat, action, args)
        elif args and args[0].isascii() and args[0].isdecimal() and len(args[0]) <= 16:
            student = self.storage.student(int(args[0]))
            if student:
                self.student_action(chat, student, action, args[1:])

    def student_action(self, chat, student, action, args):
        sid = student["id"]
        if action == "ag" and len(args) == 2:
            self.progress(chat, student, index(args[0]), index(args[1]))
        elif action == "ap":
            self.profile(chat, student)
        elif action == "aa":
            if len(args) == 1 and args[0] in BOOKS:
                self.storage.assign(sid, args[0])
                self.student_units(chat, self.storage.student(sid))
                return
            rows = [[(book["title"], f"aa:{sid}:{key}")] for key, book in BOOKS.items()]
            self.screen.show(chat, f"📚 Учебник для {student['name']}\n\n👇 Нажмите на название, чтобы назначить учебник.",
                               rows + [[("↩️ К ученику", f"ap:{sid}")]])
        elif action == "au":
            self.student_units(chat, student)
        elif action == "ad" and len(args) >= 2 and args[0] == student["book"]:
            unit = get_unit(args[0], args[1])
            if unit:
                self.access(chat, student, unit, args[2:])
