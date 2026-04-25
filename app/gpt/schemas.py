from pydantic import BaseModel, Field, field_validator

from app.profile.rules import EVENT_TYPES, PREFERENCE_KEYS, TRAIT_KEYS
from app.utils.text import clamp


def _trait_map(default: float = 0.0) -> dict[str, float]:
    return {key: default for key in TRAIT_KEYS}


class ProfilePreferences(BaseModel):
    prefers_short_answers: bool | None = None
    prefers_detailed_answers: bool | None = None
    tolerates_humor: bool | None = None
    needs_soft_tone: bool | None = None
    reacts_badly_to_pressure: bool | None = None
    likes_direct_answers: bool | None = None

    def clean_dict(self) -> dict[str, bool | None]:
        data = self.model_dump()
        return {key: data.get(key) for key in PREFERENCE_KEYS}


class ProfileEventOut(BaseModel):
    event_type: str
    target_user_telegram_id: int | None = None
    severity: float = 0.0
    confidence: float = 0.0
    description: str = ""

    @field_validator("event_type")
    @classmethod
    def valid_event_type(cls, value: str) -> str:
        return value if value in EVENT_TYPES else "public_disagreement"

    @field_validator("severity", "confidence")
    @classmethod
    def bounded_score(cls, value: float) -> float:
        return clamp(value, 0.0, 1.0)


class RelationUpdateOut(BaseModel):
    target_user_telegram_id: int
    tension_delta: float = 0.0
    friendliness_delta: float = 0.0
    trust_delta: float = 0.0
    event_description: str = ""

    @field_validator("tension_delta", "friendliness_delta", "trust_delta")
    @classmethod
    def bounded_delta(cls, value: float) -> float:
        return clamp(value, -0.3, 0.3)


class ProfileAnalysisOut(BaseModel):
    summary: str = ""
    traits_delta: dict[str, float] = Field(default_factory=_trait_map)
    confidence_delta: dict[str, float] = Field(default_factory=_trait_map)
    preferences: ProfilePreferences = Field(default_factory=ProfilePreferences)
    events: list[ProfileEventOut] = Field(default_factory=list)
    relation_updates: list[RelationUpdateOut] = Field(default_factory=list)

    @field_validator("traits_delta")
    @classmethod
    def clean_trait_deltas(cls, value: dict[str, float]) -> dict[str, float]:
        return {key: clamp(float(value.get(key, 0.0)), -0.3, 0.3) for key in TRAIT_KEYS}

    @field_validator("confidence_delta")
    @classmethod
    def clean_confidence_deltas(cls, value: dict[str, float]) -> dict[str, float]:
        return {key: clamp(float(value.get(key, 0.0)), 0.0, 0.2) for key in TRAIT_KEYS}
