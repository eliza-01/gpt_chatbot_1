from app.config import Settings
from app.db.models import ParticipantProfile
from app.profile.profile_service import apply_trait_observations, ensure_profile_defaults, profile_short_text


def test_apply_trait_observations_with_decay() -> None:
    settings = Settings(TELEGRAM_BOT_TOKEN="x")
    profile = ParticipantProfile(chat_id=1, user_id=2)
    ensure_profile_defaults(profile)
    profile.traits["politeness"] = 0.5
    apply_trait_observations(
        profile,
        {"politeness": -1.0},
        decay_factor=settings.profile_decay_factor,
        observation_weight=settings.profile_observation_weight,
        confidence_step=settings.profile_confidence_step,
    )
    assert profile.traits["politeness"] == 0.275
    assert profile.confidence["politeness"] == settings.profile_confidence_step


def test_profile_short_text_uses_rule_based_data_without_summary() -> None:
    profile = ParticipantProfile(chat_id=1, user_id=2)
    ensure_profile_defaults(profile)
    profile.preferences["prefers_short_answers"] = True
    profile.counters["total_messages"] = 3
    profile.counters["thanks_count"] = 1
    profile.traits["directness"] = 0.2
    profile.confidence["directness"] = 0.1

    text = profile_short_text(profile, "user_2")

    assert "предпочитает короткие ответы" in text
    assert "использует благодарность" in text
    assert "пишет прямо" in text
