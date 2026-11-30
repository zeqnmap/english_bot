from .admin import Admin
from .screen import Screen
from .student import Student


class Bot:
    def __init__(self, telegram, storage, admin_id):
        self.telegram = telegram
        self.storage = storage
        self.admin_id = admin_id
        self.screen = Screen(telegram, storage)
        self.admin = Admin(self.screen, storage, admin_id)
        self.student = Student(self.screen, storage)

    def handle(self, update):
        callback = update.get("callback_query")
        message = callback.get("message") if callback else update.get("message")
        if callback:
            self.telegram.ack(callback["id"])
        if not message or message["chat"]["type"] != "private":
            return
        user = (callback or message).get("from")
        if not user:
            return
        chat = message["chat"]["id"]
        if chat != user["id"]:
            return
        if callback:
            current = self.storage.screen(chat)
            if current and current["message"] != message["message_id"]:
                return
            self.screen.adopt(chat, message)
            data = callback.get("data", "").split(":")
            handler = self.admin if chat == self.admin_id else self.student
            handler.action(chat, data)
            return
        command = (message.get("text", "").split() or [""])[0].split("@")[0]
        after = message.get("message_id")
        if chat == self.admin_id:
            if command == "/help":
                self.admin.help(chat, after=after)
            else:
                self.admin.message(chat, message, command)
            return
        if command in {"/start", "/menu", "/help"}:
            name = " ".join(user[key] for key in ("first_name", "last_name") if user.get(key))
            self.storage.register(chat, name, user.get("username", ""))
            if command == "/help":
                self.student.help(chat, after=after)
            else:
                self.student.home(chat, after=after)
