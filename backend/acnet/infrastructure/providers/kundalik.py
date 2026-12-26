"""Kundalik / eMaktab (api.kundalik.com). Endpoint shapes are UNVERIFIED against live traffic;
see README.md for what was checked and what is inferred.

Login: POST /v2/authorizations/bycredentials {login, password} -> accessToken (or access_token).
Me: GET /v2/users/me (Bearer). Schools: GET /v2/users/me/schools -> [school id, ...].
School: GET /v2/schools/{id} -> name.
"""

from __future__ import annotations

from typing import Any

import httpx

from acnet.application.ports import InvalidCredentials, ProviderUnavailable, VerifiedIdentity
from acnet.infrastructure.providers._http import Reply, send

LOGIN_PATH = "/v2/authorizations/bycredentials"
ME_PATH = "/v2/users/me"
MY_SCHOOLS_PATH = "/v2/users/me/schools"
SCHOOL_PATH = "/v2/schools/{school_id}"
_REJECTED = frozenset({400, 401, 403, 422})


class KundalikRepository:
    """Raw Kundalik calls. Returns replies; deciding what they mean is the service's job."""

    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base = base_url.rstrip("/")

    async def aclose(self) -> None:
        await self._client.aclose()

    async def login(self, login: str, password: str) -> Reply:
        return await send(
            self._client, "POST", self._base + LOGIN_PATH, json_body={"login": login, "password": password}
        )

    async def me(self, token: str) -> Reply:
        return await self._get(ME_PATH, token)

    async def my_schools(self, token: str) -> Reply:
        return await self._get(MY_SCHOOLS_PATH, token)

    async def school(self, token: str, school_id: str) -> Reply:
        return await self._get(SCHOOL_PATH.format(school_id=school_id), token)

    async def _get(self, path: str, token: str) -> Reply:
        return await send(self._client, "GET", self._base + path, headers={"Authorization": f"Bearer {token}"})


class KundalikIdentityProvider:
    id = "kundalik"

    def __init__(self, repository: KundalikRepository) -> None:
        self._repo = repository

    async def aclose(self) -> None:
        await self._repo.aclose()

    async def verify(self, login: str, password: str, *, extra: dict) -> VerifiedIdentity:
        login_reply = await self._repo.login(login, password)
        if login_reply.status in _REJECTED:
            raise InvalidCredentials()
        token = _access_token(login_reply)

        me = _ok(await self._repo.me(token), "me")
        schools = _ok(await self._repo.my_schools(token), "schools")
        if not isinstance(schools, list) or not schools:
            raise ProviderUnavailable("kundalik: user has no school")
        school_id = str(schools[0])
        school = _ok(await self._repo.school(token, school_id), "school")

        try:
            return VerifiedIdentity(
                provider="kundalik",
                external_user_id=str(me["id"]),
                first_name=str(me["firstName"]),
                last_name=str(me["lastName"]),
                institution_external_id=school_id,
                institution_name=str(school["name"]),
                role=None,
            )
        except (KeyError, TypeError) as exc:
            raise ProviderUnavailable("kundalik: unexpected profile shape") from exc


def _access_token(reply: Reply) -> str:
    if reply.status != 200 or not isinstance(reply.body, dict):
        raise ProviderUnavailable(f"kundalik login http {reply.status}")
    token = reply.body.get("accessToken") or reply.body.get("access_token")
    if not isinstance(token, str) or not token:
        raise ProviderUnavailable("kundalik login: no access token")
    return token


def _ok(reply: Reply, step: str) -> Any:
    if reply.status != 200 or reply.body is None:
        raise ProviderUnavailable(f"kundalik {step} http {reply.status}")
    return reply.body
