from .admin import Admin
from .student import Student


class Bot:
    def __init__(self, telegram, storage, admin_id):
        self.telegram = telegram
        self.storage = storage
        self.admin_id = admin_id
        self.admin = Admin(telegram, storage, admin_id)
        self.student = Student(telegram, storage)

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
            data = callback.get("data", "").split(":")
            handler = self.admin if chat == self.admin_id else self.student
            handler.action(chat, data)
            return
        command = (message.get("text", "").split() or [""])[0].split("@")[0]
        if chat == self.admin_id:
            self.admin.message(chat, message, command)
            return
        if command in {"/start", "/menu"}:
            name = " ".join(user[key] for key in ("first_name", "last_name") if user.get(key))
            self.storage.register(chat, name, user.get("username", ""))
            self.student.home(chat)
