import json
import logging
import time
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class TelegramError(Exception):
    def __init__(self, code, retry_after=0, description=""):
        super().__init__(f"Telegram API: {code}")
        self.code = code
        self.retry_after = retry_after
        self.not_modified = code == 400 and "message is not modified" in description.lower()


class Telegram:
    def __init__(self, token):
        self.endpoint = f"https://api.telegram.org/bot{token}/"

    def call(self, method, **data):
        request = Request(self.endpoint + method, json.dumps(data).encode(),
                          {"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=35 if method == "getUpdates" else 10) as response:
                payload = json.load(response)
        except HTTPError as error:
            try:
                payload = json.load(error)
            except (ValueError, OSError):
                raise TelegramError(error.code) from None
        except (URLError, OSError, ValueError, HTTPException):
            raise TelegramError("network") from None
        if not payload["ok"]:
            raise TelegramError(payload["error_code"], payload.get("parameters", {}).get("retry_after", 0),
                                payload.get("description", ""))
        return payload["result"]

    def ack(self, callback):
        try:
            self.call("answerCallbackQuery", callback_query_id=callback)
        except TelegramError as error:
            if error.code != 400:
                logging.warning("Callback acknowledgement failed (%s)", error.code)

    def configure(self):
        self.call("getMe")
        self.call("setMyCommands", scope={"type": "all_private_chats"}, commands=[
            {"command": "start", "description": "В начало меню и к своему прогрессу"},
            {"command": "help", "description": "Как пользоваться ботом"},
        ])
        self.call("setChatMenuButton", menu_button={"type": "commands"})
        logging.info("Telegram bot connected; command menu configured")

    def poll(self, handler):
        delay = 1
        while True:
            try:
                self.configure()
                break
            except TelegramError as error:
                if error.code not in {"network", 429, 500, 502, 503, 504}:
                    raise
                logging.warning("Telegram startup retry (%s)", error.code)
                time.sleep(max(delay, error.retry_after))
                delay = min(30, delay * 2)

        offset = 0
        delay = 1
        while True:
            try:
                updates = self.call("getUpdates", offset=offset, timeout=25,
                                    allowed_updates=["message", "callback_query"])
            except TelegramError as error:
                if error.code == 409:
                    logging.warning("Telegram polling conflict: check for another bot instance or an active webhook")
                else:
                    logging.warning("Polling failed (%s)", error.code)
                time.sleep(max(delay, error.retry_after))
                delay = min(30, delay * 2)
                continue
            delay = 1
            for update in updates:
                try:
                    handler(update)
                except TelegramError as error:
                    logging.warning("Telegram request failed (%s)", error.code)
                except Exception:
                    logging.exception("Update failed")
                offset = update["update_id"] + 1
