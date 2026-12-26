from acnet.infrastructure.providers.registry import ProviderSettings, build_providers, close_providers

SETTINGS = ProviderSettings(
    emis_base_url="https://emis.edu.uz/api/v1/",
    kundalik_base_url="https://api.kundalik.com",
    hemis_base_url_template="https://student.{university}.uz/rest/v1/",
)


def _config(emis: bool, kundalik: bool, hemis: bool) -> dict:
    return {
        "providers": {
            "emis": {"enabled": emis, "title": "EMIS"},
            "kundalik": {"enabled": kundalik, "title": "Kundalik / eMaktab"},
            "hemis": {"enabled": hemis, "title": "HEMIS"},
        }
    }


def test_build_providers_returns_only_enabled_providers():
    providers = build_providers(SETTINGS, _config(emis=True, kundalik=False, hemis=True))

    assert set(providers) == {"emis", "hemis"}
    assert all(provider.id == key for key, provider in providers.items())


def test_build_providers_empty_when_all_disabled():
    assert build_providers(SETTINGS, _config(False, False, False)) == {}


def test_provider_settings_from_env_uses_documented_defaults():
    settings = ProviderSettings.from_env({})

    assert settings.emis_base_url == "https://emis.edu.uz/api/v1/"
    assert settings.kundalik_base_url == "https://api.kundalik.com"
    assert settings.hemis_base_url_template == "https://student.{university}.uz/rest/v1/"


def test_provider_settings_from_env_reads_overrides():
    settings = ProviderSettings.from_env(
        {
            "EMIS_GATEWAY_URL": "http://emis-gw.internal/api/v1/",
            "KUNDALIK_BASE_URL": "https://kd.example",
            "HEMIS_BASE_URL_TEMPLATE": "https://{university}.example/rest/v1/",
        }
    )

    assert settings.emis_base_url == "http://emis-gw.internal/api/v1/"
    assert settings.kundalik_base_url == "https://kd.example"
    assert settings.hemis_base_url_template == "https://{university}.example/rest/v1/"


async def test_close_providers_closes_every_http_client():
    providers = build_providers(SETTINGS, _config(True, True, True))
    await close_providers(providers)
    assert all(provider._repo._client.is_closed for provider in providers.values())
