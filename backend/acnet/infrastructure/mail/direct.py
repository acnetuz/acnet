"""Direct-to-MX outbound delivery with DKIM (implements application.ports.MailSender)."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import Sequence
from email import policy

import aiosmtplib
import dns.exception
import httpx

from acnet.application.ports import MailDeliveryError, OutgoingFile, OutgoingMail
from acnet.infrastructure.dns.mx import Resolver, public_addresses, resolve_mx
from acnet.infrastructure.mail.dkim import sign_message
from acnet.infrastructure.mail.mime import build_message

SMTP_PORT = 25
SMTP_TIMEOUT = 30.0
MAX_MX_HOSTS = 5
MAX_ADDRESSES_PER_HOST = 2
CHUNK = 64 * 1024


class DirectMxSender:
    def __init__(
        self,
        *,
        resolver: Resolver,
        http: httpx.AsyncClient,
        dkim_selector: str,
        dkim_domain: str,
        dkim_private_key_pem: bytes,
        helo_hostname: str,
        max_bytes: int,
    ) -> None:
        self._resolver = resolver
        self._http = http
        self._selector = dkim_selector
        self._dkim_domain = dkim_domain
        self._key = dkim_private_key_pem
        self._helo = helo_hostname
        self._max_bytes = max_bytes

    async def send(self, mail: OutgoingMail) -> None:
        attachments = [*mail.attachments, *await self._fetch_files(mail.files)]
        # Encoding and signing up to 20 MB is CPU work: keep it off the event loop.
        signed = await asyncio.to_thread(self._render, mail, attachments)
        for domain, recipients in _group_by_domain(mail.to).items():
            await self._deliver_to_domain(domain, mail.sender, recipients, signed)

    def _render(self, mail: OutgoingMail, attachments: Sequence[tuple[str, bytes]]) -> bytes:
        return sign_message(
            build_message(mail, attachments).as_bytes(policy=policy.SMTP),
            domain=self._dkim_domain,  # one published key; relaxed alignment covers <slug>.<root>
            selector=self._selector,
            private_key_pem=self._key,
        )

    async def _fetch_files(self, files: Sequence[OutgoingFile]) -> list[tuple[str, bytes]]:
        if sum(f.size for f in files) > self._max_bytes:
            raise MailDeliveryError("attachments exceed size limit")
        fetched: list[tuple[str, bytes]] = []
        budget = self._max_bytes
        for f in files:
            data = await self._fetch_one(f.url, budget)
            budget -= len(data)
            fetched.append((f.name, data))
        return fetched

    async def _fetch_one(self, url: str, budget: int) -> bytes:
        try:
            async with self._http.stream("GET", url) as response:
                response.raise_for_status()
                buf = bytearray()
                async for chunk in response.aiter_bytes(CHUNK):
                    buf.extend(chunk)
                    if len(buf) > budget:
                        raise MailDeliveryError("attachments exceed size limit")
                return bytes(buf)
        except httpx.HTTPError as exc:
            raise MailDeliveryError(f"attachment fetch failed: {type(exc).__name__}") from exc

    async def _deliver_to_domain(self, domain: str, sender: str, recipients: list[str], message: bytes) -> None:
        try:
            mx_hosts = await resolve_mx(self._resolver, domain)
        except dns.exception.DNSException as exc:
            raise MailDeliveryError(f"MX lookup failed for {domain}: {type(exc).__name__}") from exc

        last_error = "no MX hosts"
        for host in mx_hosts[:MAX_MX_HOSTS]:
            addresses = await public_addresses(self._resolver, host)
            if not addresses:
                last_error = f"{host}: no public address"
            for address in addresses[:MAX_ADDRESSES_PER_HOST]:
                try:
                    await self._transmit(host, address, sender, recipients, message)
                    return
                except (aiosmtplib.SMTPException, OSError, asyncio.TimeoutError) as exc:
                    last_error = f"{host}: {type(exc).__name__}"
        raise MailDeliveryError(f"delivery to {domain} failed ({last_error})")

    async def _transmit(self, host: str, address: str, sender: str, recipients: list[str], message: bytes) -> None:
        """Connects to the checked address, not the name, which could resolve differently a moment later."""
        client = aiosmtplib.SMTP(
            hostname=address, port=SMTP_PORT, local_hostname=self._helo, timeout=SMTP_TIMEOUT, start_tls=False
        )
        async with client:
            await client.ehlo()
            if client.supports_extension("starttls"):  # opportunistic, verified against the MX name
                await client.starttls(server_hostname=host)
            await client.sendmail(sender, recipients, message)


def _group_by_domain(addresses: Sequence[str]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for address in addresses:
        groups[address.rsplit("@", 1)[1].lower()].append(address)
    return groups
