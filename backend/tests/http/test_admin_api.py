from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from tests.http.conftest import ADMIN_ID, Harness, identity
from tests.http.test_api import _open_institution, _verified

API = "/api/v1/admin"
WRITE = {"X-Acnet-Admin": "1"}


@pytest.fixture
def harness() -> Harness:
    h = Harness()
    h.settings.admin_cookie_secure = False  # the test client speaks http
    return h


async def _token(h: Harness) -> str:
    link = await h.container.admin_login.issue_link(ADMIN_ID)
    base, _, token = link.partition("#token=")
    assert base == "https://admin.acnet.uz/"
    return token


async def _login(h: Harness, client) -> None:
    response = await client.post(f"{API}/session", json={"token": await _token(h)}, headers=WRITE)
    assert response.status_code == 200, response.text


def _code(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


async def test_token_becomes_a_strict_cookie_once(harness: Harness):
    harness.settings.admin_cookie_secure = True
    token = await _token(harness)
    assert token not in repr(harness.container.store.admin_tokens.items)
    async with harness.client() as client:
        first = await client.post(f"{API}/session", json={"token": token}, headers=WRITE)
        again = await client.post(f"{API}/session", json={"token": token}, headers=WRITE)
    cookie = first.headers["set-cookie"].lower()
    assert first.json() == {"telegram_id": ADMIN_ID}
    for part in ("acnet_admin=", "httponly", "secure", "samesite=strict", "path=/api/v1/admin", "max-age=43200"):
        assert part in cookie
    assert _code(again) == (401, "unauthorized")


async def test_expired_token_and_expired_session_are_rejected(harness: Harness):
    store = harness.container.store
    past = datetime.now(UTC) - timedelta(seconds=1)
    token = await _token(harness)
    store.admin_tokens.items = {k: replace(g, expires_at=past) for k, g in store.admin_tokens.items.items()}
    async with harness.client() as client:
        assert _code(await client.post(f"{API}/session", json={"token": token}, headers=WRITE))[0] == 401
        await _login(harness, client)
        assert (await client.get(f"{API}/session")).status_code == 200
        store.admin_sessions.items = {k: replace(g, expires_at=past) for k, g in store.admin_sessions.items.items()}
        assert _code(await client.get(f"{API}/session")) == (401, "unauthorized")


async def test_ownership_is_checked_on_every_request(harness: Harness):
    store = harness.container.store
    async with harness.client() as client:
        assert _code(await client.get(f"{API}/summary")) == (401, "unauthorized")
        await _login(harness, client)
        store.admin_sessions.items = {k: replace(g, telegram_id=42) for k, g in store.admin_sessions.items.items()}
        assert _code(await client.get(f"{API}/summary")) == (401, "unauthorized")


async def test_writes_need_the_header_and_a_matching_origin(harness: Harness):
    async with harness.client() as client:
        await _login(harness, client)
        body = {"telegram_id": 777}
        for headers in ({}, {**WRITE, "Origin": "https://evil.test"}, {**WRITE, "Origin": "null"}):
            assert _code(await client.post(f"{API}/recipients", json=body, headers=headers)) == (403, "forbidden")
        good = {**WRITE, "Origin": "https://admin.acnet.uz"}
        assert (await client.post(f"{API}/recipients", json=body, headers=good)).status_code == 200


async def test_logout_ends_the_session(harness: Harness):
    async with harness.client() as client:
        await _login(harness, client)
        cookie = client.cookies["acnet_admin"]
        assert (await client.delete(f"{API}/session", headers=WRITE)).status_code == 204
        stolen = await client.get(f"{API}/session", headers={"Cookie": f"acnet_admin={cookie}"})
    assert stolen.status_code == 401


async def test_token_exchange_is_rate_limited(harness: Harness):
    async with harness.client() as client:
        for _ in range(10):
            await client.post(f"{API}/session", json={"token": "x"}, headers=WRITE)
        assert _code(await client.post(f"{API}/session", json={"token": "x"}, headers=WRITE)) == (429, "rate_limited")
        other = {**WRITE, "X-Forwarded-For": "1.2.3.4"}
        assert (await client.post(f"{API}/session", json={"token": "x"}, headers=other)).status_code == 401


async def test_recipients_lifecycle(harness: Harness):
    async with harness.client() as client:
        await _login(harness, client)
        added = await client.post(f"{API}/recipients", json={"telegram_id": 777, "label": "Dean"}, headers=WRITE)
        assert added.json() | {"added_at": None} == {"telegram_id": 777, "label": "Dean", "owner": False, "added_at": None}
        assert (777, "admin.recipient_added", ()) in harness.notifier.sent
        listed = (await client.get(f"{API}/recipients")).json()
        assert [(r["telegram_id"], r["owner"]) for r in listed] == [(ADMIN_ID, True), (777, False)]

        assert _code(await client.delete(f"{API}/recipients/{ADMIN_ID}", headers=WRITE)) == (409, "is_owner")
        assert (await client.delete(f"{API}/recipients/777", headers=WRITE)).status_code == 204
        assert not await harness.container.is_admin(777)

        async def blocked(chat_id, text, buttons=()):
            raise RuntimeError("chat not found")

        harness.notifier.send = blocked
        response = await client.post(f"{API}/recipients", json={"telegram_id": 778}, headers=WRITE)
        assert _code(response) == (422, "unreachable")
        assert not await harness.container.is_admin(778)


async def test_institution_mailbox_and_outbound_flow(harness: Harness):
    async with harness.client() as client:
        await _verified(harness, client)
        await _login(harness, client)
        [row] = (await client.get(f"{API}/institutions", params={"status": "pending"})).json()
        assert row["users"] == 1 and row["created_at"] and row["source_host"] is None
        reserved = await client.post(f"{API}/institutions/{row['id']}/domain", json={"slug": "admin"}, headers=WRITE)
        assert _code(reserved) == (422, "reserved_slug")
        active = await client.post(f"{API}/institutions/{row['id']}/domain", json={"slug": "school7"}, headers=WRITE)
        assert active.json()["domain"] == "school7.acnet.uz"

        body = {"kind": "custom", "local_part": "info"}
        mailbox = (await client.post("/api/v1/mailboxes", json=body, headers=harness.auth())).json()["mailbox"]
        assert (await client.get(f"{API}/summary")).json()["mailboxes"] == 1
        [waiting] = (await client.get(f"{API}/mailboxes", params={"status": "pending_admin"})).json()["items"]
        assert (waiting["domain"], waiting["address"]) == ("school7.acnet.uz", "info@school7.acnet.uz")
        assert mailbox["domain"] is None
        [item] = await harness.container.list_pending()
        assert item.title == "info"
        decided = await client.post(f"{API}/mailboxes/{mailbox['id']}/decide", json={"approve": True}, headers=WRITE)
        assert decided.json()["owner"]["name"] == "Ali Karimov"
        assert decided.json()["institution_name"] == "School 7"

        letter = await client.post(
            "/api/v1/outbound",
            data={"mailbox_id": mailbox["id"], "to": "dean@example.com", "subject": "Hi", "body": "Body"},
            files=[("files", ("a.txt", b"x", "text/plain"))],
            headers=harness.auth(),
        )
        url = f"{API}/outbound/{letter.json()['id']}/decide"
        sent = await client.post(url, json={"approve": True}, headers=WRITE)
        assert (sent.json()["status"], sent.json()["body"]) == ("sent", "Body")
        assert _code(await client.post(url, json={"approve": True}, headers=WRITE)) == (409, "already_decided")
        assert len(harness.mail.sent) == 1


async def test_taken_slug(harness: Harness):
    async with harness.client() as client:
        await _verified(harness, client)
        await _open_institution(harness, client)
        harness.provider.identity = replace(identity("ext-2"), institution_external_id="school-8")
        await _verified(harness, client, user_id=43)
        await _login(harness, client)
        [row] = (await client.get(f"{API}/institutions", params={"status": "pending"})).json()
        response = await client.post(f"{API}/institutions/{row['id']}/domain", json={"slug": "school7"}, headers=WRITE)
        assert _code(response) == (409, "slug_taken")


async def test_search_and_reassign(harness: Harness):
    async with harness.client() as client:
        await _verified(harness, client)
        await _open_institution(harness, client)
        personal = await client.post("/api/v1/mailboxes", json={"kind": "personal"}, headers=harness.auth())
        mailbox_id = personal.json()["mailbox"]["id"]
        harness.provider.identity = identity("ext-2", first="Olim", last="Saidov")
        await _verified(harness, client, user_id=43)
        await _login(harness, client)

        async def users(q: str) -> list[int]:
            found = (await client.get(f"{API}/users", params={"q": q})).json()
            assert found["total"] == len(found["items"])
            return [u["telegram_id"] for u in found["items"]]

        assert await users("olim sai") == [43]
        assert await users("42") == [42]
        assert await users("ali.karimov@school7") == [42]
        assert await users(".*") == []

        moved = await client.post(f"{API}/mailboxes/{mailbox_id}/reassign", json={"telegram_id": 43}, headers=WRITE)
        assert moved.json()["owner"]["telegram_id"] == 43
        page = (await client.get(f"{API}/mailboxes", params={"q": "saidov"})).json()
        assert page["total"] == 1 and page["items"][0]["id"] == mailbox_id
        assert (await client.get(f"{API}/mailboxes", params={"limit": 201})).status_code == 422


async def test_verify_is_rate_limited_per_telegram_user(harness: Harness):
    body = {"provider": "emis", "login": "a", "password": "wrong"}
    async with harness.client() as client:
        for _ in range(5):
            assert (await client.post("/api/v1/verify", json=body, headers=harness.auth())).status_code == 422
        assert _code(await client.post("/api/v1/verify", json=body, headers=harness.auth())) == (429, "rate_limited")
        assert (await client.post("/api/v1/verify", json=body, headers=harness.auth(43))).status_code == 422


async def test_forwarding_routes(harness: Harness):
    async with harness.client() as client:
        auth = harness.auth()
        assert (await client.get("/api/v1/forwarding", headers=auth)).json() is None
        await _verified(harness, client)
        missing = await client.put("/api/v1/forwarding", json={"email": "me@example.com"}, headers=auth)
        assert _code(missing) == (409, "mailbox_required")
        await _open_institution(harness, client)
        await client.post("/api/v1/mailboxes", json={"kind": "personal"}, headers=auth)
        pending = (await client.put("/api/v1/forwarding", json={"email": "me@example.com"}, headers=auth)).json()
        assert pending["status"] == "pending" and pending["expires_at"].endswith("+00:00")
        assert _code(await client.post("/api/v1/forwarding/resend", headers=auth)) == (429, "rate_limited")
        assert (await client.delete("/api/v1/forwarding", headers=auth)).status_code == 204
        assert (await client.get("/api/v1/forwarding", headers=auth)).json() is None


async def test_tls_ask_allows_own_service_hosts(harness: Harness):
    async with harness.client() as client:
        for host in ("admin.acnet.uz", "status.acnet.uz", "www.acnet.uz"):
            assert (await client.get("/api/v1/internal/tls-ask", params={"domain": host})).status_code == 200


async def test_hemis_institution_shows_its_source_host(harness: Harness):
    harness.provider.identity = replace(identity(), provider="hemis", institution_external_id="evil")
    async with harness.client() as client:
        await _verified(harness, client)
        await _login(harness, client)
        [row] = (await client.get(f"{API}/institutions")).json()
    assert row["source_host"] == "student.evil.uz"


async def test_mailbox_and_outbound_requests_are_rate_limited(harness: Harness):
    async with harness.client() as client:
        for url in ("/api/v1/mailboxes", "/api/v1/outbound"):
            for _ in range(20):
                response = await client.post(url, json={"kind": "personal"}, headers=harness.auth())
                assert response.status_code != 429
            limited = await client.post(url, json={"kind": "personal"}, headers=harness.auth())
            assert _code(limited) == (429, "rate_limited")
