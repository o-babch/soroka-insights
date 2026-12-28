from decimal import Decimal

from PIL import Image

from soroka_insights.synthetic import (
    CATEGORIES,
    generate_expenses,
    generate_receipt,
    render_receipt,
)


def test_expenses_are_deterministic_for_a_seed():
    assert generate_expenses(seed=7, count=50) == generate_expenses(seed=7, count=50)
    assert generate_expenses(seed=7, count=50) != generate_expenses(seed=8, count=50)


def test_expenses_have_valid_fields():
    expenses = generate_expenses(seed=1, count=500)

    assert len(expenses) == 500
    assert all(e.amount > 0 for e in expenses)
    assert {e.category for e in expenses} <= set(CATEGORIES)
    assert len({e.household for e in expenses}) > 1


def test_receipt_total_matches_its_items():
    receipt = generate_receipt(seed=3)

    assert receipt.items
    assert receipt.total == sum((i.total for i in receipt.items), Decimal("0"))


def test_render_receipt_returns_png(tmp_path):
    path = tmp_path / "r.png"
    path.write_bytes(render_receipt(generate_receipt(seed=3)))

    with Image.open(path) as image:
        assert image.format == "PNG"
        assert image.height > image.width


def test_receipt_rejects_bad_currency_and_comma_decimals():
    import pytest
    from pydantic import ValidationError

    from soroka_insights.receipts import Receipt

    base = {"merchant": "Lidl", "purchased_on": None, "items": [], "total": "1.90"}
    with pytest.raises(ValidationError):
        Receipt.model_validate({**base, "currency": "euro"})
    with pytest.raises(ValidationError):
        Receipt.model_validate({**base, "currency": "EUR", "total": "1,90"})


def test_receipt_allows_a_missing_merchant():
    from soroka_insights.receipts import Receipt

    receipt = Receipt.model_validate(
        {"merchant": None, "purchased_on": None, "currency": "EUR", "items": [], "total": "1.90"}
    )

    assert receipt.merchant is None


def test_receipt_allows_a_missing_total():
    from soroka_insights.receipts import Receipt

    receipt = Receipt.model_validate(
        {"merchant": "Bank", "purchased_on": None, "currency": "EUR", "items": [], "total": None}
    )

    assert receipt.total is None
