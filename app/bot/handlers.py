import json
import logging
import time
from html import escape
from typing import Any

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from app.config import Settings
from app.db.models import ParticipantProfile
from app.db.repositories import Repository
from app.gpt.client import GPTClient
from app.gpt.prompts import build_reply_messages
from app.profile.analyzer import RuleBasedAnalyzer
from app.profile.profile_service import (
    apply_trait_observations,
    ensure_profile_defaults,
    profile_audit_value,
    profile_short_text,
)
from app.profile.summarizer import ProfileSummarizer
from app.utils.text import normalize_text

logger = logging.getLogger(__name__)
router = Router()
_last_reply_by_chat: dict[int, float] = {}
_last_reply_by_user: dict[tuple[int, int], float] = {}


def _has_bot_mention(text: str, settings: Settings) -> bool:
    if not settings.bot_username:
        return False
    return f"@{settings.bot_username.lower()}" in text.lower()


def _is_reply_to_bot(message: Message, settings: Settings) -> bool:
    replied = message.reply_to_message
    if not replied or not replied.from_user:
        return False
    if replied.from_user.is_bot and not settings.bot_username:
        return True
    return bool(settings.bot_username and replied.from_user.username == settings.bot_username)


def _should_reply(message: Message, settings: Settings, conflict_score: float) -> tuple[bool, str]:
    text = message.text or message.caption or ""
    if settings.always_reply:
        return True, "direct_reply"
    if _has_bot_mention(text, settings):
        return True, "mention"
    if _is_reply_to_bot(message, settings):
        return True, "direct_reply"
    if text.startswith(settings.bot_trigger_prefix):
        return True, "direct_reply"
    if (
        settings.enable_conflict_assistant
        and settings.enable_conflict_detection
        and conflict_score >= settings.conflict_trigger_score
    ):
        return True, "conflict_analysis"
    return False, ""


def _cooldown_ok(chat_id: int, user_id: int, settings: Settings) -> bool:
    now = time.monotonic()
    if now - _last_reply_by_chat.get(chat_id, 0.0) < settings.reply_cooldown_seconds:
        return False
    if now - _last_reply_by_user.get((chat_id, user_id), 0.0) < settings.user_reply_cooldown_seconds:
        return False
    _last_reply_by_chat[chat_id] = now
    _last_reply_by_user[(chat_id, user_id)] = now
    return True


def _admin_only(message: Message, settings: Settings) -> bool:
    return bool(message.from_user and settings.is_admin(message.from_user.id))


def _extract_target_token(message: Message) -> str | None:
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) < 2:
        return None
    return parts[1].strip()


def _resolve_target_profile(repo: Repository, chat_db_id: int, token: str | None) -> ParticipantProfile | None:
    if not token:
        return None
    user = None
    if token.startswith("@"):
        user = repo.get_user_by_username(token)
    else:
        try:
            user = repo.get_user_by_telegram_id(int(token))
        except ValueError:
            user = repo.get_user_by_username(token)
    return repo.get_profile(chat_db_id, user.id) if user else None


def _profile_payload(profile: ParticipantProfile) -> dict[str, Any]:
    return profile_audit_value(profile)


async def _prepare_message_state(
    message: Message,
    settings: Settings,
    repo: Repository,
    analyzer: RuleBasedAnalyzer,
) -> tuple[Any, Any, ParticipantProfile, Any, int]:
    user = message.from_user
    assert user is not None
    chat = repo.upsert_chat(
        message.chat.id,
        message.chat.title or message.chat.full_name,
        settings.is_allowed_chat(message.chat.id, message.chat.type),
    )
    db_user = repo.upsert_user(
        user.id,
        chat_id=chat.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        is_ignored=settings.is_ignored_user(user.id),
    )
    reply_to_user_id = None
    if message.reply_to_message and message.reply_to_message.from_user:
        replied = repo.get_user_by_telegram_id(message.reply_to_message.from_user.id)
        reply_to_user_id = replied.id if replied else None
    text = message.text or message.caption or ""
    has_mention = _has_bot_mention(text, settings)
    analysis = analyzer.analyze(text, has_mention=has_mention, reply_to_user_id=reply_to_user_id)
    saved = repo.save_message(
        telegram_message_id=message.message_id,
        chat_id=chat.id,
        user_id=db_user.id,
        reply_to_message_id=message.reply_to_message.message_id if message.reply_to_message else None,
        text=text,
        normalized_text=normalize_text(text),
        message_type="text",
        has_mention=has_mention,
        has_command=text.startswith("/"),
        rule_flags=analysis.flags,
        rule_scores=analysis.scores,
    )
    profile = repo.get_profile(chat.id, db_user.id)
    old_profile = profile_audit_value(profile)
    counters = dict(profile.counters)
    for key, amount in analysis.counter_increments.items():
        counters[key] = int(counters.get(key, 0)) + amount
    profile.counters = counters
    preferences = dict(profile.preferences)
    for key, value in analysis.preference_updates.items():
        if value is not None:
            preferences[key] = value
    profile.preferences = preferences
    profile.messages_since_last_analysis += 1
    apply_trait_observations(
        profile,
        analysis.trait_observations,
        decay_factor=settings.profile_decay_factor,
        observation_weight=settings.profile_observation_weight,
        confidence_step=settings.profile_confidence_step,
    )
    new_profile = profile_audit_value(profile)
    if old_profile != new_profile:
        repo.add_user_change(
            chat_id=chat.id,
            user_id=db_user.id,
            entity_type="participant_profile",
            entity_id=profile.id,
            action="rule_based_updated",
            old_value=old_profile,
            new_value=new_profile,
            details={
                "source_message_db_id": saved.id,
                "telegram_message_id": message.message_id,
                "rule_flags": analysis.flags,
                "rule_scores": analysis.scores,
            },
        )
    for event in analysis.events:
        repo.add_event(
            chat_id=chat.id,
            user_id=db_user.id,
            target_user_id=event.target_user_id,
            event_type=event.event_type,
            severity=event.severity,
            confidence=event.confidence,
            description=event.description,
            source_message_id=saved.id,
        )
    for update in analysis.relation_updates:
        repo.update_relation(
            chat_id=chat.id,
            from_user_id=db_user.id,
            to_user_id=int(update["target_user_id"]),
            tension_delta=float(update["tension_delta"]),
            friendliness_delta=float(update["friendliness_delta"]),
            trust_delta=float(update["trust_delta"]),
            event_description=str(update["event_description"]),
        )
    global_count = repo.increment_state_counter(chat.id, "messages_processed")
    if global_count % 100 == 1:
        repo.prune_retention()
    return chat, db_user, profile, analysis, global_count


@router.message(Command("profile", "profile_json", "reset_profile", "relations"))
async def user_admin_commands(message: Message, settings: Settings, repo: Repository) -> None:
    if not _admin_only(message, settings):
        await message.answer("Доступно только администраторам бота.")
        return
    chat = repo.upsert_chat(message.chat.id, message.chat.title or message.chat.full_name, True)
    token = _extract_target_token(message)
    profile = _resolve_target_profile(repo, chat.id, token)
    if profile is None:
        await message.answer("Пользователь не найден. Укажите @username или Telegram ID, который уже писал в чат.")
        return
    command = (message.text or "").split()[0].split("@")[0]
    if command == "/profile":
        await message.answer(profile_short_text(profile, f"user_{profile.user_id}"))
    elif command == "/profile_json":
        if not settings.allow_profile_export_for_admins:
            await message.answer("Экспорт JSON профиля отключен в настройках.")
            return
        payload = escape(json.dumps(_profile_payload(profile), ensure_ascii=False, indent=2))
        await message.answer(f"<pre>{payload}</pre>")
    elif command == "/reset_profile":
        old_profile = profile_audit_value(profile)
        profile.summary = ""
        profile.traits = {}
        profile.confidence = {}
        profile.preferences = {}
        profile.counters = {}
        profile.messages_since_last_analysis = 0
        profile.last_analyzed_at = None
        ensure_profile_defaults(profile)
        repo.add_user_change(
            chat_id=chat.id,
            user_id=profile.user_id,
            entity_type="participant_profile",
            entity_id=profile.id,
            action="admin_reset",
            old_value=old_profile,
            new_value=profile_audit_value(profile),
            details={"admin_telegram_user_id": message.from_user.id if message.from_user else None},
        )
        await message.answer("Профиль сброшен.")
    elif command == "/relations":
        rows = repo.get_relation_rows(chat.id, profile.user_id)
        if not rows:
            await message.answer("Отношений пока нет.")
            return
        lines = []
        for row in rows:
            target = repo.get_user(row.to_user_id)
            label = f"@{target.username}" if target and target.username else f"user_{row.to_user_id}"
            lines.append(f"{label}: tension={row.tension:.2f}, friendliness={row.friendliness:.2f}, trust={row.trust:.2f}")
        await message.answer("\n".join(lines))


@router.message(Command("profiles", "bot_stats"))
async def chat_admin_commands(message: Message, settings: Settings, repo: Repository) -> None:
    if not _admin_only(message, settings):
        await message.answer("Доступно только администраторам бота.")
        return
    chat = repo.upsert_chat(message.chat.id, message.chat.title or message.chat.full_name, True)
    command = (message.text or "").split()[0].split("@")[0]
    if command == "/profiles":
        profiles = repo.list_profiles(chat.id)
        if not profiles:
            await message.answer("Профилей пока нет.")
            return
        await message.answer("\n".join(f"user_{p.user_id}: {profile_short_text(p, f'user_{p.user_id}')}" for p in profiles))
    elif command == "/bot_stats":
        stats = repo.stats(chat.id)
        await message.answer(
            "Статистика:\n"
            f"- сообщений обработано: {stats['messages']}\n"
            f"- GPT-вызовов: {stats['gpt_calls']}\n"
            f"- последний анализ профилей: {stats['last_profile_analysis'] or 'нет'}\n"
            f"- участников: {stats['participants']}"
        )


@router.message(F.text | F.caption)
async def handle_text_message(
    message: Message,
    settings: Settings,
    repo: Repository,
    gpt: GPTClient,
    analyzer: RuleBasedAnalyzer,
    summarizer: ProfileSummarizer,
) -> None:
    if not message.from_user:
        return
    if not settings.is_allowed_chat(message.chat.id, message.chat.type):
        return
    if settings.is_ignored_user(message.from_user.id):
        return

    chat, db_user, profile, analysis, global_count = await _prepare_message_state(message, settings, repo, analyzer)
    await summarizer.maybe_run_intervals(repo, profile, global_count=global_count)
    if settings.enable_conflict_detection and analysis.conflict_score >= settings.conflict_trigger_score:
        await summarizer.analyze_one(repo, profile, reason="conflict_analysis")

    should_reply, reason = _should_reply(message, settings, analysis.conflict_score)
    if not should_reply or not _cooldown_ok(chat.telegram_chat_id, db_user.telegram_user_id, settings):
        return

    if settings.conflict_assistant_soft_reply and analysis.conflict_score >= settings.conflict_trigger_score:
        await message.answer("Давайте без перехода на личности. Лучше уточним суть вопроса.")
        return

    relations = repo.get_relation_rows(chat.id, db_user.id)
    relation_lines = [
        f"user_{row.from_user_id}->user_{row.to_user_id}: tension={row.tension:.2f}, friendliness={row.friendliness:.2f}, trust={row.trust:.2f}"
        for row in relations
    ]
    reply_messages = build_reply_messages(
        settings=settings,
        chat_messages=repo.recent_messages(chat.id, settings.max_context_messages),
        profiles=repo.list_profiles(chat.id),
        relation_lines=relation_lines,
        user_text=message.text or message.caption or "",
        conflict_score=analysis.conflict_score,
    )
    answer = await gpt.reply(reply_messages, reason=reason)
    repo.increment_state_counter(chat.id, "gpt_calls")
    if answer.strip():
        await message.answer(answer.strip())
