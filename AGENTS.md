# AGENTS.md

Secret Santa Telegram bot. Python + aiogram ^3.13, poetry, SQLite (aiosqlite).
License: MIT (`LICENSE`).

## Run / test
- `poetry install`
- `poetry run python -m bot.main` (needs BOT_TOKEN in .env)
- `poetry run pytest`
- Docker: `docker build -t secret-santa .` then `docker run --rm -it --env-file .env -v $(pwd)/data:/data secret-santa`

## Layout
- `bot/main.py` — entrypoint, polling, scheduler
- `bot/draw.py` — cycle algorithm (pure, unit-tested). Keep it dependency-free.
- `bot/service.py` — `run_draw` (shared by /draw and scheduler)
- `bot/db.py` — all SQLite in `Database`; one method per query
- `bot/commands.py` — `setMyCommands` menu; single source of truth for the command list
- `bot/handlers/` — group / member / private / common / fallback routers
- `bot/locales/uk.json` — ALL user-facing strings. Never hardcode UI text in code.

## Conventions
- i18n: every user-visible string via `i18n.t("key")`. Add key to uk.json, not inline.
- aiogram: no `CallbackDataFactory`, no `ChatTypeFilter`. Callbacks are `action:group_id` strings (see `bot/callbacks.py`).
- New command = entry in `bot/commands.py` + i18n key + handler + row in README command table. Keep all four in sync.
- Draw must stay a single cycle (no bidirectional pairs). Changes to `draw.py` require tests.
- New locale = new `bot/locales/<code>.json` + switch in `i18n.py`.
- Python range is pinned `>=3.11,<3.16` (aiogram constraint). Don't widen.

## Gotchas
- `poetry lock` then `poetry install`. pydantic pinned `^2.14` (3.14 wheel fix).
- First bot run drops pending updates (`drop_pending_updates=True`).
- README.md is English; the bot UI stays Ukrainian (`bot/locales/uk.json`). Do not translate one into the other.
