import pytest

from hotboard.config import ConfigurationError, Settings


def test_dailyhot_local_url_is_allowed_for_local_development():
    settings = Settings.from_env(
        {"DAILYHOT_API_BASE_URL": "http://127.0.0.1:6688/"}
    )

    assert settings.dailyhot_api_base_url == "http://127.0.0.1:6688"
    assert settings.dailyhot_api_fallback_direct is True


def test_dailyhot_public_url_requires_https():
    with pytest.raises(ConfigurationError, match="must use HTTPS"):
        Settings.from_env({"DAILYHOT_API_BASE_URL": "http://example.com"})


def test_scf_rejects_localhost_dailyhot_url():
    with pytest.raises(ConfigurationError, match="SCF cannot reach"):
        Settings.from_env(
            {
                "DAILYHOT_API_BASE_URL": "http://localhost:6688",
                "TENCENTCLOUD_RUNENV": "SCF",
            }
        )
