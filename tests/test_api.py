from datetime import date
from decimal import Decimal

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from soroka_insights.api import create_app
from soroka_insights.extraction import ExtractionFailed, ExtractionRefused
from soroka_insights.receipts import LineItem, Receipt

PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff\xe0"
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 "

SAMPLE = Receipt(
    merchant="Mercadona",
    purchased_on=date(2027, 1, 4),
    currency="EUR",
    items=[LineItem(description="Leche", quantity=Decimal("2"), total=Decimal("1.90"))],
    total=Decimal("1.90"),
)


class FakeExtractor:
    def __init__(self, result=SAMPLE, error=None):
        self.result = result
        self.error = error
        self.calls = []

    async def extract(self, image: bytes, media_type: str) -> Receipt:
        self.calls.append((image, media_type))
        if self.error:
            raise self.error
        return self.result


def client_with(extractor, max_bytes=1024):
    return TestClient(create_app(extractor=extractor, max_image_bytes=max_bytes))


def upload(client, data, content_type="image/png"):
    return client.post("/extract", files={"image": ("r", data, content_type)})


def _status_error(cls, status):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx2.Response(status, request=request), body=None)


def test_health():
    assert client_with(FakeExtractor()).get("/health").json() == {"status": "ok"}


def test_extract_returns_receipt():
    fake = FakeExtractor()
    response = upload(client_with(fake), PNG + b"data")

    assert response.status_code == 200
    assert response.json()["merchant"] == "Mercadona"
    assert response.json()["total"] == "1.90"
    assert fake.calls == [(PNG + b"data", "image/png")]


@pytest.mark.parametrize(
    ("data", "media_type"),
    [(PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp")],
)
def test_extract_sniffs_media_type_from_bytes(data, media_type):
    fake = FakeExtractor()
    response = upload(client_with(fake), data, content_type="application/octet-stream")

    assert response.status_code == 200
    assert fake.calls == [(data, media_type)]


def test_extract_rejects_non_image_even_with_image_header():
    fake = FakeExtractor()
    response = upload(client_with(fake), b"%PDF-1.7 not an image")

    assert response.status_code == 415
    assert fake.calls == []


def test_extract_rejects_large_file():
    fake = FakeExtractor()
    response = upload(client_with(fake, max_bytes=16), PNG + b"x" * 64)

    assert response.status_code == 413
    assert fake.calls == []


def test_request_body_over_limit_is_rejected_before_parsing():
    fake = FakeExtractor()
    response = client_with(fake, max_bytes=16).post(
        "/extract",
        content=b"x" * 100_000,
        headers={"Content-Type": "multipart/form-data; boundary=b"},
    )

    assert response.status_code == 413
    assert fake.calls == []


def test_chunked_body_over_limit_is_rejected():
    def chunks():
        for _ in range(100):
            yield b"x" * 1024

    response = client_with(FakeExtractor(), max_bytes=16).post(
        "/extract",
        content=chunks(),
        headers={"Content-Type": "multipart/form-data; boundary=b"},
    )

    assert response.status_code == 413


@pytest.mark.parametrize(
    ("error", "status", "detail"),
    [
        (ExtractionRefused("cyber"), 422, "The model declined to read this image."),
        (ExtractionFailed("max_tokens"), 422, "Could not read this receipt."),
        (_status_error(anthropic.RateLimitError, 429), 503, "AI service is busy, retry later."),
        (
            _status_error(anthropic.InternalServerError, 529),
            503,
            "AI service is busy, retry later.",
        ),
        (
            _status_error(anthropic.BadRequestError, 400),
            422,
            "The AI service rejected this request.",
        ),
        (_status_error(anthropic.AuthenticationError, 401), 502, "AI service error."),
        (
            anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")),
            503,
            "AI service is busy, retry later.",
        ),
    ],
)
def test_extractor_errors_map_to_stable_responses(error, status, detail, caplog):
    response = upload(client_with(FakeExtractor(error=error)), PNG)

    assert response.status_code == status
    assert response.json()["detail"] == detail
    assert any(r.exc_info for r in caplog.records if r.name == "soroka_insights.api")


def test_malformed_content_length_is_rejected():
    response = client_with(FakeExtractor()).post(
        "/extract", content=b"x", headers={"Content-Length": "abc"}
    )

    assert response.status_code == 400


def test_default_image_limit_matches_api_limit_of_5_mb():
    response = upload(TestClient(create_app(extractor=FakeExtractor())), PNG + b"x" * 5_000_000)

    assert response.status_code == 413
