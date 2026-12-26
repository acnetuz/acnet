"""HEMIS student API (student.<university>.uz/rest/v1). Shapes from the public HEMIS
student REST API as used by community clients; see README.md for sources and open points.

Login: POST auth/login {login, password} -> {success, data: {token}}.
Account: GET account/me (Bearer) -> {success, data: {id, first_name, second_name, third_name,
student_id_number, university}}. second_name is the family name.
"""

from __future__ import annotations

from typing import Any

import httpx

from acnet.application.ports import InvalidCredentials, ProviderUnavailable, VerifiedIdentity
from acnet.infrastructure.providers._http import Reply, send

LOGIN_PATH = "auth/login"
ACCOUNT_PATH = "account/me"
_REJECTED = frozenset({400, 401, 403, 422})


class HemisRepository:
    """Raw HEMIS calls. ``base_template`` holds ``{university}``, e.g. ``https://student.{university}.uz/rest/v1/``."""

    def __init__(self, client: httpx.AsyncClient, base_template: str) -> None:
        self._client = client
        self._template = base_template

    def base_for(self, university: str) -> str:
        return self._template.format(university=university).rstrip("/") + "/"

    async def aclose(self) -> None:
        await self._client.aclose()

    async def login(self, base: str, login: str, password: str) -> Reply:
        return await send(self._client, "POST", base + LOGIN_PATH, json_body={"login": login, "password": password})

    async def account(self, base: str, token: str) -> Reply:
        return await send(self._client, "GET", base + ACCOUNT_PATH, headers={"Authorization": f"Bearer {token}"})


class HemisIdentityProvider:
    id = "hemis"

    def __init__(self, repository: HemisRepository) -> None:
        self._repo = repository

    async def aclose(self) -> None:
        await self._repo.aclose()

    async def verify(self, login: str, password: str, *, extra: dict) -> VerifiedIdentity:
        university = extra.get("hemis_university")
        if not isinstance(university, str) or not university.strip():
            raise ValueError("hemis requires extra.hemis_university")
        university = university.strip()
        base = self._repo.base_for(university)

        login_reply = await self._repo.login(base, login, password)
        if login_reply.status in _REJECTED or (login_reply.status == 200 and _success(login_reply) is False):
            raise InvalidCredentials()
        token = _login_token(login_reply)

        account_reply = await self._repo.account(base, token)
        if account_reply.status != 200:
            raise ProviderUnavailable(f"hemis account http {account_reply.status}")
        return _identity(account_reply.body, university)


def _success(reply: Reply) -> bool | None:
    return reply.body.get("success") if isinstance(reply.body, dict) else None


def _login_token(reply: Reply) -> str:
    if reply.status != 200 or not isinstance(reply.body, dict):
        raise ProviderUnavailable(f"hemis login http {reply.status}")
    data = reply.body.get("data")
    token = data.get("token") if isinstance(data, dict) else None
    if not isinstance(token, str) or not token:
        raise ProviderUnavailable("hemis login: no token")
    return token


def _identity(body: Any, university: str) -> VerifiedIdentity:
    try:
        if not isinstance(body, dict) or body.get("success") is not True:
            raise KeyError("success")
        data = body["data"]
        university_field = data.get("university")
        if isinstance(university_field, dict):
            institution_name = str(university_field["name"])
        else:
            institution_name = str(university_field)
        external_id = data["id"] if "id" in data else data["student_id_number"]
        return VerifiedIdentity(
            provider="hemis",
            external_user_id=str(external_id),
            first_name=str(data["first_name"]),
            last_name=str(data["second_name"]),
            institution_external_id=university,
            institution_name=institution_name,
            role="student",
        )
    except (KeyError, TypeError) as exc:
        raise ProviderUnavailable("hemis account: unexpected shape") from exc
