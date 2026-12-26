"""Relays inbound mail to the recipient's Telegram chat in their locale."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from functools import partial
from typing import TYPE_CHECKING

from acnet.application.ports import MailDeliveryError, NotifyRejected
from acnet.interfaces.smtp.handler import ParsedInbound

if TYPE_CHECKING:
    from acnet.container import Container

log = logging.getLogger(__name__)

TEXT_LIMIT = 4000
SUBJECT_LIMIT = 200
LISTED_NAMES = 10
FORWARD_TIMEOUT = 60.0

Deliver = Callable[[int, ParsedInbound], Awaitable[None]]


def _skipped_note(translate, locale: str, names: Sequence[str]) -> str:
    listed = ", ".join(names[:LISTED_NAMES]) + ("…" if len(names) > LISTED_NAMES else "")
    return translate(locale, "inbound.attachments_skipped", count=len(names), names=listed)


def format_inbound(translate, locale: str, mail: ParsedInbound) -> str:
    if not mail.text.strip():
        body = translate(locale, "inbound.empty_body")
    elif len(mail.text) > TEXT_LIMIT:
        body = mail.text[:TEXT_LIMIT] + "\n\n" + translate(locale, "inbound.truncated", limit=TEXT_LIMIT)
    else:
        body = mail.text
    if mail.skipped:
        body += "\n\n" + _skipped_note(translate, locale, mail.skipped)
    subject = mail.subject[:SUBJECT_LIMIT] or translate(locale, "inbound.no_subject")
    return translate(locale, "inbound.message", sender=mail.sender, to=mail.to, subject=subject, text=body)


async def _forward(container: Container, chat_id: int, mail: ParsedInbound) -> None:
    try:
        async with asyncio.timeout(FORWARD_TIMEOUT):
            await container.forward_inbound(
                chat_id,
                sender=mail.sender,
                subject=mail.subject,
                text=mail.text,
                attachments=mail.attachments,
                raw=mail.raw,
            )
    except Exception as exc:
        # Delivery errors name only hosts; other messages might quote the letter.
        detail = f": {exc}" if isinstance(exc, MailDeliveryError) else ""
        log.warning("forwarding failed: %s%s", type(exc).__name__, detail)
        await container.forward_inbound.report_drop(chat_id, sender=mail.sender, subject=mail.subject)


async def _queue_forward(container: Container, chat_id: int, mail: ParsedInbound) -> None:
    """Telegram has the letter by now, so nothing here may fail the SMTP transaction."""
    try:
        if mail.already_forwarded or not await container.forward_inbound.enabled_for(chat_id):
            return
        size = len(mail.raw) + sum(len(data) for _, data in mail.attachments)
        job = partial(_forward, container, chat_id, mail)
        if not container.background.submit("mail forwarding", job, key=str(chat_id), size=size):
            await container.forward_inbound.report_drop(chat_id, sender=mail.sender, subject=mail.subject)
    except Exception as exc:
        log.warning("queueing a forward failed: %s", type(exc).__name__)


def make_deliver(container: Container) -> Deliver:
    async def deliver(chat_id: int, mail: ParsedInbound) -> None:
        """Raises NotifyRejected when the chat can never receive the letter, anything else to retry."""
        t = container.translator
        user = await container.store.users.get_by_telegram_id(chat_id)
        locale = user.locale if user is not None else container.config.default_language
        await container.notifier.send(chat_id, format_inbound(t, locale, mail))
        refused: list[str] = []
        for name, data in mail.attachments:
            try:
                await container.notifier.send_document_bytes(chat_id, name, data)
            except NotifyRejected:
                refused.append(name)  # the text arrived: a retry would only repeat it
        if refused:
            try:
                await container.notifier.send(chat_id, _skipped_note(t, locale, refused))
            except Exception as exc:
                log.warning("attachment notice failed: %s", type(exc).__name__)
        await _queue_forward(container, chat_id, mail)

    return deliver
