"""Settings from env (secrets, infra) and BotConfig from config/botconfig.json (brand, domains, limits)."""

from __future__ import annotations

import json
from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str = ""
    webhook_secret: str = ""
    admin_ids_raw: str = Field(default="", alias="ADMIN_IDS")
    storage: Literal["sqlite", "mongo"] = "sqlite"
    sqlite_path: Path = Path("data/acnet.db")
    mongo_url: str | None = None  # only with STORAGE=mongo
    mongo_db: str = "acnet"
    public_api_url: str = "https://app.acnet.uz"
    config_path: Path = Path("config/botconfig.json")
    legal_dir: Path = Path("legal")
    dkim_selector: str = "acnet"
    dkim_private_key_path: Path | None = None
    smtp_enabled: bool = False
    smtp_listen_port: int = 25
    smtp_listen_host: str = "0.0.0.0"
    smtp_hostname: str = "mx.acnet.uz"
    admin_cookie_secure: bool = True
    admin_origin: str = ""
    emis_gateway_url: str = ""
    kundalik_base_url: str = ""
    hemis_base_url_template: str = ""

    @cached_property
    def admin_ids(self) -> tuple[int, ...]:
        return tuple(int(part) for part in self.admin_ids_raw.split(",") if part.strip())


class Brand(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    short_name: str
    root_domain: str
    site_url: str
    app_url: str
    admin_url: str
    mx_host: str
    bot_username: str
    support_email: str
    legal_email: str
    github_url: str
    icon: str
    banner: str
    og_image: str
    bot_photo: str
    fonts: dict[str, str]
    colors: dict[str, str]


class ProviderConfig(BaseModel):
    enabled: bool
    title: str


class Limits(BaseModel):
    inbound_max_bytes: int
    outbound_max_bytes: int
    outbound_max_files: int
    custom_mailboxes_per_user: int


class BotConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    brand: Brand
    bot: dict[str, dict[str, str]]
    languages: list[str]
    default_language: str
    providers: dict[str, ProviderConfig]
    reserved_slugs: list[str]
    limits: Limits


def load_bot_config(path: Path | str) -> BotConfig:
    return BotConfig.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
