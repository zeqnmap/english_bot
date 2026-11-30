import logging

from .telegram import TelegramError


class Screen:
    def __init__(self, telegram, storage):
        self.telegram = telegram
        self.storage = storage

    def adopt(self, chat, message):
        if message.get("date") and self.storage.screen(chat) is None:
            self.storage.save_screen(chat, message["message_id"], message.get("photo"))

    def show(self, chat, text, rows=(), photo=None, *, after=None):
        keyboard = {"inline_keyboard": [
            [{"text": label, "callback_data": action} for label, action in row]
            for row in rows
        ]}
        if photo and len(text.encode("utf-16-le")) // 2 > 1024:
            photo = None
        current = self.storage.screen(chat)
        can_edit = current and (after is None or current["message"] > after)
        if can_edit and (photo or not current["photo"]):
            target = {"chat_id": chat, "message_id": current["message"], "reply_markup": keyboard}
            try:
                if photo:
                    self.telegram.call("editMessageMedia", **target,
                                       media={"type": "photo", "media": photo, "caption": text})
                else:
                    self.telegram.call("editMessageText", **target, text=text)
            except TelegramError as error:
                if error.not_modified:
                    return
                if error.code != 400:
                    raise
            else:
                self.storage.save_screen(chat, current["message"], photo)
                return

        message = self.send_new(chat, text, keyboard, photo)
        self.storage.save_screen(chat, message["message_id"], message.get("photo"))
        if current:
            self.retire(chat, current["message"])

    def send_new(self, chat, text, keyboard, photo):
        if photo:
            try:
                return self.telegram.call("sendPhoto", chat_id=chat, photo=photo, caption=text,
                                          reply_markup=keyboard)
            except TelegramError as error:
                if error.code != 400:
                    raise
        return self.telegram.call("sendMessage", chat_id=chat, text=text, reply_markup=keyboard)

    def retire(self, chat, message):
        target = {"chat_id": chat, "message_id": message}
        try:
            self.telegram.call("deleteMessage", **target)
            return
        except TelegramError as error:
            logging.debug("Old screen could not be deleted (%s)", error.code)
        try:
            self.telegram.call("editMessageReplyMarkup", **target, reply_markup={"inline_keyboard": []})
        except TelegramError as error:
            logging.debug("Old screen buttons could not be removed (%s)", error.code)
