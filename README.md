# Secret Santa — Telegram Bot

A bot for organizing a "Secret Santa" game in a Telegram group. The interface is in Ukrainian (the architecture is ready for other languages).

## Features

- The organizer creates a game in the group: budget and start date (`/new`).
- Participants join with the `/join` command and privately tell the bot what they would like to receive.
- The organizer can:
  - change the start date (`/date`);
  - forbid pairs of participants who must not be assigned to each other (`/block @a @b`, `/unblock`, `/pairs`);
  - run the draw manually before the start date (`/draw`).
- The draw starts automatically on the start date (or manually earlier).
- The draw builds **a single cycle** over all participants: each person gives a gift to the next one in the cycle. With 3+ participants this guarantees no bidirectional pairs (u1 ↔ u2).
- After the draw, each participant receives a private message with the recipient and their wish.
- Anonymous correspondence: Santa writes to their recipient, the recipient replies — no one finds out who their Santa is.

## Commands

In the group:

| Command | Who | Description |
| --- | --- | --- |
| `/new` | organizer | set up the game (budget, start date) |
| `/status` | everyone | game status |
| `/games` | everyone | participants and their wish status |
| `/join` | everyone | join the game |
| `/leave` | participant | leave the game (before the draw) |
| `/date YYYY-MM-DD` | organizer | change the start date |
| `/block @a @b` | organizer | forbid a pair (in both directions) |
| `/unblock @a @b` | organizer | unblock a pair |
| `/pairs` | everyone | list of forbidden pairs |
| `/draw` | organizer | manual draw (while the status is "awaiting start") |
| `/reset` | organizer | delete the game (asks for confirmation) |
| `/cancel` | everyone | cancel an in-progress action (`/new`, `/reset`) |

Privately:

| Command | Description |
| --- | --- |
| `/wish` | show and edit your wish |
| `/mygames` | your groups with role, status and wish |
| `/cancel` | cancel an in-progress input (wish, message draft) |
| `/help` | list of commands |

## Running

1. Create a bot via [@BotFather](https://t.me/BotFather) and get the token.
2. Turn **Group Privacy** off for the bot — otherwise in a group the bot only sees commands,
   @mentions and replies to its own messages, and will not receive regular messages
   (budget, start date) during `/new`.
   Path: @BotFather → `/mybots` → your bot → **Bot Settings** → **Group Privacy** → **Turn off**.
3. Put the token in `.env` (see `.env.example`):
   ```
   BOT_TOKEN="123456:ABC..."
   DB_PATH="./secret_santa.db"
   ```
4. Install dependencies (poetry) and run:
   ```bash
   poetry install
   poetry run python -m bot.main
   ```

### Docker

Build the image with the release tag and run:
```bash
docker build -t "secret-santa:$(git describe --tags --always --dirty)" .
docker run --rm -it --env-file .env -v $(pwd)/data:/data secret-santa
```

### Tests

```bash
poetry run pytest
```

## How It Works

- **Draw.** Everyone who joined and set a wish takes part (including the organizer). The algorithm generates a random cyclic permutation of the participants so that no forbidden pair ends up adjacent. If a cycle exists with the given blocks — the draw succeeds; if not (e.g. the blocks are too dense or there are fewer than 3 participants) — the bot reports that the draw is impossible.
- **Privacy.** A wish is visible only to its owner, the bot, and the person who drew it. Correspondence goes through the bot: the recipient sees "🎅 Your Santa wrote" without a name, and Santa sees "💌 Your recipient wrote".
- **Languages.** All UI strings live in `bot/locales/uk.json`. To add a language: a new `locales/<code>.json` file and a locale switch in `bot/i18n.py`.

## Structure

```
bot/
  main.py        # entrypoint: polling + auto draw
  config.py      # .env
  db.py          # SQLite (aiosqlite)
  draw.py        # cycle algorithm with blocks
  i18n.py        # locales
  service.py     # running the draw
  scheduler.py   # auto draw on the start date
  keyboards.py   # inline keyboards
  callbacks.py   # callback data
  handlers/      # group / participants / private chat
  locales/uk.json
```

## Limitations

- Fewer than 3 participants — the draw is impossible (with 2 a bidirectional pair would form).
- After the draw the roster and wishes are frozen (no leaving, no re-draw).
- If a participant leaves the game after the draw, their pair is blocked from correspondence.
