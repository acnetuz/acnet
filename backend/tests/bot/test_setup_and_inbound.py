from __future__ import annotations

import inspect
from datetime import UTC, datetime

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.methods import GetMe

from acnet.application.ports import NotifyRejected
from acnet.domain.user import User
from acnet.infrastructure.background import BackgroundJobs
from acnet.interfaces.bot.inbound import format_inbound, make_deliver
from acnet.interfaces.bot.setup import configure_bot
from acnet.interfaces.smtp.handler import ParsedInbound
from tests.bot.conftest import FakeForward, make_container


class FailingError(TelegramAPIError):
    def __init__(self, name: str) -> None:
        super().__init__(method=GetMe(), message=f"boom {name}")


class FakeBot:
    def __init__(self, fail_on: set[str] | None = None) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.fail_on = fail_on or set()

    def __getattr__(self, name):
        signature = inspect.signature(getattr(Bot, name))

        async def method(**kwargs):
            signature.bind(self, **kwargs)  # TypeError for parameters aiogram does not have
            self.calls.append((name, kwargs))
            if name in self.fail_on:
                raise FailingError(name)

        return method


async def test_configure_bot_sets_webhook_with_secret_and_no_drop():
    container = make_container()
    bot = FakeBot()
    await configure_bot(bot, container.config, container.settings)
    webhook = next(kw for name, kw in bot.calls if name == "set_webhook")
    assert webhook["url"] == "https://app.example.test/api/v1/telegram/webhook"
    assert webhook["secret_token"] == "s3cret"
    assert webhook["drop_pending_updates"] is False


async def test_configure_bot_sets_web_app_menu_button_to_app_url():
    container = make_container()
    bot = FakeBot()
    await configure_bot(bot, container.config, container.settings)
    menu = next(kw for name, kw in bot.calls if name == "set_chat_menu_button")
    assert menu["menu_button"].web_app.url == container.config.brand.app_url


async def test_configure_bot_sets_localized_profile_skipping_kaa_with_default_fallback():
    container = make_container()
    bot = FakeBot()
    await configure_bot(bot, container.config, container.settings)
    names = [kw for name, kw in bot.calls if name == "set_my_name"]
    codes = {kw.get("language_code") for kw in names}
    assert "kaa" not in codes
    assert None in codes
    default_name = next(kw for kw in names if kw.get("language_code") is None)
    assert default_name["name"] == container.config.bot["name"][container.config.default_language]
    assert {"set_my_description", "set_my_short_description", "set_my_commands"} <= {n for n, _ in bot.calls}


async def test_configure_bot_survives_telegram_errors():
    container = make_container()
    bot = FakeBot(fail_on={"set_webhook", "set_my_name"})
    await configure_bot(bot, container.config, container.settings)  # must not raise
    assert any(name == "set_chat_menu_button" for name, _ in bot.calls)


async def test_configure_bot_is_repeatable():
    container = make_container()
    bot = FakeBot()
    await configure_bot(bot, container.config, container.settings)
    first = len(bot.calls)
    await configure_bot(bot, container.config, container.settings)
    assert len(bot.calls) == 2 * first


async def test_inbound_text_and_attachments_are_relayed_in_recipient_locale(container):
    await container.store.users.save(User(id="u1", telegram_id=77, created_at=datetime.now(UTC), locale="ru"))
    deliver = make_deliver(container)
    parsed = ParsedInbound(
        sender="ali@example.test",
        to="ali@200maktab.acnet.uz",
        subject="Hello",
        text="Body text",
        attachments=[("a.pdf", b"%PDF"), ("b.txt", b"x")],
    )
    await deliver(77, parsed)
    assert len(container.notifier.sent) == 1
    chat_id, text, _ = container.notifier.sent[0]
    assert chat_id == 77
    assert text == format_inbound(container.translator, "ru", parsed)
    assert [(c, n, d) for c, n, d, _ in container.notifier.documents] == [
        (77, "a.pdf", b"%PDF"),
        (77, "b.txt", b"x"),
    ]


async def test_inbound_letter_is_forwarded_in_background_after_telegram(container):
    parsed = ParsedInbound(sender="s@x.test", to="t", subject="S", text="x", attachments=[("a.txt", b"1")], raw=b"raw")
    await make_deliver(container)(77, parsed)
    await container.background.drain()
    assert container.forward_inbound.calls == [
        ((77,), {"sender": "s@x.test", "subject": "S", "text": "x", "attachments": [("a.txt", b"1")], "raw": b"raw"})
    ]


async def test_already_forwarded_letter_is_not_forwarded_again(container):
    parsed = ParsedInbound(sender="s@x.test", to="t", subject="S", text="x", already_forwarded=True)
    await make_deliver(container)(77, parsed)
    await container.background.drain()
    assert len(container.notifier.sent) == 1
    assert container.forward_inbound.calls == []


async def test_telegram_failure_propagates_and_nothing_is_forwarded(container):
    async def down(chat_id, text, buttons=()):
        raise FailingError("send")

    container.notifier.send = down
    with pytest.raises(FailingError):
        await make_deliver(container)(77, ParsedInbound(sender="s", to="t", subject="S", text="x"))
    await container.background.drain()
    assert container.forward_inbound.calls == []


async def test_failed_forward_does_not_fail_delivery(container):
    container.forward_inbound = FakeForward(error=RuntimeError("smtp down"))
    await make_deliver(container)(77, ParsedInbound(sender="s", to="t", subject="S", text="x"))
    await container.background.drain()
    assert len(container.notifier.sent) == 1
    assert container.forward_inbound.dropped == [(77, {"sender": "s", "subject": "S"})]


async def test_full_forward_queue_tells_the_user(container):
    container.background = BackgroundJobs(max_bytes=3)
    await make_deliver(container)(77, ParsedInbound(sender="s", to="t", subject="S", text="x", raw=b"1234"))
    assert container.forward_inbound.calls == []
    assert container.forward_inbound.dropped == [(77, {"sender": "s", "subject": "S"})]


async def test_letters_of_users_without_forwarding_are_not_queued(container):
    container.forward_inbound = FakeForward(enabled=False)
    await make_deliver(container)(77, ParsedInbound(sender="s", to="t", subject="S", text="x"))
    await container.background.drain()
    assert container.forward_inbound.calls == [] and container.forward_inbound.dropped == []


async def test_refused_attachment_is_noted_and_the_rest_arrives(container, translator):
    send = container.notifier.send_document_bytes

    async def picky(chat_id, name, data, caption=None):
        if name == "bad.bin":
            raise NotifyRejected("TelegramBadRequest")
        await send(chat_id, name, data, caption)

    container.notifier.send_document_bytes = picky
    parsed = ParsedInbound(
        sender="s", to="t", subject="S", text="x", attachments=[("bad.bin", b"1"), ("ok.txt", b"2")], skipped=["empty.txt"]
    )
    await make_deliver(container)(77, parsed)
    assert [name for _, name, *_ in container.notifier.documents] == ["ok.txt"]
    texts = [text for _, text, _ in container.notifier.sent]
    assert "empty.txt" in texts[0] and "bad.bin" in texts[1]


async def test_inbound_unknown_chat_uses_default_language(container):
    deliver = make_deliver(container)
    parsed = ParsedInbound(sender="s", to="t", subject="", text="x")
    await deliver(4242, parsed)
    _, text, _ = container.notifier.sent[0]
    assert text == format_inbound(container.translator, container.config.default_language, parsed)


def test_format_truncates_long_body_with_note(translator):
    text = format_inbound(translator, "en", ParsedInbound(sender="s", to="t", subject="S", text="a" * 5000))
    assert "a" * 4000 in text
    assert "a" * 4001 not in text
    assert translator("en", "inbound.truncated", limit=4000) in text


def test_format_empty_body_and_missing_subject_use_placeholders(translator):
    text = format_inbound(translator, "en", ParsedInbound(sender="s", to="t", subject="", text="  "))
    assert translator("en", "inbound.empty_body") in text
    assert translator("en", "inbound.no_subject") in text
