"""Use cases: admin decisions on institutions (rule 2)."""

from __future__ import annotations

from acnet.application.context import Deps, Notify, require_admin
from acnet.domain.errors import Conflict, DuplicateRecord, InvalidState, NotFound
from acnet.domain.institution import Institution, InstitutionStatus
from acnet.domain.mailbox import MailboxStatus
from acnet.domain.names import validate_slug


async def _claim(deps: Deps, decided: Institution) -> None:
    if not await deps.institutions.replace_if(decided, status=InstitutionStatus.PENDING):
        raise InvalidState("institution is not pending", code="institution_not_pending")


def _announce(deps: Deps, notify: Notify, institution: Institution, key: str, **params: object) -> None:
    """Tells every user of the institution. A large school takes minutes, so the decision does not wait."""

    async def tell_all() -> None:
        for user in await deps.users.list_by_institution(institution.id):
            await notify.user(user, user.telegram_id, key, **params)

    deps.notices.submit("institution notices", tell_all, key=institution.id)


class SetInstitutionDomain:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, admin_telegram_id: int, institution_id: str, slug: str) -> Institution:
        await require_admin(self._d, admin_telegram_id)
        clean = validate_slug(slug, self._d.reserved_slugs)
        institution = await self._get(institution_id)
        domain = f"{clean}.{self._d.root_domain}"
        if await self._d.institutions.find_by_domain(domain) is not None:
            raise Conflict("slug already taken", code="slug_taken")
        institution = institution.set_domain(clean, self._d.root_domain)
        try:
            await _claim(self._d, institution)
        except DuplicateRecord as exc:
            raise Conflict("slug already taken", code="slug_taken") from exc

        # Mailboxes waiting for the institution domain (rule 3) activate with it.
        for mailbox in await self._d.mailboxes.list_by_institution(
            institution.id, MailboxStatus.PENDING_DOMAIN
        ):
            await self._d.mailboxes.replace_if(
                mailbox.activate_on_domain(domain), status=MailboxStatus.PENDING_DOMAIN
            )

        _announce(self._d, self._notify, institution, "user.institution_active", domain=domain)
        return institution

    async def _get(self, institution_id: str) -> Institution:
        institution = await self._d.institutions.get(institution_id)
        if institution is None:
            raise NotFound("institution not found")
        return institution


class RejectInstitution:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(self, admin_telegram_id: int, institution_id: str) -> Institution:
        await require_admin(self._d, admin_telegram_id)
        institution = await self._d.institutions.get(institution_id)
        if institution is None:
            raise NotFound("institution not found")
        institution = institution.reject()
        await _claim(self._d, institution)
        _announce(
            self._d, self._notify, institution, "user.institution_rejected", institution_name=institution.name
        )
        return institution
