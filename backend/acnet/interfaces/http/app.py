"""FastAPI application factory. Tests pass a prebuilt container; production builds deps in the lifespan."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

import dns.asyncresolver
import httpx
from aiogram import Bot
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pymongo import AsyncMongoClient

from acnet.config import Settings, load_bot_config
from acnet.container import Container, build_container
from acnet.infrastructure.dns.verifier import DnsVerifierImpl
from acnet.infrastructure.i18n import JsonTranslator
from acnet.infrastructure.mail.direct import DirectMxSender
from acnet.infrastructure.mongo.repos import MongoStore
from acnet.infrastructure.sqlite import SqliteStore
from acnet.infrastructure.providers.registry import ProviderSettings, build_providers, close_providers
from acnet.infrastructure.telegram.notifier import TelegramNotifier
from acnet.interfaces.bot import build_dispatcher
from acnet.interfaces.bot.setup import configure_bot
from acnet.interfaces.http.errors import install_error_handlers
from acnet.interfaces.http.admin import router as admin_router
from acnet.interfaces.http.routes import router
from acnet.interfaces.http.static import install_static
from acnet.interfaces.bot.inbound import make_deliver
from acnet.interfaces.smtp.handler import InboundHandler, create_smtp_controller

log = logging.getLogger(__name__)

# httpx logs every request URL at INFO, and Telegram file links contain the bot token.
logging.getLogger("httpx").setLevel(logging.WARNING)

LOCALES_DIR = Path(__file__).resolve().parents[2] / "locales"
BOT_CONFIG_PATH = Path(os.environ.get("CONFIG_PATH", Path(__file__).resolve().parents[4] / "config" / "botconfig.json"))


@asynccontextmanager
async def _serve_smtp(container: Container) -> AsyncIterator[None]:
    settings = container.settings
    if not settings.smtp_enabled:
        yield
        return

    # aiosmtpd's Controller runs its own event loop in a thread; storage and aiogram clients are bound
    # to the app loop, so every call is scheduled there.
    app_loop = asyncio.get_running_loop()
    deliver = make_deliver(container)

    async def _on_app_loop(coro: Any) -> Any:
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(coro, app_loop))

    async def resolve_local(address: str) -> int | None:
        recipient = await container.resolve_recipient(address)
        return recipient.owner_telegram_id if recipient is not None else None

    async def resolve(address: str) -> int | None:
        return await _on_app_loop(resolve_local(address))

    async def deliver_threadsafe(*args: Any, **kwargs: Any) -> Any:
        return await _on_app_loop(deliver(*args, **kwargs))

    handler = InboundHandler(
        resolve_recipient=resolve,
        deliver=deliver_threadsafe,
        max_bytes=container.config.limits.inbound_max_bytes,
    )
    controller = create_smtp_controller(handler, settings.smtp_listen_host, settings.smtp_listen_port, settings.smtp_hostname)
    controller.start()
    try:
        yield
    finally:
        controller.stop()


@asynccontextmanager
async def _production(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    config = load_bot_config(settings.config_path)
    if settings.storage == "mongo" and settings.mongo_url is None:
        raise RuntimeError("MONGO_URL is required with STORAGE=mongo")
    if settings.dkim_private_key_path is None:
        raise RuntimeError("DKIM_PRIVATE_KEY_PATH is required")

    # Resources close in reverse order: SMTP stops first, then pending forwards, then the clients they use.
    async with AsyncExitStack() as cleanup:
        if settings.storage == "mongo":  # not deployed; kept for later use
            mongo = AsyncMongoClient(settings.mongo_url)
            cleanup.push_async_callback(mongo.close)
            store = MongoStore(db=mongo[settings.mongo_db])
            await store.ensure_indexes()
        else:
            store = SqliteStore(settings.sqlite_path)
            cleanup.callback(store.close)

        providers = build_providers(
            ProviderSettings.from_env(os.environ),
            {"providers": {key: value.model_dump() for key, value in config.providers.items()}},
        )
        cleanup.push_async_callback(close_providers, providers)
        http = httpx.AsyncClient(timeout=30.0)
        cleanup.push_async_callback(http.aclose)
        mail = DirectMxSender(
            resolver=dns.asyncresolver.Resolver(),
            http=http,
            dkim_selector=settings.dkim_selector,
            dkim_domain=config.brand.root_domain,
            dkim_private_key_pem=settings.dkim_private_key_path.read_bytes(),
            helo_hostname=settings.smtp_hostname,
            max_bytes=config.limits.outbound_max_bytes,
        )
        tg_bot = Bot(settings.bot_token)
        cleanup.push_async_callback(tg_bot.session.close)
        built = build_container(
            settings,
            config,
            store,
            TelegramNotifier(tg_bot),
            JsonTranslator(LOCALES_DIR, default_language=config.default_language),
            providers,
            mail,
            DnsVerifierImpl(config.brand.mx_host),
        )
        cleanup.push_async_callback(built.background.drain)
        cleanup.push_async_callback(built.deps.notices.drain)
        dispatcher = build_dispatcher(built)
        await configure_bot(tg_bot, config, settings)
        app.state.container = built
        app.state.dispatcher = dispatcher
        app.state.bot = tg_bot
        async with _serve_smtp(built):
            yield


def create_app(
    container: Container | None = None, *, dispatcher: Any = None, bot: Any = None, static_dir: Path | None = None
) -> FastAPI:
    """With a container the app is wired in-process (tests). Without one, the lifespan builds production deps."""
    config = container.config if container is not None else load_bot_config(BOT_CONFIG_PATH)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if container is not None:
            yield
            return
        async with _production(app):
            yield

    app = FastAPI(title="acnet.uz", lifespan=lifespan)
    app.state.container = container
    app.state.dispatcher = dispatcher
    app.state.bot = bot
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.brand.app_url],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.include_router(router)
    app.include_router(admin_router)
    static_dir = static_dir or (Path(os.environ["STATIC_DIR"]) if os.environ.get("STATIC_DIR") else None)
    if static_dir is not None:
        install_static(app, static_dir, config.brand)
    return app


app = create_app()
