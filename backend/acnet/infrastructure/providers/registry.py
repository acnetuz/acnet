"""Builds the enabled identity providers from config.providers and the env base URLs."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from acnet.application.ports import IdentityProvider
from acnet.infrastructure.providers.emis import EmisIdentityProvider, EmisRepository
from acnet.infrastructure.providers.hemis import HemisIdentityProvider, HemisRepository
from acnet.infrastructure.providers.kundalik import KundalikIdentityProvider, KundalikRepository

_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


@dataclass(frozen=True, slots=True)
class ProviderSettings:
    emis_base_url: str = "https://emis.edu.uz/api/v1/"  # EMIS_GATEWAY_URL
    kundalik_base_url: str = "https://api.kundalik.com"  # KUNDALIK_BASE_URL
    hemis_base_url_template: str = "https://student.{university}.uz/rest/v1/"  # HEMIS_BASE_URL_TEMPLATE

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> ProviderSettings:
        defaults = cls()
        return cls(
            emis_base_url=env.get("EMIS_GATEWAY_URL") or defaults.emis_base_url,
            kundalik_base_url=env.get("KUNDALIK_BASE_URL") or defaults.kundalik_base_url,
            hemis_base_url_template=env.get("HEMIS_BASE_URL_TEMPLATE") or defaults.hemis_base_url_template,
        )


def build_providers(settings: ProviderSettings, config: Mapping) -> dict[str, IdentityProvider]:
    """Return the providers whose ``config["providers"][id]["enabled"]`` is true, keyed by id.

    Each provider owns its own ``httpx.AsyncClient``; ``close_providers`` closes them on shutdown.
    """
    enabled = {
        key: bool(value.get("enabled")) for key, value in config.get("providers", {}).items()
    }
    providers: dict[str, IdentityProvider] = {}
    if enabled.get("emis"):
        providers["emis"] = EmisIdentityProvider(
            EmisRepository(httpx.AsyncClient(timeout=_TIMEOUT), settings.emis_base_url)
        )
    if enabled.get("kundalik"):
        providers["kundalik"] = KundalikIdentityProvider(
            KundalikRepository(httpx.AsyncClient(timeout=_TIMEOUT), settings.kundalik_base_url)
        )
    if enabled.get("hemis"):
        providers["hemis"] = HemisIdentityProvider(
            HemisRepository(httpx.AsyncClient(timeout=_TIMEOUT), settings.hemis_base_url_template)
        )
    return providers


async def close_providers(providers: Mapping[str, IdentityProvider]) -> None:
    for provider in providers.values():
        await provider.aclose()


def source_host_finder(hemis_template: str) -> Callable[[str, str], str | None]:
    """Host that vouched for an institution when it depends on user input, which only HEMIS does."""

    def find(provider: str, external_id: str) -> str | None:
        if provider != "hemis":
            return None
        return urlsplit(hemis_template.format(university=external_id)).hostname

    return find
