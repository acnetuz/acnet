from __future__ import annotations

import base64
import email
import subprocess
from email import policy
from email.message import EmailMessage

import dkim
import pytest

from acnet.application.ports import OutgoingMail, OutgoingFile
from acnet.infrastructure.mail.dkim import has_aligned_signature, is_aligned, sign_message
from acnet.infrastructure.mail.mime import build_message

SELECTOR = "acnet"
DOMAIN = "school1.acnet.uz"
SENDER = f"ali.karimov@{DOMAIN}"


def _mail() -> OutgoingMail:
    return OutgoingMail(
        sender=SENDER,
        sender_name="Ali Karimov",
        to=["teacher@example.edu"],
        subject="Salom — тема",
        body="Hello, привет",
        files=(OutgoingFile(name="report.pdf", url="https://x", size=3),),
    )


def _public_txt(rsa_key_pem: bytes) -> str:
    pub = subprocess.run(
        ["openssl", "rsa", "-pubout", "-outform", "DER"],
        input=rsa_key_pem,
        check=True,
        capture_output=True,
    ).stdout
    return f"v=DKIM1; k=rsa; p={base64.b64encode(pub).decode()}"


def test_build_message_headers_body_and_attachment() -> None:
    msg = build_message(_mail(), attachments=[("report.pdf", b"%PDF")])

    assert isinstance(msg, EmailMessage)
    assert msg["From"].addresses[0].addr_spec == SENDER
    assert msg["From"].addresses[0].display_name == "Ali Karimov"
    assert msg["To"].addresses[0].addr_spec == "teacher@example.edu"
    assert msg["Subject"] == "Salom — тема"
    assert msg["Message-ID"].endswith(f"@{DOMAIN}>")
    assert msg["Date"] is not None

    parsed = email.message_from_bytes(msg.as_bytes(policy=policy.SMTP), policy=policy.default)
    assert "Hello, привет" in parsed.get_body(preferencelist=("plain",)).get_content()
    attachments = [p for p in parsed.iter_attachments()]
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "report.pdf"
    assert attachments[0].get_content() == b"%PDF"


def test_build_message_without_attachments_is_plain_text() -> None:
    msg = build_message(_mail(), attachments=[])
    parsed = email.message_from_bytes(msg.as_bytes(policy=policy.SMTP), policy=policy.default)
    assert list(parsed.iter_attachments()) == []


async def test_dkim_signature_verifies(rsa_key_pem: bytes) -> None:
    raw = build_message(_mail(), attachments=[("report.pdf", b"%PDF")]).as_bytes(policy=policy.SMTP)

    signed = sign_message(raw, domain=DOMAIN, selector=SELECTOR, private_key_pem=rsa_key_pem)

    assert signed.startswith(b"DKIM-Signature:")
    txt = _public_txt(rsa_key_pem).encode()
    ok = dkim.verify(signed, dnsfunc=lambda name, **_: txt if name == f"{SELECTOR}._domainkey.{DOMAIN}.".encode() else None)
    assert ok is True


def test_dkim_signature_breaks_when_body_is_tampered(rsa_key_pem: bytes) -> None:
    raw = build_message(_mail(), attachments=[]).as_bytes(policy=policy.SMTP)
    signed = sign_message(raw, domain=DOMAIN, selector=SELECTOR, private_key_pem=rsa_key_pem)
    tampered = signed.replace(b"Hello", b"Howdy")

    txt = _public_txt(rsa_key_pem).encode()
    ok = dkim.verify(tampered, dnsfunc=lambda name, **_: txt)
    assert ok is False


def test_header_values_cannot_inject_headers() -> None:
    mail = OutgoingMail(
        sender="no-reply@acnet.uz",
        sender_name="evil\r\nBcc: a@x.test via acnet",
        to=["me@example.edu"],
        subject="Hi\r\nBcc: b@x.test\u2028x",
        body="text",
        reply_to="teacher@example.edu",
        headers=(("X-Acnet-Forwarded", "1"),),
    )
    raw = build_message(mail, attachments=[("a\r\nX-Evil: 1.eml", b"From: x")]).as_bytes(policy=policy.SMTP)
    parsed = email.message_from_bytes(raw, policy=policy.default)
    assert parsed["Bcc"] is None
    assert parsed["Reply-To"] == "teacher@example.edu"
    assert parsed["X-Acnet-Forwarded"] == "1"
    attachment = next(parsed.iter_attachments())
    assert attachment["X-Evil"] is None
    assert attachment.get_content() == b"From: x"


def test_body_with_lone_surrogates_is_still_sendable() -> None:
    mail = OutgoingMail(sender=SENDER, sender_name="", to=["t@example.edu"], subject="\udce9", body="caf\udce9")
    assert build_message(mail, attachments=[]).as_bytes(policy=policy.SMTP)


def _signed(key: bytes, *, signer: str, author: str) -> bytes:
    mail = OutgoingMail(sender=author, sender_name="", to=["me@acnet.uz"], subject="s", body="hello\n")
    raw = build_message(mail, attachments=[]).as_bytes(policy=policy.SMTP)
    return sign_message(raw, domain=signer, selector=SELECTOR, private_key_pem=key)


def test_sender_is_verified_only_by_an_aligned_intact_signature(rsa_key_pem: bytes) -> None:
    txt = _public_txt(rsa_key_pem).encode()

    def dnsfunc(name, **_):
        return txt

    good = _signed(rsa_key_pem, signer="bank.uz", author="ceo@bank.uz")
    assert has_aligned_signature(good, "ceo@bank.uz", dnsfunc)
    assert has_aligned_signature(
        _signed(rsa_key_pem, signer="bank.uz", author="ceo@mail.bank.uz"), "ceo@mail.bank.uz", dnsfunc
    )
    assert not has_aligned_signature(
        _signed(rsa_key_pem, signer="evil.uz", author="ceo@bank.uz"), "ceo@bank.uz", dnsfunc
    )
    assert not has_aligned_signature(good.replace(b"hello", b"pay me"), "ceo@bank.uz", dnsfunc)
    assert not has_aligned_signature(b"From: ceo@bank.uz\r\n" + good, "ceo@bank.uz", dnsfunc)
    assert not has_aligned_signature(b"From: ceo@bank.uz\r\n\r\nhi", "ceo@bank.uz", dnsfunc)
    assert not has_aligned_signature(b"DKIM-Signature: garbage\r\nFrom: a@b.uz\r\n\r\nhi", "a@b.uz", dnsfunc)


def test_a_top_level_domain_vouches_for_nobody() -> None:
    assert not is_aligned("uz", "bank.uz")
    assert not is_aligned("ank.uz", "bank.uz")
