"""SqliteStore: what was written is there after a restart; refused writes leave nothing behind."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from acnet.domain.admin import AdminGrant, AdminRecipient
from acnet.domain.errors import DuplicateRecord
from acnet.domain.forwarding import Forwarding, ForwardingSend, ForwardingStatus
from acnet.domain.mailbox import Mailbox, MailboxKind, MailboxStatus
from acnet.domain.names import Name
from acnet.domain.outbound import OutboundFile, OutboundRequest, OutboundStatus
from acnet.domain.user import User
from acnet.infrastructure.sqlite import SqliteStore

NOW = datetime.now(UTC)


def _mailbox(mid: str, local: str, owner: str = "u1") -> Mailbox:
    return Mailbox(
        id=mid, owner_id=owner, institution_id="i1", local_part=local, kind=MailboxKind.PERSONAL,
        status=MailboxStatus.ACTIVE, created_at=NOW, domain="school.acnet.uz",
    )


async def test_records_survive_a_restart(tmp_path):
    path = tmp_path / "nested" / "acnet.db"
    store = SqliteStore(path)
    user = User(id="u1", telegram_id=7, created_at=NOW, original_name=Name("Ali", "Valiyev"))
    letter = OutboundRequest(
        id="o1", owner_id="u1", mailbox_id="m1", mailbox_address="a@school.acnet.uz", to="b@example.com",
        subject="s", body="b", created_at=NOW, files=(OutboundFile(name="f", size=1, file_id="id"),),
    )
    await store.users.save(user)
    await store.outbound.save(letter)
    await store.mailboxes.save(_mailbox("m1", "ali.valiyev"))
    await store.mailboxes.save(_mailbox("m2", "gone"))
    await store.mailboxes.delete("m2")
    await store.mailboxes.change_owner("m1", from_owner="u1", to_owner="u2")
    await store.outbound.replace_if(replace(letter, status=OutboundStatus.SENT), status=OutboundStatus.PENDING)
    await store.forwarding.save(Forwarding(user_id="u1", email="me@example.com", code_hash="h"))
    await store.forwarding.confirm("u1", code_hash="h")
    await store.forwarding.record_send(ForwardingSend("s1", "u1", "me@example.com", NOW))
    await store.admin_recipients.save(AdminRecipient(telegram_id=99, label="x", added_at=NOW))
    store.close()

    store = SqliteStore(path)
    assert await store.users.get_by_telegram_id(7) == user
    assert await store.outbound.get("o1") == replace(letter, status=OutboundStatus.SENT)
    assert (await store.mailboxes.get("m1")).owner_id == "u2"
    assert await store.mailboxes.get("m2") is None
    assert (await store.forwarding.get("u1")).status is ForwardingStatus.VERIFIED
    assert len(await store.forwarding.sends_since(NOW - timedelta(hours=1), user_id="u1", target="")) == 1
    assert (await store.admin_recipients.get(99)).label == "x"


async def test_dot_variant_is_refused_after_a_restart(tmp_path):
    store = SqliteStore(tmp_path / "a.db")
    await store.mailboxes.save(_mailbox("m1", "ali.valiyev"))
    store.close()

    store = SqliteStore(tmp_path / "a.db")
    with pytest.raises(DuplicateRecord):
        await store.mailboxes.save(_mailbox("m2", "alivaliyev", owner="u2"))
    store.close()
    assert await SqliteStore(tmp_path / "a.db").mailboxes.get("m2") is None


async def test_expired_sessions_are_purged_and_used_tokens_stay_used(tmp_path):
    store = SqliteStore(tmp_path / "a.db")
    await store.admin_sessions.save(AdminGrant("old", 1, NOW - timedelta(seconds=1)))
    await store.admin_tokens.save(AdminGrant("once", 1, NOW + timedelta(minutes=5)))
    assert await store.admin_tokens.take("once") is not None
    store.close()

    store = SqliteStore(tmp_path / "a.db")
    assert await store.admin_sessions.get("old") is None
    assert await store.admin_tokens.take("once") is None
