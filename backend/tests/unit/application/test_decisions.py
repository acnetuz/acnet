"""Races, best-effort notifications, aliases and reassignment."""

from __future__ import annotations

import asyncio
import dataclasses

import pytest

from acnet.application.context import Notify
from acnet.application.institutions import SetInstitutionDomain
from acnet.application.mailboxes import (
    DecideMailbox,
    DecideTransfer,
    DeleteMailbox,
    ReassignMailbox,
    RequestMailbox,
    ResolveRecipient,
    RespondTransfer,
)
from acnet.application.outbound import DecideOutbound, SubmitOutbound
from acnet.application.users import UpdateProfile, VerifyUser
from acnet.domain.admin import AdminRecipient
from acnet.domain.errors import AlreadyDecided, Conflict, DomainError, Forbidden, ValidationFailed
from acnet.domain.names import Name
from acnet.domain.outbound import OutboundStatus
from acnet.domain.transfer import TransferStatus
from tests.unit.application.conftest import ADMIN_ID, ROOT, World
from tests.unit.application.test_rules import _approved_institution, _custom_active, _upload, _verify

RECIPIENT = 777


async def _add_recipient(world: World) -> None:
    await world.store.admin_recipients.save(
        AdminRecipient(telegram_id=RECIPIENT, label="", added_at=world.deps.now())
    )


async def _slow_sender(world: World):
    send = world.mail.send

    async def slow(mail):
        await asyncio.sleep(0)
        await send(mail)

    world.mail.send = slow


async def _outbound(world: World, files=()):
    mb = await _custom_active(world, 1, "info")
    return await SubmitOutbound(world.deps)(1, mailbox_id=mb.id, to="x@example.com", subject="s", body="b", files=files)


async def test_simultaneous_approvals_send_once(world: World):
    await _approved_institution(world)
    request = await _outbound(world)
    await _slow_sender(world)
    decide = DecideOutbound(world.deps)
    results = await asyncio.gather(
        *(decide(ADMIN_ID, request.id, approve=True) for _ in range(3)), return_exceptions=True
    )
    assert len(world.mail.sent) == 1
    assert sorted(type(r).__name__ for r in results) == ["AlreadyDecided", "AlreadyDecided", "OutboundRequest"]


async def test_unexpected_send_error_ends_as_failed(world: World):
    await _approved_institution(world)
    request = await _outbound(world, [await _upload("a.pdf", 1)])

    async def broken(file_id):
        raise RuntimeError("file is too big")

    world.notifier.file_url = broken
    done = await DecideOutbound(world.deps)(ADMIN_ID, request.id, approve=True)
    assert done.status is OutboundStatus.FAILED
    assert (await world.store.outbound.get(request.id)).status is OutboundStatus.FAILED


async def test_blocked_bot_is_logged_and_does_not_abort(world: World, caplog):
    world.notifier.blocked = {1, ADMIN_ID}
    await _approved_institution(world)
    mb = await _custom_active(world, 1, "info")
    assert mb.is_active
    assert "RuntimeError" in caplog.text


async def test_recipients_are_notified_get_files_and_can_decide(world: World):
    await _approved_institution(world)
    await _add_recipient(world)
    request = await _outbound(world, [await _upload("a.pdf", 1)])
    assert world.notifier.relayed == [(ADMIN_ID, "a.pdf")]
    assert [(chat, fid) for chat, fid, _ in world.notifier.by_id] == [(RECIPIENT, "fid-a.pdf")]
    assert (RECIPIENT, "admin.outbound_request") in [(chat, text) for chat, text, _ in world.notifier.sent]
    assert (await DecideOutbound(world.deps)(RECIPIENT, request.id, approve=False)).status is OutboundStatus.DENIED


async def test_removed_recipient_can_neither_decide_nor_hear(world: World):
    await _approved_institution(world)
    await _add_recipient(world)
    request = await _outbound(world)
    await world.store.admin_recipients.delete(RECIPIENT)
    with pytest.raises(Forbidden):
        await DecideOutbound(world.deps)(RECIPIENT, request.id, approve=True)
    before = len(world.notifier.sent)
    await Notify(world.deps).admins("admin.new_institution")
    assert [chat for chat, _, _ in world.notifier.sent[before:]] == [ADMIN_ID]


async def test_hemis_university_reaches_the_provider_and_is_validated(world: World):
    seen: list[dict] = []

    class Provider:
        async def verify(self, login, password, *, extra):
            seen.append(extra)
            return world.provider.identity

    world.deps = dataclasses.replace(world.deps, identity_providers={"hemis": Provider()})
    verify = VerifyUser(world.deps)
    await verify(1, provider="hemis", login="l", password="p", hemis_university="tuit")
    with pytest.raises(ValidationFailed) as exc:
        await verify(1, provider="hemis", login="l", password="p", hemis_university="evil.test/?")
    assert exc.value.code == "invalid_hemis_university"
    assert seen == [{"hemis_university": "tuit"}]


async def test_dot_and_plus_variants_reach_the_mailbox(world: World):
    await _approved_institution(world)
    await _custom_active(world, 1, "class.7a")
    for local in ("class7a", "c.lass7.a", "CLASS.7A+homework"):
        found = await ResolveRecipient(world.deps)(f"{local}@school7.{ROOT}")
        assert found is not None and found.owner_telegram_id == 1, local


async def test_dot_variant_of_a_taken_address_is_a_transfer(world: World):
    await _approved_institution(world)
    mb = await _custom_active(world, 1, "class.7a")
    with pytest.raises(Conflict) as exc:
        await RequestMailbox(world.deps)(1, kind="custom", local_part="class7a")
    assert exc.value.code == "already_yours"
    await _verify(world, 2)
    result = await RequestMailbox(world.deps)(2, kind="custom", local_part="c.lass7a")
    assert result.mailbox is None and result.transfer.mailbox_id == mb.id


async def _transfer(world: World, tg: int):
    await _verify(world, tg)
    return (await RequestMailbox(world.deps)(tg, kind="custom", local_part="team")).transfer


async def test_simultaneous_owner_and_admin_decisions_complete_once(world: World):
    await _approved_institution(world)
    mb = await _custom_active(world, 1, "team")
    transfer = await _transfer(world, 2)
    get = world.store.transfers.get
    barrier = asyncio.Barrier(2)
    reads = 0

    async def together(transfer_id):  # both deciders read the same state first
        nonlocal reads
        reads += 1
        found = await get(transfer_id)
        if reads <= 2:
            await barrier.wait()
        return found

    class Transfers(type(world.store.transfers)):
        pass

    repo = Transfers(items=world.store.transfers.items)
    object.__setattr__(repo, "get", together)
    deps = dataclasses.replace(world.deps, transfers=repo)
    await asyncio.gather(
        RespondTransfer(deps)(1, transfer.id, accept=True), DecideTransfer(deps)(ADMIN_ID, transfer.id, approve=True)
    )
    assert (await get(transfer.id)).status is TransferStatus.COMPLETED
    new_owner = await world.store.users.get_by_telegram_id(2)
    assert (await world.store.mailboxes.get(mb.id)).owner_id == new_owner.id
    assert [text for _, text, _ in world.notifier.sent].count("transfer.completed") == 1


async def test_reassign_moves_mailbox_denies_transfers_and_notifies(world: World):
    await _approved_institution(world)
    mb = await _custom_active(world, 1, "team")
    transfer = await _transfer(world, 2)
    await _verify(world, 3)

    moved = await ReassignMailbox(world.deps)(ADMIN_ID, mb.id, 3)

    assert moved.owner_id == (await world.store.users.get_by_telegram_id(3)).id
    assert (await world.store.transfers.get(transfer.id)).status is TransferStatus.DENIED
    messages = [(chat, text) for chat, text, _ in world.notifier.sent]
    assert (1, "user.mailbox_moved_away") in messages
    assert (3, "user.mailbox_assigned") in messages
    assert (2, "transfer.denied") in messages
    with pytest.raises(AlreadyDecided):
        await DecideTransfer(world.deps)(ADMIN_ID, transfer.id, approve=True)


async def test_reassign_rules(world: World):
    await _approved_institution(world)
    await _add_recipient(world)
    mb = await _custom_active(world, 1, "team")
    reassign = ReassignMailbox(world.deps)

    async def code(actor: int, target: int) -> str:
        with pytest.raises(DomainError) as exc:
            await reassign(actor, mb.id, target)
        return exc.value.code

    assert await code(ADMIN_ID, 99) == "user_not_found"
    assert await code(ADMIN_ID, 1) == "already_owner"
    assert await code(RECIPIENT, 1) == "forbidden"
    world.provider.identity = dataclasses.replace(world.provider.identity, institution_external_id="school-8")
    await _verify(world, 4)
    assert await code(ADMIN_ID, 4) == "other_institution"


async def test_reassigned_mailbox_can_still_be_decided(world: World):
    await _approved_institution(world)
    mb = (await RequestMailbox(world.deps)(1, kind="custom", local_part="team")).mailbox
    await _verify(world, 2)
    await ReassignMailbox(world.deps)(ADMIN_ID, mb.id, 2)
    decided = await DecideMailbox(world.deps)(ADMIN_ID, mb.id, approve=True)
    assert decided.is_active and decided.owner_id == (await world.store.users.get_by_telegram_id(2)).id


async def test_letter_goes_out_under_the_reviewed_name(world: World):
    await _approved_institution(world)
    request = await _outbound(world)
    await UpdateProfile(world.deps)(1, display_name=Name(first="Ministry", last="of Education"))
    await DecideOutbound(world.deps)(ADMIN_ID, request.id, approve=True)
    assert world.mail.sent[0].sender_name == "Ali Karimov"


@pytest.mark.parametrize("how", ["reassign", "delete", "transfer"])
async def test_pending_letters_are_denied_when_the_address_is_lost(world: World, how: str):
    await _approved_institution(world)
    request = await _outbound(world)
    await _verify(world, 2)
    if how == "reassign":
        await ReassignMailbox(world.deps)(ADMIN_ID, request.mailbox_id, 2)
    elif how == "delete":
        await DeleteMailbox(world.deps)(1, request.mailbox_id)
    else:
        transfer = (await RequestMailbox(world.deps)(2, kind="custom", local_part="info")).transfer
        await RespondTransfer(world.deps)(1, transfer.id, accept=True)
        await DecideTransfer(world.deps)(ADMIN_ID, transfer.id, approve=True)
    assert (await world.store.outbound.get(request.id)).status is OutboundStatus.DENIED
    assert (1, "user.outbound_denied") in [(chat, text) for chat, text, _ in world.notifier.sent]
    with pytest.raises(AlreadyDecided):
        await DecideOutbound(world.deps)(ADMIN_ID, request.id, approve=True)


async def test_approval_rechecks_the_owner(world: World):
    await _approved_institution(world)
    request = await _outbound(world)
    await _verify(world, 2)
    new_owner = await world.store.users.get_by_telegram_id(2)
    # Ownership changed without the pending letter being denied (the two writes can interleave).
    await world.store.mailboxes.change_owner(request.mailbox_id, from_owner=request.owner_id, to_owner=new_owner.id)
    with pytest.raises(DomainError) as exc:
        await DecideOutbound(world.deps)(ADMIN_ID, request.id, approve=True)
    assert exc.value.code == "mailbox_changed"
    assert world.mail.sent == []
    assert (await world.store.outbound.get(request.id)).status is OutboundStatus.DENIED


async def test_moderators_see_the_body_long_ones_as_a_document(world: World):
    await _approved_institution(world)
    mb = await _custom_active(world, 1, "info")
    shown: list[str] = []

    def recording(locale, key, /, **params):
        if key == "admin.outbound_request":
            shown.append(params["body"])
        return key

    submit = SubmitOutbound(dataclasses.replace(world.deps, translate=recording))
    await submit(1, mailbox_id=mb.id, to="x@example.com", subject="s", body="short text")
    assert shown == ["short text"] and world.notifier.documents == []
    long = "word " * 1000
    await submit(1, mailbox_id=mb.id, to="x@example.com", subject="s", body=long)
    assert shown[1].endswith("…") and long.startswith(shown[1][:-1])
    assert world.notifier.documents == [(ADMIN_ID, "letter.txt", long.encode())]


async def test_one_open_transfer_per_requester(world: World):
    await _approved_institution(world)
    await _custom_active(world, 1, "team")
    first = await _transfer(world, 2)
    with pytest.raises(Conflict) as exc:
        await RequestMailbox(world.deps)(2, kind="custom", local_part="te.am")
    assert exc.value.code == "transfer_pending"
    await RespondTransfer(world.deps)(1, first.id, accept=False)
    assert (await RequestMailbox(world.deps)(2, kind="custom", local_part="team")).transfer is not None


async def test_names_are_short_single_lines(world: World):
    await _verify(world, 1)
    update = UpdateProfile(world.deps)
    with pytest.raises(ValidationFailed) as exc:
        await update(1, display_name=Name(first="a" * 65, last="b"))
    assert exc.value.code == "invalid_name"
    user = await update(1, display_name=Name(first="Ali\nTo: x", last="K"))
    assert user.display_name.first == "Ali To: x"
    world.provider.identity = dataclasses.replace(world.provider.identity, first_name="x" * 2_000_000)
    await _verify(world, 5)
    assert len((await world.store.users.get_by_telegram_id(5)).original_name.first) == 64


@pytest.mark.parametrize("local", ["adm.in", "post.master", "ABUSE", "no-reply", "s.upport"])
async def test_role_addresses_cannot_be_requested(world: World, local: str):
    await _approved_institution(world)
    with pytest.raises(ValidationFailed) as exc:
        await RequestMailbox(world.deps)(1, kind="custom", local_part=local)
    assert exc.value.code == "reserved_local_part"


async def test_role_address_from_a_personal_name_is_refused_too(world: World):
    await _approved_institution(world)
    await UpdateProfile(world.deps)(1, display_name=Name(first="Web", last="Master"))
    with pytest.raises(ValidationFailed):
        await RequestMailbox(world.deps)(1, kind="personal")


async def test_institution_decision_does_not_wait_for_notices(world: World):
    await _verify(world, 1)
    [institution] = world.store.institutions.items.values()
    gate = asyncio.Event()
    send = world.notifier.send

    async def slow(chat_id, text, buttons=()):
        await gate.wait()
        await send(chat_id, text, buttons)

    world.notifier.send = slow
    decided = await asyncio.wait_for(SetInstitutionDomain(world.deps)(ADMIN_ID, institution.id, "school7"), 1)
    assert decided.is_active
    gate.set()
    await world.deps.notices.drain()
    assert (1, "user.institution_active") in [(chat, text) for chat, text, _ in world.notifier.sent]


async def test_admin_sees_which_host_vouched(world: World):
    seen: list[dict] = []

    def recording(locale, key, /, **params):
        seen.append({"key": key, **params})
        return key

    host = lambda provider, external_id: f"student.{external_id}.uz"  # noqa: E731
    deps = dataclasses.replace(world.deps, translate=recording, source_host=host)
    await VerifyUser(deps)(1, provider="emis", login="l", password="p")
    [notice] = [p for p in seen if p["key"] == "admin.new_institution"]
    assert notice["provider"] == "emis, student.school-7.uz"
