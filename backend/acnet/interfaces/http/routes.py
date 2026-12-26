"""REST routes under /api/v1. Use cases do all rules; routes parse, call, and serialize."""

from __future__ import annotations

import asyncio
import hmac
from pathlib import Path
from typing import Annotated, Literal

from aiogram.types import Update
from fastapi import APIRouter, Depends, Query, Request, Response
from python_multipart.multipart import parse_options_header

from acnet.container import Container
from acnet.domain.custom_domain import CustomDomainStatus
from acnet.domain.errors import NotFound, Unauthorized, ValidationFailed
from acnet.domain.mailbox import MailboxKind
from acnet.domain.names import Name
from acnet.interfaces.http.auth import Caller, current_caller
from acnet.interfaces.http.schemas import DomainIn, ForwardingCodeIn, ForwardingIn, MailboxIn, ProfileIn, RespondIn, VerifyIn
from acnet.interfaces.http.upload import OutboundUpload
from acnet.interfaces.http.views import (
    custom_domain_view,
    forwarding_view,
    mailbox_view,
    me_view,
    outbound_view,
    transfer_view,
)

router = APIRouter(prefix="/api/v1")
CHUNK_BYTES = 64 * 1024
LEGAL_OVERHEAD_BYTES = 1_000_000


def get_container(request: Request) -> Container:
    return request.app.state.container


Ctx = Annotated[Container, Depends(get_container)]
Who = Annotated[Caller, Depends(current_caller)]


async def _me(c: Container, caller: Caller) -> dict:
    user = caller.user
    institution = await c.store.institutions.get(user.institution_id) if user.institution_id else None
    return me_view(user, institution)


async def _names(c: Container, user_ids: set[str]) -> dict[str, str]:
    users = await c.store.users.get_many(user_ids)
    return {
        user_id: f"{user.original_name.first} {user.original_name.last}"
        for user_id, user in users.items()
        if user.original_name is not None
    }

# --- public ---------------------------------------------------------------


@router.get("/config")
async def public_config(c: Ctx) -> dict:
    cfg = c.config
    return {
        "brand": cfg.brand.model_dump(exclude={"bot_photo"}),
        "languages": sorted(cfg.languages),
        "default_language": cfg.default_language,
        "providers": [
            {"id": key, "title": provider.title}
            for key, provider in cfg.providers.items()
            if provider.enabled
        ],
        "limits": cfg.limits.model_dump(),
    }


@router.get("/legal/{doc}")
async def legal(
    c: Ctx,
    doc: Literal["tos", "privacy"],
    lang: str | None = Query(default=None),
) -> dict:
    if lang is not None and lang not in c.config.languages:
        raise ValidationFailed("unsupported language", code="invalid_language")
    wanted = lang or c.config.default_language
    base = Path(c.settings.legal_dir)
    for candidate in (wanted, c.config.default_language):
        path = base / f"{doc}.{candidate}.md"
        if path.is_file():
            return {"doc": doc, "lang": candidate, "markdown": path.read_text(encoding="utf-8")}
    raise NotFound("legal document not found", code="not_found")


@router.get("/providers")
async def providers(c: Ctx) -> list[dict]:
    return [
        {"id": key, "title": provider.title}
        for key, provider in c.config.providers.items()
        if provider.enabled
    ]


# --- profile and verification ---------------------------------------------


@router.get("/me")
async def me(c: Ctx, caller: Who) -> dict:
    return await _me(c, caller)


@router.patch("/me")
async def update_me(body: ProfileIn, c: Ctx, caller: Who) -> dict:
    display = None
    if body.display_name is not None:
        display = Name(first=body.display_name.first, last=body.display_name.last)
    await c.update_profile(caller.telegram_id, display_name=display, locale=body.locale)
    return await _me_fresh(c, caller.telegram_id)


@router.post("/verify")
async def verify(body: VerifyIn, c: Ctx, caller: Who) -> dict:
    c.verify_limiter.hit(caller.telegram_id)
    await c.verify_user(
        caller.telegram_id,
        provider=body.provider,
        login=body.login,
        password=body.password,
        hemis_university=body.hemis_university,
    )
    return await _me_fresh(c, caller.telegram_id)


async def _me_fresh(c: Container, telegram_id: int) -> dict:
    user = await c.store.users.get_by_telegram_id(telegram_id)
    if user is None:
        raise NotFound("user not found", code="not_found")
    institution = await c.store.institutions.get(user.institution_id) if user.institution_id else None
    return me_view(user, institution)


# --- mailboxes and transfers ----------------------------------------------


@router.get("/mailboxes")
async def list_mailboxes(c: Ctx, caller: Who) -> list[dict]:
    return [mailbox_view(m) for m in await c.store.mailboxes.list_by_owner(caller.user.id)]


@router.post("/mailboxes")
async def request_mailbox(body: MailboxIn, c: Ctx, caller: Who) -> dict:
    c.mailbox_limiter.hit(caller.telegram_id)
    result = await c.request_mailbox(
        caller.telegram_id,
        kind=MailboxKind(body.kind),
        local_part=body.local_part,
        message=body.message,
    )
    transfer = None
    if result.transfer is not None:
        names = await _names(c, {result.transfer.from_user_id, result.transfer.to_user_id})
        transfer = transfer_view(result.transfer, caller.user.id, names)
    mailbox = mailbox_view(result.mailbox) if result.mailbox is not None else None
    return {"mailbox": mailbox, "transfer": transfer}


@router.delete("/mailboxes/{mailbox_id}", status_code=204)
async def delete_mailbox(mailbox_id: str, c: Ctx, caller: Who) -> Response:
    await c.delete_mailbox(caller.telegram_id, mailbox_id)
    return Response(status_code=204)


@router.get("/transfers")
async def list_transfers(c: Ctx, caller: Who) -> list[dict]:
    transfers = list(await c.store.transfers.list_for_user(caller.user.id))
    user_ids = {t.from_user_id for t in transfers} | {t.to_user_id for t in transfers}
    names = await _names(c, user_ids)
    return [transfer_view(t, caller.user.id, names) for t in transfers]


@router.post("/transfers/{transfer_id}/respond")
async def respond_transfer(transfer_id: str, body: RespondIn, c: Ctx, caller: Who) -> dict:
    transfer = await c.respond_transfer(caller.telegram_id, transfer_id, body.accept)
    names = await _names(c, {transfer.from_user_id, transfer.to_user_id})
    return transfer_view(transfer, caller.user.id, names)


# --- forwarding to a personal address --------------------------------------


@router.get("/forwarding")
async def get_forwarding(c: Ctx, caller: Who) -> dict | None:
    forwarding = await c.manage_forwarding.get(caller.telegram_id)
    return forwarding_view(forwarding) if forwarding is not None else None


@router.put("/forwarding")
async def set_forwarding(body: ForwardingIn, c: Ctx, caller: Who) -> dict:
    return forwarding_view(await c.manage_forwarding.set(caller.telegram_id, body.email))


@router.post("/forwarding/verify")
async def verify_forwarding(body: ForwardingCodeIn, c: Ctx, caller: Who) -> dict:
    return forwarding_view(await c.manage_forwarding.verify(caller.telegram_id, body.code))


@router.post("/forwarding/resend")
async def resend_forwarding(c: Ctx, caller: Who) -> dict:
    return forwarding_view(await c.manage_forwarding.resend(caller.telegram_id))


@router.delete("/forwarding", status_code=204)
async def delete_forwarding(c: Ctx, caller: Who) -> Response:
    await c.manage_forwarding.remove(caller.telegram_id)
    return Response(status_code=204)


# --- outbound -------------------------------------------------------------


@router.get("/outbound")
async def list_outbound(c: Ctx, caller: Who) -> list[dict]:
    return [outbound_view(o) for o in await c.store.outbound.list_by_owner(caller.user.id)]


@router.post("/outbound")
async def submit_outbound(request: Request, c: Ctx, caller: Who) -> dict:
    """Multipart body: text fields first, then `files` parts, streamed to the relay without spooling."""
    c.outbound_limiter.hit(caller.telegram_id)
    limits = c.config.limits
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limits.outbound_max_bytes + LEGAL_OVERHEAD_BYTES:
        raise ValidationFailed("payload too large", code="payload_too_large")
    _, params = parse_options_header(request.headers.get("content-type", "").encode())
    boundary = params.get(b"boundary")
    if not boundary:
        raise ValidationFailed("multipart body required", code="invalid_multipart")
    task: asyncio.Task | None = None

    def start() -> None:
        nonlocal task
        task = asyncio.create_task(c.submit_outbound(caller.telegram_id, **upload.submit_kwargs()))
        task.add_done_callback(lambda _: upload.abort())

    upload = OutboundUpload(boundary, limits, on_ready=start)
    try:
        async for chunk in request.stream():
            await upload.feed(chunk)
            if task is not None and task.done():
                break
        if task is None:
            start()
        if not task.done():
            upload.finish()
        outbound = await task
    except Exception as exc:
        upload.fail(exc)
        if task is not None:
            await asyncio.wait([task])  # let the use case record the abort before responding
        raise
    finally:
        if task is not None and not task.done():
            task.cancel()
    return outbound_view(outbound)


# --- custom domains -------------------------------------------------------


@router.get("/domains")
async def list_domains(c: Ctx, caller: Who) -> list[dict]:
    domains = await c.store.custom_domains.list_by_owner(caller.user.id)
    return [custom_domain_view(d, c.config.brand.mx_host) for d in domains]


@router.post("/domains")
async def add_domain(body: DomainIn, c: Ctx, caller: Who) -> dict:
    domain = await c.add_custom_domain(caller.telegram_id, domain=body.domain, scope=body.scope)
    return custom_domain_view(domain, c.config.brand.mx_host)


@router.post("/domains/{domain_id}/check")
async def check_domain(domain_id: str, c: Ctx, caller: Who) -> dict:
    domain = await c.check_custom_domain(caller.telegram_id, domain_id)
    return custom_domain_view(domain, c.config.brand.mx_host)


# --- telegram webhook and caddy on-demand TLS -----------------------------


@router.post("/telegram/webhook")
async def telegram_webhook(request: Request, c: Ctx) -> dict:
    provided = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    expected = c.settings.webhook_secret
    if not expected or not hmac.compare_digest(provided.encode(), expected.encode()):
        raise Unauthorized("bad webhook secret")
    bot = request.app.state.bot
    update = Update.model_validate(await request.json(), context={"bot": bot})
    await request.app.state.dispatcher.feed_update(bot, update)
    return {"ok": True}


@router.get("/internal/tls-ask")
async def tls_ask(domain: str, c: Ctx) -> Response:
    host = domain.strip().lower().rstrip(".")
    brand = c.config.brand
    own = {f"{name}.{brand.root_domain}" for name in ("www", "app", "admin", "status")}
    if host in own | {brand.root_domain, brand.mx_host}:
        return Response(status_code=200)
    institution = await c.store.institutions.find_by_domain(host)
    if institution is not None and institution.is_active:
        return Response(status_code=200)
    custom = await c.store.custom_domains.find_open_by_domain(host)
    if custom is not None and custom.status is CustomDomainStatus.ACTIVE:
        return Response(status_code=200)
    return Response(status_code=404)
