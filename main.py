import logging
import os
import re

from english_bot.bot import Bot
from english_bot.storage import Storage
from english_bot.telegram import Telegram, TelegramError


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    token = os.environ.get("BOT_TOKEN", "").strip()
    admin = os.environ.get("ADMIN_ID", "").strip()
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token) or not admin.isdecimal() or int(admin) == 0:
        raise SystemExit("Set BOT_TOKEN and a valid ADMIN_ID in the environment.")
    bot = Telegram(token)
    storage = Storage(os.environ.get("DB_PATH", "bot.sqlite3"))
    try:
        bot.poll(Bot(bot, storage, int(admin)).handle)
    except TelegramError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
