import json
from datetime import date
from decimal import Decimal

from soroka_insights.evals import Case, load_cases, run_cases, score, summarize
from soroka_insights.receipts import LineItem, Receipt


def receipt(merchant="Consum", purchased_on=date(2026, 8, 6), total="9.36", amounts=("4.95",)):
    return Receipt(
        merchant=merchant,
        purchased_on=purchased_on,
        currency="EUR",
        items=[LineItem(description="x", quantity=1, total=Decimal(a)) for a in amounts],
        total=Decimal(total) if total is not None else None,
    )


LABEL = {
    "merchant": "Consum",
    "date": "2026-08-06",
    "total": "9.36",
    "currency": "EUR",
    "line_items": [{"amount": "4.95"}, {"amount": "2.15"}],
}


def test_load_cases_keeps_image_cases_with_their_media_type(tmp_path):
    (tmp_path / "labels").mkdir()
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "a.jpg").write_bytes(b"jpg")
    (tmp_path / "images" / "b.png").write_bytes(b"png")
    for name, source in [("a", "images/a.jpg"), ("b", "images/b.png"), ("c", "pdf/c.pdf")]:
        (tmp_path / "labels" / f"{name}.json").write_text(json.dumps({"source": source}))

    cases = load_cases(tmp_path)

    assert [(c.name, c.media_type, c.image) for c in cases] == [
        ("a", "image/jpeg", b"jpg"),
        ("b", "image/png", b"png"),
    ]


def test_score_compares_fields_and_counts_items_matched_by_amount():
    result = score(LABEL, receipt(merchant="CONSUM ", amounts=("4.95", "9.99")))

    assert result.fields == {"merchant": True, "date": True, "total": True, "currency": True}
    assert (result.items_matched, result.items_expected, result.items_returned) == (1, 2, 2)
    assert result.answer == {
        "merchant": "CONSUM ",
        "date": "2026-08-06",
        "total": "9.36",
        "currency": "EUR",
    }


def test_score_accepts_a_merchant_from_merchant_also():
    label = {**LABEL, "merchant": "Veritas", "merchant_also": ["Ecoveritas"]}

    assert score(label, receipt(merchant="Ecoveritas")).fields["merchant"] is True


def test_score_ignores_accents_and_case_in_merchant():
    label = {**LABEL, "merchant": "Librería Publics"}

    assert score(label, receipt(merchant="libreria publics")).fields["merchant"] is True


def test_null_date_in_label_expects_no_date():
    label = {**LABEL, "date": None}

    assert score(label, receipt(purchased_on=None)).fields["date"] is True
    assert score(label, receipt(purchased_on=date(2026, 9, 13))).fields["date"] is False


def test_null_merchant_in_label_expects_no_merchant():
    label = {**LABEL, "merchant": None}

    assert score(label, receipt(merchant=None)).fields["merchant"] is True
    assert score(label, receipt(merchant="Sichuan Love Garden")).fields["merchant"] is False


def test_null_total_in_label_expects_no_total():
    label = {**LABEL, "total": None}

    assert score(label, receipt(total=None)).fields["total"] is True
    assert score(label, receipt(total="38.40")).fields["total"] is False


def test_omitted_fields_are_not_scored():
    label = {k: v for k, v in LABEL.items() if k not in ("date", "merchant", "total")}

    assert score(label, receipt()).fields == {"currency": True}


def test_failed_extraction_scores_every_field_false():
    result = score(LABEL, None, error="ExtractionFailed")

    assert set(result.fields.values()) == {False}
    assert result.items_matched == 0
    assert result.error == "ExtractionFailed"


def test_summarize_reports_accuracy_over_scored_cases_only():
    scores = [
        score(LABEL, receipt()),
        score({k: v for k, v in LABEL.items() if k != "total"}, receipt(total="1.00")),
        score(LABEL, None, error="boom"),
    ]

    summary = summarize(scores)

    assert summary["cases"] == 3
    assert summary["errors"] == 1
    assert summary["fields"]["total"] == {"correct": 1, "scored": 2}
    assert summary["items"] == {"matched": 2, "expected": 6, "returned": 2}


class FakeExtractor:
    async def extract(self, image, media_type):
        if image == b"bad":
            raise RuntimeError("API down")
        return receipt()


async def test_run_cases_scores_each_case_and_survives_a_failing_one():
    cases = [Case("good", LABEL, b"ok", "image/png"), Case("bad", LABEL, b"bad", "image/png")]

    scores = await run_cases(FakeExtractor(), cases)

    assert [(s.name, s.error) for s in scores] == [
        ("good", None),
        ("bad", "RuntimeError: API down"),
    ]
    assert scores[0].fields["total"] is True
