from aiogram.filters import BaseFilter
from aiogram.types import Message

from app.config import Settings


class AllowedChatFilter(BaseFilter):
    def __init__(self, settings: Settings):
        self.settings = settings

    async def __call__(self, message: Message) -> bool:
        return self.settings.is_allowed_chat(message.chat.id, message.chat.type)


class NotIgnoredUserFilter(BaseFilter):
    def __init__(self, settings: Settings):
        self.settings = settings

    async def __call__(self, message: Message) -> bool:
        if not message.from_user:
            return False
        return not self.settings.is_ignored_user(message.from_user.id)
