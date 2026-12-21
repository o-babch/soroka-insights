import pytest
from anthropic import AsyncAnthropic
from fastapi.testclient import TestClient
from pydantic import ValidationError

from soroka_insights.main import Settings, build_app


def test_build_app_wires_settings_into_the_api():
    settings = Settings(max_image_bytes=8)
    app = build_app(settings, client=AsyncAnthropic(api_key="test"))

    client = TestClient(app)
    assert client.get("/health").status_code == 200
    too_big = client.post(
        "/extract", files={"image": ("r.png", b"\x89PNG\r\n\x1a\n+", "image/png")}
    )
    assert too_big.status_code == 413


def test_settings_reject_unknown_effort(monkeypatch):
    monkeypatch.setenv("SOROKA_EFFORT", "medum")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_default_to_haiku_without_fallbacks(monkeypatch):
    for name in ("SOROKA_MODEL", "SOROKA_FALLBACKS"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)

    assert settings.model == "claude-haiku-5-5"
    assert settings.fallbacks is False


def test_settings_turn_fallbacks_on(monkeypatch):
    monkeypatch.setenv("SOROKA_FALLBACKS", "true")

    assert Settings(_env_file=None).fallbacks is True


def test_build_app_fails_fast_without_credentials(tmp_path, monkeypatch):
    for name in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_PROFILE",
        "ANTHROPIC_CONFIG_DIR",
        "XDG_CONFIG_HOME",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    client = AsyncAnthropic()

    with pytest.raises(RuntimeError, match="ant auth login.*ANTHROPIC_API_KEY"):
        build_app(Settings(_env_file=None), client=client)


def test_api_key_is_read_from_env_file(tmp_path, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / "test.env"
    env_file.write_text("ANTHROPIC_API_KEY=from-file\n")

    settings = Settings(_env_file=env_file)

    assert settings.anthropic_api_key.get_secret_value() == "from-file"
    build_app(settings)
