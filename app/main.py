import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from sqlalchemy.exc import OperationalError

from app.bot.filters import AllowedChatFilter, NotIgnoredUserFilter
from app.bot.handlers import router
from app.bot.middleware import AppMiddleware
from app.config import get_settings
from app.db.session import init_db, make_session_factory
from app.gpt.client import GPTClient
from app.utils.logging import setup_logging


async def init_db_with_retry(session_factory, attempts: int = 12, delay_seconds: float = 2.0) -> None:
    for attempt in range(1, attempts + 1):
        try:
            init_db(session_factory)
            return
        except OperationalError:
            if attempt == attempts:
                raise
            logging.getLogger(__name__).info(
                "MySQL is not ready yet, retrying DB init (%s/%s)", attempt, attempts
            )
            await asyncio.sleep(delay_seconds)


async def run() -> None:
    settings = get_settings()
    setup_logging(settings.log_level, settings.log_file)
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required")

    session_factory = make_session_factory(settings)
    try:
        await init_db_with_retry(session_factory)
    except OperationalError as exc:
        raise RuntimeError(
            "Не удалось подключиться к MySQL. Запустите локальную БД командой "
            "`docker compose up -d mysql phpmyadmin` и проверьте DATABASE_URL "
            "(по умолчанию порт MySQL: 3308, phpMyAdmin: http://localhost:8082)."
        ) from exc

    bot = Bot(settings.telegram_bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    gpt = GPTClient(settings)
    dp.message.middleware(AppMiddleware(session_factory, settings, gpt))
    router.message.filter(AllowedChatFilter(settings), NotIgnoredUserFilter(settings))
    dp.include_router(router)
    logging.getLogger(__name__).info("Bot started")
    await dp.start_polling(bot)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
