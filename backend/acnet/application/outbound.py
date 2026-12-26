"""Use cases: outbound mail moderation (rule 6)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterable, AsyncIterator, Iterable

from acnet.application.context import (
    Deps,
    Notify,
    admin_chat_ids,
    display_name,
    new_id,
    require_admin,
    require_verified,
)
from acnet.application.ports import OutgoingFile, OutgoingMail, RelayedFile, UploadedFile
from acnet.domain.email import parse_email
from acnet.domain.errors import AlreadyDecided, Forbidden, InvalidState, NoAdminConfigured, NotFound, ValidationFailed
from acnet.domain.mailbox import MailboxStatus
from acnet.domain.outbound import OutboundFile, OutboundRequest, OutboundStatus
from acnet.domain.user import User

log = logging.getLogger(__name__)

MAX_SUBJECT_LEN = 500
INLINE_BODY_LEN = 2000  # longer letters are attached as a text document
EXCERPT_LEN = 1000


class SubmitOutbound:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(
        self,
        telegram_id: int,
        *,
        mailbox_id: str,
        to: str,
        subject: str,
        body: str,
        files: AsyncIterable[UploadedFile] | Iterable[UploadedFile] = (),
    ) -> OutboundRequest:
        user = await require_verified(self._d, telegram_id)
        mailbox = await self._d.mailboxes.get(mailbox_id)
        if mailbox is None:
            raise NotFound("mailbox not found")
        if mailbox.owner_id != user.id:
            raise Forbidden("not your mailbox")
        if mailbox.status is not MailboxStatus.ACTIVE or mailbox.address is None:
            raise InvalidState("mailbox is not active", code="mailbox_not_active")
        recipient = parse_email(to, code="invalid_recipient")
        if len(subject) > MAX_SUBJECT_LEN:
            raise ValidationFailed("subject too long", code="subject_too_long")

        if not self._d.admin_ids:
            raise NoAdminConfigured("no admin configured")

        outbound_id = new_id()
        # Files stream from the request into the first owner's chat; only Telegram file_ids are
        # kept and the other admins receive the same file_ids.
        relay_chat, *others = await admin_chat_ids(self._d)
        stored: list[OutboundFile] = []
        total = 0
        limits = self._d.limits
        try:
            async for upload in _each(files):
                if len(stored) >= limits.outbound_max_files:
                    raise ValidationFailed("too many files", code="too_many_files")
                relayed = await self._d.notifier.relay_file(relay_chat, upload)
                total += relayed.size
                if total > limits.outbound_max_bytes:
                    raise ValidationFailed("attachments too large", code="file_too_large")
                stored.append(OutboundFile(name=relayed.name, size=relayed.size, file_id=relayed.file_id))
                for other in others:
                    await self._copy_file(other, relayed)
        except Exception:
            await self._notify.admins(
                "admin.outbound_aborted", user=display_name(user), count=len(stored)
            )
            raise

        outbound = OutboundRequest(
            id=outbound_id,
            owner_id=user.id,
            mailbox_id=mailbox.id,
            mailbox_address=mailbox.address,
            to=recipient,
            subject=subject,
            body=body,
            created_at=self._d.now(),
            files=tuple(stored),
            sender_name=display_name(user),
        )
        await self._d.outbound.save(outbound)
        excerpt = body
        if len(body) > INLINE_BODY_LEN:
            excerpt = body[:EXCERPT_LEN] + "…"
            await self._attach_body(outbound, [relay_chat, *others])
        await self._notify.admins(
            "admin.outbound_request",
            buttons=[[("btn.approve", f"out:approve:{outbound.id}"), ("btn.deny", f"out:deny:{outbound.id}")]],
            sender_address=mailbox.address,
            sender_name=outbound.sender_name,
            to=recipient,
            subject=subject,
            files_count=len(stored),
            file_ids=", ".join(f.file_id for f in stored),
            body=excerpt,
        )
        return outbound

    async def _attach_body(self, outbound: OutboundRequest, chat_ids: list[int]) -> None:
        known = {u.telegram_id: u.locale for u in await self._d.users.list_by_telegram_ids(chat_ids)}
        for chat_id in chat_ids:
            caption = self._d.translate(
                known.get(chat_id, self._d.default_locale), "admin.outbound_body", to=outbound.to
            )
            try:
                await self._d.notifier.send_document_bytes(
                    chat_id, "letter.txt", outbound.body.encode("utf-8", "replace"), caption=caption
                )
            except Exception as exc:
                log.warning("sending a letter body to %s failed: %s", chat_id, type(exc).__name__)

    async def _copy_file(self, chat_id: int, file: RelayedFile) -> None:
        """One admin who blocked the bot must not stop the letter."""
        try:
            await self._d.notifier.send_document_by_id(chat_id, file.file_id, caption=file.name)
        except Exception as exc:
            log.warning("copying an outbound file to %s failed: %s", chat_id, type(exc).__name__)


async def _each(files: AsyncIterable[UploadedFile] | Iterable[UploadedFile]) -> AsyncIterator[UploadedFile]:
    if isinstance(files, AsyncIterable):
        async for upload in files:
            yield upload
    else:
        for upload in files:
            yield upload


class DecideOutbound:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, admin_telegram_id: int, outbound_id: str, approve: bool) -> OutboundRequest:
        await require_admin(self._d, admin_telegram_id)
        outbound = await self._d.outbound.get(outbound_id)
        if outbound is None:
            raise NotFound("outbound not found")
        owner = await self._d.users.get_by_id(outbound.owner_id)

        outbound = outbound.approve() if approve else outbound.deny()
        # Claimed before sending: a double tap, a webhook retry or the web and the bot at once send once.
        if not await self._d.outbound.replace_if(outbound, status=OutboundStatus.PENDING):
            raise AlreadyDecided("outbound already decided")
        if not approve:
            await self._notify_owner(owner, "user.outbound_denied", to=outbound.to, subject=outbound.subject)
            return outbound

        # Checked after the claim: a reassignment denies pending letters, but this one is no longer pending.
        mailbox = await self._d.mailboxes.get(outbound.mailbox_id)
        if mailbox is None or not mailbox.is_active or mailbox.owner_id != outbound.owner_id:
            await self._d.outbound.replace_if(outbound.withdraw(), status=OutboundStatus.APPROVED)
            await self._notify_owner(owner, "user.outbound_denied", to=outbound.to, subject=outbound.subject)
            raise InvalidState("the sender no longer owns this mailbox", code="mailbox_changed")

        try:
            await self._d.mail.send(await self._build_mail(outbound, owner))
        except Exception as exc:
            # Whatever went wrong (Telegram file link, MIME, SMTP), the claim must end in a final state.
            log.warning("outbound %s failed: %s", outbound.id, type(exc).__name__)
            outbound = outbound.mark_failed()
            key = "user.outbound_failed"
        else:
            outbound = outbound.mark_sent()
            key = "user.outbound_sent"
        await self._d.outbound.replace_if(outbound, status=OutboundStatus.APPROVED)
        await self._notify_owner(owner, key, to=outbound.to, subject=outbound.subject)
        return outbound

    async def _build_mail(self, outbound: OutboundRequest, owner: User | None) -> OutgoingMail:
        files = [
            OutgoingFile(name=f.name, url=await self._d.notifier.file_url(f.file_id), size=f.size)
            for f in outbound.files
        ]
        return OutgoingMail(
            sender=outbound.mailbox_address,
            sender_name=outbound.sender_name if outbound.sender_name is not None else display_name(owner),
            to=[outbound.to],
            subject=outbound.subject,
            body=outbound.body,
            files=files,
        )

    async def _notify_owner(self, owner: User | None, key: str, **params: object) -> None:
        if owner is not None:
            await self._notify.user(owner, owner.telegram_id, key, **params)
