from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    bot_token: str
    db_path: Path


def load_settings() -> Settings:
    load_dotenv()
    token = os.getenv("BOT_TOKEN", "").strip().strip('"').strip("'")
    if not token or token == "YOUR_BOT_TOKEN":
        raise RuntimeError("BOT_TOKEN is not set. Add it to .env (see .env.example).")
    base = Path(__file__).resolve().parent.parent
    db_path = Path(os.getenv("DB_PATH", str(base / "secret_santa.db")))
    return Settings(bot_token=token, db_path=db_path)
