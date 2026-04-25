from sqlalchemy import select, func

from app.config import Settings
from app.db.models import UserChangeHistory
from app.db.repositories import Repository
from app.db.session import init_db, make_session_factory


def test_user_change_history_records_json_values() -> None:
    settings = Settings(TELEGRAM_BOT_TOKEN="x", DATABASE_URL="sqlite:///:memory:")
    session_factory = make_session_factory(settings)
    init_db(session_factory)
    session = session_factory()
    try:
        repo = Repository(session, settings)
        change = repo.add_user_change(
            chat_id=None,
            user_id=None,
            entity_type="participant_profile",
            entity_id=1,
            action="rule_based_updated",
            old_value={"counters": {"total_messages": 1}},
            new_value={"counters": {"total_messages": 2}},
            details={"source": "test"},
        )
        session.commit()

        assert change.id is not None
        assert session.scalar(select(func.count(UserChangeHistory.id))) == 1
        stored = session.scalar(select(UserChangeHistory))
        assert stored is not None
        assert stored.old_value == {"counters": {"total_messages": 1}}
        assert stored.new_value == {"counters": {"total_messages": 2}}
        assert stored.details == {"source": "test"}
    finally:
        session.close()
