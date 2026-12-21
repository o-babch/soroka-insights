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
        Settings()


def test_settings_turn_fallbacks_off(monkeypatch):
    monkeypatch.setenv("SOROKA_FALLBACKS", "false")

    assert Settings().fallbacks is False


def test_build_app_fails_fast_without_credentials(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    client = AsyncAnthropic()

    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        build_app(Settings(_env_file=None), client=client)


def test_api_key_is_read_from_env_file(tmp_path, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / "test.env"
    env_file.write_text("ANTHROPIC_API_KEY=from-file\n")

    settings = Settings(_env_file=env_file)

    assert settings.anthropic_api_key.get_secret_value() == "from-file"
    build_app(settings)
