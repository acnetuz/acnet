from __future__ import annotations

import pytest

from acnet.application.domains import AddCustomDomain, CheckCustomDomain, DecideCustomDomain
from acnet.application.institutions import RejectInstitution, SetInstitutionDomain
from acnet.application.mailboxes import (
    DecideMailbox,
    DecideTransfer,
    RequestMailbox,
    RespondTransfer,
    ResolveRecipient,
)
from acnet.application.outbound import DecideOutbound, SubmitOutbound
from acnet.application.ports import UploadedFile
from acnet.application.users import UpdateProfile, VerifyUser
from acnet.domain.errors import Conflict, Forbidden, NotFound, NotVerified, ValidationFailed
from acnet.domain.institution import InstitutionStatus
from acnet.domain.mailbox import MailboxStatus
from acnet.domain.names import Name
from acnet.domain.outbound import OutboundStatus
from acnet.domain.transfer import TransferStatus
from acnet.domain.custom_domain import CustomDomainStatus
from tests.unit.application.conftest import ADMIN_ID, ROOT, World
from acnet.application.ports import DnsCheck


async def _verify(world: World, tg: int, provider_identity=None) -> None:
    await VerifyUser(world.deps)(tg, provider="emis", login="l", password="p")


async def _approved_institution(world: World, slug: str = "school7") -> str:
    await _verify(world, 1)
    inst = next(iter(world.store.institutions.items.values()))
    await SetInstitutionDomain(world.deps)(ADMIN_ID, inst.id, slug)
    return inst.id


async def _custom_active(world: World, tg: int, local: str):
    mb = (await RequestMailbox(world.deps)(tg, kind="custom", local_part=local)).mailbox
    return await DecideMailbox(world.deps)(ADMIN_ID, mb.id, approve=True)


async def test_verify_creates_institution_and_notifies_admin(world: World):
    await _verify(world, 1)
    inst = next(iter(world.store.institutions.items.values()))
    user = await world.store.users.get_by_telegram_id(1)
    assert user.verified and user.institution_id == inst.id
    assert inst.status is InstitutionStatus.PENDING
    assert any(chat == ADMIN_ID and text == "admin.new_institution" for chat, text, _ in world.notifier.sent)


async def test_verify_unknown_provider_rejected(world: World):
    with pytest.raises(ValidationFailed):
        await VerifyUser(world.deps)(1, provider="nope", login="l", password="p")


async def test_set_domain_is_admin_only_and_unique(world: World):
    inst_id = await _approved_institution(world)
    other = await world.store.institutions.get(inst_id)
    assert other.domain == f"school7.{ROOT}"
    await _verify(world, 2)  # second user, different institution
    world.provider.identity = type(world.provider.identity)(
        provider="emis", external_user_id="ext-2", first_name="B", last_name="C",
        institution_external_id="school-8", institution_name="School 8",
    )
    await VerifyUser(world.deps)(3, provider="emis", login="l", password="p")
    second = [i for i in world.store.institutions.items.values() if i.id != inst_id][0]
    with pytest.raises(Forbidden):
        await SetInstitutionDomain(world.deps)(3, second.id, "school8")
    with pytest.raises(Conflict):
        await SetInstitutionDomain(world.deps)(ADMIN_ID, second.id, "school7")


async def test_set_domain_rejects_reserved_slug(world: World):
    await _verify(world, 1)
    inst = next(iter(world.store.institutions.items.values()))
    with pytest.raises(ValidationFailed):
        await SetInstitutionDomain(world.deps)(ADMIN_ID, inst.id, "admin")


async def test_reject_institution_notifies_users(world: World):
    await _verify(world, 1)
    inst = next(iter(world.store.institutions.items.values()))
    await RejectInstitution(world.deps)(ADMIN_ID, inst.id)
    await world.deps.notices.drain()
    assert world.store.institutions.items[inst.id].status is InstitutionStatus.REJECTED
    assert any(text == "user.institution_rejected" for _, text, _ in world.notifier.sent)


async def test_personal_mailbox_auto_approves_when_name_unchanged(world: World):
    await _approved_institution(world)
    result = await RequestMailbox(world.deps)(1, kind="personal")
    assert result.mailbox.status is MailboxStatus.ACTIVE
    assert result.mailbox.address.endswith(f"@school7.{ROOT}")


async def test_personal_mailbox_needs_admin_after_name_change(world: World):
    await _approved_institution(world)
    user = await world.store.users.get_by_telegram_id(1)
    await UpdateProfile(world.deps)(1, display_name=Name(first="Alisher", last="Karimov"))
    result = await RequestMailbox(world.deps)(1, kind="personal")
    assert result.mailbox.status is MailboxStatus.PENDING_ADMIN
    await DecideMailbox(world.deps)(ADMIN_ID, result.mailbox.id, approve=True)
    assert world.store.mailboxes.items[result.mailbox.id].status is MailboxStatus.ACTIVE


async def test_custom_mailbox_limit_enforced(world: World):
    await _approved_institution(world)
    for name in ("one", "two"):
        await RequestMailbox(world.deps)(1, kind="custom", local_part=name)
    with pytest.raises(Conflict):
        await RequestMailbox(world.deps)(1, kind="custom", local_part="three")


async def test_unverified_user_cannot_request_mailbox(world: World):
    with pytest.raises(NotVerified):
        await RequestMailbox(world.deps)(77, kind="custom", local_part="x")


async def test_transfer_completes_after_owner_and_admin_approve(world: World):
    await _approved_institution(world)
    owner_mb = await _custom_active(world, 1, "team")
    await VerifyUser(world.deps)(2, provider="emis", login="l", password="p")
    result = await RequestMailbox(world.deps)(2, kind="custom", local_part="team", message="hi")
    transfer = result.transfer
    assert transfer is not None and transfer.mailbox_id == owner_mb.id
    await RespondTransfer(world.deps)(1, transfer.id, accept=True)
    await DecideTransfer(world.deps)(ADMIN_ID, transfer.id, approve=True)
    assert world.store.transfers.items[transfer.id].status is TransferStatus.COMPLETED
    assert world.store.mailboxes.items[owner_mb.id].owner_id == (await world.store.users.get_by_telegram_id(2)).id


async def test_admin_denial_ends_transfer(world: World):
    await _approved_institution(world)
    await _custom_active(world, 1, "team")
    await VerifyUser(world.deps)(2, provider="emis", login="l", password="p")
    transfer = (await RequestMailbox(world.deps)(2, kind="custom", local_part="team")).transfer
    await RespondTransfer(world.deps)(1, transfer.id, accept=True)
    await DecideTransfer(world.deps)(ADMIN_ID, transfer.id, approve=False)
    assert world.store.transfers.items[transfer.id].status is TransferStatus.DENIED


async def test_resolve_recipient_only_for_active_mailbox_on_active_domain(world: World):
    await _approved_institution(world)
    mb = await _custom_active(world, 1, "info")
    found = await ResolveRecipient(world.deps)(f"INFO@school7.{ROOT}")
    assert found is not None and found.owner_telegram_id == 1
    assert await ResolveRecipient(world.deps)(f"info@other.{ROOT}") is None


async def _outbound_ready(world: World):
    await _approved_institution(world)
    mb = await _custom_active(world, 1, "info")
    return mb


async def _upload(name: str, size: int) -> UploadedFile:
    async def chunks():
        yield b""

    return UploadedFile(name=name, size=size, chunks=chunks())


async def test_outbound_sends_after_admin_approval(world: World):
    mb = await _outbound_ready(world)
    req = await SubmitOutbound(world.deps)(1, mailbox_id=mb.id, to="x@example.com", subject="s", body="b")
    assert req.status is OutboundStatus.PENDING
    done = await DecideOutbound(world.deps)(ADMIN_ID, req.id, approve=True)
    assert done.status is OutboundStatus.SENT
    assert world.mail.sent[0].to == ["x@example.com"]


async def test_outbound_failed_delivery_is_recorded(world: World):
    mb = await _outbound_ready(world)
    world.mail.fail = True
    req = await SubmitOutbound(world.deps)(1, mailbox_id=mb.id, to="x@example.com", subject="s", body="b")
    done = await DecideOutbound(world.deps)(ADMIN_ID, req.id, approve=True)
    assert done.status is OutboundStatus.FAILED


async def test_outbound_attachments_relayed_not_stored_as_bytes(world: World):
    mb = await _outbound_ready(world)
    f = await _upload("a.pdf", 10)
    req = await SubmitOutbound(world.deps)(1, mailbox_id=mb.id, to="x@example.com", subject="s", body="b", files=[f])
    assert req.files[0].file_id == "fid-a.pdf"
    assert world.notifier.relayed == [(ADMIN_ID, "a.pdf")]


async def test_outbound_rejects_too_many_files(world: World):
    mb = await _outbound_ready(world)
    files = [await _upload(f"{i}.txt", 1) for i in range(3)]
    with pytest.raises(ValidationFailed):
        await SubmitOutbound(world.deps)(1, mailbox_id=mb.id, to="x@example.com", subject="s", body="b", files=files)


async def test_outbound_rejects_bad_recipient(world: World):
    mb = await _outbound_ready(world)
    with pytest.raises(ValidationFailed):
        await SubmitOutbound(world.deps)(1, mailbox_id=mb.id, to="not an address", subject="s", body="b")


async def test_custom_domain_flow_dns_then_admin(world: World):
    await _verify(world, 1)
    rec = await AddCustomDomain(world.deps)(1, domain="mail.example.org", scope="personal")
    assert rec.status is CustomDomainStatus.PENDING_DNS
    world.dns.result = DnsCheck(mx_ok=True, txt_ok=True)
    checked = await CheckCustomDomain(world.deps)(1, rec.id)
    assert checked.status is CustomDomainStatus.PENDING_ADMIN
    active = await DecideCustomDomain(world.deps)(ADMIN_ID, rec.id, approve=True)
    assert active.status is CustomDomainStatus.ACTIVE


async def test_custom_domain_stays_pending_dns_when_records_missing(world: World):
    await _verify(world, 1)
    rec = await AddCustomDomain(world.deps)(1, domain="mail.example.org", scope="personal")
    world.dns.result = DnsCheck(mx_ok=False, txt_ok=True)
    checked = await CheckCustomDomain(world.deps)(1, rec.id)
    assert checked.status is CustomDomainStatus.PENDING_DNS


async def test_check_domain_of_other_user_forbidden(world: World):
    await _verify(world, 1)
    rec = await AddCustomDomain(world.deps)(1, domain="mail.example.org", scope="personal")
    await _verify(world, 2)
    with pytest.raises(Forbidden):
        await CheckCustomDomain(world.deps)(2, rec.id)


async def test_delete_missing_mailbox_is_not_found(world: World):
    from acnet.application.mailboxes import DeleteMailbox

    await _verify(world, 1)
    with pytest.raises(NotFound):
        await DeleteMailbox(world.deps)(1, "missing")
