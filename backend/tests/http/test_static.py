"""One process serves the API and the three frontends, chosen by Host."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from acnet.interfaces.http.app import create_app
from tests.http.conftest import Harness


@pytest.fixture
def client(tmp_path):
    for name in ("site", "webapp", "admin"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "index.html").write_text(f"{name} shell")
    (tmp_path / "site" / "en").mkdir()
    (tmp_path / "site" / "en" / "index.html").write_text("english")
    (tmp_path / "site" / "404.html").write_text("not here")
    (tmp_path / "admin" / "assets").mkdir()
    (tmp_path / "admin" / "assets" / "a.js").write_text("js")
    (tmp_path / "secret").write_text("secret")
    with TestClient(create_app(Harness().container, static_dir=tmp_path)) as test_client:
        yield test_client


def _get(client, host, path, **headers):
    return client.get(path, headers={"host": host, **headers}, follow_redirects=False)


def test_each_host_gets_its_own_frontend(client):
    assert _get(client, "acnet.uz", "/").text == "site shell"
    assert _get(client, "school.example.com", "/").text == "site shell"
    assert _get(client, "app.acnet.uz", "/some/route").text == "webapp shell"
    admin = _get(client, "admin.acnet.uz", "/schools")
    assert admin.text == "admin shell"
    assert "frame-ancestors 'none'" in admin.headers["content-security-policy"]


def test_site_directories_redirect_and_unknown_pages_are_404(client):
    assert _get(client, "acnet.uz", "/en").headers["location"] == "/en/"
    assert _get(client, "acnet.uz", "/en/").text == "english"
    missing = _get(client, "acnet.uz", "/nope")
    assert (missing.status_code, missing.text) == (404, "not here")


def test_hashed_assets_are_immutable_and_never_fall_back_to_the_shell(client):
    assert "immutable" in _get(client, "admin.acnet.uz", "/assets/a.js").headers["cache-control"]
    assert _get(client, "admin.acnet.uz", "/assets/missing.js").status_code == 404
    etag = _get(client, "acnet.uz", "/").headers["etag"]
    assert _get(client, "acnet.uz", "/", **{"if-none-match": etag}).status_code == 304


def test_files_outside_the_frontend_are_not_served(client):
    for path in ("/%2e%2e/secret", "/..%2fsecret", "/assets/%2e%2e/%2e%2e/secret"):
        response = _get(client, "admin.acnet.uz", path)
        assert "secret" not in response.text


def test_api_paths_never_return_a_page(client):
    assert client.get("/api/v1/config").status_code == 200
    unknown = _get(client, "app.acnet.uz", "/api/v1/nope")
    assert unknown.status_code == 404
    assert "shell" not in unknown.text
