"""App lifespan: a prebuilt container starts without Mongo; SMTP binds to the configured host."""

from __future__ import annotations

from fastapi.testclient import TestClient

from acnet.config import Settings, load_bot_config
from acnet.container import build_container
from acnet.infrastructure.memory import MemoryStore
from acnet.interfaces.http import app as app_module
from tests.http.conftest import BOT_TOKEN, ROOT, WEBHOOK_SECRET, FakeDns, FakeMail, FakeNotifier, Harness, translate


def test_default_smtp_listen_host_is_all_interfaces():
    assert Settings(_env_file=None).smtp_listen_host == "0.0.0.0"


def test_prebuilt_container_startup_opens_no_mongo_client(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Mongo client must not be constructed for a prebuilt container")

    monkeypatch.setattr(app_module, "AsyncMongoClient", refuse)
    harness = Harness()

    with TestClient(harness.app) as client:
        assert client.get("/api/v1/config").status_code == 200


async def test_smtp_listener_binds_to_configured_host(monkeypatch):
    bound: dict[str, object] = {}

    class FakeController:
        def start(self) -> None:
            bound["started"] = True

        def stop(self) -> None:
            bound["stopped"] = True

    def factory(handler, host, port, hostname):
        bound.update(host=host, port=port)
        return FakeController()

    monkeypatch.setattr(app_module, "create_smtp_controller", factory)
    settings = Settings(
        _env_file=None,
        bot_token=BOT_TOKEN,
        webhook_secret=WEBHOOK_SECRET,
        legal_dir=ROOT / "legal",
        config_path=ROOT / "config" / "botconfig.json",
        smtp_enabled=True,
        smtp_listen_host="127.0.0.1",
        smtp_listen_port=2525,
    )
    config = load_bot_config(settings.config_path)
    container = build_container(settings, config, MemoryStore(), FakeNotifier(), translate, {}, FakeMail(), FakeDns())

    async with app_module._serve_smtp(container):
        assert bound == {"host": "127.0.0.1", "port": 2525, "started": True}

    assert bound["stopped"] is True


async def test_production_shutdown_closes_mongo_and_provider_clients(monkeypatch, tmp_path):
    closed: list[str] = []

    class FakeMongo:
        def __init__(self, url):
            pass

        def __getitem__(self, name):
            return None

        async def close(self) -> None:
            closed.append("mongo")

    class FakeStore(MemoryStore):
        def __init__(self, db=None) -> None:
            super().__init__()

        async def ensure_indexes(self) -> None:
            pass

    class Provider:
        id = "emis"

        async def aclose(self) -> None:
            closed.append("provider")

    async def configure(*args) -> None:
        pass

    key = tmp_path / "dkim.pem"
    key.write_bytes(b"key")
    monkeypatch.setenv("STORAGE", "mongo")
    monkeypatch.setenv("MONGO_URL", "mongodb://unused")
    monkeypatch.setenv("DKIM_PRIVATE_KEY_PATH", str(key))
    monkeypatch.setenv("CONFIG_PATH", str(ROOT / "config" / "botconfig.json"))
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("SMTP_ENABLED", "0")
    monkeypatch.setattr(app_module, "AsyncMongoClient", FakeMongo)
    monkeypatch.setattr(app_module, "MongoStore", FakeStore)
    monkeypatch.setattr(app_module, "build_providers", lambda *args: {"emis": Provider()})
    monkeypatch.setattr(app_module, "configure_bot", configure)

    app = app_module.create_app()
    async with app_module._production(app):
        assert closed == []
    assert closed == ["provider", "mongo"]
