"""Use cases: identity verification (rule 1) and profile updates."""

from __future__ import annotations

from acnet.application.context import Deps, Notify, new_id
from acnet.application.ports import VerifiedIdentity
from acnet.domain.errors import DuplicateRecord, NotFound, ValidationFailed
from acnet.domain.institution import Institution
from acnet.domain.names import MAX_NAME_LEN, Name, tidy, validate_hemis_university
from acnet.domain.user import User


MAX_INSTITUTION_NAME_LEN = 200


class VerifyUser:
    def __init__(self, deps: Deps) -> None:
        self._d = deps
        self._notify = Notify(deps)

    async def __call__(
        self,
        telegram_id: int,
        *,
        provider: str,
        login: str,
        password: str,
        hemis_university: str | None = None,
    ) -> User:
        """Credentials pass straight to the provider and are never stored or logged."""
        adapter = self._d.identity_providers.get(provider)
        if adapter is None:
            raise ValidationFailed("unknown provider", code="unknown_provider")
        extra: dict[str, str] = {}
        if provider == "hemis":
            if not (hemis_university or "").strip():
                raise ValidationFailed("hemis university required", code="hemis_university_required")
            extra["hemis_university"] = validate_hemis_university(hemis_university)
        identity = await adapter.verify(login, password, extra=extra)

        institution = await self._find_institution(identity)
        if institution is None:
            institution = Institution(
                id=new_id(),
                provider=identity.provider,
                external_id=identity.institution_external_id,
                name=tidy(identity.institution_name, MAX_INSTITUTION_NAME_LEN),
                created_at=self._d.now(),
            )
            try:
                await self._d.institutions.save(institution)
            except DuplicateRecord:
                # Two first users of one institution at once: the other request created and announced it.
                return await self._link(telegram_id, identity, await self._find_institution(identity))
            host = self._d.source_host(identity.provider, identity.institution_external_id)
            await self._notify.admins(
                "admin.new_institution",
                buttons=[[("btn.set_domain", f"inst:setdomain:{institution.id}"), ("btn.reject", f"inst:reject:{institution.id}")]],
                institution_name=institution.name,
                # The host shows which server vouched for this name: anyone can run a "HEMIS" on their own domain.
                provider=f"{identity.provider}, {host}" if host else identity.provider,
                institution_id=institution.id,
            )

        return await self._link(telegram_id, identity, institution)

    async def _find_institution(self, identity: VerifiedIdentity) -> Institution | None:
        return await self._d.institutions.find_by_external(identity.provider, identity.institution_external_id)

    async def _link(self, telegram_id: int, identity: VerifiedIdentity, institution: Institution) -> User:
        user = await self._d.users.get_by_telegram_id(telegram_id)
        if user is None:
            user = User(id=new_id(), telegram_id=telegram_id, created_at=self._d.now())
        user = user.verify(
            provider=identity.provider,
            external_user_id=identity.external_user_id,
            original_name=Name(
                first=tidy(identity.first_name, MAX_NAME_LEN), last=tidy(identity.last_name, MAX_NAME_LEN)
            ),
            institution_id=institution.id,
        )
        await self._d.users.save(user)
        return user


class UpdateProfile:
    def __init__(self, deps: Deps) -> None:
        self._d = deps

    async def __call__(
        self,
        telegram_id: int,
        *,
        display_name: Name | None = None,
        locale: str | None = None,
    ) -> User:
        user = await self._d.users.get_by_telegram_id(telegram_id)
        if user is None:
            raise NotFound("user not found")
        if locale is not None:
            if locale not in self._d.languages:
                raise ValidationFailed("unsupported locale", code="invalid_locale")
            user = user.with_locale(locale)
        if display_name is not None:
            user = user.with_display_name(Name.requested(display_name.first, display_name.last))
        await self._d.users.save(user)
        return user
