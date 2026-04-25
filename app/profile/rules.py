TRAIT_KEYS = [
    "politeness",
    "warmth",
    "directness",
    "emotional_intensity",
    "cooperativeness",
    "conflict_tendency",
    "engagement",
    "humor_tendency",
]

PREFERENCE_KEYS = [
    "prefers_short_answers",
    "prefers_detailed_answers",
    "tolerates_humor",
    "needs_soft_tone",
    "reacts_badly_to_pressure",
    "likes_direct_answers",
]

COUNTER_KEYS = [
    "total_messages",
    "questions_count",
    "thanks_count",
    "apology_count",
    "insult_count",
    "supportive_count",
    "conflict_count",
    "bot_mentions_count",
]

EVENT_TYPES = {
    "targeted_insult",
    "rude_reply",
    "sarcasm_targeted",
    "public_disagreement",
    "supportive_reply",
    "apology",
    "gratitude",
    "ignores_question",
    "requests_brief_answer",
    "requests_detailed_answer",
    "uses_humor",
    "escalates_conflict",
    "deescalates_conflict",
    "direct_command",
    "positive_feedback",
    "negative_feedback",
}

RUDE_WORDS = {
    "дурак",
    "идиот",
    "тупой",
    "тупая",
    "тупые",
    "бред",
    "заткнись",
    "замолчи",
    "херня",
    "фигня",
    "говно",
}

THANKS_WORDS = {"спасибо", "благодарю", "спс", "пасиб"}
APOLOGY_WORDS = {"извини", "извините", "сорри", "прости", "простите"}
GREETING_WORDS = {"привет", "здравствуй", "здравствуйте", "добрый"}
SUPPORT_WORDS = {"согласен", "поддерживаю", "верно", "класс", "отлично", "хорошо"}
HUMOR_MARKERS = {"лол", "ахах", "ха-ха", "хаха", ":)", "😁", "😂"}
SHORT_REQUESTS = {"кратко", "коротко", "без воды", "в двух словах"}
DETAIL_REQUESTS = {"подробнее", "объясни", "распиши", "детально", "развернуто"}
DIRECT_COMMANDS = {"сделай", "ответь", "замолчи", "хватит", "перестань", "покажи"}


def default_traits() -> dict[str, float]:
    return {key: 0.0 for key in TRAIT_KEYS}


def default_confidence() -> dict[str, float]:
    return {key: 0.0 for key in TRAIT_KEYS}


def default_preferences() -> dict[str, bool | None]:
    return {key: None for key in PREFERENCE_KEYS}


def default_counters() -> dict[str, int]:
    return {key: 0 for key in COUNTER_KEYS}
