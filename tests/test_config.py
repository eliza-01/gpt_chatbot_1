from app.config import Settings, parse_int_list


def test_parse_int_list_from_comma_string() -> None:
    assert parse_int_list("1, 2,-100") == [1, 2, -100]


def test_settings_allowed_chat_and_ignored_user() -> None:
    settings = Settings(
        TELEGRAM_ALLOWED_CHAT_IDS="10,20",
        TELEGRAM_IGNORED_USER_IDS="5",
        TELEGRAM_BOT_TOKEN="x",
    )
    assert settings.is_allowed_chat(10, "group") is True
    assert settings.is_allowed_chat(99, "group") is False
    assert settings.is_ignored_user(5) is True
    assert settings.is_ignored_user(6) is False


def test_private_messages_disabled_by_default() -> None:
    settings = Settings(TELEGRAM_ALLOWED_CHAT_IDS="1", TELEGRAM_BOT_TOKEN="x")
    assert settings.is_allowed_chat(1, "private") is False
