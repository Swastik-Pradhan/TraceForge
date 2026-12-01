"""Tax calculation module for Pulse Commerce (Sample Repository)."""

from decimal import Decimal, ROUND_HALF_UP


REGIONAL_TAX_RATES: dict[str, Decimal] = {
    "US-CA": Decimal("0.0825"),
    "US-NY": Decimal("0.08875"),
    "EU-DE": Decimal("0.19"),
    "UK": Decimal("0.20"),
}


def get_tax_rate(region: str) -> Decimal:
    """Return configured tax rate for a region, defaulting to 5%."""
    return REGIONAL_TAX_RATES.get(region.upper(), Decimal("0.05"))


def calculate_tax(subtotal: Decimal, region: str) -> Decimal:
    """Compute rounded tax amount for a subtotal and region."""
    if subtotal < Decimal("0"):
        raise ValueError("Subtotal cannot be negative")
    rate = get_tax_rate(region)
    return (subtotal * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
