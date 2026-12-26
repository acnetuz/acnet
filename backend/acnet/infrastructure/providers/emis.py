"""EMIS (emis.edu.uz API, or the gateway at EMIS_GATEWAY_URL with the same paths).

Login: POST student-profiles/login/ {login, password} -> result.access_token.
Profile: GET student-profiles/profile/ with the raw token in the Authorization header (no Bearer).
"""

from __future__ import annotations

from typing import Any

import httpx

from acnet.application.ports import InvalidCredentials, ProviderUnavailable, VerifiedIdentity
from acnet.infrastructure.providers._http import Reply, send

LOGIN_PATH = "student-profiles/login/"
PROFILE_PATH = "student-profiles/profile/"
_REJECTED = frozenset({400, 401, 403, 422})


class EmisRepository:
    """Raw EMIS calls. Returns replies; deciding what they mean is the service's job."""

    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base = base_url.rstrip("/") + "/"

    async def aclose(self) -> None:
        await self._client.aclose()

    async def login(self, login: str, password: str) -> Reply:
        return await send(
            self._client,
            "POST",
            self._base + LOGIN_PATH,
            json_body={"login": login, "password": password},
        )

    async def profile(self, token: str) -> Reply:
        return await send(self._client, "GET", self._base + PROFILE_PATH, headers={"Authorization": token})


class EmisIdentityProvider:
    id = "emis"

    def __init__(self, repository: EmisRepository) -> None:
        self._repo = repository

    async def aclose(self) -> None:
        await self._repo.aclose()

    async def verify(self, login: str, password: str, *, extra: dict) -> VerifiedIdentity:
        login_reply = await self._repo.login(login, password)
        if login_reply.status in _REJECTED:
            raise InvalidCredentials()
        token = _access_token(login_reply)

        profile_reply = await self._repo.profile(token)
        if profile_reply.status != 200:
            raise ProviderUnavailable(f"emis profile http {profile_reply.status}")
        return _identity(profile_reply.body)


def _access_token(reply: Reply) -> str:
    if reply.status != 200:
        raise ProviderUnavailable(f"emis login http {reply.status}")
    token = _result(reply.body).get("access_token") if _is_dict(reply.body) else None
    if not isinstance(token, str) or not token:
        raise ProviderUnavailable("emis login: no access_token")
    return token


def _identity(body: Any) -> VerifiedIdentity:
    try:
        result = _result(body)
        citizen = result["citizen"]
        institution_name = _first_name(result.get("institution"))
        return VerifiedIdentity(
            provider="emis",
            external_user_id=str(result["id"]),
            first_name=str(citizen["first_name"]),
            last_name=str(citizen["last_name"]),
            institution_external_id=str(result["institution_id"]),
            institution_name=institution_name,
            role="student",
        )
    except (KeyError, TypeError) as exc:
        raise ProviderUnavailable("emis profile: unexpected shape") from exc


def _result(body: Any) -> dict[str, Any]:
    if not _is_dict(body) or not _is_dict(body.get("result")):
        raise ProviderUnavailable("emis: response has no result object")
    return body["result"]


def _first_name(institution: Any) -> str:
    """Institution name in uz, then ru, then en (the first one present)."""
    names = institution.get("name") if _is_dict(institution) else None
    if not _is_dict(names):
        raise ProviderUnavailable("emis profile: no institution name")
    for language in ("uz", "ru", "en"):
        value = names.get(language)
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise ProviderUnavailable("emis profile: no institution name")


def _is_dict(value: Any) -> bool:
    return isinstance(value, dict)
