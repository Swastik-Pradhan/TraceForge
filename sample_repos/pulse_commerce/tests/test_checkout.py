"""Integration tests for checkout flow."""

from decimal import Decimal
from src.checkout_service import CheckoutService
from src.pricing import LineItem


def test_checkout_confirmed():
    svc = CheckoutService()
    result = svc.process_checkout(
        order_id="ORD-100",
        items=[LineItem(sku="SKU-9", unit_price=Decimal("25.00"), quantity=2)],
        region="UK",
    )
    assert result["status"] == "confirmed"
    assert result["total"] == "60.00"
