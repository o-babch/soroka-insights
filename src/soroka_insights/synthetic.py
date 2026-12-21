"""Deterministic synthetic data: the same seed always gives the same rows."""

import io
import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from PIL import Image, ImageDraw, ImageFont

from soroka_insights.receipts import LineItem, Receipt

CATEGORIES = (
    "groceries",
    "eating_out",
    "transport",
    "utilities",
    "health",
    "kids",
    "home",
    "entertainment",
)

MERCHANTS = {
    "groceries": ["Mercadona", "Lidl", "Carrefour", "Aldi", "Consum"],
    "eating_out": ["Bar Central", "Pizzeria Napoli", "Sushi Go", "Cafe del Mar"],
    "transport": ["Repsol", "Cepsa", "Renfe", "Uber"],
    "utilities": ["Iberdrola", "Movistar", "Aguas de Denia"],
    "health": ["Farmacia Lopez", "Clinica Dental Sonrisa"],
    "kids": ["Toys R Fun", "Escuela de Musica", "Decathlon"],
    "home": ["IKEA", "Leroy Merlin", "Amazon"],
    "entertainment": ["Cinesa", "Spotify", "Netflix", "Steam"],
}

EUR_AMOUNT_RANGE = {
    "groceries": (8, 160),
    "eating_out": (6, 90),
    "transport": (2, 80),
    "utilities": (25, 140),
    "health": (4, 220),
    "kids": (5, 120),
    "home": (5, 400),
    "entertainment": (5, 60),
}

GROCERY_ITEMS = [
    ("Leche entera 1L", Decimal("0.95")),
    ("Pan de molde", Decimal("1.35")),
    ("Huevos L x12", Decimal("2.60")),
    ("Tomates 1kg", Decimal("2.10")),
    ("Aceite de oliva 1L", Decimal("8.95")),
    ("Platanos 1kg", Decimal("1.89")),
    ("Yogur natural x4", Decimal("1.20")),
    ("Pollo entero", Decimal("6.40")),
    ("Arroz 1kg", Decimal("1.25")),
    ("Cafe molido 250g", Decimal("3.15")),
    ("Queso manchego", Decimal("5.80")),
    ("Agua 6x1.5L", Decimal("1.98")),
]

HOUSEHOLDS = ("garcia", "kovalenko", "smith", "novak")
MEMBERS = {
    "garcia": ("Lucia", "Pablo"),
    "kovalenko": ("Olena", "Taras"),
    "smith": ("Emma", "Jack"),
    "novak": ("Petra", "Marek"),
}


@dataclass(frozen=True)
class Expense:
    id: int
    household: str
    member: str
    spent_on: date
    merchant: str
    category: str
    amount: Decimal
    currency: str
    note: str


def generate_expenses(
    seed: int, count: int, start: date = date(2026, 1, 1), days: int = 365
) -> list[Expense]:
    rng = random.Random(seed)  # noqa: S311 - test data, not security
    expenses = []
    for i in range(1, count + 1):
        household = rng.choice(HOUSEHOLDS)
        category = rng.choices(CATEGORIES, weights=(30, 15, 12, 6, 6, 9, 10, 12))[0]
        low, high = EUR_AMOUNT_RANGE[category]
        merchant = rng.choice(MERCHANTS[category])
        amount = Decimal(str(round(rng.uniform(low, high), 2)))
        expenses.append(
            Expense(
                id=i,
                household=household,
                member=rng.choice(MEMBERS[household]),
                spent_on=start + timedelta(days=rng.randrange(days)),
                merchant=merchant,
                category=category,
                amount=amount,
                currency="EUR",
                note=f"{merchant} {category.replace('_', ' ')}",
            )
        )
    return expenses


def generate_receipt(seed: int) -> Receipt:
    rng = random.Random(seed)  # noqa: S311 - test data, not security
    picks = rng.sample(GROCERY_ITEMS, k=rng.randint(3, 8))
    items = []
    for name, price in picks:
        quantity = Decimal(rng.randint(1, 3))
        items.append(LineItem(description=name, quantity=quantity, total=price * quantity))
    return Receipt(
        merchant=rng.choice(MERCHANTS["groceries"]),
        purchased_on=date(2026, 1, 1) + timedelta(days=rng.randrange(365)),
        currency="EUR",
        items=items,
        total=sum((i.total for i in items), Decimal("0")),
    )


def render_receipt(receipt: Receipt) -> bytes:
    font = ImageFont.load_default(size=18)
    lines = [
        receipt.merchant.upper(),
        "C/ Marques de Campo 12, Denia",
        receipt.purchased_on.strftime("%d/%m/%Y") if receipt.purchased_on else "",
        "-" * 32,
    ]
    for item in receipt.items:
        lines.append(f"{int(item.quantity)} x {item.description}")
        lines.append(f"{item.total:>30} EUR")
    lines += ["-" * 32, f"TOTAL {receipt.total:>24} EUR", "", "Gracias por su compra"]

    width, line_height = 420, 26
    image = Image.new("RGB", (width, 40 + line_height * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    for n, text in enumerate(lines):
        draw.text((20, 20 + n * line_height), text, fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
