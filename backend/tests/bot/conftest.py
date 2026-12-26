"""Shared fakes for bot tests: real botconfig + locales, MemoryStore, recording use cases."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import pytest

from acnet.config import Settings, load_bot_config
from acnet.infrastructure.background import BackgroundJobs
from acnet.infrastructure.i18n import JsonTranslator
from acnet.infrastructure.memory import MemoryStore

REPO = Path(__file__).resolve().parents[3]
LOCALES_DIR = Path(__file__).resolve().parents[2] / "acnet" / "locales"
CONFIG_PATH = REPO / "config" / "botconfig.json"
ADMIN_ID = 900
ADMIN_2_ID = 901


class Recorder:
    """Async callable that records calls and returns `result` or raises `error`."""

    def __init__(self, result=None, error: Exception | None = None) -> None:
        self.calls: list[tuple[tuple, dict]] = []
        self.result = result
        self.error = error

    async def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.error is not None:
            raise self.error
        return self.result


class FakeForward(Recorder):
    """Stands in for ForwardInbound: `enabled` = the user has a verified address."""

    def __init__(self, *, enabled: bool = True, error: Exception | None = None) -> None:
        super().__init__(result=True, error=error)
        self.enabled = enabled
        self.dropped: list[tuple[int, dict]] = []

    async def enabled_for(self, telegram_id: int) -> bool:
        return self.enabled

    async def report_drop(self, telegram_id: int, **letter) -> None:
        self.dropped.append((telegram_id, letter))


@dataclass
class FakeNotifier:
    sent: list = field(default_factory=list)
    documents: list = field(default_factory=list)

    async def send(self, chat_id, text, buttons=()):
        self.sent.append((chat_id, text, buttons))

    async def send_document_bytes(self, chat_id, name, data, caption=None):
        self.documents.append((chat_id, name, data, caption))


async def is_admin(telegram_id: int) -> bool:
    return telegram_id in (ADMIN_ID, ADMIN_2_ID)


def make_container(**overrides):
    config = load_bot_config(CONFIG_PATH)
    settings = Settings(
        _env_file=None,
        public_api_url="https://app.example.test",
        webhook_secret="s3cret",
        ADMIN_IDS="900,901",
    )
    translator = JsonTranslator(LOCALES_DIR, default_language=config.default_language)
    base = dict(
        settings=settings,
        config=config,
        store=MemoryStore(),
        notifier=FakeNotifier(),
        translator=translator,
        is_admin=is_admin,
        background=BackgroundJobs(),
        forward_inbound=FakeForward(),
        providers=None,
        set_institution_domain=Recorder(),
        reject_institution=Recorder(),
        decide_mailbox=Recorder(),
        respond_transfer=Recorder(),
        decide_transfer=Recorder(),
        decide_outbound=Recorder(),
        decide_custom_domain=Recorder(),
        update_profile=Recorder(),
        list_pending=Recorder(result=[]),
    )
    base.update(overrides)
    return SimpleNamespace(**base)


@pytest.fixture
def container():
    return make_container()


@pytest.fixture
def config():
    return load_bot_config(CONFIG_PATH)


@pytest.fixture
def translator():
    return JsonTranslator(LOCALES_DIR, default_language="uz")
