import base64
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from anthropic import transform_schema

from soroka_insights.extraction import (
    ClaudeReceiptExtractor,
    ExtractionFailed,
    ExtractionRefused,
)
from soroka_insights.receipts import Receipt

RECEIPT = Receipt(
    merchant="Lidl",
    purchased_on=date(2027, 1, 5),
    currency="EUR",
    items=[],
    total=Decimal("0"),
)


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def fake_client(response):
    messages = FakeMessages(response)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def message(text, stop_reason="end_turn", category=None):
    return SimpleNamespace(
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category=category) if category else None,
        content=[SimpleNamespace(type="text", text=text)],
    )


async def test_sends_image_and_schema_and_returns_receipt():
    client, messages = fake_client(message(RECEIPT.model_dump_json()))
    extractor = ClaudeReceiptExtractor(client, model="claude-haiku-5-5")

    result = await extractor.extract(b"img-bytes", "image/png")

    assert result == RECEIPT
    assert messages.kwargs["model"] == "claude-haiku-5-5"
    assert messages.kwargs["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": transform_schema(Receipt)},
    }
    assert "fallbacks" not in messages.kwargs
    assert "betas" not in messages.kwargs
    image_block = messages.kwargs["messages"][0]["content"][0]
    assert image_block["source"] == {
        "type": "base64",
        "media_type": "image/png",
        "data": base64.standard_b64encode(b"img-bytes").decode(),
    }


async def test_fallbacks_can_be_turned_on():
    client, messages = fake_client(message(RECEIPT.model_dump_json()))

    await ClaudeReceiptExtractor(client, model="m", fallbacks=True).extract(b"x", "image/png")

    assert messages.kwargs["fallbacks"] == "default"
    assert messages.kwargs["betas"] == ["server-side-fallback-2026-07-01"]


async def test_refusal_with_text_raises_refused():
    client, _ = fake_client(
        message("I can't help with that.", stop_reason="refusal", category="cyber")
    )

    with pytest.raises(ExtractionRefused):
        await ClaudeReceiptExtractor(client, model="m").extract(b"x", "image/png")


@pytest.mark.parametrize(
    "response",
    [
        message('{"merchant": "Li', stop_reason="max_tokens"),
        message("not json"),
        message('{"merchant": "Lidl"}'),
    ],
)
async def test_incomplete_or_invalid_output_raises_failed(response):
    client, _ = fake_client(response)

    with pytest.raises(ExtractionFailed):
        await ClaudeReceiptExtractor(client, model="m").extract(b"x", "image/png")


async def test_tells_the_model_todays_date():
    client, messages = fake_client(message(RECEIPT.model_dump_json()))
    extractor = ClaudeReceiptExtractor(client, model="m", today=lambda: date(2026, 12, 28))

    await extractor.extract(b"x", "image/png")

    text_block = messages.kwargs["messages"][0]["content"][1]
    assert "2026-12-28" in text_block["text"]
