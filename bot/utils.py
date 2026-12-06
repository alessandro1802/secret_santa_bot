from __future__ import annotations

from datetime import date, datetime, timedelta


def parse_date(raw: str) -> date | None:
    """Parse user dates: YYYY-MM-DD, DD.MM, DD.MM.YYYY (also with dashes)."""
    s = " ".join(raw.strip().split())
    for text in (s, s.replace(".", "-")):
        for fmt in ("%Y-%m-%d", "%d-%m", "%d-%m-%Y", "%m-%d"):
            try:
                parsed = datetime.strptime(text, fmt).date()
            except ValueError:
                continue
            if fmt in ("%d-%m", "%m-%d") and parsed.year == 1900:
                today = date.today()
                parsed = parsed.replace(year=today.year)
                if parsed < today - timedelta(days=1):
                    parsed = parsed.replace(year=today.year + 1)
            return parsed
    return None
