"""Mongo repositories against a real server. Skipped unless MONGO_URL is set."""

from __future__ import annotations

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from pymongo import AsyncMongoClient

from acnet.domain.custom_domain import CustomDomain, CustomDomainStatus, DomainScope
from acnet.domain.errors import DuplicateRecord
from acnet.domain.forwarding import Forwarding, ForwardingStatus
from acnet.domain.mailbox import Mailbox, MailboxKind, MailboxStatus
from acnet.domain.outbound import OutboundRequest, OutboundStatus
from acnet.infrastructure.mongo.repos import MongoStore

MONGO_URL = os.environ.get("MONGO_URL")

pytestmark = pytest.mark.skipif(not MONGO_URL, reason="MONGO_URL not set")

NOW = datetime(2025, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
async def store() -> AsyncIterator[MongoStore]:
    client = AsyncMongoClient(MONGO_URL)
    name = f"acnet_test_{uuid.uuid4().hex[:12]}"
    try:
        db_store = MongoStore(client[name])
        await db_store.ensure_indexes()
        yield db_store
    finally:
        await client.drop_database(name)
        await client.close()


def _mailbox(mid: str, *, institution: str = "inst-1", domain: str | None = "school7.acnet.uz",
             status: MailboxStatus = MailboxStatus.ACTIVE, local: str = "info") -> Mailbox:
    return Mailbox(
        id=mid,
        owner_id=f"user-{mid}",
        institution_id=institution,
        local_part=local,
        kind=MailboxKind.CUSTOM,
        status=status,
        created_at=NOW,
        domain=domain,
    )


def _domain(did: str, domain: str, status: CustomDomainStatus = CustomDomainStatus.PENDING_DNS) -> CustomDomain:
    return CustomDomain(
        id=did,
        owner_id="user-1",
        domain=domain,
        scope=DomainScope.PERSONAL,
        token="tok",
        created_at=NOW,
        status=status,
        institution_id=None,
    )


async def test_mailbox_round_trip(store: MongoStore):
    await store.mailboxes.save(_mailbox("mb-1"))
    found = await store.mailboxes.find_by_address("info", "school7.acnet.uz")
    assert found is not None and found.id == "mb-1"


async def test_duplicate_active_address_is_rejected(store: MongoStore):
    await store.mailboxes.save(_mailbox("mb-1", institution="inst-1"))
    with pytest.raises(DuplicateRecord):
        await store.mailboxes.save(_mailbox("mb-2", institution="inst-2"))


async def test_duplicate_open_local_part_per_institution_is_rejected(store: MongoStore):
    await store.mailboxes.save(_mailbox("mb-1", domain=None, status=MailboxStatus.PENDING_DOMAIN))
    with pytest.raises(DuplicateRecord):
        await store.mailboxes.save(_mailbox("mb-2", domain=None, status=MailboxStatus.PENDING_ADMIN))


async def test_denied_mailbox_does_not_block_its_local_part(store: MongoStore):
    await store.mailboxes.save(_mailbox("mb-1", domain=None, status=MailboxStatus.DENIED))
    await store.mailboxes.save(_mailbox("mb-2", domain=None, status=MailboxStatus.PENDING_ADMIN))
    assert (await store.mailboxes.find_open("inst-1", "info")).id == "mb-2"


async def test_duplicate_open_custom_domain_is_rejected(store: MongoStore):
    await store.custom_domains.save(_domain("cd-1", "mail.example.org"))
    with pytest.raises(DuplicateRecord):
        await store.custom_domains.save(_domain("cd-2", "mail.example.org", CustomDomainStatus.PENDING_ADMIN))


async def test_rejected_custom_domain_can_be_requested_again(store: MongoStore):
    await store.custom_domains.save(_domain("cd-1", "mail.example.org", CustomDomainStatus.REJECTED))
    await store.custom_domains.save(_domain("cd-2", "mail.example.org"))
    found = await store.custom_domains.find_open_by_domain("mail.example.org")
    assert found is not None and found.id == "cd-2"


async def test_dot_and_plus_variants_resolve_and_collide(store: MongoStore):
    await store.mailboxes.save(_mailbox("mb-1", local="ali.karimov"))
    found = await store.mailboxes.find_by_address("a.likarimov+news", "school7.acnet.uz")
    assert found is not None and found.id == "mb-1"
    with pytest.raises(DuplicateRecord):
        await store.mailboxes.save(_mailbox("mb-2", local="alikarimov"))


async def test_startup_backfills_local_key_and_tolerates_old_duplicates(store: MongoStore, caplog):
    col = store.db["mailboxes"]
    await col.drop_index("mailboxes_open_local_key_unique")
    await store.mailboxes.save(_mailbox("mb-1", local="a.b"))
    await store.mailboxes.save(_mailbox("mb-2", local="ab"))
    await col.update_many({}, {"$unset": {"local_key": ""}})

    await store.ensure_indexes()

    assert "mailboxes_open_local_key_unique" in caplog.text
    # Each owner of the old duplicates still receives mail for the exact address.
    assert (await store.mailboxes.find_by_address("a.b", "school7.acnet.uz")).id == "mb-1"
    assert (await store.mailboxes.find_by_address("ab", "school7.acnet.uz")).id == "mb-2"
    assert (await store.mailboxes.find_by_address("ab+tag", "school7.acnet.uz")).id == "mb-2"


async def test_outbound_claim_is_won_once(store: MongoStore):
    request = OutboundRequest(
        id="o-1", owner_id="u", mailbox_id="m", mailbox_address="a@b.uz", to="x@y.uz", subject="s", body="b",
        created_at=NOW,
    )
    await store.outbound.save(request)
    wins = await asyncio.gather(
        *(store.outbound.replace_if(request.approve(), status=OutboundStatus.PENDING) for _ in range(5))
    )
    assert sorted(wins) == [False] * 4 + [True]


async def test_forwarding_attempts_are_bounded_and_code_confirms_once(store: MongoStore):
    pending = Forwarding(user_id="u", email="x@y.uz", code_hash="h", expires_at=NOW)
    await store.forwarding.save(pending)
    taken = [await store.forwarding.take_attempt("u", max_attempts=2) for _ in range(3)]
    assert [t.attempts if t else None for t in taken] == [1, 2, None]
    assert taken[0].expires_at == NOW  # timezone-aware
    assert (await store.forwarding.confirm("u", code_hash="h")).status is ForwardingStatus.VERIFIED
    assert await store.forwarding.confirm("u", code_hash="h") is None


async def test_mailbox_search_treats_regex_characters_literally(store: MongoStore):
    await store.mailboxes.save(_mailbox("mb-1", local="info"))
    assert (await store.mailboxes.search("in.o", limit=10))[1] == 0
    assert (await store.mailboxes.search("INFO@school7", limit=10))[1] == 1


async def test_change_owner_only_from_the_expected_owner(store: MongoStore):
    mailbox = _mailbox("mb-1")
    await store.mailboxes.save(mailbox)
    assert not await store.mailboxes.change_owner("mb-1", from_owner="someone", to_owner="new")
    assert await store.mailboxes.change_owner("mb-1", from_owner=mailbox.owner_id, to_owner="new")
    assert await store.mailboxes.get("mb-1") == replace(mailbox, owner_id="new")
