"""Admin commands and buttons through the real dispatcher, container and use cases."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram import Bot
from aiogram.types import Update

from acnet.domain.admin import AdminRecipient
from acnet.domain.institution import Institution, InstitutionStatus
from acnet.domain.mailbox import Mailbox, MailboxKind, MailboxStatus
from acnet.interfaces.bot import build_dispatcher
from tests.bot.test_notifier import RecordingSession
from tests.http.conftest import ADMIN_ID, Harness

RECIPIENT = 777
NOW = datetime(2026, 1, 1, tzinfo=UTC)


class Chat:
    def __init__(self) -> None:
        self.h = Harness()
        self.store = self.h.container.store
        self.session = RecordingSession()
        self.bot = Bot("123:TEST", session=self.session)
        self.dispatcher = build_dispatcher(self.h.container)

    async def _feed(self, **payload) -> None:
        await self.dispatcher.feed_update(self.bot, Update.model_validate({"update_id": 1, **payload}))

    @staticmethod
    def _user(user_id: int) -> dict:
        return {"id": user_id, "is_bot": False, "first_name": "A"}

    async def text(self, user_id: int, text: str, chat_type: str = "private") -> None:
        message = {
            "message_id": 1,
            "date": 1,
            "chat": {"id": user_id, "type": chat_type},
            "from": self._user(user_id),
            "text": text,
        }
        if text.startswith("/"):
            message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text)}]
        await self._feed(message=message)

    async def tap(self, user_id: int, data: str) -> None:
        message = {"message_id": 9, "date": 1, "chat": {"id": user_id, "type": "private"}, "text": "request"}
        await self._feed(
            callback_query={"id": "1", "from": self._user(user_id), "chat_instance": "c", "data": data, "message": message}
        )

    def replies(self) -> list[str]:
        return [c.text for c in self.session.calls if getattr(c, "text", None)]


@pytest.fixture
async def chat() -> Chat:
    c = Chat()
    await c.store.institutions.save(Institution(id="i1", provider="emis", external_id="1", name="S", created_at=NOW))
    await c.store.mailboxes.save(
        Mailbox(id="m1", owner_id="u1", institution_id="i1", local_part="info", kind=MailboxKind.CUSTOM,
                status=MailboxStatus.PENDING_ADMIN, created_at=NOW)
    )
    return c


async def _add_recipient(chat: Chat) -> None:
    await chat.store.admin_recipients.save(AdminRecipient(telegram_id=RECIPIENT, label="", added_at=NOW))


async def test_recipient_decides_from_telegram_until_revoked(chat: Chat):
    await _add_recipient(chat)
    await chat.tap(RECIPIENT, "mbx:approve:m1")
    assert chat.store.mailboxes.items["m1"].status is MailboxStatus.PENDING_DOMAIN

    await chat.h.container.manage_recipients.remove(ADMIN_ID, RECIPIENT)
    await chat.tap(RECIPIENT, "inst:reject:i1")
    assert chat.store.institutions.items["i1"].status is InstitutionStatus.PENDING
    assert "admin.forbidden" in chat.replies()


async def test_recipient_sets_institution_domain(chat: Chat):
    await _add_recipient(chat)
    await chat.tap(RECIPIENT, "inst:setdomain:i1")
    await chat.text(RECIPIENT, "school7")
    assert chat.store.institutions.items["i1"].domain == "school7.acnet.uz"


async def test_recipient_removed_during_slug_prompt_cannot_finish(chat: Chat):
    await _add_recipient(chat)
    await chat.tap(RECIPIENT, "inst:setdomain:i1")
    await chat.store.admin_recipients.delete(RECIPIENT)
    await chat.text(RECIPIENT, "school7")
    assert chat.store.institutions.items["i1"].status is InstitutionStatus.PENDING


async def test_admin_link_is_for_owners_in_private_chat_only(chat: Chat):
    await _add_recipient(chat)
    await chat.text(RECIPIENT, "/admin")
    await chat.text(ADMIN_ID, "/admin", chat_type="group")
    assert chat.store.admin_tokens.items == {}
    await chat.tap(ADMIN_ID, "inst:setdomain:i1")  # an open slug prompt must not swallow the command
    await chat.text(ADMIN_ID, "/admin")
    assert len(chat.store.admin_tokens.items) == 1
    assert "admin.login_link" in chat.replies()
