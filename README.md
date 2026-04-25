# Telegram GPT Group Dialog Bot

Бот для группового Telegram-чата: отвечает через GPT API, хранит компактный контекст сообщений и постепенно обновляет нейтральный диалоговый профиль каждого участника.

## Установка

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Настройка

Скопируйте `.env.example` в `.env` и заполните значения:

```powershell
Copy-Item .env.example .env
```

Минимально нужны:

- `TELEGRAM_BOT_TOKEN` - токен из `@BotFather`
- `TELEGRAM_ALLOWED_CHAT_IDS` - ID разрешенных групп
- `TELEGRAM_ADMIN_USER_IDS` - Telegram ID админов бота
- `BOT_USERNAME` - username бота без `@`
- `OPENAI_API_KEY` - ключ OpenAI или совместимого API

## Запуск

```powershell
python -m app.main
```

## База данных в Docker

По умолчанию проект использует локальную MySQL 8 из `docker-compose.yml`. MySQL поддерживает нативный тип `JSON`, который используется для `rule_flags`, `rule_scores`, `traits`, `confidence`, `preferences`, `counters`, `last_events` и `bot_state.value`.

Запуск базы и phpMyAdmin:

```powershell
docker compose up -d mysql phpmyadmin
```

Этот compose использует отдельные порты `3308/8082` и отдельный volume
`dialogbot_mysql_3308_data`, чтобы не конфликтовать с другими локальными MySQL-проектами.

Подключение приложения:

```env
DATABASE_URL=mysql+pymysql://admin:admin@127.0.0.1:3308/dialogbot?charset=utf8mb4
```

phpMyAdmin доступен по адресу:

```text
http://localhost:8082
```

Данные для входа:

- сервер: `mysql`
- пользователь: `root`
- пароль: `admin`

При первом запуске приложения таблицы создаются автоматически через SQLAlchemy.

## История изменений по участникам

Все изменения, которые касаются пользователей чата, документируются в таблице
`user_change_history`. В нее пишутся:

- создание и обновление записей `users`;
- сохранение сообщений с rule-based flags/scores;
- создание и обновление `participant_profiles`;
- GPT-обновления профилей;
- profile events;
- изменения `participant_relations`;
- ручной сброс профиля админом.

Для каждой записи сохраняются `chat_id`, `user_id`, `target_user_id`, тип сущности,
действие, `old_value`, `new_value`, `details` и время создания. Поля значений имеют
тип `JSON` в MySQL.

## Как узнать chat_id группы

1. Добавьте бота в группу.
2. Временно включите бота через BotFather privacy settings или отправьте сообщение с упоминанием бота.
3. Посмотрите update через `https://api.telegram.org/bot<token>/getUpdates`.
4. Возьмите `message.chat.id`, обычно он выглядит как `-1001234567890`.
5. Добавьте ID в `TELEGRAM_ALLOWED_CHAT_IDS`.

## Когда бот отвечает

Бот работает только в группах из `TELEGRAM_ALLOWED_CHAT_IDS` и игнорирует пользователей из `TELEGRAM_IGNORED_USER_IDS`.

Ответ создается, если:

- бота упомянули через `@BOT_USERNAME`;
- ответили на сообщение бота;
- сообщение начинается с `BOT_TRIGGER_PREFIX`;
- `ALWAYS_REPLY=true`;
- найден конфликтный триггер и включен конфликтный ассистент.

GPT не вызывается на каждое сообщение: каждое сообщение проходит дешевый rule-based анализ, а GPT-анализ профиля запускается только по интервалам или конфликтному триггеру.

## Админ-команды

Доступны только пользователям из `TELEGRAM_ADMIN_USER_IDS`:

- `/profile @user` - краткий профиль пользователя в текущем чате
- `/profiles` - краткие профили всех участников
- `/profile_json @user` - JSON профиля
- `/reset_profile @user` - сброс профиля
- `/relations @user` - отношения пользователя с другими участниками
- `/bot_stats` - количество сообщений, GPT-вызовов, последний анализ, участники

Обычные пользователи не могут читать профили других участников.

## PROFILE_LEARNING_INTERVAL_MODE

- `global` - после каждого `PROFILE_LEARNING_GLOBAL_MESSAGE_INTERVAL` нового сообщения в чате бот анализирует профили участников с новыми данными.
- `per_user` - после `PROFILE_LEARNING_PER_USER_MESSAGE_INTERVAL` новых сообщений конкретного участника анализируется только его профиль.
- `hybrid` - используются оба режима.

Перед первым GPT-анализом профиль должен набрать минимум `PROFILE_MIN_MESSAGES_BEFORE_ANALYSIS` сообщений. Повторный анализ ограничен `PROFILE_ANALYSIS_COOLDOWN_SECONDS`.

## Тесты

```powershell
pytest
```
