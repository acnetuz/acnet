from __future__ import annotations

from datetime import UTC, datetime

from acnet.domain.errors import NotFound
from acnet.domain.user import User
from acnet.interfaces.bot.commands import locale_for, start_keyboard_url, legal_url


async def _store_user(container, telegram_id: int, locale: str) -> None:
    await container.store.users.save(
        User(id=f"u{telegram_id}", telegram_id=telegram_id, created_at=datetime.now(UTC), locale=locale)
    )


async def test_locale_comes_from_registered_user_first(container):
    await _store_user(container, 10, "ru")
    assert await locale_for(container, 10, "en") == "ru"


async def test_unregistered_user_uses_telegram_language_when_supported(container):
    assert await locale_for(container, 11, "ky-KG") == "ky"


async def test_unsupported_telegram_language_falls_back_to_default(container):
    assert await locale_for(container, 12, "fr") == container.config.default_language


async def test_no_telegram_language_falls_back_to_default(container):
    assert await locale_for(container, 13, None) == container.config.default_language


def test_web_app_url_is_taken_from_brand_config(container):
    assert start_keyboard_url(container) == container.config.brand.app_url


def test_legal_url_uses_site_and_locale(container):
    url = legal_url(container, "privacy", "kk")
    assert url == f"{container.config.brand.site_url}/kk/privacy"
