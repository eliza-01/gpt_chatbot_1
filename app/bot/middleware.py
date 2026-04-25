from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.orm import sessionmaker

from app.config import Settings
from app.db.repositories import Repository
from app.gpt.client import GPTClient
from app.profile.analyzer import RuleBasedAnalyzer
from app.profile.summarizer import ProfileSummarizer


class AppMiddleware(BaseMiddleware):
    def __init__(self, session_factory: sessionmaker, settings: Settings, gpt: GPTClient):
        self.session_factory = session_factory
        self.settings = settings
        self.gpt = gpt
        self.analyzer = RuleBasedAnalyzer()
        self.summarizer = ProfileSummarizer(settings, gpt)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session = self.session_factory()
        try:
            data["settings"] = self.settings
            data["repo"] = Repository(session, self.settings)
            data["gpt"] = self.gpt
            data["analyzer"] = self.analyzer
            data["summarizer"] = self.summarizer
            result = await handler(event, data)
            session.commit()
            return result
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
