"""Inbound SMTP (aiosmtpd). Accepts only known recipients; parses but never executes content.

Senders are anonymous, so everything they control is bounded: connections, bytes held in memory,
recipients, header size, MIME structure, attachments. Parsing runs in worker threads because hostile
headers can take long.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from collections import Counter, OrderedDict
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from email.message import EmailMessage
from email.parser import BytesParser
from email.policy import EmailPolicy
from email.utils import parseaddr
from html.parser import HTMLParser
from itertools import islice

from aiosmtpd.controller import Controller
from aiosmtpd.smtp import SMTP, syntax

from acnet.application.forwarding import FORWARDED_HEADER
from acnet.application.ports import NotifyRejected
from acnet.domain.email import is_email

log = logging.getLogger(__name__)

ResolveRecipient = Callable[[str], Awaitable[int | None]]
Deliver = Callable[[int, "ParsedInbound"], Awaitable[None]]

DEFAULT_ATTACHMENT_NAME = "attachment"
MAX_RECIPIENTS = 50
MAX_HEADER_BLOCK = 64 * 1024
MAX_HEADER_VALUE = 4096
MAX_PARSED_HEADERS = 1_000_000
MAX_ATTACHMENTS = 50
MAX_NAME_CHARS = 100
MAX_SENDER_CHARS = 120
LISTED_ADDRESSES = 5
PARSE_THREADS = 2
MAX_CONNECTIONS = 20
MAX_CONNECTIONS_PER_IP = 5
MAX_IN_FLIGHT_BYTES = 200_000_000
LINE_OVERHEAD = 64  # memory each buffered line costs besides its own bytes
MAX_BOUNDARY_LINES = 300
MAX_MIME_DEPTH = 20
SESSION_TIMEOUT = 120.0
DELIVERY_TIMEOUT = 600.0  # covers waiting out Telegram flood limits
REMEMBERED_MESSAGES = 10_000

TRY_LATER = "451 4.3.0 Temporary failure, try again later"
BUSY = "451 4.3.2 Server busy, try again later"
TOO_COMPLEX = "552 5.3.4 Message structure too complex"

# Lines starting like a MIME delimiter; the signature separator "-- " is not one.
_BOUNDARY_LINE = re.compile(rb"--(?:(?<=\A--)|(?<=[\r\n]--))\S")


class ByteBudget:
    """Bytes held for messages being received or parsed. Used only from the SMTP event loop."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0


@dataclass(slots=True)
class ParsedInbound:
    sender: str
    to: str
    subject: str
    text: str
    attachments: list[tuple[str, bytes]] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # names of attachments left out: empty or too many
    already_forwarded: bool = False  # carries our own forwarding header: never forward it again
    raw: bytes = b""


class InboundHandler:
    def __init__(
        self,
        *,
        resolve_recipient: ResolveRecipient,
        deliver: Deliver,
        max_bytes: int,
        max_in_flight_bytes: int = MAX_IN_FLIGHT_BYTES,
    ) -> None:
        self._resolve = resolve_recipient
        self._deliver = deliver
        self.max_bytes = max_bytes
        self.budget = ByteBudget(max_in_flight_bytes)
        self._pool = ThreadPoolExecutor(PARSE_THREADS, thread_name_prefix="mail-parse")
        # Message digest -> chats already served, so a sender's retry repeats the letter for nobody.
        self._served: OrderedDict[bytes, set[int]] = OrderedDict()

    async def handle_RCPT(self, server, session, envelope, address, rcpt_options):  # noqa: N802 (aiosmtpd hook)
        if len(envelope.rcpt_tos) >= MAX_RECIPIENTS:
            return "452 4.5.3 Too many recipients"
        if await self._resolve(address) is None:
            return "550 5.1.1 Recipient address rejected: user unknown"
        envelope.rcpt_tos.append(address)
        return "250 2.1.5 OK"

    async def handle_exception(self, error):
        """Our own failures (database, loop) are temporary; aiosmtpd would answer a permanent 500."""
        log.error("smtp session failed: %s", type(error).__name__, exc_info=error)
        return TRY_LATER

    async def handle_DATA(self, server, session, envelope):  # noqa: N802 (aiosmtpd hook)
        content = envelope.content
        if len(content) > self.max_bytes:
            return "552 5.3.4 Message size exceeds fixed limit"
        if header_block_too_large(content):
            return "552 5.3.4 Message header size exceeds fixed limit"
        if too_many_boundary_lines(content):
            return TOO_COMPLEX

        # Aliases and several mailboxes of one person lead to one chat, which gets one copy.
        addresses: dict[int, list[str]] = {}
        for address in envelope.rcpt_tos:
            chat_id = await self._resolve(address)
            if chat_id is not None:  # else the mailbox disappeared between RCPT and DATA
                addresses.setdefault(chat_id, []).append(address)
        if not addresses:
            return "550 5.1.1 Recipient address rejected: user unknown"

        loop = asyncio.get_running_loop()
        parsing = loop.run_in_executor(self._pool, _digest_and_parse, content, envelope.mail_from or "")
        # The thread holds the message even if the client hangs up: charge it until parsing ends.
        size = len(content)
        self.budget.used += size

        def parsed_or_failed(future: asyncio.Future) -> None:
            self.budget.used -= size
            if not future.cancelled():
                future.exception()  # retrieved, so an abandoned failure is not reported by asyncio

        parsing.add_done_callback(parsed_or_failed)
        try:
            digest, parsed = await asyncio.shield(parsing)
        except MimeTooDeep:
            return TOO_COMPLEX
        except Exception as exc:
            log.warning("unparseable message: %s", type(exc).__name__)
            return "554 5.6.0 Message could not be parsed"

        served = self._served.setdefault(digest, set())
        if len(self._served) > REMEMBERED_MESSAGES:
            self._served.popitem(last=False)
        retry = False
        rejected = 0
        for chat_id, to in addresses.items():
            if chat_id in served:
                continue
            try:
                await self._deliver(chat_id, replace(parsed, to=", ".join(dict.fromkeys(to[:LISTED_ADDRESSES]))))
            except NotifyRejected as exc:
                log.warning("inbound letter refused by chat %s: %s", chat_id, exc)
                rejected += 1
            except Exception:
                # Temporary: the sender retries later instead of losing the letter.
                log.exception("inbound delivery failed")
                retry = True
                continue
            served.add(chat_id)
        if retry:
            return TRY_LATER
        self._served.pop(digest, None)
        if rejected == len(addresses):
            return "550 5.2.1 Mailbox unavailable"
        return "250 2.0.0 OK"


def header_block_too_large(content: bytes) -> bool:
    if len(content) <= MAX_HEADER_BLOCK:
        return False
    return re.search(rb"\r?\n\r?\n", content[: MAX_HEADER_BLOCK + 4]) is None


def too_many_boundary_lines(content: bytes) -> bool:
    """The parser's cost grows with parts times lines, so count likely delimiters before parsing."""
    return next(islice(_BOUNDARY_LINE.finditer(content), MAX_BOUNDARY_LINES, None), None) is not None


class MimeTooDeep(ValueError):
    pass


class _Part(EmailMessage):
    """The parser attaches a part before reading it, so this stops nesting while parsing."""

    depth = 0

    def attach(self, payload):
        payload.depth = self.depth + 1
        if payload.depth > MAX_MIME_DEPTH:
            raise MimeTooDeep("MIME parts nested too deeply")
        super().attach(payload)


class _BoundedPolicy(EmailPolicy):
    """Structured header parsing is slower than linear, and nested parts bring headers of their own.

    One instance per message: `spent` adds up the characters parsed in all of its parts.
    """

    spent: list[int] | None = None

    def header_fetch_parse(self, name, value):
        value = value[:MAX_HEADER_VALUE]
        self.spent[0] += len(value)
        if self.spent[0] > MAX_PARSED_HEADERS:
            raise ValueError("too many header characters")
        return super().header_fetch_parse(name, value)


def _digest_and_parse(raw: bytes, envelope_sender: str) -> tuple[bytes, ParsedInbound]:
    return hashlib.sha256(raw).digest(), parse_message(raw, to="", fallback_sender=envelope_sender)


def _sender(from_header: str, envelope_sender: str) -> str:
    for candidate in (parseaddr(from_header)[1], envelope_sender):
        if is_email(candidate):
            return candidate
    return envelope_sender[:MAX_SENDER_CHARS]


def parse_message(raw: bytes, *, to: str, fallback_sender: str = "") -> ParsedInbound:
    msg: EmailMessage = BytesParser(policy=_BoundedPolicy(spent=[0], message_factory=_Part)).parsebytes(raw)
    plain: str | None = None
    html: str | None = None
    attachments: list[tuple[str, bytes]] = []
    skipped: list[str] = []

    for part in msg.walk():
        if part.is_multipart():
            continue
        if part.get_filename() or part.get_content_disposition() == "attachment":
            name = part.get_filename() or DEFAULT_ATTACHMENT_NAME
            data = part.get_payload(decode=True) or b""
            if data and len(attachments) < MAX_ATTACHMENTS:
                attachments.append((name, data))
            else:
                skipped.append(name[:MAX_NAME_CHARS])
            continue
        content_type = part.get_content_type()
        if content_type == "text/plain" and plain is None:
            plain = _text(part)
        elif content_type == "text/html" and html is None:
            html = _text(part)

    text = plain if plain is not None else _html_to_text(html or "")
    return ParsedInbound(
        sender=_sender(str(msg.get("From", "")), fallback_sender),
        to=to,
        subject=str(msg.get("Subject", "")),
        text=text,
        attachments=attachments,
        skipped=skipped,
        already_forwarded=FORWARDED_HEADER in msg,
        raw=raw,
    )


def _text(part: EmailMessage) -> str:
    try:
        return part.get_content()
    except LookupError:  # unknown charset name
        return (part.get_payload(decode=True) or b"").decode("utf-8", "replace")


class _TextExtractor(HTMLParser):
    _SKIP = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self._SKIP and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data):
        if not self._skip_depth:
            self.parts.append(data)


_WHITESPACE = re.compile(r"[ \t]+")


def _html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    extractor.close()
    lines = (_WHITESPACE.sub(" ", line).strip() for line in "".join(extractor.parts).splitlines())
    return "\n".join(line for line in lines if line)


class ConnectionLimit:
    """Open sessions, in total and per peer. Used only from the SMTP event loop."""

    def __init__(self, total: int = MAX_CONNECTIONS, per_ip: int = MAX_CONNECTIONS_PER_IP) -> None:
        self._total = total
        self._per_ip = per_ip
        self._open: Counter[str] = Counter()

    def enter(self, ip: str) -> bool:
        if self._open.total() >= self._total or self._open[ip] >= self._per_ip:
            return False
        self._open[ip] += 1
        return True

    def leave(self, ip: str) -> None:
        self._open[ip] -= 1
        if not self._open[ip]:
            del self._open[ip]


class _LimitedSMTP(SMTP):
    def __init__(self, handler: InboundHandler, connections: ConnectionLimit, **kwargs) -> None:
        super().__init__(handler, **kwargs)
        self._connections = connections
        self._budget = handler.budget
        self._admitted_ip: str | None = None
        self._in_data = False
        self._received = 0  # bytes of the DATA in progress
        self._charged = 0  # what they add to the budget

    @syntax("DATA")
    async def smtp_DATA(self, arg):  # noqa: N802 (aiosmtpd command)
        if self._budget.used >= self._budget.limit:
            await self.push(BUSY)
            return
        self._in_data = True
        self._received = 0
        try:
            await super().smtp_DATA(arg)
        finally:
            self._in_data = False
            self._budget.used -= self._charged
            self._charged = 0

    async def _call_handler_hook(self, command, *args):
        if command == "DATA":
            self._reset_timeout(DELIVERY_TIMEOUT)
        return await super()._call_handler_hook(command, *args)

    def connection_made(self, transport):
        ip = str((transport.get_extra_info("peername") or ("",))[0])
        if not self._connections.enter(ip):
            transport.write(b"421 4.7.0 Too many connections, try again later\r\n")
            transport.close()
            return
        self._admitted_ip = ip
        super().connection_made(transport)

    def connection_lost(self, error):
        if self._admitted_ip is None:  # refused above: no session was ever set up
            return
        self._connections.leave(self._admitted_ip)
        self._admitted_ip = None
        super().connection_lost(error)

    def data_received(self, data):
        if self._admitted_ip is None:
            return
        # Past the size limit aiosmtpd discards what arrives, so it costs nothing more.
        if self._in_data and self._received <= self.data_size_limit:
            self._received += len(data)
            cost = len(data) + data.count(b"\n") * LINE_OVERHEAD
            self._charged += cost
            self._budget.used += cost
            if self._budget.used > self._budget.limit:
                self.transport.write(BUSY.encode() + b"\r\n")
                self.transport.close()
                return
        super().data_received(data)

    def eof_received(self):
        return super().eof_received() if self._admitted_ip is not None else False


class _InboundController(Controller):
    def __init__(self, handler: InboundHandler, connections: ConnectionLimit, **kwargs) -> None:
        self._connections = connections
        super().__init__(handler, **kwargs)

    def factory(self):
        return _LimitedSMTP(self.handler, self._connections, **self.SMTP_kwargs)


def create_smtp_controller(
    handler: InboundHandler, host: str, port: int, hostname: str, connections: ConnectionLimit | None = None
) -> Controller:
    """`host`/`port` is the listen address; `hostname` is the name announced in the SMTP banner."""
    return _InboundController(
        handler,
        connections or ConnectionLimit(),
        hostname=host,
        port=port,
        server_hostname=hostname,
        data_size_limit=handler.max_bytes,
        timeout=SESSION_TIMEOUT,
    )
