from .admin import Admin
from .student import Student
from .screen import Screen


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
        user = callback["from"] if callback else message["from"]
        chat = message["chat"]["id"]
        if chat != user["id"]:
            return
        if callback:
            self.screen.adopt(chat, message)
            data = callback.get("data", "").split(":")
            handler = self.admin if chat == self.admin_id else self.student
            handler.action(chat, data)
            return
        command = (message.get("text", "").split() or [""])[0].split("@")[0]
        if command == "/help":
            handler = self.admin if chat == self.admin_id else self.student
            handler.help(chat, after=message.get("message_id"))
            return
        if chat == self.admin_id:
            self.admin.message(chat, message, command)
            return
        if command in {"/start", "/menu"}:
            name = " ".join(user[key] for key in ("first_name", "last_name") if user.get(key))
            self.storage.register(chat, name, user.get("username", ""))
            self.student.home(chat, after=message.get("message_id"))
