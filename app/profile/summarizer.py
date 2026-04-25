from datetime import datetime, timedelta
import logging

from app.config import Settings
from app.db.models import ParticipantProfile
from app.db.repositories import Repository
from app.gpt.client import GPTClient
from app.gpt.prompts import PROFILE_ANALYSIS_SYSTEM_PROMPT, build_profile_analysis_prompt
from app.profile.profile_service import apply_profile_deltas, profile_audit_value

logger = logging.getLogger(__name__)


class ProfileSummarizer:
    def __init__(self, settings: Settings, gpt: GPTClient):
        self.settings = settings
        self.gpt = gpt

    def should_analyze_profile(self, profile: ParticipantProfile, *, reason: str) -> bool:
        if not self.settings.profile_learning_enabled:
            return False
        if profile.counters.get("total_messages", 0) < self.settings.profile_min_messages_before_analysis:
            return False
        if profile.last_analyzed_at:
            cooldown = timedelta(seconds=self.settings.profile_analysis_cooldown_seconds)
            if datetime.utcnow() - profile.last_analyzed_at < cooldown and reason != "conflict_analysis":
                return False
        return True

    async def analyze_one(self, repo: Repository, profile: ParticipantProfile, *, reason: str) -> bool:
        if not self.should_analyze_profile(profile, reason=reason):
            return False
        user_messages = repo.recent_user_messages(
            profile.chat_id,
            profile.user_id,
            self.settings.profile_analysis_user_message_limit,
        )
        chat_context = repo.recent_messages(profile.chat_id, self.settings.profile_analysis_chat_context_limit)
        prompt = build_profile_analysis_prompt(
            profile=profile,
            user_label=f"user_{profile.user_id}",
            user_messages=user_messages,
            chat_context=chat_context,
        )
        result = await self.gpt.analyze_profile(PROFILE_ANALYSIS_SYSTEM_PROMPT, prompt, reason=reason)
        old_profile = profile_audit_value(profile)
        apply_profile_deltas(
            profile,
            summary=result.summary,
            traits_delta=result.traits_delta,
            confidence_delta=result.confidence_delta,
            preferences=result.preferences.clean_dict(),
            settings=self.settings,
        )
        repo.add_user_change(
            chat_id=profile.chat_id,
            user_id=profile.user_id,
            entity_type="participant_profile",
            entity_id=profile.id,
            action="gpt_analysis_updated",
            old_value=old_profile,
            new_value=profile_audit_value(profile),
            details={
                "reason": reason,
                "events_count": len(result.events),
                "relation_updates_count": len(result.relation_updates),
            },
        )

        for event in result.events:
            target_user = repo.get_user_by_telegram_id(event.target_user_telegram_id) if event.target_user_telegram_id else None
            target = target_user.id if target_user else None
            repo.add_event(
                chat_id=profile.chat_id,
                user_id=profile.user_id,
                target_user_id=target,
                event_type=event.event_type,
                severity=event.severity,
                confidence=event.confidence,
                description=event.description,
                source_message_id=None,
            )
        for update in result.relation_updates:
            target = repo.get_user_by_telegram_id(update.target_user_telegram_id)
            if target:
                repo.update_relation(
                    chat_id=profile.chat_id,
                    from_user_id=profile.user_id,
                    to_user_id=target.id,
                    tension_delta=update.tension_delta,
                    friendliness_delta=update.friendliness_delta,
                    trust_delta=update.trust_delta,
                    event_description=update.event_description,
                )
        repo.increment_state_counter(profile.chat_id, "gpt_calls")
        repo.set_state_value(profile.chat_id, "last_profile_analysis", {"at": datetime.utcnow().isoformat(), "reason": reason})
        logger.info("Updated profile id=%s reason=%s", profile.id, reason)
        return True

    async def maybe_run_intervals(self, repo: Repository, profile: ParticipantProfile, *, global_count: int) -> None:
        mode = self.settings.profile_learning_interval_mode
        if mode in {"per_user", "hybrid"}:
            if profile.messages_since_last_analysis >= self.settings.profile_learning_per_user_message_interval:
                await self.analyze_one(repo, profile, reason="profile_per_user_interval")
        if mode in {"global", "hybrid"} and global_count % self.settings.profile_learning_global_message_interval == 0:
            for candidate in repo.list_profiles(profile.chat_id):
                if candidate.messages_since_last_analysis > 0:
                    await self.analyze_one(repo, candidate, reason="profile_global_interval")
