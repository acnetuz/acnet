"""Use cases: custom domains (rule 8)."""

from __future__ import annotations

import secrets

from acnet.application.context import Deps, Notify, new_id, require_admin, require_verified
from acnet.domain.custom_domain import CustomDomain, CustomDomainStatus, DomainScope, normalize_domain
from acnet.domain.errors import AlreadyDecided, Conflict, Forbidden, NotFound


class AddCustomDomain:
    def __init__(self, deps: Deps) -> None:
        self._d = deps

    async def __call__(self, telegram_id: int, *, domain: str, scope: str) -> CustomDomain:
        user = await require_verified(self._d, telegram_id)
        clean = normalize_domain(domain, root_domain=self._d.root_domain)
        domain_scope = DomainScope(scope)
        if await self._d.custom_domains.find_open_by_domain(clean) is not None:
            raise Conflict("domain already requested", code="domain_taken")
        record = CustomDomain(
            id=new_id(),
            owner_id=user.id,
            domain=clean,
            scope=domain_scope,
            token=secrets.token_hex(16),
            created_at=self._d.now(),
            institution_id=user.institution_id if domain_scope is DomainScope.INSTITUTION else None,
        )
        await self._d.custom_domains.save(record)
        return record


class CheckCustomDomain:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, telegram_id: int, domain_id: str) -> CustomDomain:
        user = await require_verified(self._d, telegram_id)
        record = await self._d.custom_domains.get(domain_id)
        if record is None:
            raise NotFound("domain not found")
        if record.owner_id != user.id:
            raise Forbidden("not your domain")
        if record.status is not CustomDomainStatus.PENDING_DNS:
            return record
        result = await self._d.dns.check(record.domain, token=record.token)
        record = record.dns_checked(passed=result.mx_ok and result.txt_ok)
        if record.status is CustomDomainStatus.PENDING_ADMIN:
            if not await self._d.custom_domains.replace_if(record, status=CustomDomainStatus.PENDING_DNS):
                return await self._d.custom_domains.get(domain_id) or record  # a parallel check got here first
            await self._notify.admins(
                "admin.domain_request",
                buttons=[[("btn.approve", f"dom:approve:{record.id}"), ("btn.deny", f"dom:deny:{record.id}")]],
                domain=record.domain,
                scope=record.scope.value,
                requester_name=user.display_name.first if user.display_name else "",
                domain_id=record.id,
            )
        return record


class DecideCustomDomain:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, admin_telegram_id: int, domain_id: str, approve: bool) -> CustomDomain:
        await require_admin(self._d, admin_telegram_id)
        record = await self._d.custom_domains.get(domain_id)
        if record is None:
            raise NotFound("domain not found")
        record = record.admin_decide(approve)
        if not await self._d.custom_domains.replace_if(record, status=CustomDomainStatus.PENDING_ADMIN):
            raise AlreadyDecided("domain already decided")
        owner = await self._d.users.get_by_id(record.owner_id)
        if owner is not None:
            key = "user.domain_active" if approve else "user.domain_rejected"
            await self._notify.user(owner, owner.telegram_id, key, domain=record.domain)
        return record
