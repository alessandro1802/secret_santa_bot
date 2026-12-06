from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
DEFAULT_LOCALE = "uk"


@lru_cache(maxsize=None)
def _load(locale: str) -> dict:
    path = LOCALES_DIR / f"{locale}.json"
    if not path.exists():
        path = LOCALES_DIR / f"{DEFAULT_LOCALE}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _escape(value) -> str:
    # Parameter values are user data (names, wishes): neutralize format braces.
    return str(value).replace("{", "{{").replace("}", "}}")


def t(key: str, **params) -> str:
    table = _load(DEFAULT_LOCALE)
    text = table.get(key)
    if text is None:
        raise KeyError(f"Missing i18n key: {key}")
    if not params:
        return text
    return text.format(**{k: _escape(v) for k, v in params.items()})
