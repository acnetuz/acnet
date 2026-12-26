"""Telegram Mini App authentication: `Authorization: tma <initData>` (WebApp data signature check)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl

from fastapi import Header, Request

from acnet.application.context import new_id, utcnow
from acnet.domain.errors import DuplicateRecord, Unauthorized
from acnet.domain.user import User

MAX_AGE_SECONDS = 86400


@dataclass(frozen=True, slots=True)
class InitData:
    telegram_id: int
    language_code: str | None


def parse_init_data(raw: str, bot_token: str, *, now: int) -> InitData:
    """Verify Telegram's HMAC over the sorted data-check-string and its freshness."""
    if not bot_token:
        raise Unauthorized("bot token not configured")
    fields = dict(parse_qsl(raw, keep_blank_values=True))
    received = fields.pop("hash", None)
    if not received:
        raise Unauthorized("missing signature")
    check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        raise Unauthorized("bad signature")
    try:
        auth_date = int(fields.get("auth_date", ""))
        user = json.loads(fields.get("user", ""))
        telegram_id = int(user["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise Unauthorized("malformed init data") from exc
    if now - auth_date > MAX_AGE_SECONDS:
        raise Unauthorized("init data expired")
    language = user.get("language_code")
    return InitData(telegram_id=telegram_id, language_code=language if isinstance(language, str) else None)


@dataclass(frozen=True, slots=True)
class Caller:
    telegram_id: int
    user: User


async def current_caller(request: Request, authorization: str | None = Header(default=None)) -> Caller:
    container = request.app.state.container
    if not authorization or not authorization.startswith("tma "):
        raise Unauthorized("missing authorization")
    init = parse_init_data(authorization[4:], container.settings.bot_token, now=int(time.time()))
    user = await container.store.users.get_by_telegram_id(init.telegram_id)
    if user is None:
        locale = init.language_code if init.language_code in container.config.languages else None
        user = User(
            id=new_id(),
            telegram_id=init.telegram_id,
            created_at=utcnow(),
            locale=locale or container.config.default_language,
        )
        try:
            await container.store.users.save(user)
        except DuplicateRecord:
            # The mini app opens with parallel requests; another one registered this user first.
            user = await container.store.users.get_by_telegram_id(init.telegram_id) or user
    return Caller(telegram_id=init.telegram_id, user=user)
