from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from acnet.application.context import Deps
from acnet.application.ports import Button, DnsCheck, MailDeliveryError, RelayedFile, VerifiedIdentity
from acnet.infrastructure.background import BackgroundJobs
from acnet.infrastructure.memory import MemoryStore

ADMIN_ID = 900
ADMIN_2_ID = 901
ROOT = "acnet.uz"


@dataclass
class FakeNotifier:
    sent: list = field(default_factory=list)
    relayed: list = field(default_factory=list)
    by_id: list = field(default_factory=list)
    documents: list = field(default_factory=list)
    blocked: set = field(default_factory=set)

    async def send(self, chat_id: int, text: str, buttons=()) -> None:
        if chat_id in self.blocked:
            raise RuntimeError("bot was blocked by the user")
        self.sent.append((chat_id, text, buttons))

    async def send_document_by_id(self, chat_id: int, file_id: str, caption=None) -> None:
        self.by_id.append((chat_id, file_id, caption))

    async def relay_file(self, chat_id: int, file, caption=None) -> RelayedFile:
        self.relayed.append((chat_id, file.name))
        return RelayedFile(name=file.name, size=file.size, file_id=f"fid-{file.name}")

    async def send_document_bytes(self, chat_id, name, data, caption=None) -> None:
        self.documents.append((chat_id, name, data))

    async def file_url(self, file_id: str) -> str:
        return f"https://files/{file_id}"


@dataclass
class FakeProvider:
    id: str = "emis"
    identity: VerifiedIdentity = VerifiedIdentity(
        provider="emis",
        external_user_id="ext-1",
        first_name="Ali",
        last_name="Karimov",
        institution_external_id="school-7",
        institution_name="School 7",
    )

    async def verify(self, login, password, *, extra=None):
        return self.identity


@dataclass
class FakeDns:
    result: DnsCheck = DnsCheck(mx_ok=True, txt_ok=True)

    async def check(self, domain: str, *, token: str) -> DnsCheck:
        return self.result


@dataclass
class FakeMail:
    sent: list = field(default_factory=list)
    fail: bool = False

    async def send(self, mail) -> None:
        if self.fail:
            raise MailDeliveryError("smtp down")
        self.sent.append(mail)


def translate(locale: str, key: str, /, **params: object) -> str:
    return key


class World:
    """Wires the use cases to in-memory repositories and recording fakes."""

    def __init__(self, admin_ids: tuple[int, ...] = (ADMIN_ID,)) -> None:
        self.store = MemoryStore()
        self.notifier = FakeNotifier()
        self.mail = FakeMail()
        self.dns = FakeDns()
        self.provider = FakeProvider()
        from acnet.application.context import Limits

        self.deps = Deps(
            users=self.store.users,
            institutions=self.store.institutions,
            mailboxes=self.store.mailboxes,
            transfers=self.store.transfers,
            outbound=self.store.outbound,
            custom_domains=self.store.custom_domains,
            forwarding=self.store.forwarding,
            admin_recipients=self.store.admin_recipients,
            admin_tokens=self.store.admin_tokens,
            admin_sessions=self.store.admin_sessions,
            notifier=self.notifier,
            translate=translate,
            identity_providers={"emis": self.provider},
            dns=self.dns,
            mail=self.mail,
            sender_verified=self._sender_verified,
            notices=BackgroundJobs(),
            source_host=lambda provider, external_id: None,
            admin_ids=admin_ids,
            reserved_slugs=frozenset({"admin", "www"}),
            root_domain=ROOT,
            brand_name="acnet.uz",
            brand_short_name="acnet",
            admin_url="https://admin.acnet.uz",
            secret=b"test-secret",
            mx_host="mx.acnet.uz",
            languages=frozenset({"uz", "ru", "en", "kaa", "tg", "kk", "ky"}),
            default_locale="uz",
            limits=Limits(custom_mailboxes_per_user=2, outbound_max_files=2, outbound_max_bytes=100),
        )

    async def _sender_verified(self, raw: bytes, sender: str) -> bool:
        return raw == b"signed"


@pytest.fixture
def world() -> World:
    return World()


__all__ = ["ADMIN_ID", "ADMIN_2_ID", "ROOT", "World", "Button"]
