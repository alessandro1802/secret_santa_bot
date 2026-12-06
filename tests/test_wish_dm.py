"""DM wish flow (bot.handlers.private): a plain text message is saved only
when exactly one group still owes a wish; with several pending groups the
user must pick one via the keyboard and nothing is saved."""
import asyncio
from types import SimpleNamespace

from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage

from bot.db import Database
from bot.handlers.private import cb_set_wish, dm_other, dm_text

USER = 7
G1 = -100
G2 = -200


class FakeMessage:
    def __init__(self, text):
        self.text = text
        self.from_user = SimpleNamespace(id=USER)
        self.chat = SimpleNamespace(type="private")
        self.answers = []

    async def answer(self, text=None, reply_markup=None):
        self.answers.append((text, reply_markup))


def _kb_callbacks(markup):
    return [btn.callback_data for row in markup.inline_keyboard for btn in row]


class FakeCallbackMessage:
    def __init__(self):
        self.edited = []

    async def edit_text(self, text):
        self.edited.append(text)


class FakeCallback:
    def __init__(self, data):
        self.data = data
        self.from_user = SimpleNamespace(id=USER)
        self.message = FakeCallbackMessage()
        self.answered = False

    async def answer(self, *args, **kwargs):
        self.answered = True


def _state():
    return FSMContext(MemoryStorage(), StorageKey(user_id=USER, bot_id=1, chat_id=USER))


async def _two_pending(db: Database) -> None:
    await db.create_group(G1, "TEST", "100", "2026-12-24", 1)
    await db.create_group(G2, "2TEST", "100", "2026-12-24", 1)
    await db.add_participant(G1, USER, "Alessandro", "ale", wish_pending=G1)
    await db.add_participant(G2, USER, "Alessandro", "ale", wish_pending=G2)


def test_multi_pending_text_gets_picker_and_saves_nothing(tmp_path):
    async def scenario():
        db = Database(tmp_path / "t.db")
        await db.connect()
        try:
            await _two_pending(db)

            msg = FakeMessage("моє бажання")
            await dm_text(msg, _state(), db)

            assert len(msg.answers) == 1
            text, markup = msg.answers[0]
            assert markup is not None
            assert sorted(_kb_callbacks(markup)) == ["setwish:-100", "setwish:-200"]

            # Nothing was saved and both wishes are still owed.
            assert (await db.get_participant(G1, USER))["wish"] == ""
            assert (await db.get_participant(G2, USER))["wish"] == ""
            assert len(await db.get_pending_wishes(USER)) == 2
        finally:
            await db.close()

    asyncio.run(scenario())


def test_multi_pending_non_text_gets_picker(tmp_path):
    async def scenario():
        db = Database(tmp_path / "t.db")
        await db.connect()
        try:
            await _two_pending(db)

            msg = FakeMessage(None)
            await dm_other(msg, _state(), db)

            assert len(msg.answers) == 1
            text, markup = msg.answers[0]
            assert markup is not None
            assert sorted(_kb_callbacks(markup)) == ["setwish:-100", "setwish:-200"]
            assert len(await db.get_pending_wishes(USER)) == 2
        finally:
            await db.close()

    asyncio.run(scenario())


def test_single_pending_text_is_saved(tmp_path):
    async def scenario():
        db = Database(tmp_path / "t.db")
        await db.connect()
        try:
            await db.create_group(G1, "TEST", "100", "2026-12-24", 1)
            await db.create_group(G2, "2TEST", "100", "2026-12-24", 1)
            await db.add_participant(G1, USER, "Alessandro", "ale", wish_pending=G1)
            await db.add_participant(G2, USER, "Alessandro", "ale", wish_pending=G2)
            # G2 wish already set -> only G1 is pending.
            await db.set_wish(G2, USER, "wish two")

            msg = FakeMessage("new wish one")
            await dm_text(msg, _state(), db)

            assert len(msg.answers) == 1
            text, markup = msg.answers[0]
            assert markup is None
            assert (await db.get_participant(G1, USER))["wish"] == "new wish one"
            assert await db.get_pending_wishes(USER) == []
        finally:
            await db.close()

    asyncio.run(scenario())


def test_explicit_picker_choice_beats_pending_list(tmp_path):
    """User picked G1 in the /wish keyboard while G2 is also pending:
    the next text saves to G1, not to a guessed group."""
    async def scenario():
        db = Database(tmp_path / "t.db")
        await db.connect()
        try:
            await _two_pending(db)

            state = _state()
            cb = FakeCallback(f"setwish:{G1}")
            await cb_set_wish(cb, db, state)
            assert cb.answered and cb.message.edited

            msg = FakeMessage("wish for one")
            await dm_text(msg, state, db)

            assert (await db.get_participant(G1, USER))["wish"] == "wish for one"
            # G2 untouched and still owed; state cleared.
            assert (await db.get_participant(G2, USER))["wish"] == ""
            assert len(await db.get_pending_wishes(USER)) == 1
            assert await state.get_state() is None
        finally:
            await db.close()

    asyncio.run(scenario())


def test_no_pending_text_gets_help(tmp_path):
    async def scenario():
        db = Database(tmp_path / "t.db")
        await db.connect()
        try:
            await db.create_group(G1, "TEST", "100", "2026-12-24", 1)
            await db.add_participant(G1, USER, "Alessandro", "ale")

            msg = FakeMessage("hello")
            await dm_text(msg, _state(), db)

            assert len(msg.answers) == 1
            text, markup = msg.answers[0]
            assert markup is None
            assert "/help" in text
        finally:
            await db.close()

    asyncio.run(scenario())
