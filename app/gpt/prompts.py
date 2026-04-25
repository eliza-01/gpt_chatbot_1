import logging

from app.config import Settings
from app.db.models import Message, ParticipantProfile
from app.profile.profile_service import profile_short_text

logger = logging.getLogger(__name__)


PROFILE_ANALYSIS_SYSTEM_PROMPT = """
Ты анализируешь не личность человека, а его стиль общения в конкретном Telegram-чате.
Не ставь диагнозы, не используй оскорбительные ярлыки и бытовые психотипы.
Возвращай только JSON по схеме, без Markdown.
Учитывай только наблюдаемое поведение.
Не делай сильных выводов по одному сообщению, если нет явного события.
Если данных мало, меняй confidence минимально.
Все описания и summary пиши нейтрально на русском.
""".strip()


def build_profile_analysis_prompt(
    *,
    profile: ParticipantProfile,
    user_label: str,
    user_messages: list[Message],
    chat_context: list[Message],
) -> str:
    user_lines = "\n".join(f"- {message.normalized_text[:500]}" for message in user_messages)
    context_lines = "\n".join(f"- user_{message.user_id}: {message.normalized_text[:300]}" for message in chat_context)
    return f"""
Проанализируй обновление диалогового профиля для {user_label}.

Текущий summary:
{profile.summary or "пока нет"}

Текущие traits:
{profile.traits}

Текущие preferences:
{profile.preferences}

Последние сообщения пользователя:
{user_lines or "- нет"}

Контекст чата:
{context_lines or "- нет"}

Верни JSON строго такого вида:
{{
  "summary": "string",
  "traits_delta": {{
    "politeness": 0.0,
    "warmth": 0.0,
    "directness": 0.0,
    "emotional_intensity": 0.0,
    "cooperativeness": 0.0,
    "conflict_tendency": 0.0,
    "engagement": 0.0,
    "humor_tendency": 0.0
  }},
  "confidence_delta": {{
    "politeness": 0.0,
    "warmth": 0.0,
    "directness": 0.0,
    "emotional_intensity": 0.0,
    "cooperativeness": 0.0,
    "conflict_tendency": 0.0,
    "engagement": 0.0,
    "humor_tendency": 0.0
  }},
  "preferences": {{
    "prefers_short_answers": null,
    "prefers_detailed_answers": null,
    "tolerates_humor": null,
    "needs_soft_tone": null,
    "reacts_badly_to_pressure": null,
    "likes_direct_answers": null
  }},
  "events": [],
  "relation_updates": []
}}
""".strip()


def build_reply_messages(
    *,
    settings: Settings,
    chat_messages: list[Message],
    profiles: list[ParticipantProfile],
    relation_lines: list[str],
    user_text: str,
    conflict_score: float,
) -> list[dict[str, str]]:
    system = settings.bot_persona
    if conflict_score >= settings.conflict_trigger_score:
        system += "\nВ чате есть признаки напряжения. Отвечай мягко, без сарказма и без принятия стороны."

    extras: list[str] = []
    if settings.include_user_profiles_in_prompt and profiles:
        profile_lines = []
        for profile in profiles:
            profile_lines.append(f"- user_{profile.user_id}: {profile_short_text(profile, f'user_{profile.user_id}')[:250]}")
        extras.append("Participant profiles:\n" + "\n".join(profile_lines))
    if settings.include_relation_profiles_in_prompt and relation_lines:
        extras.append("Participant relations:\n" + "\n".join(relation_lines[:20]))

    context = "\n".join(f"user_{message.user_id}: {message.normalized_text}" for message in chat_messages)
    if len(context) > settings.max_context_chars:
        context = context[-settings.max_context_chars :]

    logger.debug(
        "Built reply prompt from DB context: messages=%s profiles=%s relations=%s context_chars=%s",
        len(chat_messages),
        len(profiles),
        len(relation_lines),
        len(context),
    )

    return [
        {"role": "system", "content": system},
        {"role": "system", "content": "\n\n".join(extras) if extras else "Дополнительных профилей пока нет."},
        {"role": "user", "content": f"Контекст чата:\n{context}\n\nСообщение для ответа:\n{user_text}"},
    ]
