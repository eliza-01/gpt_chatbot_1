from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import (
    BotState,
    Chat,
    Message,
    ParticipantProfile,
    ParticipantRelation,
    ProfileEvent,
    User,
    UserChangeHistory,
)
from app.profile.profile_service import ensure_profile_defaults
from app.profile.rules import default_confidence, default_counters, default_preferences, default_traits
from app.utils.text import clamp


class Repository:
    def __init__(self, session: Session, settings: Settings):
        self.session = session
        self.settings = settings

    def add_user_change(
        self,
        *,
        chat_id: int | None,
        user_id: int | None,
        target_user_id: int | None = None,
        entity_type: str,
        entity_id: int | None = None,
        action: str,
        old_value: dict[str, Any] | None = None,
        new_value: dict[str, Any] | None = None,
        details: dict[str, Any] | None = None,
    ) -> UserChangeHistory:
        change = UserChangeHistory(
            chat_id=chat_id,
            user_id=user_id,
            target_user_id=target_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            old_value=old_value,
            new_value=new_value,
            details=details or {},
        )
        self.session.add(change)
        return change

    def upsert_chat(self, telegram_chat_id: int, title: str | None, is_allowed: bool) -> Chat:
        chat = self.session.scalar(select(Chat).where(Chat.telegram_chat_id == telegram_chat_id))
        if chat is None:
            chat = Chat(telegram_chat_id=telegram_chat_id, title=title, is_allowed=is_allowed)
            self.session.add(chat)
            self.session.flush()
            return chat
        chat.title = title
        chat.is_allowed = is_allowed
        chat.updated_at = datetime.utcnow()
        return chat

    def upsert_user(
        self,
        telegram_user_id: int,
        *,
        chat_id: int | None = None,
        username: str | None,
        first_name: str | None,
        last_name: str | None,
        is_ignored: bool,
    ) -> User:
        user = self.session.scalar(select(User).where(User.telegram_user_id == telegram_user_id))
        if user is None:
            user = User(telegram_user_id=telegram_user_id)
            self.session.add(user)
            self.session.flush()
            self.add_user_change(
                chat_id=chat_id,
                user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                action="created",
                new_value={"telegram_user_id": telegram_user_id},
            )
        old_value = {
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "is_ignored": user.is_ignored,
        }
        user.username = username if self.settings.store_usernames else None
        user.first_name = first_name if self.settings.store_first_last_names else None
        user.last_name = last_name if self.settings.store_first_last_names else None
        user.is_ignored = is_ignored
        user.updated_at = datetime.utcnow()
        new_value = {
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "is_ignored": user.is_ignored,
        }
        if old_value != new_value:
            self.add_user_change(
                chat_id=chat_id,
                user_id=user.id,
                entity_type="user",
                entity_id=user.id,
                action="updated",
                old_value=old_value,
                new_value=new_value,
            )
        return user

    def get_user_by_telegram_id(self, telegram_user_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.telegram_user_id == telegram_user_id))

    def get_user_by_username(self, username: str) -> User | None:
        clean = username.lstrip("@").lower()
        return self.session.scalar(select(User).where(func.lower(User.username) == clean))

    def get_profile(self, chat_id: int, user_id: int) -> ParticipantProfile:
        profile = self.session.scalar(
            select(ParticipantProfile).where(
                ParticipantProfile.chat_id == chat_id,
                ParticipantProfile.user_id == user_id,
            )
        )
        if profile is None:
            profile = ParticipantProfile(
                chat_id=chat_id,
                user_id=user_id,
                traits=default_traits(),
                confidence=default_confidence(),
                preferences=default_preferences(),
                counters=default_counters(),
            )
            self.session.add(profile)
            self.session.flush()
            self.add_user_change(
                chat_id=chat_id,
                user_id=user_id,
                entity_type="participant_profile",
                entity_id=profile.id,
                action="created",
                new_value={
                    "traits": profile.traits,
                    "confidence": profile.confidence,
                    "preferences": profile.preferences,
                    "counters": profile.counters,
                },
            )
        ensure_profile_defaults(profile)
        return profile

    def list_profiles(self, chat_id: int) -> list[ParticipantProfile]:
        profiles = list(self.session.scalars(select(ParticipantProfile).where(ParticipantProfile.chat_id == chat_id)))
        for profile in profiles:
            ensure_profile_defaults(profile)
        return profiles

    def save_message(
        self,
        *,
        telegram_message_id: int,
        chat_id: int,
        user_id: int,
        reply_to_message_id: int | None,
        text: str,
        normalized_text: str,
        message_type: str,
        has_mention: bool,
        has_command: bool,
        rule_flags: dict[str, Any],
        rule_scores: dict[str, Any],
    ) -> Message:
        stored_text = text if self.settings.save_raw_messages else ""
        message = Message(
            telegram_message_id=telegram_message_id,
            chat_id=chat_id,
            user_id=user_id,
            reply_to_message_id=reply_to_message_id,
            text=stored_text,
            normalized_text=normalized_text,
            message_type=message_type,
            has_mention=has_mention,
            has_command=has_command,
            rule_flags=rule_flags,
            rule_scores=rule_scores,
        )
        self.session.add(message)
        self.session.flush()
        self.add_user_change(
            chat_id=chat_id,
            user_id=user_id,
            entity_type="message",
            entity_id=message.id,
            action="saved",
            new_value={
                "telegram_message_id": telegram_message_id,
                "message_type": message_type,
                "has_mention": has_mention,
                "has_command": has_command,
                "rule_flags": rule_flags,
                "rule_scores": rule_scores,
            },
        )
        return message

    def add_event(
        self,
        *,
        chat_id: int,
        user_id: int,
        target_user_id: int | None,
        event_type: str,
        severity: float,
        confidence: float,
        description: str,
        source_message_id: int | None,
    ) -> ProfileEvent:
        event = ProfileEvent(
            chat_id=chat_id,
            user_id=user_id,
            target_user_id=target_user_id,
            event_type=event_type,
            severity=clamp(severity, 0.0, 1.0),
            confidence=clamp(confidence, 0.0, 1.0),
            description=description[:500],
            source_message_id=source_message_id,
        )
        self.session.add(event)
        self.session.flush()
        self.add_user_change(
            chat_id=chat_id,
            user_id=user_id,
            target_user_id=target_user_id,
            entity_type="profile_event",
            entity_id=event.id,
            action="created",
            new_value={
                "event_type": event_type,
                "severity": event.severity,
                "confidence": event.confidence,
                "description": event.description,
                "source_message_id": source_message_id,
            },
        )
        return event

    def update_relation(
        self,
        *,
        chat_id: int,
        from_user_id: int,
        to_user_id: int,
        tension_delta: float,
        friendliness_delta: float,
        trust_delta: float,
        event_description: str,
    ) -> ParticipantRelation:
        relation = self.session.scalar(
            select(ParticipantRelation).where(
                ParticipantRelation.chat_id == chat_id,
                ParticipantRelation.from_user_id == from_user_id,
                ParticipantRelation.to_user_id == to_user_id,
            )
        )
        if relation is None:
            relation = ParticipantRelation(chat_id=chat_id, from_user_id=from_user_id, to_user_id=to_user_id)
            self.session.add(relation)
            self.session.flush()
            old_value = None
            action = "created"
        else:
            old_value = {
                "tension": relation.tension,
                "friendliness": relation.friendliness,
                "trust": relation.trust,
                "last_events": relation.last_events,
            }
            action = "updated"
        relation.tension = clamp(relation.tension + tension_delta, -1.0, 1.0)
        relation.friendliness = clamp(relation.friendliness + friendliness_delta, -1.0, 1.0)
        relation.trust = clamp(relation.trust + trust_delta, -1.0, 1.0)
        events = list(relation.last_events or [])
        events.append({"at": datetime.utcnow().isoformat(), "description": event_description[:200]})
        relation.last_events = events[-self.settings.profile_max_recent_events :]
        relation.updated_at = datetime.utcnow()
        self.add_user_change(
            chat_id=chat_id,
            user_id=from_user_id,
            target_user_id=to_user_id,
            entity_type="participant_relation",
            entity_id=relation.id,
            action=action,
            old_value=old_value,
            new_value={
                "tension": relation.tension,
                "friendliness": relation.friendliness,
                "trust": relation.trust,
                "last_events": relation.last_events,
            },
            details={
                "tension_delta": tension_delta,
                "friendliness_delta": friendliness_delta,
                "trust_delta": trust_delta,
                "event_description": event_description,
            },
        )
        return relation

    def get_relation_rows(self, chat_id: int, from_user_id: int) -> list[ParticipantRelation]:
        return list(
            self.session.scalars(
                select(ParticipantRelation).where(
                    ParticipantRelation.chat_id == chat_id,
                    ParticipantRelation.from_user_id == from_user_id,
                )
            )
        )

    def get_user(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def recent_messages(self, chat_id: int, limit: int) -> list[Message]:
        stmt: Select[tuple[Message]] = select(Message).where(Message.chat_id == chat_id).order_by(Message.id.desc()).limit(limit)
        return list(reversed(list(self.session.scalars(stmt))))

    def recent_user_messages(self, chat_id: int, user_id: int, limit: int) -> list[Message]:
        stmt = (
            select(Message)
            .where(Message.chat_id == chat_id, Message.user_id == user_id)
            .order_by(Message.id.desc())
            .limit(limit)
        )
        return list(reversed(list(self.session.scalars(stmt))))

    def increment_state_counter(self, chat_id: int, key: str, amount: int = 1) -> int:
        state = self.session.scalar(select(BotState).where(BotState.chat_id == chat_id, BotState.key == key))
        if state is None:
            state = BotState(chat_id=chat_id, key=key, value={"count": 0})
            self.session.add(state)
            self.session.flush()
        value = dict(state.value or {})
        value["count"] = int(value.get("count", 0)) + amount
        state.value = value
        state.updated_at = datetime.utcnow()
        return value["count"]

    def set_state_value(self, chat_id: int, key: str, value: dict[str, Any]) -> None:
        state = self.session.scalar(select(BotState).where(BotState.chat_id == chat_id, BotState.key == key))
        if state is None:
            state = BotState(chat_id=chat_id, key=key, value=value)
            self.session.add(state)
        else:
            state.value = value
            state.updated_at = datetime.utcnow()

    def get_state_value(self, chat_id: int, key: str) -> dict[str, Any]:
        state = self.session.scalar(select(BotState).where(BotState.chat_id == chat_id, BotState.key == key))
        return dict(state.value or {}) if state else {}

    def stats(self, chat_id: int) -> dict[str, Any]:
        return {
            "messages": self.session.scalar(select(func.count(Message.id)).where(Message.chat_id == chat_id)) or 0,
            "participants": self.session.scalar(select(func.count(ParticipantProfile.id)).where(ParticipantProfile.chat_id == chat_id)) or 0,
            "gpt_calls": self.get_state_value(chat_id, "gpt_calls").get("count", 0),
            "last_profile_analysis": self.get_state_value(chat_id, "last_profile_analysis").get("at"),
        }

    def prune_retention(self) -> None:
        now = datetime.utcnow()
        if self.settings.save_raw_messages and self.settings.raw_message_retention_days > 0:
            raw_cutoff = now - timedelta(days=self.settings.raw_message_retention_days)
            self.session.execute(update(Message).where(Message.created_at < raw_cutoff).values(text=""))
        if self.settings.profile_event_retention_days > 0:
            event_cutoff = now - timedelta(days=self.settings.profile_event_retention_days)
            self.session.execute(delete(ProfileEvent).where(ProfileEvent.created_at < event_cutoff))
