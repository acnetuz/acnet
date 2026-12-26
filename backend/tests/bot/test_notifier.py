"""TelegramNotifier through a real aiogram Bot, so unknown Bot API parameters fail here."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramServerError
from aiogram.methods import SendMessage
from aiogram.types import Chat, Message

from acnet.application.ports import Button, NotifyRejected
from acnet.infrastructure.telegram.notifier import TelegramNotifier


class RecordingSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.calls: list = []

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        return Message(message_id=1, date=datetime.now(UTC), chat=Chat(id=1, type="private"))

    async def stream_content(self, *args, **kwargs):  # pragma: no cover - not used
        yield b""

    async def close(self) -> None:
        pass


def _notifier() -> tuple[TelegramNotifier, RecordingSession]:
    session = RecordingSession()
    return TelegramNotifier(Bot("123:TEST", session=session)), session


async def test_send_disables_link_preview_and_keeps_buttons():
    notifier, session = _notifier()
    await notifier.send(5, "hi https://example.test", [[Button(text="OK", callback_data="mbx:approve:1")]])
    [call] = session.calls
    assert isinstance(call, SendMessage)
    assert call.link_preview_options.is_disabled is True
    assert call.reply_markup.inline_keyboard[0][0].callback_data == "mbx:approve:1"


async def test_long_text_is_split_at_telegram_limit_with_buttons_last():
    notifier, session = _notifier()
    text = "a" * 4095 + "\N{GRINNING FACE}" * 5000
    await notifier.send(5, text, [[Button(text="OK", callback_data="x")]])
    assert "".join(c.text for c in session.calls) == text
    assert all(len(c.text.encode("utf-16-le")) <= 8192 for c in session.calls)
    assert [c.reply_markup is not None for c in session.calls] == [False] * (len(session.calls) - 1) + [True]


async def test_huge_text_never_becomes_a_flood():
    notifier, session = _notifier()
    await notifier.send(5, "a" * 2_000_000, [[Button(text="OK", callback_data="x")]])
    assert len(session.calls) == 4
    assert session.calls[-1].text.endswith("…") and len(session.calls[-1].text) == 4096
    assert session.calls[-1].reply_markup is not None


async def test_flood_wait_retries_only_the_piece_that_was_refused(monkeypatch):
    notifier, session = _notifier()
    sent: list[str] = []
    waits: list[float] = []
    refusals = [30]

    async def make_request(bot, method, timeout=None):
        if sent and refusals:
            raise TelegramRetryAfter(method=method, message="slow down", retry_after=refusals.pop())
        sent.append(method.text)
        return Message(message_id=1, date=datetime.now(UTC), chat=Chat(id=1, type="private"))

    async def sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr("asyncio.sleep", sleep)
    session.make_request = make_request
    text = "a" * 4096 + "b" * 10
    await notifier.send(5, text)
    assert "".join(sent) == text and len(sent) == 2
    assert waits == [30]

    refusals.append(3600)
    with pytest.raises(TelegramRetryAfter):
        await notifier.send(5, "hi")
    assert waits == [30]


async def test_only_permanent_refusals_become_notify_rejected():
    notifier, session = _notifier()

    async def fail_with(error):
        async def make_request(bot, method, timeout=None):
            raise error(method=method, message="no")

        session.make_request = make_request
        await notifier.send(5, "hi")

    with pytest.raises(NotifyRejected):
        await fail_with(TelegramForbiddenError)
    with pytest.raises(TelegramServerError):
        await fail_with(TelegramServerError)
