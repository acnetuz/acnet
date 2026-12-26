"""MIME construction for outbound mail."""

from __future__ import annotations

import mimetypes
import re
from collections.abc import Sequence
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid

from acnet.application.ports import OutgoingMail

_CONTROL = re.compile(r"[\x00-\x1f\x7f\u0085\u2028\u2029]+")


def _encodable(value: str) -> str:
    """Parsed inbound mail may carry lone surrogates, which UTF-8 cannot encode."""
    return value.encode("utf-8", "replace").decode("utf-8")


def _header(value: str) -> str:
    """Line breaks and other control characters become a space, so a value cannot add headers."""
    return _CONTROL.sub(" ", _encodable(value)).strip()


def _content_type(name: str) -> tuple[str, str]:
    guessed, _ = mimetypes.guess_type(name)
    maintype, subtype = (guessed or "application/octet-stream").split("/", 1)
    # message/* must not be base64-encoded (RFC 2046 §5.2), and attachment bytes are opaque here.
    return ("application", "octet-stream") if maintype in ("message", "multipart") else (maintype, subtype)


def build_message(mail: OutgoingMail, attachments: Sequence[tuple[str, bytes]]) -> EmailMessage:
    """Plain-text letter with the given (name, bytes) attachments. Attachment bytes are opaque."""
    domain = mail.sender.rsplit("@", 1)[1]
    msg = EmailMessage()
    msg["From"] = formataddr((_header(mail.sender_name), mail.sender))
    msg["To"] = ", ".join(mail.to)
    if mail.reply_to:
        msg["Reply-To"] = _header(mail.reply_to)
    msg["Subject"] = _header(mail.subject)
    msg["Date"] = formatdate(localtime=False, usegmt=True)
    msg["Message-ID"] = make_msgid(domain=domain)
    for name, value in mail.headers:
        msg[name] = _header(value)
    msg.set_content(_encodable(mail.body), charset="utf-8")

    for name, data in attachments:
        maintype, subtype = _content_type(name)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=_header(name) or "attachment")
    return msg
