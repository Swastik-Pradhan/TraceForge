"""Unit tests for pricing and tax calculations."""

from decimal import Decimal
from src.pricing import LineItem, PricingEngine
from src.tax import calculate_tax


def test_calculate_tax_ca():
    assert calculate_tax(Decimal("100.00"), "US-CA") == Decimal("8.25")


def test_pricing_engine_with_promo():
    engine = PricingEngine()
    breakdown = engine.calculate_total(
        items=[LineItem(sku="SKU-1", unit_price=Decimal("50.00"), quantity=2)],
        region="US-CA",
        promo_code="WELCOME10",
    )
    assert breakdown.discount == Decimal("10.00")
    assert breakdown.total == Decimal("97.43")
