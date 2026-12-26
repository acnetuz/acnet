from __future__ import annotations

import email
from email import policy

import aiosmtplib
import httpx
import pytest

from acnet.application.ports import MailDeliveryError, OutgoingFile, OutgoingMail
from acnet.infrastructure.mail.direct import DirectMxSender

from tests.mail.fakes import FakeResolver, ip as _ip, mx as _mx

SELECTOR = "acnet"
DKIM_DOMAIN = "acnet.uz"
FILE_URL = "https://api.telegram.test/file/bot/doc.pdf"


def _mail(files=()) -> OutgoingMail:
    return OutgoingMail(
        sender="ali@school1.acnet.uz",
        sender_name="Ali",
        to=["teacher@example.edu"],
        subject="Hi",
        body="Body text",
        files=tuple(files),
    )


def _client(payload: bytes) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == FILE_URL
        return httpx.Response(200, content=payload)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_sends_to_mx_in_priority_order_and_falls_back(monkeypatch, rsa_key_pem: bytes) -> None:
    resolver = FakeResolver(
        {
            ("example.edu", "MX"): [_mx("mx2.example.edu.", 20), _mx("mx1.example.edu.", 10)],
            ("mx1.example.edu", "A"): [_ip("8.8.8.8")],
            ("mx2.example.edu", "A"): [_ip("8.8.4.4")],
        }
    )
    attempts: list[str] = []
    delivered: list[bytes] = []

    async def fake_send(self, host, address, sender, recipients, message):
        attempts.append(host)
        if host == "mx1.example.edu":
            raise aiosmtplib.SMTPConnectError("refused")
        delivered.append(message)
        assert sender == "ali@school1.acnet.uz"
        assert recipients == ["teacher@example.edu"]

    monkeypatch.setattr(DirectMxSender, "_transmit", fake_send)
    sender = DirectMxSender(
        resolver=resolver,
        http=_client(b"PDF"),
        dkim_selector=SELECTOR,
        dkim_domain=DKIM_DOMAIN,
        dkim_private_key_pem=rsa_key_pem,
        helo_hostname="mx.acnet.uz",
        max_bytes=1_000,
    )

    await sender.send(_mail())

    assert attempts == ["mx1.example.edu", "mx2.example.edu"]
    parsed = email.message_from_bytes(delivered[0], policy=policy.default)
    # The institution's subdomain sends, the root domain signs: only its key is published.
    assert "d=acnet.uz;" in parsed["DKIM-Signature"]


async def test_all_mx_failing_raises_delivery_error(monkeypatch, rsa_key_pem: bytes) -> None:
    resolver = FakeResolver({("example.edu", "MX"): [_mx("mx1.example.edu.", 10)], ("mx1.example.edu", "A"): [_ip("8.8.8.8")]})

    async def fake_send(self, host, address, sender, recipients, message):
        raise aiosmtplib.SMTPTimeoutError("timeout")

    monkeypatch.setattr(DirectMxSender, "_transmit", fake_send)
    sender = DirectMxSender(
        resolver=resolver,
        http=_client(b""),
        dkim_selector=SELECTOR,
        dkim_domain=DKIM_DOMAIN,
        dkim_private_key_pem=rsa_key_pem,
        helo_hostname="mx.acnet.uz",
        max_bytes=1_000,
    )

    with pytest.raises(MailDeliveryError):
        await sender.send(_mail())


async def test_attachment_is_fetched_and_embedded(monkeypatch, rsa_key_pem: bytes) -> None:
    resolver = FakeResolver({("example.edu", "MX"): [_mx("mx1.example.edu.", 10)], ("mx1.example.edu", "A"): [_ip("8.8.8.8")]})
    delivered: list[bytes] = []

    async def fake_send(self, host, address, sender, recipients, message):
        delivered.append(message)

    monkeypatch.setattr(DirectMxSender, "_transmit", fake_send)
    sender = DirectMxSender(
        resolver=resolver,
        http=_client(b"%PDF-1.4"),
        dkim_selector=SELECTOR,
        dkim_domain=DKIM_DOMAIN,
        dkim_private_key_pem=rsa_key_pem,
        helo_hostname="mx.acnet.uz",
        max_bytes=1_000,
    )

    await sender.send(_mail([OutgoingFile(name="doc.pdf", url=FILE_URL, size=8)]))

    parsed = email.message_from_bytes(delivered[0], policy=policy.default)
    attachments = list(parsed.iter_attachments())
    assert [a.get_content() for a in attachments] == [b"%PDF-1.4"]


async def test_oversized_attachment_is_refused_without_sending(monkeypatch, rsa_key_pem: bytes) -> None:
    resolver = FakeResolver({("example.edu", "MX"): [_mx("mx1.example.edu.", 10)], ("mx1.example.edu", "A"): [_ip("8.8.8.8")]})
    sent: list[bytes] = []

    async def fake_send(self, host, address, sender, recipients, message):
        sent.append(message)

    monkeypatch.setattr(DirectMxSender, "_transmit", fake_send)
    sender = DirectMxSender(
        resolver=resolver,
        http=_client(b"x" * 50),
        dkim_selector=SELECTOR,
        dkim_domain=DKIM_DOMAIN,
        dkim_private_key_pem=rsa_key_pem,
        helo_hostname="mx.acnet.uz",
        max_bytes=10,
    )

    with pytest.raises(MailDeliveryError):
        await sender.send(_mail([OutgoingFile(name="big.bin", url=FILE_URL, size=50)]))
    assert sent == []


def _sender(resolver: FakeResolver, key: bytes) -> DirectMxSender:
    return DirectMxSender(
        resolver=resolver,
        http=_client(b""),
        dkim_selector=SELECTOR,
        dkim_domain=DKIM_DOMAIN,
        dkim_private_key_pem=key,
        helo_hostname="mx.acnet.uz",
        max_bytes=1_000,
    )


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "172.18.0.2", "::1", "::ffff:10.0.0.5", "fd00::1"])
async def test_mx_pointing_inside_our_network_is_never_contacted(monkeypatch, rsa_key_pem: bytes, address: str) -> None:
    rdtype = "AAAA" if ":" in address else "A"
    resolver = FakeResolver(
        {("example.edu", "MX"): [_mx("mx1.example.edu.", 10)], ("mx1.example.edu", rdtype): [_ip(address)]}
    )
    contacted: list[str] = []

    async def fake_send(self, host, address, sender, recipients, message):
        contacted.append(address)

    monkeypatch.setattr(DirectMxSender, "_transmit", fake_send)
    with pytest.raises(MailDeliveryError):
        await _sender(resolver, rsa_key_pem).send(_mail())
    assert contacted == []


async def test_only_five_mx_hosts_are_tried(monkeypatch, rsa_key_pem: bytes) -> None:
    answers: dict = {("example.edu", "MX"): [_mx(f"mx{i}.example.edu.", i) for i in range(20)]}
    answers |= {(f"mx{i}.example.edu", "A"): [_ip("8.8.8.8")] for i in range(20)}
    attempts: list[str] = []

    async def fake_send(self, host, address, sender, recipients, message):
        attempts.append(host)
        raise aiosmtplib.SMTPConnectError("refused")

    monkeypatch.setattr(DirectMxSender, "_transmit", fake_send)
    with pytest.raises(MailDeliveryError):
        await _sender(FakeResolver(answers), rsa_key_pem).send(_mail())
    assert attempts == [f"mx{i}.example.edu" for i in range(5)]


async def test_transmit_speaks_smtp_to_the_checked_address(monkeypatch, rsa_key_pem: bytes) -> None:
    from aiosmtpd.controller import Controller

    from acnet.infrastructure.mail import direct as direct_module

    received: list[tuple] = []

    class Sink:
        async def handle_DATA(self, server, session, envelope):  # noqa: N802
            received.append((envelope.mail_from, envelope.rcpt_tos, envelope.content))
            return "250 OK"

    controller = Controller(Sink(), hostname="127.0.0.1", port=0)
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        controller.port = probe.getsockname()[1]
    monkeypatch.setattr(direct_module, "SMTP_PORT", controller.port)
    controller.start()
    try:
        sender = _sender(FakeResolver({}), rsa_key_pem)
        await sender._transmit("mx.unresolvable.test", "127.0.0.1", "a@b.uz", ["c@d.uz"], b"Subject: x\r\n\r\nhi\r\n")
    finally:
        controller.stop()
    assert received == [("a@b.uz", ["c@d.uz"], b"Subject: x\r\n\r\nhi\r\n")]
