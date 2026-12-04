"""Entry point for the Telegram version of the bot."""

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from adapters.telegram.bot import Runtime, build_dispatcher
from core.packs import list_packs
from core.storage import Storage

logger = logging.getLogger(__name__)


async def main() -> None:
    load_dotenv()

    token = os.getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError(
            "BOT_TOKEN is not set. Create a .env file with BOT_TOKEN=<your bot token>."
        )

    db_path = Path(os.getenv("DB_PATH", "data/bot.db"))
    packs_dir = Path(os.getenv("PACKS_DIR", "packs"))
    packs_dir.mkdir(parents=True, exist_ok=True)

    storage = Storage(db_path)
    await storage.init()
    packs = list_packs(packs_dir)
    logger.info("Loaded %d pack(s) from %s", len(packs), packs_dir)

    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    runtime = Runtime()
    dp = build_dispatcher(storage=storage, packs=packs, runtime=runtime)

    try:
        await dp.start_polling(bot)
    finally:
        await storage.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(main())
