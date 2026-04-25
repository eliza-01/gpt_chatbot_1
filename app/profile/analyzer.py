from dataclasses import dataclass, field

from app.profile.rules import (
    APOLOGY_WORDS,
    DETAIL_REQUESTS,
    DIRECT_COMMANDS,
    GREETING_WORDS,
    HUMOR_MARKERS,
    RUDE_WORDS,
    SHORT_REQUESTS,
    SUPPORT_WORDS,
    THANKS_WORDS,
)
from app.utils.text import normalize_text


@dataclass(slots=True)
class RuleEvent:
    event_type: str
    severity: float
    confidence: float
    description: str
    target_user_id: int | None = None


@dataclass(slots=True)
class RuleAnalysis:
    flags: dict[str, bool] = field(default_factory=dict)
    scores: dict[str, float] = field(default_factory=dict)
    trait_observations: dict[str, float] = field(default_factory=dict)
    preference_updates: dict[str, bool | None] = field(default_factory=dict)
    counter_increments: dict[str, int] = field(default_factory=dict)
    events: list[RuleEvent] = field(default_factory=list)
    relation_updates: list[dict[str, float | int | str]] = field(default_factory=list)
    conflict_score: float = 0.0


class RuleBasedAnalyzer:
    def analyze(
        self,
        text: str,
        *,
        has_mention: bool = False,
        reply_to_user_id: int | None = None,
        addressed_user_id: int | None = None,
    ) -> RuleAnalysis:
        normalized = normalize_text(text)
        words = set(normalized.replace("?", " ").replace("!", " ").split())
        contains = lambda variants: any(item in normalized for item in variants)

        has_rude = contains(RUDE_WORDS)
        has_thanks = contains(THANKS_WORDS)
        has_apology = contains(APOLOGY_WORDS)
        has_greeting = contains(GREETING_WORDS)
        has_support = contains(SUPPORT_WORDS)
        has_humor = contains(HUMOR_MARKERS)
        wants_short = contains(SHORT_REQUESTS)
        wants_detail = contains(DETAIL_REQUESTS)
        has_direct_command = bool(words & DIRECT_COMMANDS)
        has_question = "?" in text
        has_caps = len(text) >= 8 and sum(1 for char in text if char.isupper()) / max(1, sum(1 for char in text if char.isalpha())) > 0.7
        has_many_punctuation = "!!!" in text or "???" in text
        target_user_id = addressed_user_id or reply_to_user_id

        flags = {
            "rude": has_rude,
            "thanks": has_thanks,
            "apology": has_apology,
            "greeting": has_greeting,
            "supportive": has_support,
            "humor": has_humor,
            "requests_short": wants_short,
            "requests_detailed": wants_detail,
            "direct_command": has_direct_command,
            "question": has_question,
            "caps_lock": has_caps,
            "many_punctuation": has_many_punctuation,
            "reply_to_user": reply_to_user_id is not None,
            "addressed_user": addressed_user_id is not None,
        }

        counters = {"total_messages": 1}
        if has_question:
            counters["questions_count"] = 1
        if has_thanks:
            counters["thanks_count"] = 1
        if has_apology:
            counters["apology_count"] = 1
        if has_rude:
            counters["insult_count"] = 1
        if has_support:
            counters["supportive_count"] = 1
        if has_mention:
            counters["bot_mentions_count"] = 1

        observations: dict[str, float] = {}
        preferences: dict[str, bool | None] = {}
        events: list[RuleEvent] = []

        if has_thanks or has_greeting:
            observations["politeness"] = 0.7
            observations["warmth"] = 0.45
        if has_thanks:
            events.append(RuleEvent("gratitude", 0.2, 0.9, "Благодарность", target_user_id))
        if has_support:
            observations["cooperativeness"] = 0.6
            observations["warmth"] = max(observations.get("warmth", 0.0), 0.5)
            events.append(RuleEvent("supportive_reply", 0.35, 0.75, "Поддерживающая реплика", target_user_id))
        if has_rude:
            observations["politeness"] = -0.75
            observations["emotional_intensity"] = 0.65
            observations["conflict_tendency"] = 0.6
            counters["conflict_count"] = 1
            events.append(RuleEvent("targeted_insult" if target_user_id else "rude_reply", 0.75, 0.75, "Резкая или грубая формулировка", target_user_id))
        if has_apology:
            observations["politeness"] = max(observations.get("politeness", 0.0), 0.65)
            observations["conflict_tendency"] = -0.45
            events.append(RuleEvent("apology", 0.35, 0.85, "Извинение или смягчение тона", target_user_id))
            events.append(RuleEvent("deescalates_conflict", 0.45, 0.75, "Пользователь смягчил тон", target_user_id))
        if has_direct_command:
            observations["directness"] = 0.7
            events.append(RuleEvent("direct_command", 0.35, 0.7, "Короткая прямая команда", target_user_id))
        if wants_short:
            observations["directness"] = max(observations.get("directness", 0.0), 0.55)
            preferences["prefers_short_answers"] = True
            preferences["prefers_detailed_answers"] = False
            events.append(RuleEvent("requests_brief_answer", 0.25, 0.9, "Просьба отвечать кратко", None))
        if wants_detail:
            preferences["prefers_detailed_answers"] = True
            events.append(RuleEvent("requests_detailed_answer", 0.25, 0.85, "Просьба объяснить подробнее", None))
        if has_humor:
            observations["humor_tendency"] = 0.55
            preferences["tolerates_humor"] = True
            events.append(RuleEvent("uses_humor", 0.2, 0.7, "Юмор или смех в сообщении", None))
        if has_question:
            observations["engagement"] = 0.45
        if has_caps or has_many_punctuation:
            observations["emotional_intensity"] = max(observations.get("emotional_intensity", 0.0), 0.7)

        conflict_score = 0.0
        if has_rude:
            conflict_score += 0.55
        if has_caps:
            conflict_score += 0.2
        if has_many_punctuation:
            conflict_score += 0.15
        if target_user_id and (has_rude or has_direct_command):
            conflict_score += 0.15
        conflict_score = min(1.0, conflict_score)

        relation_updates: list[dict[str, float | int | str]] = []
        if target_user_id:
            if has_rude:
                relation_updates.append(
                    {
                        "target_user_id": target_user_id,
                        "tension_delta": 0.25,
                        "friendliness_delta": -0.15,
                        "trust_delta": -0.05,
                        "event_description": "Резкая реплика в адрес участника",
                    }
                )
            elif has_support or has_thanks:
                relation_updates.append(
                    {
                        "target_user_id": target_user_id,
                        "tension_delta": -0.08,
                        "friendliness_delta": 0.12,
                        "trust_delta": 0.04,
                        "event_description": "Позитивная реплика в адрес участника",
                    }
                )

        return RuleAnalysis(
            flags=flags,
            scores={"conflict": conflict_score, "emotional_intensity": observations.get("emotional_intensity", 0.0)},
            trait_observations=observations,
            preference_updates=preferences,
            counter_increments=counters,
            events=events,
            relation_updates=relation_updates,
            conflict_score=conflict_score,
        )
