from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def parse_int_list(value: str | list[int] | tuple[int, ...] | None) -> list[int]:
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple)):
        return [int(item) for item in value]
    return [int(item.strip()) for item in value.split(",") if item.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    telegram_bot_token: str = Field("", alias="TELEGRAM_BOT_TOKEN")
    telegram_allowed_chat_ids: Annotated[list[int], NoDecode] = Field(
        default_factory=list, alias="TELEGRAM_ALLOWED_CHAT_IDS"
    )
    telegram_ignored_user_ids: Annotated[list[int], NoDecode] = Field(
        default_factory=list, alias="TELEGRAM_IGNORED_USER_IDS"
    )
    telegram_admin_user_ids: Annotated[list[int], NoDecode] = Field(
        default_factory=list, alias="TELEGRAM_ADMIN_USER_IDS"
    )
    bot_trigger_prefix: str = Field("!", alias="BOT_TRIGGER_PREFIX")
    bot_username: str = Field("", alias="BOT_USERNAME")
    always_reply: bool = Field(False, alias="ALWAYS_REPLY")
    enable_private_messages: bool = Field(False, alias="ENABLE_PRIVATE_MESSAGES")

    openai_api_key: str = Field("", alias="OPENAI_API_KEY")
    openai_base_url: str | None = Field(None, alias="OPENAI_BASE_URL")
    openai_model: str = Field("gpt-4.1-mini", alias="OPENAI_MODEL")
    openai_profile_model: str = Field("gpt-4.1-mini", alias="OPENAI_PROFILE_MODEL")
    openai_temperature: float = Field(0.7, alias="OPENAI_TEMPERATURE")
    openai_max_output_tokens: int = Field(700, alias="OPENAI_MAX_OUTPUT_TOKENS")
    openai_profile_temperature: float = Field(0.2, alias="OPENAI_PROFILE_TEMPERATURE")
    openai_profile_max_output_tokens: int = Field(500, alias="OPENAI_PROFILE_MAX_OUTPUT_TOKENS")
    openai_timeout_seconds: int = Field(30, alias="OPENAI_TIMEOUT_SECONDS")

    system_bot_name: str = Field("DialogBot", alias="SYSTEM_BOT_NAME")
    bot_persona: str = Field(
        "Ты дружелюбный, спокойный и полезный помощник в групповом Telegram-чате. "
        "Отвечай естественно, кратко и по делу.",
        alias="BOT_PERSONA",
    )
    bot_language: str = Field("ru", alias="BOT_LANGUAGE")
    max_context_messages: int = Field(30, alias="MAX_CONTEXT_MESSAGES")
    max_context_chars: int = Field(12000, alias="MAX_CONTEXT_CHARS")
    include_user_profiles_in_prompt: bool = Field(True, alias="INCLUDE_USER_PROFILES_IN_PROMPT")
    include_relation_profiles_in_prompt: bool = Field(True, alias="INCLUDE_RELATION_PROFILES_IN_PROMPT")
    reply_cooldown_seconds: int = Field(5, alias="REPLY_COOLDOWN_SECONDS")
    user_reply_cooldown_seconds: int = Field(15, alias="USER_REPLY_COOLDOWN_SECONDS")

    profile_learning_enabled: bool = Field(True, alias="PROFILE_LEARNING_ENABLED")
    profile_learning_interval_mode: Literal["global", "per_user", "hybrid"] = Field(
        "hybrid", alias="PROFILE_LEARNING_INTERVAL_MODE"
    )
    profile_learning_global_message_interval: int = Field(10, alias="PROFILE_LEARNING_GLOBAL_MESSAGE_INTERVAL")
    profile_learning_per_user_message_interval: int = Field(5, alias="PROFILE_LEARNING_PER_USER_MESSAGE_INTERVAL")
    profile_min_messages_before_analysis: int = Field(5, alias="PROFILE_MIN_MESSAGES_BEFORE_ANALYSIS")
    profile_analysis_cooldown_seconds: int = Field(300, alias="PROFILE_ANALYSIS_COOLDOWN_SECONDS")
    profile_analysis_user_message_limit: int = Field(20, alias="PROFILE_ANALYSIS_USER_MESSAGE_LIMIT")
    profile_analysis_chat_context_limit: int = Field(40, alias="PROFILE_ANALYSIS_CHAT_CONTEXT_LIMIT")

    profile_decay_factor: float = Field(0.85, alias="PROFILE_DECAY_FACTOR")
    profile_observation_weight: float = Field(0.15, alias="PROFILE_OBSERVATION_WEIGHT")
    profile_confidence_step: float = Field(0.08, alias="PROFILE_CONFIDENCE_STEP")
    profile_max_recent_events: int = Field(10, alias="PROFILE_MAX_RECENT_EVENTS")
    profile_max_summary_chars: int = Field(1200, alias="PROFILE_MAX_SUMMARY_CHARS")

    enable_conflict_detection: bool = Field(True, alias="ENABLE_CONFLICT_DETECTION")
    enable_conflict_assistant: bool = Field(True, alias="ENABLE_CONFLICT_ASSISTANT")
    conflict_trigger_score: float = Field(0.65, alias="CONFLICT_TRIGGER_SCORE")
    conflict_recent_window_messages: int = Field(15, alias="CONFLICT_RECENT_WINDOW_MESSAGES")
    conflict_analysis_cooldown_seconds: int = Field(180, alias="CONFLICT_ANALYSIS_COOLDOWN_SECONDS")
    conflict_assistant_soft_reply: bool = Field(True, alias="CONFLICT_ASSISTANT_SOFT_REPLY")

    database_url: str = Field(
        "mysql+pymysql://admin:admin@127.0.0.1:3308/dialogbot?charset=utf8mb4",
        alias="DATABASE_URL",
    )
    save_raw_messages: bool = Field(True, alias="SAVE_RAW_MESSAGES")
    raw_message_retention_days: int = Field(30, alias="RAW_MESSAGE_RETENTION_DAYS")
    profile_event_retention_days: int = Field(90, alias="PROFILE_EVENT_RETENTION_DAYS")

    anonymize_profile_prompts: bool = Field(False, alias="ANONYMIZE_PROFILE_PROMPTS")
    store_usernames: bool = Field(True, alias="STORE_USERNAMES")
    store_first_last_names: bool = Field(True, alias="STORE_FIRST_LAST_NAMES")
    allow_profile_export_for_admins: bool = Field(True, alias="ALLOW_PROFILE_EXPORT_FOR_ADMINS")

    log_level: str = Field("INFO", alias="LOG_LEVEL")
    log_file: str = Field("logs/bot.log", alias="LOG_FILE")

    @field_validator("telegram_allowed_chat_ids", "telegram_ignored_user_ids", "telegram_admin_user_ids", mode="before")
    @classmethod
    def _parse_int_list(cls, value: str | list[int] | None) -> list[int]:
        return parse_int_list(value)

    def is_allowed_chat(self, chat_id: int, chat_type: str | None = None) -> bool:
        if chat_type == "private" and not self.enable_private_messages:
            return False
        return chat_id in self.telegram_allowed_chat_ids

    def is_ignored_user(self, user_id: int) -> bool:
        return user_id in self.telegram_ignored_user_ids

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.telegram_admin_user_ids


@lru_cache
def get_settings() -> Settings:
    return Settings()
