from datetime import datetime

from app.config import Settings
from app.db.models import ParticipantProfile
from app.profile.rules import default_confidence, default_counters, default_preferences, default_traits
from app.utils.text import clamp, truncate


def ensure_profile_defaults(profile: ParticipantProfile) -> None:
    traits = default_traits()
    traits.update(profile.traits or {})
    confidence = default_confidence()
    confidence.update(profile.confidence or {})
    preferences = default_preferences()
    preferences.update(profile.preferences or {})
    counters = default_counters()
    counters.update(profile.counters or {})
    profile.traits = traits
    profile.confidence = confidence
    profile.preferences = preferences
    profile.counters = counters


def apply_trait_observations(
    profile: ParticipantProfile,
    observations: dict[str, float],
    *,
    decay_factor: float,
    observation_weight: float,
    confidence_step: float,
) -> None:
    ensure_profile_defaults(profile)
    traits = dict(profile.traits)
    confidence = dict(profile.confidence)
    for key, observation in observations.items():
        if key not in traits:
            continue
        traits[key] = clamp((traits[key] * decay_factor) + (observation * observation_weight), -1.0, 1.0)
        confidence[key] = clamp(confidence.get(key, 0.0) + confidence_step, 0.0, 1.0)
    profile.traits = traits
    profile.confidence = confidence


def apply_profile_deltas(
    profile: ParticipantProfile,
    *,
    summary: str | None,
    traits_delta: dict[str, float],
    confidence_delta: dict[str, float],
    preferences: dict[str, bool | None],
    settings: Settings,
) -> None:
    ensure_profile_defaults(profile)
    traits = dict(profile.traits)
    confidence = dict(profile.confidence)
    current_preferences = dict(profile.preferences)

    for key, delta in traits_delta.items():
        if key in traits:
            traits[key] = clamp(traits[key] + clamp(delta, -0.3, 0.3), -1.0, 1.0)
    for key, delta in confidence_delta.items():
        if key in confidence:
            confidence[key] = clamp(confidence[key] + clamp(delta, 0.0, 0.2), 0.0, 1.0)
    for key, value in preferences.items():
        if key in current_preferences and value is not None:
            current_preferences[key] = value

    if summary:
        profile.summary = truncate(summary.strip(), settings.profile_max_summary_chars)
    profile.traits = traits
    profile.confidence = confidence
    profile.preferences = current_preferences
    profile.messages_since_last_analysis = 0
    profile.last_analyzed_at = datetime.utcnow()


def profile_audit_value(profile: ParticipantProfile) -> dict[str, object]:
    ensure_profile_defaults(profile)
    return {
        "summary": profile.summary,
        "traits": profile.traits,
        "confidence": profile.confidence,
        "preferences": profile.preferences,
        "counters": profile.counters,
        "messages_since_last_analysis": profile.messages_since_last_analysis,
        "last_analyzed_at": profile.last_analyzed_at.isoformat() if profile.last_analyzed_at else None,
    }


def profile_short_text(profile: ParticipantProfile, fallback_name: str) -> str:
    ensure_profile_defaults(profile)
    if profile.summary:
        return profile.summary
    traits = profile.traits or {}
    confidence = profile.confidence or {}
    counters = profile.counters or {}
    prefs = profile.preferences or {}
    parts: list[str] = []
    if prefs.get("prefers_short_answers"):
        parts.append("предпочитает короткие ответы")
    if prefs.get("prefers_detailed_answers"):
        parts.append("нормально воспринимает подробные ответы")
    if prefs.get("needs_soft_tone"):
        parts.append("в споре лучше мягкий тон")
    if prefs.get("likes_direct_answers"):
        parts.append("ценит прямые ответы")

    if counters.get("total_messages", 0):
        if counters.get("questions_count", 0) >= 2:
            parts.append("часто задает вопросы")
        if counters.get("thanks_count", 0) >= 1:
            parts.append("использует благодарность")
        if counters.get("apology_count", 0) >= 1:
            parts.append("может смягчать тон после резкой реплики")
        if counters.get("conflict_count", 0) >= 1:
            parts.append("в напряженных обсуждениях лучше отвечать спокойно и без сарказма")

    def confident_trait(key: str, threshold: float = 0.08) -> float | None:
        if confidence.get(key, 0.0) <= 0:
            return None
        value = float(traits.get(key, 0.0))
        return value if abs(value) >= threshold else None

    directness = confident_trait("directness")
    if directness is not None:
        parts.append("пишет прямо" if directness > 0 else "лучше заходят мягкие формулировки")
    warmth = confident_trait("warmth")
    if warmth is not None and warmth > 0:
        parts.append("обычно дружелюбный тон")
    emotional = confident_trait("emotional_intensity")
    if emotional is not None and emotional > 0:
        parts.append("при сильных формулировках лучше отвечать сдержанно")
    humor = confident_trait("humor_tendency")
    if humor is not None and humor > 0:
        parts.append("нормально использует юмор")

    if parts:
        return f"{fallback_name}: " + ", ".join(dict.fromkeys(parts))
    return f"{fallback_name}: данных пока мало"
