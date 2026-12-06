import asyncio

import aiosqlite

from bot.db import Database

USER = 7
G1 = -100  # joined earlier
G2 = -200  # joined later

OLD_SCHEMA = """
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
    joined_at TEXT NOT NULL,
    PRIMARY KEY (group_id, tg_user_id)
);
"""


def test_picked_group_wins_over_newer_join(tmp_path):
    """Reported bug: /wish picker chose G1, but the wish was saved to G2
    (the group joined most recently)."""
    async def scenario():
        db = Database(tmp_path / "t.db")
        await db.connect()
        try:
            await db.create_group(G1, "TEST", "100", "2026-12-24", 1)
            await db.create_group(G2, "2TEST", "100", "2026-12-24", 1)

            # G1: joined, wish already set (pending cleared).
            await db.add_participant(G1, USER, "Alessandro", "ale", wish_pending=G1)
            await db.set_wish(G1, USER, "old wish")
            # G2: joined later, wish still owed.
            await db.add_participant(G2, USER, "Alessandro", "ale", wish_pending=G2)

            # /wish picker: user explicitly chooses G1 -> it must come first.
            await db.set_wish_pending(G1, USER, G1)
            pendings = await db.get_pending_wishes(USER)
            assert len(pendings) == 2 and pendings[0]["group_id"] == G1, pendings

            # Wish for G1 saved -> only G2 is still owed.
            await db.set_wish(G1, USER, "new wish")
            pendings = await db.get_pending_wishes(USER)
            assert len(pendings) == 1 and pendings[0]["group_id"] == G2, pendings

            # No wishes left owed.
            await db.set_wish(G2, USER, "wish two")
            assert await db.get_pending_wishes(USER) == []
        finally:
            await db.close()

    asyncio.run(scenario())


def test_join_without_picker_resolves_to_newest_join(tmp_path):
    """No explicit choice: the group joined most recently comes first."""
    async def scenario():
        db = Database(tmp_path / "t.db")
        await db.connect()
        try:
            await db.create_group(G1, "TEST", "100", "2026-12-24", 1)
            await db.create_group(G2, "2TEST", "100", "2026-12-24", 1)
            await db.add_participant(G1, USER, "Alessandro", "ale")
            await db.add_participant(G2, USER, "Alessandro", "ale", wish_pending=G2)

            pendings = await db.get_pending_wishes(USER)
            assert len(pendings) == 1 and pendings[0]["group_id"] == G2, pendings
        finally:
            await db.close()

    asyncio.run(scenario())


def test_legacy_db_migration_and_fallback(tmp_path):
    """Pre-migration DB: column added on connect; NULL timestamps fall back
    to join order, and an explicit picker choice on a legacy row wins."""
    path = tmp_path / "legacy.db"

    async def make_legacy():
        conn = await aiosqlite.connect(path)
        try:
            await conn.executescript(OLD_SCHEMA)
            await conn.execute(
                "INSERT INTO groups (chat_id, name, budget, start_date, status, organizer_id) "
                "VALUES (?, 'TEST', '100', '2026-12-24', 'active', 1), "
                "(?, '2TEST', '100', '2026-12-24', 'active', 1)",
                (G1, G2),
            )
            await conn.execute(
                "INSERT INTO participants (group_id, tg_user_id, name, wish, wish_pending, joined_at) "
                "VALUES (?, ?, 'Alessandro', 'old wish', ?, '2026-12-01T00:00:00'), "
                "(?, ?, 'Alessandro', '', ?, '2026-12-02T00:00:00')",
                (G1, USER, G1, G2, USER, G2),
            )
            await conn.commit()
        finally:
            await conn.close()

    asyncio.run(make_legacy())

    async def scenario():
        db = Database(path)
        await db.connect()
        try:
            # Migration ran: new column exists, old values preserved.
            cur = await db.conn.execute("PRAGMA table_info(participants)")
            cols = {r[1] for r in await cur.fetchall()}
            assert "wish_pending_at" in cols
            assert await db.get_participant(G1, USER) is not None

            # Legacy fallback: newest join comes first while both rows have NULL timestamp.
            pendings = await db.get_pending_wishes(USER)
            assert len(pendings) == 2 and pendings[0]["group_id"] == G2, pendings

            # Explicit picker choice on G1 (legacy row) must now come first.
            await db.set_wish_pending(G1, USER, G1)
            pendings = await db.get_pending_wishes(USER)
            assert len(pendings) == 2 and pendings[0]["group_id"] == G1, pendings
        finally:
            await db.close()

    asyncio.run(scenario())
