from __future__ import annotations

import aiosqlite
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS groups (
    chat_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    budget TEXT NOT NULL DEFAULT '',
    start_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    organizer_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS participants (
    group_id INTEGER NOT NULL REFERENCES groups(chat_id) ON DELETE CASCADE,
    tg_user_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    username TEXT,
    wish TEXT NOT NULL DEFAULT '',
    wish_pending INTEGER,
    wish_pending_at TEXT,
    joined_at TEXT NOT NULL,
    PRIMARY KEY (group_id, tg_user_id)
);
CREATE TABLE IF NOT EXISTS blocked_pairs (
    group_id INTEGER NOT NULL REFERENCES groups(chat_id) ON DELETE CASCADE,
    user_a INTEGER NOT NULL,
    user_b INTEGER NOT NULL,
    PRIMARY KEY (group_id, user_a, user_b)
);
CREATE TABLE IF NOT EXISTS assignments (
    group_id INTEGER NOT NULL REFERENCES groups(chat_id) ON DELETE CASCADE,
    santa_id INTEGER NOT NULL,
    recipient_id INTEGER NOT NULL,
    PRIMARY KEY (group_id, santa_id)
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_id INTEGER NOT NULL,
    from_uid INTEGER NOT NULL,
    to_uid INTEGER NOT NULL,
    body TEXT NOT NULL,
    ts TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def now_precise_iso() -> str:
    # Microsecond precision: a join and a picker choice can land in the same second.
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class Database:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA foreign_keys = ON")
        await self._conn.executescript(SCHEMA)
        cur = await self._conn.execute("PRAGMA table_info(participants)")
        cols = {r[1] for r in await cur.fetchall()}
        if "wish_pending_at" not in cols:
            await self._conn.execute("ALTER TABLE participants ADD COLUMN wish_pending_at TEXT")
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def conn(self) -> aiosqlite.Connection:
        assert self._conn is not None, "Database is not connected"
        return self._conn

    # --- groups ---

    async def create_group(self, chat_id: int, name: str, budget: str, start_date: str, organizer_id: int) -> None:
        await self.conn.execute(
            "INSERT INTO groups (chat_id, name, budget, start_date, status, organizer_id) "
            "VALUES (?, ?, ?, ?, 'active', ?)",
            (chat_id, name, budget, start_date, organizer_id),
        )
        await self.conn.commit()

    async def get_group(self, chat_id: int) -> aiosqlite.Row | None:
        cur = await self.conn.execute("SELECT * FROM groups WHERE chat_id = ?", (chat_id,))
        return await cur.fetchone()

    async def update_group_date(self, chat_id: int, start_date: str) -> None:
        await self.conn.execute("UPDATE groups SET start_date = ? WHERE chat_id = ?", (start_date, chat_id))
        await self.conn.commit()

    async def set_group_status(self, chat_id: int, status: str) -> None:
        await self.conn.execute("UPDATE groups SET status = ? WHERE chat_id = ?", (status, chat_id))
        await self.conn.commit()

    async def drop_group(self, chat_id: int) -> None:
        """Delete the group and everything attached to it (ON DELETE CASCADE)."""
        await self.conn.execute("DELETE FROM groups WHERE chat_id = ?", (chat_id,))
        await self.conn.commit()

    async def get_due_groups(self) -> list[aiosqlite.Row]:
        cur = await self.conn.execute(
            "SELECT * FROM groups WHERE status = 'active' AND start_date <= date('now')"
        )
        return await cur.fetchall()

    # --- participants ---

    async def add_participant(self, group_id: int, tg_user_id: int, name: str, username: str | None, wish_pending: int | None = None) -> None:
        await self.conn.execute(
            "INSERT OR IGNORE INTO participants "
            "(group_id, tg_user_id, name, username, wish, wish_pending, wish_pending_at, joined_at) "
            "VALUES (?, ?, ?, ?, '', ?, ?, ?)",
            (group_id, tg_user_id, name, username, wish_pending,
             now_precise_iso() if wish_pending is not None else None, now_iso()),
        )
        await self.conn.commit()

    async def remove_participant(self, group_id: int, tg_user_id: int) -> None:
        await self.conn.execute(
            "DELETE FROM participants WHERE group_id = ? AND tg_user_id = ?", (group_id, tg_user_id)
        )
        await self.conn.commit()

    async def get_participant(self, group_id: int, tg_user_id: int) -> aiosqlite.Row | None:
        cur = await self.conn.execute(
            "SELECT * FROM participants WHERE group_id = ? AND tg_user_id = ?", (group_id, tg_user_id)
        )
        return await cur.fetchone()

    async def get_participants(self, group_id: int) -> list[aiosqlite.Row]:
        cur = await self.conn.execute(
            "SELECT * FROM participants WHERE group_id = ? ORDER BY joined_at", (group_id,)
        )
        return await cur.fetchall()

    async def get_user_games_full(self, tg_user_id: int) -> list[aiosqlite.Row]:
        """User's games with group details and their wish (for /mygames)."""
        cur = await self.conn.execute(
            "SELECT g.chat_id, g.name, g.status, g.budget, g.start_date, g.organizer_id, p.wish "
            "FROM participants p JOIN groups g ON g.chat_id = p.group_id "
            "WHERE p.tg_user_id = ? ORDER BY p.joined_at",
            (tg_user_id,),
        )
        return await cur.fetchall()

    async def set_wish(self, group_id: int, tg_user_id: int, wish: str) -> None:
        await self.conn.execute(
            "UPDATE participants SET wish = ?, wish_pending = NULL, wish_pending_at = NULL "
            "WHERE group_id = ? AND tg_user_id = ?",
            (wish, group_id, tg_user_id),
        )
        await self.conn.commit()

    async def set_wish_pending(self, group_id: int, tg_user_id: int, value: int | None) -> None:
        await self.conn.execute(
            "UPDATE participants SET wish_pending = ?, wish_pending_at = ? "
            "WHERE group_id = ? AND tg_user_id = ?",
            (value, now_precise_iso() if value is not None else None, group_id, tg_user_id),
        )
        await self.conn.commit()

    async def get_pending_wishes(self, tg_user_id: int) -> list[aiosqlite.Row]:
        """All active groups the user still owes a wish for.

        Ordered by when the wish was last pended (join or explicit /wish
        picker choice), so an explicit picker choice comes first. Rows
        without a timestamp (pre-migration) fall back to the join order.
        Drawn groups are excluded: their wish can no longer be set.
        """
        cur = await self.conn.execute(
            "SELECT p.group_id, g.name AS group_name, g.budget "
            "FROM participants p JOIN groups g ON g.chat_id = p.group_id "
            "WHERE p.tg_user_id = ? AND p.wish_pending IS NOT NULL AND g.status != 'drawn' "
            "ORDER BY p.wish_pending_at DESC, p.joined_at DESC",
            (tg_user_id,),
        )
        return await cur.fetchall()

    async def find_participant_by_username(self, group_id: int, username: str) -> aiosqlite.Row | None:
        cur = await self.conn.execute(
            "SELECT * FROM participants WHERE group_id = ? AND username IS NOT NULL AND LOWER(username) = LOWER(?)",
            (group_id, username),
        )
        return await cur.fetchone()

    async def find_participant_by_name(self, group_id: int, name: str) -> aiosqlite.Row | None:
        cur = await self.conn.execute(
            "SELECT * FROM participants WHERE group_id = ? AND LOWER(name) = LOWER(?)", (group_id, name)
        )
        return await cur.fetchone()

    # --- blocked pairs ---

    async def block_pair(self, group_id: int, a: int, b: int) -> bool:
        if a > b:
            a, b = b, a
        cur = await self.conn.execute(
            "SELECT 1 FROM blocked_pairs WHERE group_id = ? AND user_a = ? AND user_b = ?",
            (group_id, a, b),
        )
        if await cur.fetchone() is not None:
            return False
        await self.conn.execute(
            "INSERT INTO blocked_pairs (group_id, user_a, user_b) VALUES (?, ?, ?)", (group_id, a, b)
        )
        await self.conn.commit()
        return True

    async def unblock_pair(self, group_id: int, a: int, b: int) -> None:
        if a > b:
            a, b = b, a
        await self.conn.execute(
            "DELETE FROM blocked_pairs WHERE group_id = ? AND user_a = ? AND user_b = ?", (group_id, a, b)
        )
        await self.conn.commit()

    async def has_blocked_pair(self, group_id: int, a: int, b: int) -> bool:
        if a > b:
            a, b = b, a
        cur = await self.conn.execute(
            "SELECT 1 FROM blocked_pairs WHERE group_id = ? AND user_a = ? AND user_b = ?",
            (group_id, a, b),
        )
        return await cur.fetchone() is not None

    async def get_blocked_pairs(self, group_id: int) -> list[aiosqlite.Row]:
        cur = await self.conn.execute("SELECT user_a, user_b FROM blocked_pairs WHERE group_id = ?", (group_id,))
        return await cur.fetchall()

    # --- assignments ---

    async def set_assignments(self, group_id: int, pairs: list[tuple[int, int]]) -> None:
        await self.conn.execute("DELETE FROM assignments WHERE group_id = ?", (group_id,))
        await self.conn.executemany(
            "INSERT INTO assignments (group_id, santa_id, recipient_id) VALUES (?, ?, ?)",
            [(group_id, s, r) for s, r in pairs],
        )
        await self.conn.commit()

    async def get_assignment(self, group_id: int, user_id: int) -> aiosqlite.Row | None:
        """Assignment where the user is the Santa."""
        cur = await self.conn.execute(
            "SELECT * FROM assignments WHERE group_id = ? AND santa_id = ?", (group_id, user_id)
        )
        return await cur.fetchone()

    async def get_assignment_as_recipient(self, group_id: int, user_id: int) -> aiosqlite.Row | None:
        """The Santa of the user."""
        cur = await self.conn.execute(
            "SELECT * FROM assignments WHERE group_id = ? AND recipient_id = ?", (group_id, user_id)
        )
        return await cur.fetchone()

    # --- messages ---

    async def add_message(self, group_id: int, from_uid: int, to_uid: int, body: str) -> None:
        await self.conn.execute(
            "INSERT INTO messages (group_id, from_uid, to_uid, body, ts) VALUES (?, ?, ?, ?, ?)",
            (group_id, from_uid, to_uid, body, now_iso()),
        )
        await self.conn.commit()
