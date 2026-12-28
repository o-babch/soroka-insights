"""Score receipt extraction against the hand-labelled golden set in data/golden."""

import asyncio
import json
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from soroka_insights.extraction import ReceiptExtractor
from soroka_insights.receipts import Receipt

MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@dataclass(frozen=True)
class Case:
    name: str
    label: dict
    image: bytes
    media_type: str


@dataclass
class Score:
    name: str = ""
    fields: dict[str, bool] = field(default_factory=dict)
    items_matched: int = 0
    items_expected: int = 0
    items_returned: int = 0
    answer: dict[str, str | None] = field(default_factory=dict)
    error: str | None = None


def load_cases(golden: Path) -> list[Case]:
    cases = []
    for path in sorted((golden / "labels").glob("*.json")):
        label = json.loads(path.read_text(encoding="utf-8"))
        source = golden / label["source"]
        media_type = MEDIA_TYPES.get(source.suffix.lower())
        if media_type:
            cases.append(Case(path.stem, label, source.read_bytes(), media_type))
    return cases


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).lower().split())


def score(label: dict, receipt: Receipt | None, error: str | None = None) -> Score:
    expected = [Decimal(item["amount"]) for item in label.get("line_items", [])]
    result = Score(items_expected=len(expected), error=error)

    answer = (
        {
            "merchant": receipt.merchant,
            "date": receipt.purchased_on.isoformat() if receipt.purchased_on else None,
            "total": str(receipt.total) if receipt.total is not None else None,
            "currency": receipt.currency,
        }
        if receipt is not None
        else {}
    )

    def accepted(name: str) -> set:
        values = [label[name], *label.get(f"{name}_also", [])]
        if name == "merchant":
            return {_plain(v) if v else None for v in values}
        if name == "total":
            return {Decimal(v) if v else None for v in values}
        return set(values)

    got = {
        "merchant": _plain(receipt.merchant) if receipt and receipt.merchant else None,
        "date": answer.get("date"),
        "total": receipt.total if receipt else None,
        "currency": answer.get("currency"),
    }
    # A field the label leaves out is not scored; a null in the label expects null.
    for name in ("merchant", "date", "total", "currency"):
        if name in label:
            result.fields[name] = receipt is not None and got[name] in accepted(name)

    if receipt is not None:
        result.answer = answer
        returned = Counter(item.total for item in receipt.items)
        result.items_returned = sum(returned.values())
        result.items_matched = sum((Counter(expected) & returned).values())
    return result


async def run_cases(
    extractor: ReceiptExtractor, cases: list[Case], concurrency: int = 4
) -> list[Score]:
    gate = asyncio.Semaphore(concurrency)

    async def one(case: Case) -> Score:
        async with gate:
            try:
                receipt = await extractor.extract(case.image, case.media_type)
                result = score(case.label, receipt)
            except Exception as error:  # noqa: BLE001 - one bad case must not stop the run
                result = score(case.label, None, error=f"{type(error).__name__}: {error}")
        result.name = case.name
        return result

    return await asyncio.gather(*(one(case) for case in cases))


def summarize(scores: list[Score]) -> dict:
    fields: dict[str, dict[str, int]] = {}
    for s in scores:
        for name, ok in s.fields.items():
            tally = fields.setdefault(name, {"correct": 0, "scored": 0})
            tally["scored"] += 1
            tally["correct"] += ok
    return {
        "cases": len(scores),
        "errors": sum(s.error is not None for s in scores),
        "fields": fields,
        "items": {
            "matched": sum(s.items_matched for s in scores),
            "expected": sum(s.items_expected for s in scores),
            "returned": sum(s.items_returned for s in scores),
        },
    }
