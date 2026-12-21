from anthropic import AsyncAnthropic
from fastapi import FastAPI
from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from soroka_insights.api import create_app
from soroka_insights.extraction import ClaudeReceiptExtractor, Effort


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SOROKA_", env_file=".env", extra="ignore")

    anthropic_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("ANTHROPIC_API_KEY")
    )
    model: str = "claude-haiku-5-5"
    effort: Effort = "low"
    fallbacks: bool = False
    max_image_bytes: int = 5_000_000


def build_app(settings: Settings | None = None, client: AsyncAnthropic | None = None) -> FastAPI:
    settings = settings or Settings()
    if client is None:
        key = settings.anthropic_api_key
        client = AsyncAnthropic(api_key=key.get_secret_value()) if key else AsyncAnthropic()
    if not (client.api_key or client.auth_token or client.credentials):
        raise RuntimeError(
            "No Anthropic credentials: run `ant auth login` or set ANTHROPIC_API_KEY in .env."
        )
    extractor = ClaudeReceiptExtractor(
        client,
        model=settings.model,
        effort=settings.effort,
        fallbacks=settings.fallbacks,
    )
    return create_app(extractor=extractor, max_image_bytes=settings.max_image_bytes)


def app() -> FastAPI:
    return build_app()
