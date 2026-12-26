"""Admin web API under /api/v1/admin. Owners only: cookie session issued through the bot's /admin link."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable, Mapping
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Query, Request, Response

from acnet.application.admins import SESSION_TTL
from acnet.application.context import display_name
from acnet.container import Container
from acnet.domain.admin import AdminRecipient
from acnet.domain.custom_domain import CustomDomain, CustomDomainStatus
from acnet.domain.errors import Forbidden, Unauthorized
from acnet.domain.institution import Institution, InstitutionStatus
from acnet.domain.mailbox import Mailbox, MailboxStatus
from acnet.domain.outbound import OutboundRequest, OutboundStatus
from acnet.domain.transfer import Transfer, TransferStatus
from acnet.domain.user import User
from acnet.interfaces.http.routes import Ctx
from acnet.interfaces.http.schemas import AdminSessionIn, DecideIn, ReassignIn, RecipientIn, SlugIn
from acnet.interfaces.http.views import institution_view

COOKIE = "acnet_admin"
COOKIE_PATH = "/api/v1/admin"
SAFE_METHODS = frozenset({"GET", "HEAD"})


def _allowed_origin(c: Container) -> str:
    parts = urlsplit(c.settings.admin_origin or c.config.brand.admin_url)
    return f"{parts.scheme}://{parts.netloc}"


async def guard(request: Request, response: Response, c: Ctx) -> None:
    """CSRF checks for writes; runs for every admin route, the login exchange included."""
    response.headers["Cache-Control"] = "no-store"
    if request.method in SAFE_METHODS:
        return
    if request.headers.get("X-Acnet-Admin") != "1":
        raise Forbidden("missing X-Acnet-Admin header")
    origin = request.headers.get("Origin")
    if origin is not None and origin != _allowed_origin(c):
        raise Forbidden("bad origin")


async def current_owner(request: Request, c: Ctx) -> int:
    session = request.cookies.get(COOKIE)
    if not session:
        raise Unauthorized("sign in with /admin in the bot")
    return await c.admin_login.authenticate(session)


Owner = Annotated[int, Depends(current_owner)]
Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
Search = Annotated[str, Query(max_length=100)]

router = APIRouter(prefix=COOKIE_PATH, dependencies=[Depends(guard)])


# --- session ----------------------------------------------------------------


def _client_ip(request: Request) -> str:
    # Only Caddy reaches this port; the last X-Forwarded-For entry is the address it saw.
    forwarded = request.headers.get("X-Forwarded-For", "").rpartition(",")[2].strip()
    return forwarded or (request.client.host if request.client else "")


@router.post("/session")
async def create_session(body: AdminSessionIn, request: Request, response: Response, c: Ctx) -> dict:
    c.admin_login_limiter.hit(_client_ip(request))
    session, telegram_id = await c.admin_login.exchange(body.token)
    response.set_cookie(
        COOKIE,
        session,
        max_age=int(SESSION_TTL.total_seconds()),
        path=COOKIE_PATH,
        secure=c.settings.admin_cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return {"telegram_id": telegram_id}


@router.get("/session")
async def get_session(owner: Owner) -> dict:
    return {"telegram_id": owner}


@router.delete("/session", status_code=204)
async def delete_session(request: Request, c: Ctx) -> Response:
    if session := request.cookies.get(COOKIE):
        await c.admin_login.logout(session)
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE, path=COOKIE_PATH, secure=c.settings.admin_cookie_secure, httponly=True, samesite="strict"
    )
    return response


@router.get("/summary")
async def summary(c: Ctx, owner: Owner) -> dict:
    store = c.store
    counts = await asyncio.gather(
        store.institutions.count(InstitutionStatus.PENDING),
        store.mailboxes.count(MailboxStatus.PENDING_ADMIN),
        store.transfers.count(TransferStatus.PENDING),
        store.outbound.count(OutboundStatus.PENDING),
        store.custom_domains.count(CustomDomainStatus.PENDING_ADMIN),
        store.users.count(),
    )
    return dict(zip(("institutions", "mailboxes", "transfers", "outbound", "domains", "users"), counts, strict=True))


# --- rows: every builder loads the referenced users/institutions in one query ---


def _ref(user_id: str, users: Mapping[str, User]) -> dict:
    user = users.get(user_id)
    return {"id": user_id, "telegram_id": user.telegram_id if user else 0, "name": display_name(user)}


async def _institution_rows(c: Container, items: Iterable[Institution]) -> list[dict]:
    items = list(items)
    counts = await c.store.users.count_by_institution({i.id for i in items})
    return [
        {
            **institution_view(i),
            "source_host": c.deps.source_host(i.provider, i.external_id),
            "created_at": i.created_at.isoformat(),
            "users": counts.get(i.id, 0),
        }
        for i in items
    ]


async def _mailbox_rows(c: Container, items: Iterable[Mailbox]) -> list[dict]:
    items = list(items)
    users, institutions = await asyncio.gather(
        c.store.users.get_many({m.owner_id for m in items}),
        c.store.institutions.get_many({m.institution_id for m in items}),
    )
    return [_mailbox_row(m, users, institutions.get(m.institution_id)) for m in items]


def _mailbox_row(m: Mailbox, users: Mapping[str, User], institution: Institution | None) -> dict:
    domain = m.domain
    if domain is None and m.status is MailboxStatus.PENDING_ADMIN and institution is not None:
        domain = institution.domain  # what the address will be once approved
    return {
        "id": m.id,
        "address": f"{m.local_part}@{domain}" if domain else None,
        "local_part": m.local_part,
        "domain": domain,
        "kind": str(m.kind),
        "status": str(m.status),
        "created_at": m.created_at.isoformat(),
        "owner": _ref(m.owner_id, users),
        "institution_name": institution.name if institution is not None else "",
    }


async def _transfer_rows(c: Container, items: Iterable[Transfer]) -> list[dict]:
    items = list(items)
    users = await c.store.users.get_many({i for t in items for i in (t.from_user_id, t.to_user_id)})
    return [
        {
            "id": t.id,
            "address": t.address,
            "from": _ref(t.from_user_id, users),
            "to": _ref(t.to_user_id, users),
            "message": t.message,
            "owner_decision": str(t.owner_decision),
            "admin_decision": str(t.admin_decision),
            "status": str(t.status),
            "created_at": t.created_at.isoformat(),
        }
        for t in items
    ]


async def _outbound_rows(c: Container, items: Iterable[OutboundRequest]) -> list[dict]:
    items = list(items)
    users = await c.store.users.get_many({o.owner_id for o in items})
    return [
        {
            "id": o.id,
            "mailbox_address": o.mailbox_address,
            "sender": _ref(o.owner_id, users) | ({"name": o.sender_name} if o.sender_name is not None else {}),
            "to": o.to,
            "subject": o.subject,
            "body": o.body,
            "files": [{"name": f.name, "size": f.size} for f in o.files],
            "status": str(o.status),
            "created_at": o.created_at.isoformat(),
        }
        for o in items
    ]


async def _domain_rows(c: Container, items: Iterable[CustomDomain]) -> list[dict]:
    items = list(items)
    users = await c.store.users.get_many({d.owner_id for d in items})
    return [
        {
            "id": d.id,
            "domain": d.domain,
            "scope": str(d.scope),
            "status": str(d.status),
            "owner": _ref(d.owner_id, users),
            "created_at": d.created_at.isoformat(),
        }
        for d in items
    ]


# --- institutions -------------------------------------------------------------


@router.get("/institutions")
async def list_institutions(c: Ctx, owner: Owner, status: InstitutionStatus | None = None) -> list[dict]:
    return await _institution_rows(c, await c.store.institutions.list_recent(status))


@router.post("/institutions/{institution_id}/domain")
async def set_institution_domain(institution_id: str, body: SlugIn, c: Ctx, owner: Owner) -> dict:
    return (await _institution_rows(c, [await c.set_institution_domain(owner, institution_id, body.slug)]))[0]


@router.post("/institutions/{institution_id}/reject")
async def reject_institution(institution_id: str, c: Ctx, owner: Owner) -> dict:
    return (await _institution_rows(c, [await c.reject_institution(owner, institution_id)]))[0]


# --- mailboxes ------------------------------------------------------------------


@router.get("/mailboxes")
async def list_mailboxes(
    c: Ctx,
    owner: Owner,
    status: MailboxStatus | None = None,
    q: Search = "",
    limit: Limit = 50,
    offset: Offset = 0,
) -> dict:
    owner_ids: set[str] = set()
    if q.strip():
        matching, _ = await c.store.users.search(q, limit=200)
        owner_ids = {u.id for u in matching}
    items, total = await c.store.mailboxes.search(q, status=status, owner_ids=owner_ids, limit=limit, offset=offset)
    return {"items": await _mailbox_rows(c, items), "total": total}


@router.post("/mailboxes/{mailbox_id}/decide")
async def decide_mailbox(mailbox_id: str, body: DecideIn, c: Ctx, owner: Owner) -> dict:
    return (await _mailbox_rows(c, [await c.decide_mailbox(owner, mailbox_id, body.approve)]))[0]


@router.post("/mailboxes/{mailbox_id}/reassign")
async def reassign_mailbox(mailbox_id: str, body: ReassignIn, c: Ctx, owner: Owner) -> dict:
    return (await _mailbox_rows(c, [await c.reassign_mailbox(owner, mailbox_id, body.telegram_id)]))[0]


# --- transfers, outbound, custom domains ------------------------------------------


@router.get("/transfers")
async def list_transfers(c: Ctx, owner: Owner, status: TransferStatus | None = None) -> list[dict]:
    return await _transfer_rows(c, await c.store.transfers.list_recent(status))


@router.post("/transfers/{transfer_id}/decide")
async def decide_transfer(transfer_id: str, body: DecideIn, c: Ctx, owner: Owner) -> dict:
    return (await _transfer_rows(c, [await c.decide_transfer(owner, transfer_id, body.approve)]))[0]


@router.get("/outbound")
async def list_outbound(c: Ctx, owner: Owner, status: OutboundStatus | None = None) -> list[dict]:
    return await _outbound_rows(c, await c.store.outbound.list_recent(status))


@router.post("/outbound/{outbound_id}/decide")
async def decide_outbound(outbound_id: str, body: DecideIn, c: Ctx, owner: Owner) -> dict:
    return (await _outbound_rows(c, [await c.decide_outbound(owner, outbound_id, body.approve)]))[0]


@router.get("/domains")
async def list_domains(c: Ctx, owner: Owner, status: CustomDomainStatus | None = None) -> list[dict]:
    return await _domain_rows(c, await c.store.custom_domains.list_recent(status))


@router.post("/domains/{domain_id}/decide")
async def decide_domain(domain_id: str, body: DecideIn, c: Ctx, owner: Owner) -> dict:
    return (await _domain_rows(c, [await c.decide_custom_domain(owner, domain_id, body.approve)]))[0]


# --- users and recipients -----------------------------------------------------------


@router.get("/users")
async def list_users(c: Ctx, owner: Owner, q: Search = "", limit: Limit = 50, offset: Offset = 0) -> dict:
    by_address = await c.store.mailboxes.owners_matching(q) if q.strip() else ()
    users, total = await c.store.users.search(q, also_ids=by_address, limit=limit, offset=offset)
    mailboxes, institutions = await asyncio.gather(
        c.store.mailboxes.list_by_owners({u.id for u in users}),
        c.store.institutions.get_many({u.institution_id for u in users if u.institution_id}),
    )
    addresses: dict[str, list[str]] = {}
    for mailbox in mailboxes:
        if mailbox.address and mailbox.is_active:
            addresses.setdefault(mailbox.owner_id, []).append(mailbox.address)
    return {
        "items": [
            {
                "id": u.id,
                "telegram_id": u.telegram_id,
                "name": display_name(u),
                "verified": u.verified,
                "provider": u.provider,
                "institution_name": institutions[u.institution_id].name if u.institution_id in institutions else None,
                "addresses": addresses.get(u.id, []),
            }
            for u in users
        ],
        "total": total,
    }


def _recipient_view(recipient: AdminRecipient) -> dict:
    return {
        "telegram_id": recipient.telegram_id,
        "label": recipient.label,
        "owner": False,
        "added_at": recipient.added_at.isoformat(),
    }


@router.get("/recipients")
async def list_recipients(c: Ctx, owner: Owner) -> list[dict]:
    owner_ids = c.settings.admin_ids
    names = {u.telegram_id: display_name(u) for u in await c.store.users.list_by_telegram_ids(owner_ids)}
    owners = [{"telegram_id": i, "label": names.get(i, ""), "owner": True, "added_at": None} for i in owner_ids]
    recipients = await c.store.admin_recipients.list_all()
    return owners + [_recipient_view(r) for r in recipients if r.telegram_id not in owner_ids]


@router.post("/recipients")
async def add_recipient(body: RecipientIn, c: Ctx, owner: Owner) -> dict:
    return _recipient_view(await c.manage_recipients.add(owner, body.telegram_id, body.label))


@router.delete("/recipients/{telegram_id}", status_code=204)
async def remove_recipient(telegram_id: int, c: Ctx, owner: Owner) -> Response:
    await c.manage_recipients.remove(owner, telegram_id)
    return Response(status_code=204)
