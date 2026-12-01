"""Core pricing calculator combining line items, discounts, and tax."""

from dataclasses import dataclass
from decimal import Decimal

from src.discounts import apply_discount
from src.tax import calculate_tax


@dataclass
class LineItem:
    sku: str
    unit_price: Decimal
    quantity: int


@dataclass
class PriceBreakdown:
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal


class PricingEngine:
    """Computes final order totals for carts and invoices."""

    def __init__(self, currency: str = "USD") -> None:
        self.currency = currency

    def compute_subtotal(self, items: list[LineItem]) -> Decimal:
        total = Decimal("0.00")
        for item in items:
            if item.quantity <= 0:
                raise ValueError(f"Invalid quantity for {item.sku}")
            total += item.unit_price * item.quantity
        return total.quantize(Decimal("0.01"))

    def calculate_total(
        self,
        items: list[LineItem],
        region: str,
        promo_code: str | None = None,
    ) -> PriceBreakdown:
        subtotal = self.compute_subtotal(items)
        discount = apply_discount(subtotal, promo_code)
        taxable_amount = max(Decimal("0.00"), subtotal - discount)
        tax = calculate_tax(taxable_amount, region)
        total = (taxable_amount + tax).quantize(Decimal("0.01"))
        return PriceBreakdown(
            subtotal=subtotal,
            discount=discount,
            tax=tax,
            total=total,
        )
