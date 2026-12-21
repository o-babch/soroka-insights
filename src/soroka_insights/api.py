import logging
from typing import Annotated

import anthropic
from fastapi import FastAPI, File, HTTPException, UploadFile
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from soroka_insights.extraction import ExtractionFailed, ExtractionRefused, ReceiptExtractor
from soroka_insights.receipts import Receipt

_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"\xff\xd8\xff": "image/jpeg",
}
_MULTIPART_OVERHEAD = 16 * 1024
_BUSY = "AI service is busy, retry later."
log = logging.getLogger(__name__)


class _BodyTooLarge(Exception):
    pass


class BodyLimit:
    """Stops reading a request body once it passes the limit, before multipart parsing."""

    def __init__(self, app: ASGIApp, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = dict(scope["headers"]).get(b"content-length")
        if declared is not None and not declared.isdigit():
            await PlainTextResponse("Invalid Content-Length.", 400)(scope, receive, send)
            return
        if declared is not None and int(declared) > self.max_bytes:
            await PlainTextResponse("Request is too large.", 413)(scope, receive, send)
            return

        seen = 0
        rejected = False

        async def limited_receive() -> Message:
            nonlocal seen, rejected
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > self.max_bytes and not rejected:
                # Reply here: the form parser turns errors raised from receive() into a 400.
                rejected = True
                await PlainTextResponse("Request is too large.", 413)(scope, receive, send)
                raise _BodyTooLarge
            return message

        async def guarded_send(message: Message) -> None:
            if not rejected:
                await send(message)

        try:
            await self.app(scope, limited_receive, guarded_send)
        except _BodyTooLarge:
            pass


def _http_error(error: Exception) -> tuple[int, str]:
    match error:
        case ExtractionRefused():
            return 422, "The model declined to read this image."
        case ExtractionFailed():
            return 422, "Could not read this receipt."
        case anthropic.BadRequestError():
            return 422, "The AI service rejected this request."
        case (
            anthropic.RateLimitError()
            | anthropic.InternalServerError()
            | anthropic.APIConnectionError()
        ):
            return 503, _BUSY
        case anthropic.APIStatusError():
            return 502, "AI service error."
    raise error


def _sniff(data: bytes) -> str | None:
    for magic, media_type in _SIGNATURES.items():
        if data.startswith(magic):
            return media_type
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def create_app(extractor: ReceiptExtractor, max_image_bytes: int = 5_000_000) -> FastAPI:
    app = FastAPI(title="Soroka Insights")
    app.add_middleware(BodyLimit, max_bytes=max_image_bytes + _MULTIPART_OVERHEAD)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/extract")
    async def extract(image: Annotated[UploadFile, File()]) -> Receipt:
        data = await image.read(max_image_bytes + 1)
        if len(data) > max_image_bytes:
            raise HTTPException(413, "Image is too large.")
        media_type = _sniff(data)
        if media_type is None:
            raise HTTPException(415, "Send a PNG, JPEG or WebP image.")
        try:
            return await extractor.extract(data, media_type)
        except Exception as error:
            log.error("extraction failed", exc_info=error)
            raise HTTPException(*_http_error(error)) from error

    return app
