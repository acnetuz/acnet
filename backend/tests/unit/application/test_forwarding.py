from __future__ import annotations

import dataclasses
from datetime import UTC, datetime, timedelta

import pytest

from acnet.application.domains import AddCustomDomain, CheckCustomDomain, DecideCustomDomain
from acnet.application.forwarding import ForwardInbound, ManageForwarding
from acnet.domain.errors import DomainError
from acnet.domain.forwarding import ForwardingStatus
from tests.unit.application.conftest import ADMIN_ID, World
from tests.unit.application.test_rules import _custom_active, _verify, _approved_institution


class Clock:
    def __init__(self) -> None:
        self.value = datetime(2026, 1, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.value

    def pass_(self, **delta: float) -> None:
        self.value += timedelta(**delta)


def translate(locale: str, key: str, /, **params: object) -> str:
    return str(params["code"]) if key == "forwarding.code_body" else key


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
async def ready(world: World, clock: Clock) -> World:
    world.deps = dataclasses.replace(world.deps, translate=translate, now=clock)
    await _approved_institution(world)
    await _custom_active(world, 1, "info")
    return world


@pytest.fixture
def manage(ready: World) -> ManageForwarding:
    return ManageForwarding(ready.deps)


async def _fails(call, code: str) -> None:
    with pytest.raises(DomainError) as exc:
        await call
    assert exc.value.code == code


def _wrong(code: str) -> str:
    return "000000" if code != "000000" else "111111"


async def test_code_confirms_the_address(ready: World, manage: ManageForwarding):
    pending = await manage.set(1, "me@Example.com")
    assert pending.status is ForwardingStatus.PENDING and pending.email == "me@example.com"
    mail = ready.mail.sent[-1]
    assert mail.sender == "no-reply@acnet.uz" and mail.to == ["me@example.com"]
    assert mail.body not in repr(ready.store.forwarding.items)

    await _fails(manage.verify(1, _wrong(mail.body)), "invalid_code")
    assert (await manage.verify(1, mail.body)).status is ForwardingStatus.VERIFIED
    sent = len(ready.mail.sent)
    assert (await manage.set(1, "me@example.com")).is_verified  # same address: no new code
    assert len(ready.mail.sent) == sent


async def test_five_wrong_attempts_invalidate_the_code(ready: World, manage: ManageForwarding):
    await manage.set(1, "me@example.com")
    code = ready.mail.sent[-1].body
    for _ in range(5):
        await _fails(manage.verify(1, _wrong(code)), "invalid_code")
    await _fails(manage.verify(1, code), "code_expired")


async def test_code_expires(ready: World, manage: ManageForwarding, clock: Clock):
    await manage.set(1, "me@example.com")
    clock.pass_(minutes=30)
    await _fails(manage.verify(1, ready.mail.sent[-1].body), "code_expired")


async def test_cooldown_and_daily_limit_survive_removal(manage: ManageForwarding, clock: Clock):
    await manage.set(1, "me0@example.com")
    await _fails(manage.resend(1), "rate_limited")
    for i in range(1, 5):
        await manage.remove(1)
        clock.pass_(seconds=60)
        await manage.set(1, f"me{i}@example.com")
    await manage.remove(1)
    clock.pass_(minutes=5)
    await _fails(manage.set(1, "me9@example.com"), "rate_limited")
    clock.pass_(hours=24)
    assert await manage.set(1, "me9@example.com")


async def test_target_limit_covers_variants_of_one_inbox(manage: ManageForwarding, clock: Clock):
    for email in ("vic.tim@gmail.com", "victim+1@gmail.com", "victim@gmail.com"):
        await manage.set(1, email)
        clock.pass_(minutes=2)
    await _fails(manage.set(1, "v.ictim+9@gmail.com"), "rate_limited")


async def test_rejected_addresses(ready: World, manage: ManageForwarding):
    record = await AddCustomDomain(ready.deps)(1, domain="own.example.org", scope="personal")
    await CheckCustomDomain(ready.deps)(1, record.id)
    await DecideCustomDomain(ready.deps)(ADMIN_ID, record.id, approve=True)
    await _fails(manage.set(1, "nope"), "invalid_email")
    for email in ("a@acnet.uz", "a@school7.ACNET.uz", "a@own.example.org"):
        await _fails(manage.set(1, email), "own_domain")
    assert ready.mail.sent == []


async def test_mailbox_is_required(world: World):
    await _verify(world, 1)
    await _fails(ManageForwarding(world.deps).set(1, "me@example.com"), "mailbox_required")


async def test_failed_code_mail_keeps_the_verified_address(ready: World, manage: ManageForwarding, clock: Clock):
    await manage.set(1, "me@example.com")
    await manage.verify(1, ready.mail.sent[-1].body)
    clock.pass_(minutes=2)
    ready.mail.fail = True
    await _fails(manage.set(1, "new@example.com"), "mail_failed")
    assert (await manage.get(1)).email == "me@example.com"


async def test_inbound_copy_is_marked_and_answers_go_to_the_sender(ready: World, manage: ManageForwarding):
    forward = ForwardInbound(ready.deps)
    letter = {"sender": "dean@uni.test", "subject": "Hi", "text": "Body", "attachments": [("a.pdf", b"%PDF")], "raw": b"signed"}
    await manage.set(1, "me@example.com")
    assert await forward(1, **letter) is False  # not confirmed yet
    await manage.verify(1, ready.mail.sent[-1].body)

    assert await forward(1, **letter) is True
    mail = ready.mail.sent[-1]
    assert (mail.sender, mail.sender_name) == ("no-reply@acnet.uz", "dean@uni.test via acnet")
    assert mail.to == ["me@example.com"] and mail.reply_to == "dean@uni.test"
    assert ("X-Acnet-Forwarded", "1") in mail.headers
    assert mail.attachments == [("a.pdf", b"%PDF")]
    assert mail.body == "Body"

    await forward(1, **{**letter, "raw": b"forged"})
    assert ready.mail.sent[-1].body == "forwarding.unverified_sender\n\nBody"


async def test_dropped_forwards_are_reported_once_an_hour(ready: World, manage: ManageForwarding):
    forward = ForwardInbound(ready.deps)
    await forward.report_drop(1, sender="a@b.uz", subject="s")  # nothing configured, nothing to say
    await manage.set(1, "me@example.com")
    await manage.verify(1, ready.mail.sent[-1].body)
    for _ in range(3):
        await forward.report_drop(1, sender="a@b.uz", subject="s")
    assert [text for _, text, _ in ready.notifier.sent].count("forwarding.dropped") == 1
