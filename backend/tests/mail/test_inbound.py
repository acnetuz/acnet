from __future__ import annotations

import asyncio
import socket
import time
from contextlib import asynccontextmanager
from email.message import EmailMessage

import aiosmtplib
import pytest

from acnet.application.ports import NotifyRejected
from acnet.interfaces.smtp.handler import (
    ConnectionLimit,
    InboundHandler,
    ParsedInbound,
    create_smtp_controller,
    parse_message,
)

MAX_BYTES = 2_000


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _message(sender="teacher@example.edu", subject="Hi", text="Plain body", html=None, attachment=None) -> bytes:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = "ali@school1.acnet.uz"
    msg["Subject"] = subject
    msg.set_content(text)
    if html is not None:
        msg.add_alternative(html, subtype="html")
    if attachment is not None:
        name, data = attachment
        msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    return msg.as_bytes()


class Recorder:
    def __init__(self, known: set[str]) -> None:
        self.known = known
        self.delivered: list[tuple[int, ParsedInbound]] = []

    async def resolve(self, address: str) -> int | None:
        return 42 if address in self.known else None

    async def deliver(self, chat_id: int, parsed: ParsedInbound) -> None:
        self.delivered.append((chat_id, parsed))


@pytest.fixture
async def smtp_server():
    recorder = Recorder({"ali@school1.acnet.uz"})
    handler = InboundHandler(
        resolve_recipient=recorder.resolve,
        deliver=recorder.deliver,
        max_bytes=MAX_BYTES,
    )
    port = _free_port()
    controller = create_smtp_controller(handler, host="127.0.0.1", port=port, hostname="mx.acnet.uz")
    controller.start()
    try:
        yield recorder, port
    finally:
        controller.stop()


async def _send(port: int, recipient: str, data: bytes):
    return await aiosmtplib.send(
        data,
        hostname="127.0.0.1",
        port=port,
        sender="teacher@example.edu",
        recipients=[recipient],
    )


async def test_unknown_recipient_is_rejected_with_550(smtp_server) -> None:
    recorder, port = smtp_server
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused) as exc:
        await _send(port, "nobody@school1.acnet.uz", _message())
    assert [r.code for r in exc.value.recipients] == [550]
    assert recorder.delivered == []


async def test_oversized_message_is_refused_with_552(smtp_server) -> None:
    recorder, port = smtp_server
    big = _message(text="x" * (MAX_BYTES * 2))
    with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
        await _send(port, "ali@school1.acnet.uz", big)
    assert exc.value.code == 552
    assert recorder.delivered == []


async def test_plain_text_message_is_parsed_and_delivered(smtp_server) -> None:
    recorder, port = smtp_server

    await _send(port, "ali@school1.acnet.uz", _message(subject="Grades", text="Your grades"))

    assert len(recorder.delivered) == 1
    chat_id, parsed = recorder.delivered[0]
    assert chat_id == 42
    assert parsed.sender == "teacher@example.edu"
    assert parsed.to == "ali@school1.acnet.uz"
    assert parsed.subject == "Grades"
    assert parsed.text.strip() == "Your grades"
    assert parsed.attachments == []


async def test_html_only_body_is_stripped_to_text(smtp_server) -> None:
    recorder, port = smtp_server
    msg = EmailMessage()
    msg["From"] = "teacher@example.edu"
    msg["To"] = "ali@school1.acnet.uz"
    msg["Subject"] = "Html"
    msg.set_content("<p>Hello <b>there</b></p><script>alert(1)</script>", subtype="html")

    await _send(port, "ali@school1.acnet.uz", msg.as_bytes())

    parsed = recorder.delivered[0][1]
    assert "Hello there" in parsed.text
    assert "<b>" not in parsed.text
    assert "alert" not in parsed.text


async def test_attachment_bytes_are_extracted_untouched(smtp_server) -> None:
    recorder, port = smtp_server
    payload = b"MZ\x90\x00 not really an exe"

    await _send(port, "ali@school1.acnet.uz", _message(attachment=("run.exe", payload)))

    parsed = recorder.delivered[0][1]
    assert parsed.attachments == [("run.exe", payload)]


async def test_failed_relay_answers_451_so_the_sender_retries(smtp_server) -> None:
    recorder, port = smtp_server

    async def down(chat_id, parsed):
        raise RuntimeError("telegram down")

    handler = InboundHandler(resolve_recipient=recorder.resolve, deliver=down, max_bytes=MAX_BYTES)
    own_port = _free_port()
    controller = create_smtp_controller(handler, host="127.0.0.1", port=own_port, hostname="mx.acnet.uz")
    controller.start()
    try:
        with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
            await _send(own_port, "ali@school1.acnet.uz", _message())
    finally:
        controller.stop()
    assert exc.value.code == 451


def test_forwarding_marker_is_detected() -> None:
    assert parse_message(b"X-Acnet-Forwarded: 1\r\n\r\nhi", to="a@b.uz").already_forwarded
    assert not parse_message(b"Subject: x\r\n\r\nhi", to="a@b.uz").already_forwarded


def test_unknown_charset_does_not_lose_the_letter() -> None:
    raw = b"Content-Type: text/plain; charset=x-nope\r\n\r\nhello"
    assert parse_message(raw, to="a@b.uz").text.strip() == "hello"


@asynccontextmanager
async def _server(deliver, *, resolve=None, max_bytes: int = 5_000_000, connections: ConnectionLimit | None = None):
    async def everyone(address: str) -> int | None:
        return 42

    handler = InboundHandler(resolve_recipient=resolve or everyone, deliver=deliver, max_bytes=max_bytes)
    port = _free_port()
    controller = create_smtp_controller(handler, "127.0.0.1", port, "mx.acnet.uz", connections)
    controller.start()
    try:
        yield port
    finally:
        controller.stop()


async def _ok(chat_id, parsed) -> None:
    pass


async def test_aliases_of_one_chat_get_one_copy() -> None:
    delivered: list[tuple[int, str]] = []

    async def deliver(chat_id, parsed):
        delivered.append((chat_id, parsed.to))

    async with _server(deliver) as port:
        await aiosmtplib.send(
            _message(), hostname="127.0.0.1", port=port, sender="t@example.edu",
            recipients=[f"john+{i}@school1.acnet.uz" for i in range(20)],
        )
    assert len(delivered) == 1


async def test_recipients_are_capped_with_452() -> None:
    async with _server(_ok) as port, aiosmtplib.SMTP(hostname="127.0.0.1", port=port) as client:
        await client.ehlo()
        await client.mail("t@example.edu")
        for i in range(50):
            await client.rcpt(f"u{i}@school1.acnet.uz")
        with pytest.raises(aiosmtplib.SMTPRecipientRefused) as exc:
            await client.rcpt("one-more@school1.acnet.uz")
    assert exc.value.code == 452


async def test_retry_after_451_reaches_only_the_recipient_that_failed() -> None:
    delivered: list[int] = []
    down = {2}

    async def resolve(address):
        return int(address[1])

    async def deliver(chat_id, parsed):
        if chat_id in down:
            raise RuntimeError("telegram down")
        delivered.append(chat_id)

    message = _message()
    async with _server(deliver, resolve=resolve) as port:

        async def send():
            await aiosmtplib.send(
                message, hostname="127.0.0.1", port=port, sender="t@example.edu",
                recipients=["u1@s.uz", "u2@s.uz", "u3@s.uz"],
            )

        with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
            await send()
        assert exc.value.code == 451
        down.clear()
        await send()
    assert delivered == [1, 3, 2]


async def test_permanent_refusal_is_final_and_does_not_affect_others() -> None:
    async def resolve(address):
        return int(address[1])

    async def deliver(chat_id, parsed):
        if chat_id == 1:
            raise NotifyRejected("blocked")

    async with _server(deliver, resolve=resolve) as port:
        await aiosmtplib.send(
            _message(), hostname="127.0.0.1", port=port, sender="t@example.edu", recipients=["u1@s.uz", "u2@s.uz"]
        )
        with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
            await aiosmtplib.send(
                _message(), hostname="127.0.0.1", port=port, sender="t@example.edu", recipients=["u1@s.uz"]
            )
    assert exc.value.code == 550


async def test_failing_lookup_is_temporary() -> None:
    async def resolve(address):
        raise RuntimeError("database down")

    async with _server(_ok, resolve=resolve) as port:
        with pytest.raises(aiosmtplib.SMTPRecipientsRefused) as exc:
            await _send(port, "a@s.uz", _message())
    assert [r.code for r in exc.value.recipients] == [451]


async def test_huge_header_is_refused_quickly() -> None:
    folded = b"From: " + b"".join(b' "a" (b)\r\n' for _ in range(100_000)) + b" <a@b.uz>\r\nSubject: x\r\n\r\nhi\r\n"
    async with _server(_ok) as port:
        started = time.monotonic()
        with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
            await _send(port, "a@s.uz", folded)
    assert exc.value.code == 552
    assert time.monotonic() - started < 3


async def test_slow_parsing_does_not_block_other_clients(monkeypatch) -> None:
    from acnet.interfaces.smtp import handler as handler_module

    def slow(raw, sender):
        time.sleep(1)
        raise ValueError("bad")

    monkeypatch.setattr(handler_module, "_digest_and_parse", slow)
    async with _server(_ok) as port:
        first = asyncio.create_task(_send(port, "a@s.uz", _message()))
        await asyncio.sleep(0.2)
        started = time.monotonic()
        async with aiosmtplib.SMTP(hostname="127.0.0.1", port=port):
            assert time.monotonic() - started < 0.5
        with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
            await first
    assert exc.value.code == 554


async def test_connections_are_limited_and_released() -> None:
    async with _server(_ok, connections=ConnectionLimit(total=5, per_ip=1)) as port:
        async with aiosmtplib.SMTP(hostname="127.0.0.1", port=port):
            with pytest.raises(aiosmtplib.SMTPConnectResponseError) as exc:
                await aiosmtplib.SMTP(hostname="127.0.0.1", port=port).connect()
            assert exc.value.code == 421
        for _ in range(20):
            await asyncio.sleep(0.05)
            try:
                async with aiosmtplib.SMTP(hostname="127.0.0.1", port=port):
                    break
            except aiosmtplib.SMTPException:
                continue
        else:
            pytest.fail("the closed connection was not released")


@pytest.mark.parametrize("bad", ["not an address", '"' + "a" * 5000 + '"@x.uz', ""])
def test_sender_is_the_envelope_when_from_is_not_an_address(bad: str) -> None:
    raw = f"From: {bad}\r\n\r\nhi".encode()
    assert parse_message(raw, to="a@b.uz", fallback_sender="real@x.uz").sender == "real@x.uz"
    assert len(parse_message(raw, to="a@b.uz", fallback_sender="z" * 9000).sender) <= 120


def test_empty_and_excess_attachments_are_listed_not_delivered() -> None:
    msg = EmailMessage()
    msg.set_content("hi")
    msg.add_attachment(b"", maintype="application", subtype="octet-stream", filename="empty.bin")
    for i in range(51):
        msg.add_attachment(b"x", maintype="application", subtype="octet-stream", filename=f"{i}.bin")
    parsed = parse_message(msg.as_bytes(), to="a@b.uz")
    assert len(parsed.attachments) == 50
    assert parsed.skipped == ["empty.bin", "50.bin"]


def _multipart(part: bytes, count: int) -> bytes:
    return b"Content-Type: multipart/mixed; boundary=b\r\n\r\n" + (b"--b\r\n" + part) * count + b"--b--\r\n"


def _nested(depth: int) -> bytes:
    opening = b"".join(b"Content-Type: multipart/mixed; boundary=b%d\r\n\r\n--b%d\r\n" % (i, i) for i in range(depth))
    return opening + b"\r\nx\r\n"


async def test_too_many_parts_or_too_deep_nesting_is_refused() -> None:
    async with _server(_ok) as port:
        for hostile in (_multipart(b"\r\nx\r\n", 301), _nested(40)):
            with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
                await _send(port, "a@s.uz", hostile)
            assert exc.value.code == 552
        await _send(port, "a@s.uz", _nested(5))


async def test_bytes_in_flight_are_bounded_and_released() -> None:
    handler = InboundHandler(
        resolve_recipient=Recorder({"a@s.uz"}).resolve, deliver=_ok, max_bytes=1_000_000, max_in_flight_bytes=100_000
    )
    port = _free_port()
    controller = create_smtp_controller(handler, host="127.0.0.1", port=port, hostname="mx.acnet.uz")
    controller.start()
    try:
        with pytest.raises((aiosmtplib.SMTPException, ConnectionError)):
            await _send(port, "a@s.uz", _message(text="x" * 70 + "\n" + ("y" * 70 + "\n") * 3000))
        await _send(port, "a@s.uz", _message())
        await asyncio.sleep(0.1)
        assert handler.budget.used == 0

        handler.budget.used = handler.budget.limit
        with pytest.raises(aiosmtplib.SMTPResponseException) as exc:
            await _send(port, "a@s.uz", _message())
        assert exc.value.code == 451
    finally:
        controller.stop()


def test_hostile_part_headers_are_given_up_on_but_many_plain_parts_are_fine() -> None:
    hostile = b"Content-Type: text/plain;\r\n" + b' "a" (b)\r\n' * 400 + b"\r\nx\r\n"
    started = time.monotonic()
    with pytest.raises(ValueError):
        parse_message(_multipart(hostile, 5000), to="a@b.uz")
    assert time.monotonic() - started < 10

    plain = b'Content-Type: image/png\r\nContent-Disposition: attachment; filename="photo.png"\r\n\r\nx\r\n'
    parsed = parse_message(_multipart(plain, 1000), to="a@b.uz")
    assert len(parsed.attachments) + len(parsed.skipped) == 1000
